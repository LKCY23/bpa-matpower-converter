"""
fix_gen_and_convert.py

Fix the bus 5 generator (63,655 MW → cap at 3000 MW, redistribute excess),
re-solve MATPOWER, and convert to BPA.

Input:  output/case2016fd_v23_base100.m (baseMVA=100, converges)
Output: output/case2016fd_v23_base100.m (fixed, overwritten)
        output/case2016fd_for_bpa_v23.dat (BPA format)
"""

import re
import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent
OUT = PROJECT_ROOT / "output"
CASE_FILE = OUT / "case2016fd_v23_base100.m"
BPA_FILE = OUT / "case2016fd_for_bpa_v23.dat"

MAX_PG = 3000.0  # max single generator MW


def fix_case():
    print("=" * 60)
    print("Fix bus 5 generator and rebuild")
    print("=" * 60)

    with open(CASE_FILE, 'r', encoding='utf-8', errors='replace') as f:
        content = f.read()

    baseMVA = float(re.search(r'mpc\.baseMVA\s*=\s*([\d.]+)', content).group(1))
    print(f"baseMVA: {baseMVA}")

    # Parse gen matrix
    m = re.search(r'(mpc\.gen\s*=\s*\[)(.*?)(\];)', content, re.DOTALL)
    gen_lines = [l.strip() for l in m.group(2).split('\n') if l.strip() and not l.strip().startswith('%')]

    gens = []
    for l in gen_lines:
        parts = l.replace(';', '').split()
        gens.append([float(x) for x in parts[:21]])

    # Find the oversized generator
    n_fixed = 0
    removed_pg = 0.0
    for g in gens:
        if g[1] > MAX_PG:
            old_pg = g[1]
            removed_pg += (old_pg - MAX_PG)
            g[1] = MAX_PG
            n_fixed += 1
            print(f"Fixed: bus {int(g[0])} Pg {old_pg:.0f} -> {MAX_PG:.0f} MW")
        # Ensure Pmax >= Pg (BPA requires Pmax >= Pgen for PV buses)
        if len(g) > 8 and g[8] < g[1]:
            g[8] = g[1]

    if removed_pg > 0:
        # Redistribute to other online generators
        eligible = [g for g in gens if 0 < g[1] <= MAX_PG]
        total_eligible = sum(g[1] for g in eligible)
        if total_eligible > 0:
            print(f"Redistributing {removed_pg:.0f} MW to {len(eligible)} generators...")
            removed_remaining = removed_pg
            # First pass: proportional distribution
            for g in eligible:
                share = g[1] / total_eligible
                add = removed_pg * share
                g[1] = min(g[1] + add, MAX_PG)
                removed_remaining -= add
            # If any remains (due to capping), distribute more
            while removed_remaining > 1.0:
                eligible2 = [g for g in gens if 0 < g[1] < MAX_PG]
                if not eligible2:
                    break
                total_eligible2 = sum(MAX_PG - g[1] for g in eligible2)
                if total_eligible2 < 0.1:
                    break
                for g in eligible2:
                    headroom = MAX_PG - g[1]
                    add = min(headroom, removed_remaining * headroom / total_eligible2)
                    g[1] += add
                    removed_remaining -= add

    # Ensure Pmax >= Pg for all generators after redistribution
    n_pmax_fixed = 0
    for g in gens:
        if len(g) > 8 and g[8] < g[1]:
            g[8] = g[1]
            n_pmax_fixed += 1
    if n_pmax_fixed > 0:
        print(f"Fixed Pmax >= Pg for {n_pmax_fixed} generators")

    Pg_total = sum(g[1] for g in gens)
    print(f"After fix: total Pg = {Pg_total:.0f} MW")

    # Rebuild gen matrix text
    new_gen_lines = []
    for g in gens:
        parts = [str(int(g[0]))]
        for j in range(1, len(g)):
            if j in [1, 2, 9]:
                parts.append(f'{g[j]:.1f}')
            elif j in [3, 4]:
                parts.append(f'{g[j]:.4f}')
            elif j == 5:
                parts.append(f'{g[j]:.6f}')
            elif j == 6:
                parts.append(str(int(g[j])))
            elif j in [7, 8]:
                parts.append(f'{g[j]:.1f}')
            else:
                parts.append(f'{g[j]}' if g[j] == int(g[j]) else f'{g[j]:.6f}')
        new_gen_lines.append('\t' + '\t'.join(parts) + ';')

    new_gen_text = '\n'.join(new_gen_lines)
    new_content = (content[:m.start(1)] + m.group(1) + '\n' + new_gen_text +
                   '\n' + m.group(3) + content[m.end(3):])

    with open(CASE_FILE, 'w', encoding='utf-8', newline='\n') as f:
        f.write(new_content)

    print(f"Updated: {CASE_FILE}")
    return Pg_total


if __name__ == '__main__':
    fix_case()
