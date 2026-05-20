"""
build_v23b_100k.py

Variant: keep baseMVA=100000 (where Newton converges),
but rescale impedances to physically reasonable values.

The key insight: if baseMVA=100 fails because the Jacobian becomes singular
with larger per-unit powers, keep baseMVA=100000 and scale impedances UP
to reach physically reasonable values.

Input:  output/case2016fd_clean_split.m (baseMVA=100000)
Output: output/case2016fd_v23.m (baseMVA=100000, physically correct Z)
"""

import re
import math
import numpy as np
from pathlib import Path
from collections import defaultdict

PROJECT_ROOT = Path(__file__).parent.parent
INPUT_FILE = PROJECT_ROOT / "output" / "case2016fd_clean_split.m"
OUTPUT_FILE = PROJECT_ROOT / "output" / "case2016fd_v23.m"

# Same target physical X as build_v23_rescale_z.py
# Target physical X in ohms for each voltage pair
TARGET_X_OHM = {}  # populated below

def _init_targets():
    """Initialize target X dictionary."""
    targets = {}
    # Same-voltage lines
    line_targets = {
        (525, 525): 70, (500, 500): 65, (400, 400): 55,
        (330, 330): 30, (230, 230): 20, (220, 220): 18,
        (115, 115): 10, (110, 110): 8, (66, 66): 3,
        (38.5, 38.5): 2, (38, 38): 2, (37.5, 37.5): 2, (37, 37): 2,
        (36, 36): 2, (35.5, 35.5): 2, (35, 35): 2, (34.5, 34.5): 2, (34, 34): 2,
        (27, 27): 1.5, (26, 26): 1.5, (23.5, 23.5): 1.5, (23, 23): 1.5,
        (22, 22): 1.0, (21, 21): 1.0, (20, 20): 1.0,
        (19, 19): 0.8, (18, 18): 0.8, (16, 16): 0.8,
        (14, 14): 0.7, (12, 12): 0.6, (11, 11): 0.5,
        (10.5, 10.5): 0.5, (10, 10): 0.5, (6.3, 6.3): 0.3,
        (6, 6): 0.3, (1, 1): 0.1, (0.7, 0.7): 0.05,
    }
    targets.update(line_targets)

    # Transformers - comprehensive list by HV level
    tf_targets = {}
    for hv in [525, 500, 400, 340, 330, 230, 220, 210, 209, 199, 198,
                135, 121, 120, 115, 110, 66, 38.5, 38, 37.5, 37, 36, 35.5, 35, 34.5, 34,
                27, 26, 24, 23.5, 23, 22, 21, 20, 19, 18, 16, 14, 12, 11, 10.5, 10, 6.3, 6, 1, 0.7]:
        if hv >= 500:
            base_x = 37
        elif hv >= 400:
            base_x = 30
        elif hv >= 330:
            base_x = 28
        elif hv >= 220:
            base_x = 22
        elif hv >= 200:
            base_x = 20
        elif hv >= 110:
            base_x = 13
        elif hv >= 66:
            base_x = 8
        elif hv >= 30:
            base_x = 5
        elif hv >= 20:
            base_x = 2.5
        elif hv >= 10:
            base_x = 1.5
        else:
            base_x = 0.6
        for lv in [400, 340, 330, 230, 220, 210, 209, 199, 198,
                    135, 121, 120, 115, 110, 66, 38.5, 38, 37.5, 37, 36, 35.5, 35, 34.5, 34,
                    27, 26, 24, 23.5, 23, 22, 21, 20, 19, 18, 16, 14, 12, 11, 10.5, 10, 6.3, 6, 1, 0.7]:
            if lv < hv:
                targets[(hv, lv)] = base_x

    targets.update(tf_targets)
    return targets

TARGET_X_OHM = _init_targets()


def load_mpc_text(filepath):
    with open(filepath, 'r', encoding='utf-8', errors='replace') as f:
        return f.read()


def parse_matrix(text, matrix_name):
    pattern = rf'mpc\.{matrix_name}\s*=\s*\[(.*?)\];'
    m = re.search(pattern, text, re.DOTALL)
    if not m:
        return None
    raw = m.group(1).strip()
    lines = []
    for line in raw.split('\n'):
        line = line.strip()
        if line and not line.startswith('%'):
            if line.endswith(';'):
                line = line[:-1]
            lines.append(line)
    return lines


def parse_line_floats(line):
    return [float(x) for x in line.split()]


def format_float(val):
    if abs(val) < 1e-15:
        return '0'
    if abs(val) >= 1e6:
        return f'{val:.6e}'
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


def std_kv(kv):
    for s in [525, 500, 400, 340, 330, 230, 220, 210, 209, 199, 198,
               135, 121, 120, 115, 110, 66, 38.5, 38, 37.5, 37, 36, 35.5, 35, 34.5, 34,
               27, 26, 24, 23.5, 23, 22, 21, 20, 19, 18, 16, 14, 12, 11,
               10.5, 10, 6.3, 6, 1, 0.7]:
        if abs(kv - s) < 0.5:
            return s
    return round(kv, 1)


