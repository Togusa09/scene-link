# Auto-increment patch version for Blender plugin
# Usage: Run this script before build/export to increment the patch version in __init__.py

# Auto-increment patch version for Blender plugin
# Usage: Run this script before build/export to increment the patch version in __init__.py

import re
import os

INIT_FILE = os.path.join(os.path.dirname(__file__), '__init__.py')
VERSION_PATTERN = re.compile(r'(\s*"version"\s*:\s*\()(\d+)\s*,\s*(\d+)\s*,\s*(\d+)(\))')

with open(INIT_FILE, 'r', encoding='utf-8') as f:
    lines = f.readlines()


# Always preserve trailing comma after version tuple
for i, line in enumerate(lines):
    match = VERSION_PATTERN.search(line)
    if match:
        major, minor, patch = int(match.group(2)), int(match.group(3)), int(match.group(4))
        patch += 1
        # Check if the line already ends with a comma (ignoring whitespace)
        trailing = ',' if not line.rstrip().endswith(',') else ''
        new_line = f'{match.group(1)}{major}, {minor}, {patch}{match.group(5)}{trailing}\n'
        lines[i] = new_line
        print(f'Updated version: {major}.{minor}.{patch-1} -> {major}.{minor}.{patch}')
        break
else:
    raise RuntimeError('Could not find version tuple in __init__.py')

with open(INIT_FILE, 'w', encoding='utf-8') as f:
    f.writelines(lines)

def bump_version_in_file(file_path):
    VERSION_PATTERN = re.compile(r'(\s*"version"\s*:\s*\()(\d+)\s*,\s*(\d+)\s*,\s*(\d+)(\))')
    with open(file_path, 'r', encoding='utf-8') as f:
        lines = f.readlines()
    for i, line in enumerate(lines):
        match = VERSION_PATTERN.search(line)
        if match:
            major, minor, patch = int(match.group(2)), int(match.group(3)), int(match.group(4))
            patch += 1
            # Always enforce a trailing comma after the version tuple
            new_line = f'{match.group(1)}{major}, {minor}, {patch}{match.group(5)},\n'
            lines[i] = new_line
            print(f'Updated {os.path.basename(file_path)}: {major}.{minor}.{patch-1} -> {major}.{minor}.{patch}')
            break
    else:
        raise RuntimeError(f'Could not find version tuple in {file_path}')
    with open(file_path, 'w', encoding='utf-8') as f:
        f.writelines(lines)
    return major, minor, patch

plugin_dir = os.path.dirname(__file__)
init_file = os.path.join(plugin_dir, '__init__.py')
constants_file = os.path.join(plugin_dir, 'constants.py')

# Bump version in __init__.py (trailing comma enforced)
major, minor, patch = bump_version_in_file(init_file)
# Bump version in constants.py (trailing comma enforced)
bump_version_in_file(constants_file)
