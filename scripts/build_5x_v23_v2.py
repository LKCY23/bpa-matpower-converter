#!/usr/bin/env python3
"""
V2: Test different inter-chunk tie parameters and perturbation levels.
Builds multiple variants for comparison.
"""
import re
import random
import os

BASE_FILE = 'G:/Large-scale Grid Power Flow Calculation Example Project/output/case2016fd_v23.m'
OUT_DIR = 'G:/Large-scale Grid Power Flow Calculation Example Project/output/'
NUM_COPIES = 5

random.seed(42)

with open(BASE_FILE, 'r', encoding='utf-8', errors='replace') as f:
    content = f.read()

bus_match = re.search(r'mpc\.bus\s*=\s*\[(.*?)\];', content, re.DOTALL)
gen_match = re.search(r'mpc\.gen\s*=\s*\[(.*?)\];', content, re.DOTALL)
branch_match = re.search(r'mpc\.branch\s*=\s*\[(.*?)\];', content, re.DOTALL)
gencost_match = re.search(r'mpc\.gencost\s*=\s*\[(.*?)\];', content, re.DOTALL)
baseMVA = float(re.search(r'mpc\.baseMVA\s*=\s*([\d.]+)', content).group(1))

bus_lines = [l.strip() for l in bus_match.group(1).split('\n') if l.strip() and not l.strip().startswith('%')]
gen_lines = [l.strip() for l in gen_match.group(1).split('\n') if l.strip() and not l.strip().startswith('%')]
branch_lines = [l.strip() for l in branch_match.group(1).split('\n') if l.strip() and not l.strip().startswith('%')]
gencost_lines = []
if gencost_match:
    gencost_lines = [l.strip() for l in gencost_match.group(1).split('\n') if l.strip() and not l.strip().startswith('%')]

orig_ids = []
for line in bus_lines:
    orig_ids.append(int(line.replace(';', '').split()[0]))
id_map = {orig_id: i+1 for i, orig_id in enumerate(orig_ids)}
base_bus_count = len(orig_ids)


def build_variant(name, perturb_ratio, perturb_mag, tie_R, tie_X, n_ties):
    """Build a variant with given parameters."""
    random.seed(42)
    all_bus_lines = []
    all_gen_lines = []
    all_gencost_lines = []
    all_branch_lines = []

    for c in range(NUM_COPIES):
        offset = c * base_bus_count

        for i, line in enumerate(bus_lines):
            parts = line.replace(';', '').split()
            parts[0] = str(i + 1 + offset)
            if random.random() < perturb_ratio:
                for col in [2, 3]:
                    val = float(parts[col])
                    if abs(val) > 1e-6:
                        val *= 1.0 + random.uniform(-perturb_mag, perturb_mag)
                        parts[col] = f'{val:.2f}'
            if c > 0 and parts[1] == '3':
                parts[1] = '2'
            all_bus_lines.append('\t' + '\t'.join(parts) + ';')

        for line in gen_lines:
            parts = line.replace(';', '').split()
            orig_gen_bus = int(parts[0])
            parts[0] = str(id_map[orig_gen_bus] + offset)
            if random.random() < perturb_ratio:
                for col in [1, 2]:
                    val = float(parts[col])
                    if abs(val) > 1e-6:
                        val *= 1.0 + random.uniform(-perturb_mag, perturb_mag)
                        parts[col] = f'{val:.2f}'
            all_gen_lines.append('\t' + '\t'.join(parts) + ';')

        for line in gencost_lines:
            all_gencost_lines.append('\t' + line.strip().replace(';', '') + ';')

        for line in branch_lines:
            parts = line.replace(';', '').split()
            orig_fbus, orig_tbus = int(parts[0]), int(parts[1])
            parts[0] = str(id_map[orig_fbus] + offset)
            parts[1] = str(id_map[orig_tbus] + offset)
            all_branch_lines.append('\t' + '\t'.join(parts) + ';')

    inter_lines = []
    for c in range(1, NUM_COPIES):
        offset = c * base_bus_count
        for _ in range(n_ties):
            src_idx = random.randint(1, base_bus_count) + offset
            dst_idx = random.randint(1, base_bus_count)
            inter_lines.append(
                f'\t{src_idx}\t{dst_idx}\t{tie_R}\t{tie_X}\t0.0\t9999.0\t9999.0\t9999.0\t0.0000\t0.00\t1\t-360.0\t360.0;'
            )

    all_branch_lines.extend(inter_lines)

    output_path = os.path.join(OUT_DIR, f'case2016fd_v23_x5_{name}.m')
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(f'function mpc = case2016fd_v23_x5_{name}\n')
        f.write(f'% 5x replicated v23 case (variant: {name})\n')
        f.write(f'%   perturb={perturb_ratio*100:.0f}%/{perturb_mag*100:.0f}%, tie_R={tie_R}, tie_X={tie_X}, ties={n_ties}\n')
        f.write(f'%   Total: {len(all_bus_lines)} buses, {len(all_gen_lines)} gens, {len(all_branch_lines)} branches\n\n')
        f.write("mpc.version = '2';\n")
        f.write(f'mpc.baseMVA = {baseMVA};\n')
        f.write('\nmpc.bus = [\n' + '\n'.join(all_bus_lines) + '\n];\n')
        f.write('\nmpc.gen = [\n' + '\n'.join(all_gen_lines) + '\n];\n')
        if all_gencost_lines:
            f.write('\nmpc.gencost = [\n' + '\n'.join(all_gencost_lines) + '\n];\n')
        f.write('\nmpc.branch = [\n' + '\n'.join(all_branch_lines) + '\n];\n')

    return output_path, len(all_bus_lines), len(all_branch_lines)


# Build variants
variants = [
    # (name, perturb_ratio, perturb_mag, tie_R, tie_X, n_ties)
    ("no_perturb",  0.0,  0.0,  0.01, 0.1,  100),  # no perturbation
    ("weak_ties",   0.10, 0.10, 0.01, 1.0,  100),  # weaker ties (X=1.0)
    ("more_ties",   0.10, 0.10, 0.01, 0.1,  200),  # more ties
    ("v_weak_ties", 0.10, 0.10, 0.01, 5.0,  100),  # very weak ties (X=5.0)
    ("no_pert_weak",0.0,  0.0,  0.01, 1.0,  100),  # no perturb + weak ties
]

print(f'Base: {base_bus_count} buses, {len(branch_lines)} branches')
print(f'Building {len(variants)} variants...\n')

for name, pr, pm, tr, tx, nt in variants:
    path, nb, nbr = build_variant(name, pr, pm, tr, tx, nt)
    size_mb = os.path.getsize(path) / 1024 / 1024
    print(f'  {name:20s}: {nb} buses, {nbr} branches, {size_mb:.1f} MB')
