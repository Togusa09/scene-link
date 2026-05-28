#!/usr/bin/env python3
"""
Quick verification script for SceneLink Publisher.

This script runs a series of checks to ensure the plugin is properly installed
and functional without needing Blender to be open.

Usage:
  python verify_installation.py
  
  or from Blender's Python console:
  exec(open("./verify_installation.py").read())
"""

import os
import sys
from pathlib import Path


def check_plugin_structure():
    """Verify plugin folder structure is correct"""
    print("\n" + "="*60)
    print("CHECK 1: Plugin Folder Structure")
    print("="*60)
    
    plugin_dir = Path(__file__).parent
    required_files = [
        "__init__.py",
        "constants.py",
        "path_utils.py",
        "logging_utils.py",
        "validation.py",
        "operators.py",
        "preferences.py",
        "ui_panel.py",
        "README.md",
        "INSTALLATION.md",
        "TESTING.md",
    ]
    
    required_dirs = [
        "tests",
    ]
    
    all_pass = True
    
    print(f"\nPlugin location: {plugin_dir}")
    print(f"\nChecking required files:")
    
    for filename in required_files:
        filepath = plugin_dir / filename
        exists = filepath.exists()
        status = "✓" if exists else "✗"
        print(f"  {status} {filename}")
        if not exists:
            all_pass = False
    
    print(f"\nChecking required directories:")
    
    for dirname in required_dirs:
        dirpath = plugin_dir / dirname
        exists = dirpath.exists() and dirpath.is_dir()
        status = "✓" if exists else "✗"
        print(f"  {status} {dirname}/")
        if not exists:
            all_pass = False
    
    return all_pass


def check_imports():
    """Verify Python imports work"""
    print("\n" + "="*60)
    print("CHECK 2: Python Module Imports")
    print("="*60)
    
    modules_to_check = [
        ("constants", "Asset types and FBX settings"),
        ("path_utils", "Path generation and validation"),
        ("logging_utils", "Logger with color support"),
        ("validation", "Comprehensive validation framework"),
        ("operators", "Export operators"),
        ("preferences", "Add-on preferences"),
        ("ui_panel", "3D Viewport UI panel"),
    ]
    
    all_pass = True
    plugin_dir = Path(__file__).parent
    sys.path.insert(0, str(plugin_dir.parent))
    
    for module_name, description in modules_to_check:
        try:
            __import__(f"space1_unity_export.{module_name}")
            print(f"  ✓ {module_name:20} - {description}")
        except ImportError as e:
            print(f"  ✗ {module_name:20} - FAILED: {e}")
            all_pass = False
        except Exception as e:
            print(f"  ✗ {module_name:20} - ERROR: {e}")
            all_pass = False
    
    return all_pass


def check_path_utils():
    """Verify path generation logic works"""
    print("\n" + "="*60)
    print("CHECK 3: Path Utilities")
    print("="*60)
    
    try:
        from space1_unity_export import path_utils, constants
        
        # Test 1: General model path
        path, valid = path_utils.generate_export_path(
            asset_type="GENERAL",
            unity_project_root="/path/to/Unity-Project",
            filename="Battery",
        )
        assert valid and "Models" in path
        print("  ✓ General asset path generation")
        
        # Test 2: Splicing plug path
        path, valid = path_utils.generate_export_path(
            asset_type="PLUG",
            faction="CORP",
            role="CORE",
            name="Plug_Corp_SecureLink_Core",
            unity_project_root="/path/to/Unity-Project",
            filename="Plug_Corp_SecureLink_Core",
        )
        assert valid and "Splicing/Factions/Corp/Core" in path
        print("  ✓ Splicing asset path generation")
        
        # Test 3: Path validation
        assert path_utils.is_valid_unity_path("/path/Assets/_Game/Models/Battery.fbx")
        print("  ✓ Path format validation")
        
        # Test 4: Filename extraction
        filename = path_utils.get_filename_from_blend("/path/to/Battery.blend")
        assert filename == "Battery"
        print("  ✓ Filename extraction from .blend")
        
        return True
    except Exception as e:
        print(f"  ✗ Path utilities check failed: {e}")
        return False


def check_validation():
    """Verify validation framework works"""
    print("\n" + "="*60)
    print("CHECK 4: Validation Framework")
    print("="*60)
    
    try:
        from space1_unity_export import validation
        
        # Test 1: Valid metadata
        result = validation.validate_metadata("PLUG", faction="CORP", role="CORE", name="Example_Plug")
        assert result.is_valid
        print("  ✓ Valid metadata validation")
        
        # Test 2: Invalid metadata (missing faction)
        result = validation.validate_metadata("PLUG", faction=None, role="CORE", name="Example_Plug")
        assert not result.is_valid
        print("  ✓ Invalid metadata detection")
        
        # Test 3: Path validation
        result = validation.validate_export_path(
            "/path/Assets/_Game/Models/Battery.fbx",
            check_exists=False
        )
        assert result.is_valid
        print("  ✓ Export path validation")
        
        # Test 4: Filename validation
        result = validation.validate_filename("Battery")
        assert result.is_valid
        print("  ✓ Filename validation")
        
        return True
    except Exception as e:
        print(f"  ✗ Validation check failed: {e}")
        return False


