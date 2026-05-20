"""
build_v23_rescale_z.py

Rescale branch impedances in case2016fd_clean_split.m to physically reasonable
values, then switch to baseMVA=100.

Input:  output/case2016fd_clean_split.m (baseMVA=100000)
Output: output/case2016fd_v23.m (baseMVA=100)
"""

import re
import copy
import math
from pathlib import Path
from collections import defaultdict

PROJECT_ROOT = Path(__file__).parent.parent
INPUT_FILE = PROJECT_ROOT / "output" / "case2016fd_clean_split.m"
OUTPUT_FILE = PROJECT_ROOT / "output" / "case2016fd_v23.m"

# Target physical X in ohms for each voltage pair (HV, LV)
# For lines (same kV): X = 0.35 ohm/km * typical line length
# For transformers: X = 10% on typical MVA base at HV side
# Key: (kv_high, kv_low) with kv_high >= kv_low
TARGET_X_OHM = {
    # Same-voltage transmission lines
    (525, 525): 70.0,    # 0.35 ohm/km * 200km
    (500, 500): 65.0,    # 0.35 ohm/km * 185km
    (400, 400): 55.0,
    (330, 330): 30.0,
    (230, 230): 20.0,    # 0.35 ohm/km * 57km
    (220, 220): 18.0,    # 0.35 ohm/km * 51km
    (115, 115): 10.0,    # 0.35 ohm/km * 29km
    (110, 110): 8.0,     # 0.35 ohm/km * 23km
    (66,  66):  3.0,
    (38,  38):  2.0,
    (37,  37):  2.0,
    (37.5, 37.5): 2.0,
    (36,  36):  2.0,
    (35,  35):  2.0,
    (34,  34):  2.0,
    (27,  27):  1.5,
    (26,  26):  1.5,
    (22,  22):  1.0,
    (20,  20):  1.0,
    (16,  16):  0.8,
    (14,  14):  0.7,
    (11,  11):  0.5,
    (10.5, 10.5): 0.5,
    (10,  10):  0.5,
    (6,   6):   0.3,
    (6.3, 6.3): 0.3,
    (0.7, 0.7): 0.05,

    # Transformers: X = 10% on typical MVA base, at HV side
    # 525kV system
    (525, 500): 37.0,
    (525, 400): 37.0,
    (525, 340): 37.0,
    (525, 330): 37.0,
    (525, 230): 37.0,   # 10% * 525²/750MVA = 36.8 ohm
    (525, 220): 37.0,
    (525, 210): 37.0,
    (525, 209): 37.0,
    (525, 199): 37.0,
    (525, 198): 37.0,
    (525, 135): 37.0,
    (525, 115): 37.0,
    (525, 110): 37.0,
    (525, 38):  37.0,
    (525, 37):  37.0,
    (525, 36):  37.0,
    (525, 35):  37.0,
    (525, 34):  37.0,
    (525, 27):  37.0,
    (525, 26):  37.0,
    (525, 22):  37.0,
    (525, 20):  37.0,
    (525, 16):  37.0,
    (525, 10):  37.0,
    (525, 6):   37.0,

    # 500kV system
    (500, 400): 35.0,
    (500, 230): 35.0,   # 10% * 500²/700MVA
    (500, 220): 35.0,
    (500, 115): 35.0,
    (500, 110): 35.0,
    (500, 37):  35.0,
    (500, 35):  35.0,
    (500, 27):  35.0,
    (500, 26):  35.0,
    (500, 20):  35.0,
    (500, 10):  35.0,

    # 400kV system
    (400, 230): 28.0,
    (400, 220): 28.0,
    (400, 115): 28.0,
    (400, 110): 28.0,
    (400, 26):  28.0,
    (400, 24):  28.0,
    (400, 23):  28.0,
    (400, 20):  28.0,

    # 230kV system
    (230, 135): 22.0,   # 10% * 230²/240MVA
    (230, 115): 22.0,
    (230, 110): 22.0,
    (230, 38):  22.0,
    (230, 37):  22.0,
    (230, 36):  22.0,
    (230, 35):  22.0,
    (230, 34):  22.0,
    (230, 27):  22.0,
    (230, 26):  22.0,
    (230, 22):  22.0,
    (230, 20):  22.0,
    (230, 18):  22.0,
    (230, 16):  22.0,
    (230, 14):  22.0,
    (230, 10):  22.0,
    (230, 6):   22.0,

    # 220kV system
    (220, 120): 20.0,   # 10% * 220²/240MVA
    (220, 115): 20.0,
    (220, 110): 20.0,
    (220, 66):  20.0,
    (220, 38):  20.0,
    (220, 37):  20.0,
    (220, 35):  20.0,
    (220, 34):  20.0,
    (220, 27):  20.0,
    (220, 26):  20.0,
    (220, 22):  20.0,
    (220, 21):  20.0,
    (220, 20):  20.0,
    (220, 19):  20.0,
    (220, 18):  20.0,
    (220, 16):  20.0,
    (220, 14):  20.0,
    (220, 10):  20.0,
    (220, 6):   20.0,

    # 115kV system
    (115, 38):  13.0,   # 10% * 115²/100MVA
    (115, 37):  13.0,
    (115, 35):  13.0,
    (115, 27):  13.0,
    (115, 26):  13.0,
    (115, 23):  13.0,
    (115, 22):  13.0,
    (115, 20):  13.0,
    (115, 16):  13.0,
    (115, 14):  13.0,
    (115, 12):  13.0,
    (115, 11):  13.0,
    (115, 10):  13.0,
    (115, 6):   13.0,

    # 110kV system
    (110, 38):  12.0,   # 10% * 110²/100MVA
    (110, 37):  12.0,
    (110, 35):  12.0,
    (110, 27):  12.0,
    (110, 22):  12.0,
    (110, 20):  12.0,
    (110, 16):  12.0,
    (110, 14):  12.0,
    (110, 10):  12.0,
    (110, 6):   12.0,

    # 66kV
    (66, 38):  8.0,
    (66, 37):  8.0,
    (66, 35):  8.0,
    (66, 20):  8.0,
    (66, 10):  8.0,

    # 38kV and below distribution
    (38, 37):  5.0,     # 10% * 37²/25MVA
    (38, 36):  5.0,
    (38, 35):  5.0,
    (38, 27):  5.0,
    (38, 22):  5.0,
    (38, 20):  5.0,
    (38, 11):  5.0,
    (38, 10):  5.0,
    (38, 6):   5.0,

    (37, 36):  4.5,
    (37, 35):  4.5,
    (37, 27):  4.5,
    (37, 22):  4.5,
    (37, 20):  4.5,
    (37, 10):  4.5,
    (37, 6):   4.5,

    (35, 27):  4.0,
    (35, 22):  4.0,
    (35, 20):  4.0,
    (35, 11):  4.0,
    (35, 10):  4.0,
    (35, 6):   4.0,

    (27, 10):  2.5,
    (27, 6):   2.5,
    (26, 10):  2.5,
    (26, 6):   2.5,

    (22, 14):  2.0,
    (22, 10):  2.0,
    (22, 6):   2.0,

    (20, 16):  1.5,
    (20, 14):  1.5,
    (20, 10):  1.5,
    (20, 6):   1.5,

    (18, 6):   1.2,
    (16, 6):   1.0,
    (14, 10):  1.0,
    (14, 6):   0.8,

    (10, 6):   0.6,
    (10, 1):   0.6,
    (6.3, 6.3): 0.3,
    (6,  1):   0.3,

    # Additional distribution-level voltage pairs
    (38.5, 38.5): 2.0,
    (38.5, 38): 5.0, (38.5, 37.5): 5.0, (38.5, 37): 5.0,
    (38.5, 36): 5.0, (38.5, 35.5): 5.0, (38.5, 35): 5.0,
    (38.5, 34.5): 5.0, (38.5, 27): 5.0, (38.5, 22): 5.0,
    (38.5, 20): 5.0, (38.5, 11): 5.0, (38.5, 10.5): 5.0,
    (38.5, 10): 5.0, (38.5, 6.3): 5.0, (38.5, 6): 5.0,

    (37.5, 37.5): 2.0, (37.5, 37): 4.5, (37.5, 36): 4.5,
    (37.5, 35.5): 4.5, (37.5, 35): 4.5, (37.5, 34.5): 4.5,
    (37.5, 27): 4.5, (37.5, 22): 4.5, (37.5, 20): 4.5,
    (37.5, 10.5): 4.5, (37.5, 10): 4.5, (37.5, 6.3): 4.5, (37.5, 6): 4.5,

    (35.5, 35.5): 2.0, (35.5, 35): 4.0, (35.5, 34.5): 4.0,
    (35.5, 27): 4.0, (35.5, 22): 4.0, (35.5, 20): 4.0,
    (35.5, 14): 4.0, (35.5, 11): 4.0, (35.5, 10.5): 4.0,
    (35.5, 10): 4.0, (35.5, 6.3): 4.0, (35.5, 6): 4.0,

    (34.5, 34.5): 2.0, (34.5, 27): 4.0, (34.5, 10.5): 4.0,
    (34.5, 10): 4.0, (34.5, 6.3): 4.0, (34.5, 6): 4.0,

    (26, 24): 2.5, (26, 23.5): 2.5,
    (23.5, 23.5): 1.5, (23, 23): 1.5,
    (23.5, 10.5): 2.0, (23.5, 10): 2.0, (23.5, 6.3): 2.0, (23.5, 6): 2.0,

    (22, 21): 2.0, (22, 20): 2.0, (22, 10.5): 2.0,
    (21, 10.5): 2.0, (21, 10): 2.0,
    (19, 6.3): 1.5, (19, 6): 1.5,
    (18, 10.5): 1.5, (18, 10): 1.5,
    (16, 10.5): 1.5, (16, 10): 1.5,
    (14, 11): 1.0, (14, 10.5): 1.0,
    (12, 6.3): 1.0, (12, 6): 1.0,
    (11, 6.3): 0.8, (11, 6): 0.8,

    (10.5, 10.5): 0.5, (10.5, 10): 0.6, (10.5, 6.3): 0.6,
    (10.5, 6): 0.6, (10.5, 1): 0.6, (10.5, 0.7): 0.5,
    (10, 0.7): 0.5,
    (6.3, 1): 0.3, (6, 0.7): 0.2,
    (1, 0.7): 0.1, (0.7, 0.7): 0.05,
}