def build_v23b():
    print("=" * 60)
    print("Building case2016fd_v23 (baseMVA=100000, physical Z)")
    print("=" * 60)

    content = load_mpc_text(INPUT_FILE)
    old_base_mva = float(re.search(r'baseMVA\s*=\s*([\d.]+)', content).group(1))
    print(f"baseMVA = {old_base_mva:.0f} (keeping)")

    # Parse buses
    bus_lines = parse_matrix(content, 'bus')
    buses = [parse_line_floats(l) for l in bus_lines]
    bus_kv = {int(b[0]): b[9] for b in buses}
    print(f"{len(buses)} buses")

    # Parse branches
    branch_lines = parse_matrix(content, 'branch')
    branches = [parse_line_floats(l) for l in branch_lines]
    print(f"{len(branches)} branches")

    # Count parallel branches
    par_count = defaultdict(int)
    for br in branches:
        f, t = int(br[0]), int(br[1])
        par_count[(min(f,t), max(f,t))] += 1

    # Rescale branches
    print("Rescaling impedances...")
    link_count = 0
    new_branches = []
    no_target = set()
    sf_stats = []

    for br in branches:
        f, t = int(br[0]), int(br[1])
        fkv = bus_kv.get(f, -1)
        tkv = bus_kv.get(t, -1)

        R_old = br[2]
        X_old = br[3]

        # Detect link branches (R=0, very small X)
        if abs(R_old) < 1e-15 and X_old <= 1e-4:
            new_br = list(br)
            # Keep as link but with reasonable small X for baseMVA=100000
            new_br[3] = 0.1  # 0.1 pu at 100k base = very small physical
            new_br[4] = 0.0
            new_branches.append(new_br)
            link_count += 1
            continue

        sfkv = std_kv(fkv)
        stkv = std_kv(tkv)
        hv = max(sfkv, stkv)
        lv = min(sfkv, stkv)
        key = (hv, lv)

        target_x = TARGET_X_OHM.get(key)
        if target_x is None:
            # Fallback
            if abs(hv - lv) < 0.5:
                target_x = hv * 0.05  # rough line estimate
            else:
                target_x = hv * 0.05  # rough transformer estimate
            no_target.add(key)

        # Parallel line adjustment
        if abs(hv - lv) < 0.5:
            n_par = par_count[(min(f,t), max(f,t))]
            if n_par > 1:
                target_x *= n_par

        # Current physical X
        Zbase_old = hv ** 2 / old_base_mva
        X_phys_now = X_old * Zbase_old

        if X_phys_now < 1e-12:
            sf = 1.0
            X_pu_new = target_x / Zbase_old
            R_pu_new = R_old  # keep as-is
        else:
            sf = target_x / X_phys_now
            X_pu_new = X_old * sf
            R_pu_new = R_old * sf

        # Cap R/X ratio
        is_xfmer = abs(sfkv - stkv) > 0.5
        max_rx = 0.05 if is_xfmer else 0.5
        if X_pu_new > 1e-12 and abs(R_pu_new / X_pu_new) > max_rx:
            R_pu_new = X_pu_new * max_rx * (1.0 if R_pu_new > 0 else -1.0)

        sf_stats.append(sf)
        new_br = list(br)
        new_br[2] = R_pu_new
        new_br[3] = X_pu_new
        new_br[4] = 0.0  # B=0 for now
        new_branches.append(new_br)

    # Stats
    if sf_stats:
        sf = np.array(sf_stats)
        print(f"  Scale factors: min={np.min(sf):.1f}x median={np.median(sf):.1f}x max={np.max(sf):.1f}x")
    print(f"  Link branches: {link_count}")
    if no_target:
        print(f"  Missing targets: {len(no_target)} unique pairs")

    # Verify new values
    X_new = np.array([br[3] for br in new_branches])
    R_new = np.array([br[2] for br in new_branches])
    print(f"  New X_pu (100k base): min={np.min(X_new):.4f} max={np.max(X_new):.1f} mean={np.mean(X_new):.2f}")
    print(f"  New R_pu (100k base): min={np.min(R_new):.6f} max={np.max(R_new):.1f} mean={np.mean(R_new):.4f}")

    # Write output
    print("Writing case2016fd_v23.m...")
    new_content = content  # keep baseMVA as is (100000)

    # Replace branch matrix
    br_match = re.search(r'(mpc\.branch\s*=\s*\[)(.*?)(\];)', new_content, re.DOTALL)
    new_br_lines = []
    for br in new_branches:
        parts = [str(int(br[0])), str(int(br[1])),
                 format_float(br[2]), format_float(br[3]), format_float(br[4])]
        for j in range(5, 8):
            parts.append(format_float(br[j]) if j < len(br) else '0')
        parts.append(format_float(br[8]) if len(br) > 8 else '0')
        parts.append(format_float(br[9]) if len(br) > 9 else '0')
        parts.append(str(int(br[10])) if len(br) > 10 else '1')
        for j in range(11, 13):
            parts.append(format_float(br[j]) if j < len(br) else ('-360' if j == 11 else '360'))
        new_br_lines.append('\t' + '\t'.join(parts) + ';')

    new_br_text = '\n'.join(new_br_lines)
    new_content = (new_content[:br_match.start(1)] + br_match.group(1) + '\n' +
                   new_br_text + '\n' + br_match.group(3) + new_content[br_match.end(3):])

    # Update case name
    new_content = new_content.replace('2016FD_CLEAN_SPLIT', '2016FD_V23')

    with open(OUTPUT_FILE, 'w', encoding='utf-8', newline='\n') as f:
        f.write(new_content)

    print(f"Wrote {OUTPUT_FILE} ({OUTPUT_FILE.stat().st_size / 1024:.0f} KB)")
    print("=" * 60)
    print("Build complete: case2016fd_v23.m (baseMVA=100000)")


if __name__ == '__main__':
    build_v23b()
