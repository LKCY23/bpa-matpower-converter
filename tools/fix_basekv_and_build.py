"""
fix_basekv_and_build.py

1. Match clean case buses to raw case buses to get correct baseKV
2. Apply corrected baseKV to clean_split case
3. Scale branch impedances by 10x (sf=10, verified to give 3.8% losses)
4. Output case2016fd_v23.m

Input:  output/case2016fd_clean_split.m, output/case2016fd_from_bpa_raw.m
Output: output/case2016fd_v23.m
"""

import re
import numpy as np
from pathlib import Path
from collections import defaultdict

PROJECT_ROOT = Path(__file__).parent.parent
OUT = PROJECT_ROOT / "output"
RAW_FILE = OUT / "case2016fd_from_bpa_raw.m"
CLN_FILE = OUT / "case2016fd_clean_split.m"
OUTPUT_FILE = OUT / "case2016fd_v23.m"

SF = 10  # impedance scale factor


def load_mpc_full(filepath):
    with open(filepath, 'r', encoding='utf-8', errors='replace') as f:
        content = f.read()
    m = re.search(r'baseMVA\s*=\s*([\d.]+)', content)
    bmva = float(m.group(1))

    def parse_mat(name):
        m = re.search(rf'mpc\.{name}\s*=\s*\[(.*?)\];', content, re.DOTALL)
        if not m:
            return []
        rows = []
        for l in m.group(1).strip().split('\n'):
            l = l.strip()
            if l and not l.startswith('%'):
                if l.endswith(';'):
                    l = l[:-1]
                rows.append([float(x) for x in l.split()])
        return rows

    return bmva, parse_mat('bus'), parse_mat('branch'), parse_mat('gen')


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


