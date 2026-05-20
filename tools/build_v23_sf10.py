"""
build_v23_sf10.py

Simple fix: multiply all non-link branch impedances by 10x.
Keeps baseMVA=100000 (where Newton converges).
Reduces losses from 25% to ~3.8%.

Input:  output/case2016fd_clean_split.m
Output: output/case2016fd_v23.m
"""

import re
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent
INPUT_FILE = PROJECT_ROOT / "output" / "case2016fd_clean_split.m"
OUTPUT_FILE = PROJECT_ROOT / "output" / "case2016fd_v23.m"
SF = 10  # impedance scale factor


def format_float(val):
    if abs(val) < 1e-15:
        return '0'
    if abs(val) >= 100:
        return f'{val:.4f}'
    if abs(val) >= 10:
        return f'{val:.5f}'
    if abs(val) >= 1:
        return f'{val:.6f}'
    if abs(val) >= 0.1:
        return f'{val:.7f}'
    if abs(val) >= 0.01:
        return f'{val:.8f}'
    return f'{val:.10f}'


def build():
    print("Building case2016fd_v23 (sf=10x, baseMVA=100000)")

    with open(INPUT_FILE, 'r', encoding='utf-8', errors='replace') as f:
        content = f.read()

    # Parse branches
    m = re.search(r'mpc\.branch\s*=\s*\[(.*?)\];', content, re.DOTALL)
    br_section = m.group(1)
    br_lines = [l.strip() for l in br_section.split('\n') if l.strip() and not l.strip().startswith('%')]

    branches = []
    for l in br_lines:
        parts = l.replace(';', '').split()
        branches.append([float(x) for x in parts[:13]])

    n_link = 0
    new_br_lines = []
    for br in branches:
        R = br[2]
        X = br[3]
        is_link = (abs(R) < 1e-15 and X <= 1e-4)

        new_br = list(br)
        if not is_link:
            new_br[2] = R * SF
            new_br[3] = X * SF
            # Link branch X stays as-is (very small)
        else:
            new_br[4] = 0.0  # link B=0
            n_link += 1

        # Format
        parts = [str(int(new_br[0])), str(int(new_br[1])),
                 format_float(new_br[2]), format_float(new_br[3]), format_float(new_br[4])]
        for j in range(5, 8):
            parts.append(format_float(new_br[j]) if j < len(new_br) else '0')
        parts.append(format_float(new_br[8]) if len(new_br) > 8 else '0')
        parts.append(format_float(new_br[9]) if len(new_br) > 9 else '0')
        parts.append(str(int(new_br[10])) if len(new_br) > 10 else '1')
        for j in range(11, 13):
            parts.append(format_float(new_br[j]) if j < len(new_br) else ('-360' if j == 11 else '360'))
        new_br_lines.append('\t' + '\t'.join(parts) + ';')

    new_br_text = '\n'.join(new_br_lines)

    # Replace in content
    new_content = re.sub(
        r'(mpc\.branch\s*=\s*\[)(.*?)(\];)',
        lambda m: m.group(1) + '\n' + new_br_text + '\n' + m.group(3),
        content, flags=re.DOTALL
    )

    # Update case name
    new_content = new_content.replace('2016FD_CLEAN_SPLIT', '2016FD_V23')

    with open(OUTPUT_FILE, 'w', encoding='utf-8', newline='\n') as f:
        f.write(new_content)

    print(f"Scaled {len(branches) - n_link} branches by {SF}x")
    print(f"Link branches preserved: {n_link}")
    print(f"Wrote {OUTPUT_FILE} ({OUTPUT_FILE.stat().st_size / 1024:.0f} KB)")


if __name__ == '__main__':
    build()