def load_mpc_text(filepath):
    """Read MATPOWER case file as text."""
    with open(filepath, 'r', encoding='utf-8', errors='replace') as f:
        return f.read()


def parse_matrix(text, matrix_name):
    """Parse a MATPOWER matrix like mpc.bus = [...];"""
    pattern = rf'mpc\.{matrix_name}\s*=\s*\[(.*?)\];'
    m = re.search(pattern, text, re.DOTALL)
    if not m:
        return None
    raw = m.group(1).strip()
    lines = []
    for line in raw.split('\n'):
        line = line.strip()
        if line and not line.startswith('%'):
            # Remove trailing semicolon
            if line.endswith(';'):
                line = line[:-1]
            lines.append(line)
    return lines


def parse_bus_line(line):
    """Parse a single bus data line into list of floats."""
    parts = line.split()
    return [float(x) for x in parts]


def parse_branch_line(line):
    """Parse a single branch data line into list of floats."""
    parts = line.split()
    return [float(x) for x in parts]


def format_float(val, width=0):
    """Format a float compactly, preserving precision."""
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
    # Use scientific for very small values
    return f'{val:.10f}'


def build_v23():
    print("=" * 60)
    print("Building case2016fd_v23: Rescale Z -> baseMVA=100")
    print("=" * 60)

    # 1. Read input file
    print("\n[1] Reading case2016fd_clean_split.m...")
    content = load_mpc_text(INPUT_FILE)
    lines_all = content.split('\n')

    # 2. Parse baseMVA
    m = re.search(r'baseMVA\s*=\s*([\d.]+)', content)
    old_base_mva = float(m.group(1))
    print(f"    Old baseMVA = {old_base_mva:.0f}")

    # 3. Parse bus data
    print("[2] Parsing bus data...")
    bus_lines = parse_matrix(content, 'bus')
    buses = []
    for line in bus_lines:
        buses.append(parse_bus_line(line))
    n_bus = len(buses)
    print(f"    {n_bus} buses")

    # Build bus_id -> baseKV map
    bus_kv = {}
    for b in buses:
        bus_id = int(b[0])
        kv = b[9]
        bus_kv[bus_id] = kv

    # 4. Parse branch data
    print("[3] Parsing branch data...")
    branch_lines = parse_matrix(content, 'branch')
    branches = []
    for line in branch_lines:
        branches.append(parse_branch_line(line))
    n_br = len(branches)
    print(f"    {n_br} branches")

    # 5. Parse gen data
    print("[4] Parsing generator data...")
    gen_lines = parse_matrix(content, 'gen')
    gens = []
    for line in gen_lines:
        gens.append(parse_branch_line(line))
    print(f"    {len(gens)} generators")

    # 6. Parse gencost data (if present)
    gencost_lines = parse_matrix(content, 'gencost')
    print(f"    {len(gencost_lines) if gencost_lines else 0} gencost entries")

    # 7. Standardize voltage levels
    def std_kv(kv):
        """Round to standard voltage level."""
        for s in [525, 500, 400, 340, 330, 230, 220, 210, 209, 199, 198,
                   135, 121, 120, 115, 110, 66, 38.5, 38, 37.5, 37, 36, 35.5, 35, 34.5, 34,
                   27, 26, 24, 23.5, 23, 22, 21, 20, 19, 18, 16, 14, 12, 11,
                   10.5, 10, 6.3, 6, 1, 0.7]:
            if abs(kv - s) < 0.5:
                return s
        return round(kv, 1)

    # 6.5 Fix clearly corrupt generator data and redistribute excess
    # Only fix values that are physically impossible for a SINGLE unit
    # (>3000 MW is impossible for any single generator)
    # Redistribute the removed generation to other generators proportionally
    print("[4.5] Fixing corrupt generator data...")
    MAX_SINGLE_GEN_MW = 3000
    removed_pg = 0.0
    new_gens = []
    for g in gens:
        new_g = list(g)
        if len(new_g) > 1 and new_g[1] > MAX_SINGLE_GEN_MW:
            old_pg = new_g[1]
            removed_pg += (old_pg - MAX_SINGLE_GEN_MW)
            new_g[1] = MAX_SINGLE_GEN_MW
            print(f"    FIXED: gen bus={int(g[0])} Pg {old_pg:.0f} -> {MAX_SINGLE_GEN_MW} MW")
        new_gens.append(new_g)

    if removed_pg > 0:
        # Redistribute removed generation to other online generators proportionally
        total_eligible_pg = sum(g[1] for g in new_gens if g[1] > 0 and g[1] <= MAX_SINGLE_GEN_MW)
        if total_eligible_pg > 0:
            print(f"    Redistributing {removed_pg:.0f} MW to {sum(1 for g in new_gens if g[1] > 0)} gens...")
            for g in new_gens:
                if g[1] > 0 and g[1] <= MAX_SINGLE_GEN_MW:
                    share = g[1] / total_eligible_pg
                    g[1] += removed_pg * share

    new_gens_final = []
    for g in new_gens:
        # Ensure no gen exceeds MAX after redistribution
        if g[1] > MAX_SINGLE_GEN_MW:
            g[1] = MAX_SINGLE_GEN_MW
        new_gens_final.append(g)

    gens = new_gens_final
    Pg_total = sum(g[1] for g in gens)
    print(f"    After fix: total Pg = {Pg_total:.0f} MW")

    # 8. Count parallel branches between same bus pairs
    print("[5] Counting parallel branches...")
    parallel_count = defaultdict(int)
    for br in branches:
        f = int(br[0])
        t = int(br[1])
        key = (min(f, t), max(f, t))
        parallel_count[key] += 1

    # 9. Compute scale factors and rescale
    print("[6] Computing scale factors and rescaling...")
    link_mask = []  # track which branches are link branches
    scale_factors = []
    no_target = []
    new_branches = []

    for i, br in enumerate(branches):
        f = int(br[0])
        t = int(br[1])
        fkv = bus_kv.get(f, -1)
        tkv = bus_kv.get(t, -1)

        if fkv < 0 or tkv < 0:
            print(f"    WARNING: branch {i} has unknown bus kV, skipping scaling")
            new_branches.append(list(br))
            link_mask.append(False)
            scale_factors.append(1.0)
            continue

        sfkv = std_kv(fkv)
        stkv = std_kv(tkv)

        # Identify link branches: R=0 and X very small
        R_old = br[2]
        X_old = br[3]
        is_link = (abs(R_old) < 1e-15 and X_old <= 1e-4)
        link_mask.append(is_link)

        if is_link:
            # Link branch: set X=1e-5 pu at baseMVA=100
            new_br = list(br)
            new_br[2] = 0.0  # R
            new_br[3] = 1e-5  # X
            new_br[4] = 0.0  # B
            new_branches.append(new_br)
            scale_factors.append(1.0)
            continue

        # Determine voltage key
        hv = max(sfkv, stkv)
        lv = min(sfkv, stkv)
        key = (hv, lv)

        # Look up target X
        target_x = TARGET_X_OHM.get(key)
        if target_x is None:
            # Fallback: estimate
            if abs(hv - lv) < 0.5:
                # Line
                if hv >= 400:
                    target_x = hv * 0.13
                elif hv >= 200:
                    target_x = hv * 0.09
                elif hv >= 100:
                    target_x = hv * 0.08
                elif hv >= 30:
                    target_x = hv * 0.05
                else:
                    target_x = hv * 0.04
            else:
                # Transformer: X = 10% on (0.8 * hv * hv / 100) base
                target_x = 0.1 * hv * hv / (0.8 * hv)
                target_x = hv * 0.125  # simplified
            no_target.append(key)

        # For parallel lines: divide target by n_parallel to get per-line target
        par_key = (min(f, t), max(f, t))
        n_par = parallel_count[par_key]
        if abs(hv - lv) < 0.5 and n_par > 1:
            # Each parallel line should have higher impedance
            target_x = target_x * n_par

        # Current physical X at HV side
        Zbase_old = hv ** 2 / old_base_mva
        X_phys_now = X_old * Zbase_old

        if X_phys_now < 1e-12:
            # Zero X, can't scale - use target directly
            sf = 1.0
            X_pu_new = target_x / (hv ** 2 / 100.0)
            R_pu_new = R_old * 0.001  # just scale R to baseMVA=100
        else:
            sf = target_x / X_phys_now
            # New per-unit: Z_pu_new = Z_pu_old * sf * (100 / 100000)
            scale = sf * 100.0 / old_base_mva
            X_pu_new = X_old * scale
            R_pu_new = R_old * scale

        scale_factors.append(sf)

        # Cap R/X ratio to physically reasonable values
        # Lines: R/X <= 0.5, Transformers: R/X <= 0.05
        is_xfmer = abs(sfkv - stkv) > 0.5
        max_rx = 0.05 if is_xfmer else 0.5
        if X_pu_new > 1e-12 and abs(R_pu_new / X_pu_new) > max_rx:
            R_pu_new = X_pu_new * max_rx * (1.0 if R_pu_new > 0 else -1.0)

        # Build new branch line
        new_br = list(br)
        new_br[2] = R_pu_new
        new_br[3] = X_pu_new
        # B (charging) kept at 0 for now
        new_br[4] = 0.0
        new_branches.append(new_br)

    # 10. Statistics
    sf_array = [s for s, is_l in zip(scale_factors, link_mask) if not is_l]
    if sf_array:
        import statistics
        print(f"\n    Scale factor stats (non-link branches):")
        print(f"      min={min(sf_array):.1f}x  median={statistics.median(sf_array):.1f}x  max={max(sf_array):.1f}x")
        print(f"      mean={sum(sf_array)/len(sf_array):.1f}x")
        n_ge_1000 = sum(1 for s in sf_array if s >= 1000)
        n_le_10 = sum(1 for s in sf_array if s <= 10)
        print(f"      >=1000x: {n_ge_1000}, <=10x: {n_le_10}")

    if no_target:
        print(f"\n    Branches without target_X entry: {len(no_target)}")
        unique_missing = sorted(set(no_target))
        for k in unique_missing[:20]:
            print(f"      ({k[0]}, {k[1]})")

    # 11. Verify new impedances
    print("\n[7] Verifying new impedances...")
    X_new_all = [br[3] for br in new_branches]
    R_new_all = [br[2] for br in new_branches]
    print(f"    X_pu (baseMVA=100): min={min(X_new_all):.6f} max={max(X_new_all):.4f} mean={sum(X_new_all)/len(X_new_all):.6f}")
    print(f"    R_pu (baseMVA=100): min={min(R_new_all):.6f} max={max(R_new_all):.4f} mean={sum(R_new_all)/len(R_new_all):.6f}")

    # 12. Build output file
    print("\n[8] Writing case2016fd_v23.m...")

    # Find the baseMVA line and replace it
    new_content = re.sub(
        r'mpc\.baseMVA\s*=\s*[\d.]+;',
        'mpc.baseMVA = 100.0;',
        content
    )

    # Replace the branch matrix
    # Find old branch section
    br_match = re.search(r'(mpc\.branch\s*=\s*\[)(.*?)(\];)', new_content, re.DOTALL)
    if not br_match:
        print("ERROR: could not find branch matrix")
        return

    # Build new branch section
    new_br_lines = []
    for br in new_branches:
        # Format: fbus tbus r x b rateA rateB rateC ratio angle status angmin angmax
        parts = []
        # fbus, tbus (integers)
        parts.append(str(int(br[0])))
        parts.append(str(int(br[1])))
        # r, x, b (floating)
        parts.append(format_float(br[2]))
        parts.append(format_float(br[3]))
        parts.append(format_float(br[4]))
        # rateA, rateB, rateC (floating)
        for j in range(5, 8):
            if j < len(br):
                parts.append(format_float(br[j]))
            else:
                parts.append('0')
        # ratio (tap)
        if len(br) > 8:
            parts.append(format_float(br[8]))
        else:
            parts.append('0')
        # angle (shift)
        if len(br) > 9:
            parts.append(format_float(br[9]))
        else:
            parts.append('0')
        # status
        if len(br) > 10:
            parts.append(str(int(br[10])))
        else:
            parts.append('1')
        # angmin, angmax
        for j in range(11, 13):
            if j < len(br):
                parts.append(format_float(br[j]))
            else:
                parts.append('-360' if j == 11 else '360')

        new_br_lines.append('\t' + '\t'.join(parts) + ';')

    new_br_text = '\n'.join(new_br_lines)

    before_br = new_content[:br_match.start(1)]
    after_br = new_content[br_match.end(3):]
    new_content = before_br + br_match.group(1) + '\n' + new_br_text + '\n' + br_match.group(3) + after_br

    # Replace the bus matrix
    bus_match = re.search(r'(mpc\.bus\s*=\s*\[)(.*?)(\];)', new_content, re.DOTALL)
    if bus_match:
        new_bus_lines = []
        for b in buses:
            parts = [str(int(b[0]))]  # bus_i
            for j in range(1, len(b)):
                if j == 9:  # baseKV - format with 1 decimal
                    parts.append(f'{b[j]:.1f}')
                elif j in [7, 8]:  # Vm, Va
                    parts.append(f'{b[j]:.4f}')
                elif j == 1:  # bus type
                    parts.append(str(int(b[j])))
                else:
                    parts.append(format_float(b[j]))
            new_bus_lines.append('\t' + '\t'.join(parts) + ';')
        new_bus_text = '\n'.join(new_bus_lines)
        before_bus = new_content[:bus_match.start(1)]
        after_bus = new_content[bus_match.end(3):]
        new_content = before_bus + bus_match.group(1) + '\n' + new_bus_text + '\n' + bus_match.group(3) + after_bus
        print("    Replaced bus matrix")

    # Replace the gen matrix
    gen_match = re.search(r'(mpc\.gen\s*=\s*\[)(.*?)(\];)', new_content, re.DOTALL)
    if gen_match:
        new_gen_lines = []
        for g in gens:
            parts = [str(int(g[0]))]  # bus
            for j in range(1, len(g)):
                if j in [1, 2, 9]:  # Pg, Qg, Qmax
                    parts.append(f'{g[j]:.1f}')
                elif j in [3, 4]:  # Qmin, Vg
                    parts.append(f'{g[j]:.4f}')
                elif j == 5:  # mBase
                    parts.append(format_float(g[j]))
                elif j == 6:  # status
                    parts.append(str(int(g[j])))
                elif j in [7, 8]:  # Pmax, Pmin
                    parts.append(f'{g[j]:.1f}')
                else:
                    parts.append(format_float(g[j]))
            new_gen_lines.append('\t' + '\t'.join(parts) + ';')
        new_gen_text = '\n'.join(new_gen_lines)
        before_gen = new_content[:gen_match.start(1)]
        after_gen = new_content[gen_match.end(3):]
        new_content = before_gen + gen_match.group(1) + '\n' + new_gen_text + '\n' + gen_match.group(3) + after_gen
        print("    Replaced gen matrix")

    # Update case name
    new_content = new_content.replace(
        '2016FD_CLEAN_SPLIT',
        '2016FD_V23'
    )

    # Write output
    with open(OUTPUT_FILE, 'w', encoding='utf-8', newline='\n') as f:
        f.write(new_content)

    file_size = OUTPUT_FILE.stat().st_size
    print(f"    Wrote {OUTPUT_FILE}")
    print(f"    Size: {file_size / 1024:.0f} KB")

    # 13. Summary
    print(f"\n{'=' * 60}")
    print(f"Build complete: case2016fd_v23.m")
    print(f"  Buses:    {n_bus}")
    print(f"  Branches: {n_br}")
    print(f"  Gens:     {len(gens)}")
    print(f"  baseMVA:  100")
    print(f"  Link br:  {sum(link_mask)} (kept at X=1e-5 pu)")
    print(f"{'=' * 60}")


if __name__ == '__main__':
    build_v23()