def main():
    print("=" * 60)
    print("Fix baseKV + rebuild v23")
    print("=" * 60)

    # 1. Load both cases
    print("[1] Loading raw and clean_split cases...")
    bmva_raw, bus_raw, br_raw, gen_raw = load_mpc_full(RAW_FILE)
    bmva_cln, bus_cln, br_cln, gen_cln = load_mpc_full(CLN_FILE)
    print(f"    Raw:  {len(bus_raw)} buses, baseMVA={bmva_raw:.0f}")
    print(f"    Clean:{len(bus_cln)} buses, baseMVA={bmva_cln:.0f}")

    # 2. Build generator lookup
    raw_pg = defaultdict(float)
    for g in gen_raw:
        raw_pg[int(g[0])] += g[1]
    cln_pg = defaultdict(float)
    for g in gen_cln:
        cln_pg[int(g[0])] += g[1]

    # 3. Build connection counts
    raw_conn = defaultdict(int)
    for br in br_raw:
        raw_conn[int(br[0])] += 1
        raw_conn[int(br[1])] += 1
    cln_conn = defaultdict(int)
    for br in br_cln:
        cln_conn[int(br[0])] += 1
        cln_conn[int(br[1])] += 1

    # 4. Match buses by fingerprint
    print("[2] Matching buses by fingerprint...")
    TOL = 0.1

    def fingerprint(bus, pg):
        bid = int(bus[0])
        return (
            int(bus[1]),
            round(bus[2] / TOL) * TOL,
            round(bus[3] / TOL) * TOL,
            round(bus[4] / TOL) * TOL,
            round(bus[5] / TOL) * TOL,
            round(pg.get(bid, 0) / TOL) * TOL,
        )

    raw_fp_to_ids = defaultdict(list)
    for bus in bus_raw:
        fp = fingerprint(bus, raw_pg)
        raw_fp_to_ids[fp].append(int(bus[0]))

    # First pass: unique fingerprint match
    raw_kv_lookup = {int(bus[0]): bus[9] for bus in bus_raw}
    kv_map = {}

    for bus in bus_cln:
        cid = int(bus[0])
        fp = fingerprint(bus, cln_pg)
        candidates = raw_fp_to_ids.get(fp, [])
        if len(candidates) == 1:
            kv_map[cid] = raw_kv_lookup[candidates[0]]

    # Second pass: break ties with connection count
    for bus in bus_cln:
        cid = int(bus[0])
        if cid in kv_map:
            continue
        fp = fingerprint(bus, cln_pg)
        candidates = raw_fp_to_ids.get(fp, [])
        if not candidates:
            kv_map[cid] = bus[9]  # keep original
            continue
        c_conn = cln_conn.get(cid, 0)
        best_rid = min(candidates, key=lambda rid: abs(raw_conn.get(rid, 0) - c_conn))
        kv_map[cid] = raw_kv_lookup[best_rid]

    print(f"    Matched {len(kv_map)} / {len(bus_cln)} buses")
    n_changed = sum(1 for cid, kv in kv_map.items()
                    if abs(kv - bus_cln[[i for i, b in enumerate(bus_cln) if int(b[0]) == cid][0]][9]) > 0.1)
    print(f"    BaseKV changed: {n_changed}")

    # 5. Apply baseKV fixes
    print("[3] Applying baseKV fixes...")
    new_buses = []
    for bus in bus_cln:
        cid = int(bus[0])
        new_bus = list(bus)
        if cid in kv_map:
            new_bus[9] = kv_map[cid]
        new_buses.append(new_bus)
    bus_cln = new_buses

    # 6. Scale branches by SF=10 (same as build_v23_sf10.py)
    print(f"[4] Scaling non-link branches by {SF}x...")
    n_link = 0
    new_branches = []
    for br in br_cln:
        R, X = br[2], br[3]
        is_link = (abs(R) < 1e-15 and X <= 1e-4)
        new_br = list(br)
        if not is_link:
            new_br[2] = R * SF
            new_br[3] = X * SF
        else:
            new_br[4] = 0.0
            n_link += 1
        new_branches.append(new_br)
    print(f"    Scaled {len(new_branches) - n_link} branches, {n_link} links preserved")

    # 7. Write output
    print("[5] Writing case2016fd_v23.m...")
    with open(CLN_FILE, 'r', encoding='utf-8', errors='replace') as f:
        content = f.read()

    # Replace bus matrix
    bus_match = re.search(r'(mpc\.bus\s*=\s*\[)(.*?)(\];)', content, re.DOTALL)
    new_bus_lines = []
    for b in new_buses:
        parts = [str(int(b[0]))]
        for j in range(1, len(b)):
            if j == 9:
                parts.append(f'{b[j]:.1f}')
            elif j in [7, 8]:
                parts.append(f'{b[j]:.4f}')
            elif j == 1:
                parts.append(str(int(b[j])))
            else:
                parts.append(format_float(b[j]))
        new_bus_lines.append('\t' + '\t'.join(parts) + ';')
    new_bus_text = '\n'.join(new_bus_lines)
    before = content[:bus_match.start(1)]
    after = content[bus_match.end(3):]
    content = before + bus_match.group(1) + '\n' + new_bus_text + '\n' + bus_match.group(3) + after

    # Replace branch matrix
    br_match = re.search(r'(mpc\.branch\s*=\s*\[)(.*?)(\];)', content, re.DOTALL)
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
    before = content[:br_match.start(1)]
    after = content[br_match.end(3):]
    content = before + br_match.group(1) + '\n' + new_br_text + '\n' + br_match.group(3) + after

    content = content.replace('2016FD_CLEAN_SPLIT', '2016FD_V23')

    with open(OUTPUT_FILE, 'w', encoding='utf-8', newline='\n') as f:
        f.write(content)

    print(f"    Wrote {OUTPUT_FILE} ({OUTPUT_FILE.stat().st_size / 1024:.0f} KB)")

    # 8. Verify
    print(f"\n[6] Verification:")
    new_kv = [b[9] for b in new_buses]
    from collections import Counter
    kv_dist = Counter(new_kv)
    print(f"    BaseKV distribution (top 15):")
    for kv, n in sorted(kv_dist.items(), key=lambda x: -x[1])[:15]:
        print(f"      {kv:6.1f} kV: {n:5d} buses")

    print(f"\n{'=' * 60}")
    print("Done: case2016fd_v23.m with corrected baseKV + sf=10")


if __name__ == '__main__':
    main()