def check_constants():
    """Verify constants are defined correctly"""
    print("\n" + "="*60)
    print("CHECK 5: Plugin Constants")
    print("="*60)
    
    try:
        from space1_unity_export import constants
        
        # Check ASSET_TYPES
        assert "PLUG" in constants.ASSET_TYPES
        assert "SOCKET" in constants.ASSET_TYPES
        assert "CONTROL" in constants.ASSET_TYPES
        assert "GENERAL" in constants.ASSET_TYPES
        print(f"  ✓ Asset types defined ({len(constants.ASSET_TYPES)} types)")
        
        # Check FAMILIES
        assert "CORP" in constants.FAMILIES
        assert "LEGACY" in constants.FAMILIES
        assert "ARES" in constants.FAMILIES
        assert "LEGACY" in constants.FAMILIES
        print(f"  ✓ Families defined ({len(constants.FAMILIES)} families)")
        
        # Check ROLES
        assert "CORE" in constants.ROLES
        assert "POWERHV" in constants.ROLES
        assert "DATADIGITAL" in constants.ROLES
        assert "CONTROLANALOG" in constants.ROLES
        assert "SUITUMBILICAL" in constants.ROLES
        print(f"  ✓ Roles defined ({len(constants.ROLES)} roles)")
        
        # Check FBX settings
        assert "use_visible" in constants.FBX_EXPORT_SETTINGS
        assert "axis_forward" in constants.FBX_EXPORT_SETTINGS
        assert "axis_up" in constants.FBX_EXPORT_SETTINGS
        print(f"  ✓ FBX export settings configured")
        
        # Check BL_INFO
        assert constants.BL_INFO["name"] == "SceneLink Publisher"
        assert constants.BL_INFO["blender"] >= (5, 0, 0)
        print(f"  ✓ Plugin metadata (v{constants.BL_INFO['version']})")
        
        return True
    except Exception as e:
        print(f"  ✗ Constants check failed: {e}")
        return False


def run_unit_tests():
    """Run unit tests if pytest is available"""
    print("\n" + "="*60)
    print("CHECK 6: Unit Tests")
    print("="*60)
    
    try:
        import pytest
        
        test_dir = Path(__file__).parent / "tests"
        if test_dir.exists():
            print(f"\nRunning pytest in {test_dir}")
            result = pytest.main(["-v", str(test_dir)])
            return result == 0
        else:
            print("  ⚠ Tests directory not found")
            return None
    except ImportError:
        print("  ⚠ pytest not installed; skipping unit tests")
        print("    Install with: pip install pytest")
        return None
    except Exception as e:
        print(f"  ✗ Test execution failed: {e}")
        return False


def print_summary(results):
    """Print summary of all checks"""
    print("\n" + "="*60)
    print("VERIFICATION SUMMARY")
    print("="*60)
    
    checks = [
        ("Plugin Structure", results[0]),
        ("Module Imports", results[1]),
        ("Path Utilities", results[2]),
        ("Validation Framework", results[3]),
        ("Plugin Constants", results[4]),
        ("Unit Tests", results[5]),
    ]
    
    passed = sum(1 for _, result in checks if result is True)
    failed = sum(1 for _, result in checks if result is False)
    skipped = sum(1 for _, result in checks if result is None)
    
    print()
    for name, result in checks:
        if result is True:
            status = "✓ PASS"
        elif result is False:
            status = "✗ FAIL"
        else:
            status = "⊘ SKIP"
        print(f"  {status:8} {name}")
    
    print()
    if failed == 0 and passed > 0:
        print(f"✓ All checks passed! ({passed} passed, {skipped} skipped)")
        return True
    elif failed > 0:
        print(f"✗ Some checks failed: {passed} passed, {failed} failed, {skipped} skipped")
        print("\nNext steps:")
        print("  1. Check the output above for details")
        print("  2. Verify plugin installation (see INSTALLATION.md)")
        print("  3. Check System Console in Blender for error messages")
        return False
    else:
        print(f"⊘ Could not verify all checks ({skipped} skipped)")
        return None


def main():
    """Run all verification checks"""
    print("\n" + "="*60)
    print("SceneLink Publisher - Installation Verification")
    print("="*60)
    
    results = [
        check_plugin_structure(),
        check_imports(),
        check_path_utils(),
        check_validation(),
        check_constants(),
        run_unit_tests(),
    ]
    
    success = print_summary(results)
    
    print("\n" + "="*60)
    if success:
        print("Installation verified! You're ready to use the plugin.")
        print("\nNext steps:")
        print("  1. See INSTALLATION.md for Blender setup")
        print("  2. See TESTING.md for manual testing guide")
        print("  3. See README.md for usage documentation")
    elif success is None:
        print("Some checks were skipped. Review output above.")
    else:
        print("Please resolve issues above before using the plugin.")
    print("="*60 + "\n")
    
    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main())
