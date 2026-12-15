param(
    [string]$OutputDirectory = "dist",
    [switch]$SkipTests,
    [switch]$Clean,
    [switch]$BootstrapDeps
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$packageName = "scene_link"
$packageDir = Join-Path $scriptDir $packageName
$outputDir = Join-Path $scriptDir $OutputDirectory
$tempRoot = Join-Path $scriptDir ".build_tmp"
$stagingDir = Join-Path $tempRoot $packageName

Write-Host "=== SceneLink Publisher Blender Add-on Build ===" -ForegroundColor Cyan
Write-Host "Package directory: $packageDir"
Write-Host "Output directory: $outputDir"

if ($Clean) {
    if (Test-Path $outputDir) {
        Remove-Item -Path $outputDir -Recurse -Force
    }
    if (Test-Path $tempRoot) {
        Remove-Item -Path $tempRoot -Recurse -Force
    }
}

New-Item -ItemType Directory -Path $outputDir -Force | Out-Null

function Require-Command {
    param([Parameter(Mandatory = $true)][string]$Name)
    if (-not (Get-Command $Name -ErrorAction SilentlyContinue)) {
        throw "Required command '$Name' was not found in PATH."
    }
}

function Get-PythonExe {
    # Prefer repository-local venv Python when present
    $repoVenv = Join-Path $scriptDir ".venv\Scripts\python.exe"
    if (Test-Path $repoVenv) {
        return $repoVenv
    }

    # Windows: try plain python on PATH
    $py = Get-Command python -ErrorAction SilentlyContinue
    if ($py) { return $py.Path }

    throw "Could not locate a Python executable. Ensure 'python' is on PATH or create a .venv in the repository root."
}

function Sync-UnityPackage {
    # Copies tests/fixtures/config into the Unity package and writes missing .meta files.
    Write-Host "Syncing Unity package fixtures..." -ForegroundColor Yellow
    $pythonExe = Get-PythonExe
    Push-Location $scriptDir
    try {
        & $pythonExe -m tests.unity_package
        if ($LASTEXITCODE -ne 0) {
            throw "Syncing the Unity package fixtures failed."
        }
    }
    finally {
        Pop-Location
    }
}

function Run-Tests {
    Write-Host "Running unit tests..." -ForegroundColor Yellow

    # Use headless unit tests only (no Blender runtime needed).
    $pythonExe = Get-PythonExe

    # Verify pytest available
    try {
        & $pythonExe -m pytest --version > $null 2>&1
    }
    catch {
        throw "pytest is not available for $pythonExe. Install test dependencies or run build with -BootstrapDeps to create a venv and install dev deps."
    }

    & $pythonExe -m pytest "$scriptDir\tests" -q
    if ($LASTEXITCODE -ne 0) {
        throw "Unit tests failed. Packaging aborted."
    }

    Write-Host "Tests passed." -ForegroundColor Green
}

function Get-PluginVersion {
    $initPath = Join-Path $packageDir "__init__.py"
    $content = Get-Content -Path $initPath -Raw

    $versionMatch = [regex]::Match($content, '"version"\s*:\s*\((\d+)\s*,\s*(\d+)\s*,\s*(\d+)\)')
    if (-not $versionMatch.Success) {
        throw "Could not parse plugin version from __init__.py"
    }

    $blenderMatch = [regex]::Match($content, '"blender"\s*:\s*\((\d+)\s*,\s*(\d+)\s*,\s*(\d+)\)')
    if (-not $blenderMatch.Success) {
        throw "Could not parse Blender compatibility from __init__.py"
    }

    $major = [int]$blenderMatch.Groups[1].Value
    if ($major -lt 5) {
        throw "Blender compatibility must be 5.0+ (found $($blenderMatch.Groups[1].Value).$($blenderMatch.Groups[2].Value).$($blenderMatch.Groups[3].Value))."
    }

    $version = "$($versionMatch.Groups[1].Value).$($versionMatch.Groups[2].Value).$($versionMatch.Groups[3].Value)"
    return $version
}

function Stage-Files {
    Write-Host "Staging files..." -ForegroundColor Yellow

    if (Test-Path $tempRoot) {
        Remove-Item -Path $tempRoot -Recurse -Force
    }

    New-Item -ItemType Directory -Path $stagingDir -Force | Out-Null

    $sourceFiles = Get-ChildItem -Path $packageDir -Recurse -File

    foreach ($file in $sourceFiles) {
        $relative = $file.FullName.Substring($packageDir.Length).TrimStart([char[]]"\\/")
        $normalized = $relative -replace '/', '\\'

        $skip = (
            $normalized -like "dist\\*" -or
            $normalized -like ".build_tmp\\*" -or
            $normalized -like ".pytest_cache\\*" -or
            $normalized -like "*\\.pytest_cache\\*" -or
            $normalized -like "__pycache__\\*" -or
            $normalized -like "*\\__pycache__\\*" -or
            $normalized -like "*.pyc" -or
            $normalized -like "*.pyo"
        )

        if ($skip) {
            continue
        }

        $destination = Join-Path $stagingDir $relative
        $destinationDir = Split-Path -Parent $destination
        New-Item -ItemType Directory -Path $destinationDir -Force | Out-Null
        Copy-Item -Path $file.FullName -Destination $destination -Force
    }

    Write-Host "Staging complete." -ForegroundColor Green
}

function Build-Package {
    param([Parameter(Mandatory = $true)][string]$Version)

    $zipName = "$packageName-v$Version-blender5.zip"
    $zipPath = Join-Path $outputDir $zipName
    $hashPath = "$zipPath-sha256.txt"

    if (Test-Path $zipPath) {
        Remove-Item -Path $zipPath -Force
    }

    Write-Host "Creating package: $zipName" -ForegroundColor Yellow
    Compress-Archive -Path $stagingDir -DestinationPath $zipPath -CompressionLevel Optimal

    $hash = (Get-FileHash -Path $zipPath -Algorithm SHA256).Hash
    "$hash  $zipName" | Set-Content -Path $hashPath

    Write-Host "Package created: $zipPath" -ForegroundColor Green
    Write-Host "SHA256 written: $hashPath" -ForegroundColor Green
}

try {
    if ($BootstrapDeps) {
        Write-Host "Bootstrapping dev dependencies into .venv..." -ForegroundColor Yellow
        $venvPath = Join-Path $scriptDir ".venv"
        if (-not (Test-Path $venvPath)) {
            & python -m venv $venvPath
        }

        $pipExe = Join-Path $venvPath "Scripts\python.exe"
        if (-not (Test-Path $pipExe)) { $pipExe = Get-PythonExe }

        $reqFile = Join-Path $scriptDir "dev-requirements.txt"
        if (Test-Path $reqFile) {
            Write-Host "Installing dev requirements from $reqFile" -ForegroundColor Yellow
            & $pipExe -m pip install -r $reqFile
        } else {
            Write-Host "No dev-requirements.txt found; skipping bootstrap install." -ForegroundColor DarkYellow
        }
    }

    Sync-UnityPackage

    if (-not $SkipTests) {
        Run-Tests
    }
    else {
        Write-Host "Skipping tests by request." -ForegroundColor DarkYellow
    }

    $version = Get-PluginVersion
    Write-Host "Detected plugin version: $version"

    Stage-Files
    Build-Package -Version $version

    Write-Host "Build complete." -ForegroundColor Cyan
    exit 0
}
catch {
    Write-Error $_
    exit 1
}
finally {
    if (Test-Path $tempRoot) {
        Remove-Item -Path $tempRoot -Recurse -Force
    }
}
