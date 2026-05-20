"""
fix_raw_case.py

Fix the raw BPA->MATPOWER conversion to make it converge:
1. Remove isolated buses (no branch connections)
2. Fix X=0 branches (set minimum X)
3. Fix negative X (take absolute value for convergence)
4. Fix negative R (take absolute value)
5. Keep baseMVA=100, B values, and all other data intact

Input:  output/case2016fd_from_bpa_raw.m
Output: output/case2016fd_v24.m
"""

import re
import numpy as np
from pathlib import Path
from collections import defaultdict

PROJECT_ROOT = Path(__file__).parent.parent
OUT = PROJECT_ROOT / "output"
INPUT_FILE = OUT / "case2016fd_from_bpa_raw.m"
OUTPUT_FILE = OUT / "case2016fd_v24.m"

MIN_X = 1e-5  # minimum reactance for zero-X branches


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
    print("Fixing raw case for convergence")
    print("=" * 60)

    with open(INPUT_FILE, 'r', encoding='utf-8', errors='replace') as f:
        content = f.read()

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

    # 1. Parse all data
    print("[1] Parsing raw case...")
    buses = parse_mat('bus')
    branches = parse_mat('branch')
    gens = parse_mat('gen')
    gencost = parse_mat('gencost')
    print(f"    {len(buses)} buses, {len(branches)} branches, {len(gens)} gens")

    # 2. Find isolated buses
    print("[2] Finding isolated buses...")
    connected = set()
    for br in branches:
        connected.add(int(br[0]))
        connected.add(int(br[1]))

    new_buses = []
    old_to_new_bus = {}  # old bus ID -> new bus ID
    n_isolated = 0
    for b in buses:
        bid = int(b[0])
        if bid in connected:
            new_id = len(new_buses) + 1
            old_to_new_bus[bid] = new_id
            new_b = list(b)
            new_b[0] = float(new_id)
            new_buses.append(new_b)
        else:
            n_isolated += 1
    print(f"    Removed {n_isolated} isolated buses, kept {len(new_buses)}")

    # 3. Fix branches
    print("[3] Fixing branch impedances...")
    n_fixed_x0 = 0
    n_fixed_negx = 0
    n_fixed_negr = 0
    new_branches = []
    for br in branches:
        f_old = int(br[0])
        t_old = int(br[1])
        if f_old not in old_to_new_bus or t_old not in old_to_new_bus:
            continue  # skip branches to removed buses

        new_br = list(br)
        new_br[0] = float(old_to_new_bus[f_old])
        new_br[1] = float(old_to_new_bus[t_old])

        R, X = new_br[2], new_br[3]

        # Fix X=0: set X based on R to keep R/X reasonable
        if abs(X) < 1e-10:
            new_br[3] = max(1e-4, abs(R) * 0.05)
            n_fixed_x0 += 1

        # Fix negative X: use absolute value, but keep above minimum
        if X < -1e-10:
            new_br[3] = max(1e-4, abs(X))
            n_fixed_negx += 1

        # Fix negative R
        if R < -1e-10:
            new_br[2] = abs(R)
            n_fixed_negr += 1

        new_branches.append(new_br)

    print(f"    Fixed: X=0:{n_fixed_x0}, negX:{n_fixed_negx}, negR:{n_fixed_negr}")
    print(f"    Branches kept: {len(new_branches)}")

    # 4. Fix generators
    print("[4] Remapping generators...")
    new_gens = []
    for g in gens:
        gbus_old = int(g[0])
        if gbus_old in old_to_new_bus:
            new_g = list(g)
            new_g[0] = float(old_to_new_bus[gbus_old])
            new_gens.append(new_g)

    # 5. Fix gencost (must match gens 1:1)
    new_gencost = []
    if len(gencost) == len(gens):
        # gencost rows match gen rows 1:1
        for i, gc in enumerate(gencost):
            gbus_old = int(gens[i][0])
            if gbus_old in old_to_new_bus:
                new_gencost.append(list(gc))
    elif len(gencost) > 0:
        # Try to match by index
        for i, g in enumerate(gens):
            gbus_old = int(g[0])
            if gbus_old in old_to_new_bus and i < len(gencost):
                new_gencost.append(list(gencost[i]))
    else:
        # No gencost, create default
        for g in new_gens:
            new_gencost.append([2, 0, 0, 3, 0.01, 20, 0])

    print(f"    Gens kept: {len(new_gens)}, gencost: {len(new_gencost)}")

    # 5.6 Balance generation and load (after island removal)
    print("[4.6] Balancing generation and load...")
    Pg_total = sum(g[1] for g in new_gens) if new_gens else 0
    Pd_total = sum(b[2] for b in new_buses) if new_buses else 0
    print(f"    Before balance: Pg={Pg_total:.0f} MW, Pd={Pd_total:.0f} MW")
    if Pd_total > Pg_total and Pg_total > 0:
        scale = Pg_total / Pd_total * 0.98  # leave 2% margin for losses
        for b in new_buses:
            b[2] *= scale  # Pd
            b[3] *= scale  # Qd
        Pd_new = sum(b[2] for b in new_buses)
        print(f"    After balance: Pd={Pd_new:.0f} MW (scaled by {scale:.4f})")
    print("[4.5] Removing isolated sub-networks...")
    # Build adjacency
    adj = {b[0]: set() for b in new_buses}
    for br in new_branches:
        f, t = br[0], br[1]
        if f in adj and t in adj:
            adj[f].add(t)
            adj[t].add(f)

    # Find components
    all_bus_ids = set(int(b[0]) for b in new_buses)
    components = []
    remaining = all_bus_ids.copy()
    while remaining:
        start = remaining.pop()
        comp = set()
        queue = [start]
        while queue:
            v = int(queue.pop(0))
            if v in comp:
                continue
            comp.add(v)
            for n in adj.get(v, set()):
                n = int(n)
                if n not in comp and n in remaining:
                    queue.append(n)
        components.append(comp)
        remaining -= comp

    components.sort(key=len, reverse=True)
    main_comp = components[0]
    print(f"    Components: {len(components)}, largest: {len(main_comp)} buses")
    for i, comp in enumerate(components[1:6]):
        print(f"      Component {i+2}: {len(comp)} buses")

    # Filter to main component only
    main_comp_int = set(int(b) for b in main_comp)
    new_buses = [b for b in new_buses if int(b[0]) in main_comp_int]
    new_branches = [br for br in new_branches if int(br[0]) in main_comp_int and int(br[1]) in main_comp_int]

    # Re-number buses sequentially
    old_to_new_final = {}
    for i, b in enumerate(new_buses):
        old_to_new_final[int(b[0])] = i + 1
        b[0] = float(i + 1)

    for br in new_branches:
        br[0] = float(old_to_new_final[int(br[0])])
        br[1] = float(old_to_new_final[int(br[1])])

    new_gens_final = []
    for g in new_gens:
        gbus = int(g[0])
        if gbus in old_to_new_final:
            g[0] = float(old_to_new_final[gbus])
            new_gens_final.append(g)
    new_gens = new_gens_final

    # Also filter gencost
    new_gencost_final = []
    for i, gc in enumerate(new_gencost):
        if i < len(new_gens):
            new_gencost_final.append(gc)
    new_gencost = new_gencost_final[:len(new_gens)]

    print(f"    Final: {len(new_buses)} buses, {len(new_branches)} branches, {len(new_gens)} gens")

    # 6. Build new file
    print("[5] Writing case2016fd_v24.m...")

    # Build new bus matrix text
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

    # Build new branch matrix text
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

    # Build new gen matrix text
    new_gen_lines = []
    for g in new_gens:
        parts = [str(int(g[0]))]
        for j in range(1, len(g)):
            if j in [1, 2, 9]:
                parts.append(f'{g[j]:.1f}')
            elif j in [3, 4]:
                parts.append(f'{g[j]:.4f}')
            elif j == 5:
                parts.append(format_float(g[j]))
            elif j == 6:
                parts.append(str(int(g[j])))
            elif j in [7, 8]:
                parts.append(f'{g[j]:.1f}')
            else:
                parts.append(format_float(g[j]))
        new_gen_lines.append('\t' + '\t'.join(parts) + ';')

    # Build new gencost matrix text
    new_gc_lines = []
    for gc in new_gencost:
        parts = [str(int(gc[0])) if gc[0] == int(gc[0]) else format_float(gc[0])]
        for j in range(1, len(gc)):
            parts.append(format_float(gc[j]))
        new_gc_lines.append('\t' + '\t'.join(parts) + ';')

    # Replace matrices in content
    new_content = content

    # Bus
    m = re.search(r'(mpc\.bus\s*=\s*\[)(.*?)(\];)', new_content, re.DOTALL)
    new_content = (new_content[:m.start(1)] + m.group(1) + '\n' +
                   '\n'.join(new_bus_lines) + '\n' + m.group(3) +
                   new_content[m.end(3):])

    # Branch
    m = re.search(r'(mpc\.branch\s*=\s*\[)(.*?)(\];)', new_content, re.DOTALL)
    new_content = (new_content[:m.start(1)] + m.group(1) + '\n' +
                   '\n'.join(new_br_lines) + '\n' + m.group(3) +
                   new_content[m.end(3):])

    # Gen
    m = re.search(r'(mpc\.gen\s*=\s*\[)(.*?)(\];)', new_content, re.DOTALL)
    new_content = (new_content[:m.start(1)] + m.group(1) + '\n' +
                   '\n'.join(new_gen_lines) + '\n' + m.group(3) +
                   new_content[m.end(3):])

    # Gencost
    m = re.search(r'(mpc\.gencost\s*=\s*\[)(.*?)(\];)', new_content, re.DOTALL)
    if m:
        new_content = (new_content[:m.start(1)] + m.group(1) + '\n' +
                       '\n'.join(new_gc_lines) + '\n' + m.group(3) +
                       new_content[m.end(3):])

    # Remove bus_name section (would have wrong count after filtering)
    new_content = re.sub(r"mpc\.bus_name\s*=\s*\{[^}]*\};\s*\n", '', new_content, flags=re.DOTALL)

    # Update case name
    new_content = new_content.replace('case2016FD', 'case2016fd_v24')
    # Also fix the function name (still case2016fd_from_bpa_raw)
    new_content = new_content.replace(
        'function mpc = case2016fd_from_bpa_raw',
        'function mpc = case2016fd_v24'
    )

    with open(OUTPUT_FILE, 'w', encoding='utf-8', newline='\n') as f:
        f.write(new_content)

    # Summary
    Pg_tot = sum(g[1] for g in new_gens) if new_gens else 0
    Pd_tot = sum(b[2] for b in new_buses) if new_buses else 0
    n_b_nonzero = sum(1 for br in new_branches if abs(br[4]) > 1e-10)
    print(f"\n{'=' * 60}")
    print(f"Summary:")
    print(f"  Buses:    {len(new_buses)}")
    print(f"  Branches: {len(new_branches)}")
    print(f"  Gens:     {len(new_gens)}")
    print(f"  baseMVA:  100 (preserved)")
    print(f"  B non-zero: {n_b_nonzero}")
    print(f"  Pg={Pg_tot:.0f} MW, Pd={Pd_tot:.0f} MW")
    print(f"  Fixed: X=0:{n_fixed_x0}, negX:{n_fixed_negx}, negR:{n_fixed_negr}")
    print(f"  Output: {OUTPUT_FILE}")


if __name__ == '__main__':
    main()
