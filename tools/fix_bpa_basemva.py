"""
fix_bpa_basemva.py

Fix BPA file: change baseMVA from 100000 to 100,
scaling per-unit R, X, B values in L/T cards using fixed column positions.

BPA L card columns:
  R: 38-43 (F6.5)
  X: 44-49 (F6.5)
  B: 56-61 (F6.5)

BPA T card columns:
  R: 38-43 (F6.5)
  X: 44-49 (F6.5)
"""

from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent
BPA_FILE = PROJECT_ROOT / "output" / "case2016fd_for_bpa_v23.dat"
OLD_BASE = 100000.0
NEW_BASE = 100.0
SCALE = NEW_BASE / OLD_BASE


def scale_field(line, start, end):
    """Extract, scale, and replace an F6.5 field at columns [start, end)."""
    if len(line) <= end:
        return line
    field = line[start:end]
    try:
        val = float(field)
        new_val = val * SCALE
        # Format: F6.5, right-aligned
        if abs(new_val) < 1e-9:
            new_field = '.00000'
        else:
            # F6.5 format: strip leading zero if present to fit in 6 chars
            new_field = f'{new_val:.5f}'
            if new_field.startswith('0.'):
                new_field = new_field[1:]  # '0.12345' -> '.12345'
            if len(new_field) > 6:
                new_field = f'{new_val:.4f}'
                if new_field.startswith('0.'):
                    new_field = new_field[1:]
        # Pad to 6 chars
        new_field = new_field.rjust(6)
        return line[:start] + new_field + line[end:]
    except ValueError:
        return line


def fix():
    print(f"Fixing BPA baseMVA: {OLD_BASE:.0f} -> {NEW_BASE:.0f}")

    with open(BPA_FILE, 'r', encoding='gbk', errors='replace') as f:
        content = f.read()

    # 1. Fix MVA_BASE line
    content = content.replace('/MVA_BASE=100000.0\\', '/MVA_BASE=100.0\\')
    content = content.replace('/MVA_BASE=100000\\', '/MVA_BASE=100.0\\')

    # 2. Fix R, X, B in L and T cards
    lines = content.split('\n')
    new_lines = []
    n_l = 0
    n_t = 0

    for line in lines:
        stripped = line.lstrip()

        if stripped.startswith('L ') and len(line) >= 62:
            # L card: R at 1-idx 39-44 (0-idx 38-43), X at 1-idx 45-50 (0-idx 44-49), B at 1-idx 57-62 (0-idx 56-61)
            line = scale_field(line, 38, 44)  # R
            line = scale_field(line, 44, 50)  # X
            line = scale_field(line, 56, 62)  # B
            n_l += 1

        elif stripped.startswith('T ') and len(line) >= 50:
            # T card: R at 1-idx 39-44 (0-idx 38-43), X at 1-idx 45-50 (0-idx 44-49)
            line = scale_field(line, 38, 44)  # R
            line = scale_field(line, 44, 50)  # X
            n_t += 1

        new_lines.append(line)

    content = '\n'.join(new_lines)

    with open(BPA_FILE, 'w', encoding='gbk', errors='replace') as f:
        f.write(content)

    print(f"Scaled R/X/B in {n_l} L cards and {n_t} T cards")
    print(f"Done: {BPA_FILE}")


if __name__ == '__main__':
    fix()
