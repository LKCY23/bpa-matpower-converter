#!/usr/bin/env python3
"""
Build 5x replicated case from case2016fd_v23_base100.m (baseMVA=100).
Each chunk keeps its own slack bus for self-balancing.
"""
import re
import random
import os

BASE_FILE = 'G:/Large-scale Grid Power Flow Calculation Example Project/output/case2016fd_v23_base100.m'
OUTPUT_FILE = 'G:/Large-scale Grid Power Flow Calculation Example Project/output/case2016fd_v23_base100_x4.m'
NUM_COPIES = 4
PERTURB_RATIO = 0.10
PERTURB_MAG = 0.10
TIE_R = 0.001
TIE_X = 0.1
TIES_PER_CHUNK = 100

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

orig_ids = [int(l.replace(';', '').split()[0]) for l in bus_lines]
id_map = {orig_id: i+1 for i, orig_id in enumerate(orig_ids)}
base_bus_count = len(orig_ids)

print(f'Base case: {base_bus_count} buses, {len(gen_lines)} gens, {len(branch_lines)} branches, baseMVA={baseMVA}')

all_bus_lines = []
all_gen_lines = []
all_gencost_lines = []
all_branch_lines = []

for c in range(NUM_COPIES):
    offset = c * base_bus_count

    for i, line in enumerate(bus_lines):
        parts = line.replace(';', '').split()
        parts[0] = str(i + 1 + offset)

        # 10% perturbation on Pd, Qd
        if random.random() < PERTURB_RATIO:
            for col in [2, 3]:
                val = float(parts[col])
                if abs(val) > 1e-6:
                    val *= 1.0 + random.uniform(-PERTURB_MAG, PERTURB_MAG)
                    parts[col] = f'{val:.2f}'

        # MATPOWER handles multiple slacks; BPA conversion will reduce to 1.
        all_bus_lines.append('\t' + '\t'.join(parts) + ';')

    for line in gen_lines:
        parts = line.replace(';', '').split()
        orig_gen_bus = int(parts[0])
        parts[0] = str(id_map[orig_gen_bus] + offset)
        if random.random() < PERTURB_RATIO:
            for col in [1, 2]:
                val = float(parts[col])
                if abs(val) > 1e-6:
                    val *= 1.0 + random.uniform(-PERTURB_MAG, PERTURB_MAG)
                    parts[col] = f'{val:.2f}'
        # Also perturb Pmax to keep it >= Pgen
        if len(parts) > 9:
            pg_val = float(parts[1])
            pmax_val = float(parts[9])
            if pmax_val < pg_val:
                parts[9] = f'{pg_val:.1f}'
        all_gen_lines.append('\t' + '\t'.join(parts) + ';')

    for line in gencost_lines:
        all_gencost_lines.append('\t' + line.strip().replace(';', '') + ';')

    for line in branch_lines:
        parts = line.replace(';', '').split()
        orig_fbus, orig_tbus = int(parts[0]), int(parts[1])
        parts[0] = str(id_map[orig_fbus] + offset)
        parts[1] = str(id_map[orig_tbus] + offset)
        all_branch_lines.append('\t' + '\t'.join(parts) + ';')

# Inter-chunk ties: weak, just for numerical connectivity
inter_lines = []
for c in range(1, NUM_COPIES):
    offset = c * base_bus_count
    for _ in range(TIES_PER_CHUNK):
        src_idx = random.randint(1, base_bus_count) + offset
        dst_idx = random.randint(1, base_bus_count)
        inter_lines.append(
            f'\t{src_idx}\t{dst_idx}\t{TIE_R}\t{TIE_X}\t0.0\t9999.0\t9999.0\t9999.0\t0.0000\t0.00\t1\t-360.0\t360.0;'
        )
all_branch_lines.extend(inter_lines)

# Check slack bus count
slack_count = sum(1 for l in all_bus_lines if l.split('\t')[2] == '3')
print(f'Slack buses: {slack_count}')
print(f'Inter-chunk ties: {len(inter_lines)}')
print(f'Total: {len(all_bus_lines)} buses, {len(all_gen_lines)} gens, {len(all_branch_lines)} branches')

# Write
with open(OUTPUT_FILE, 'w', encoding='utf-8') as f:
    f.write('function mpc = case2016fd_v23_base100_x5\n')
    f.write(f'% 5x replicated case from case2016fd_v23_base100.m (baseMVA={baseMVA})\n')
    f.write(f'%   perturb={PERTURB_RATIO*100:.0f}%/+-{PERTURB_MAG*100:.0f}%, ties={TIES_PER_CHUNK}/chunk, tie_X={TIE_X}\n')
    f.write(f'%   Total: {len(all_bus_lines)} buses, {len(all_gen_lines)} gens, {len(all_branch_lines)} branches\n\n')
    f.write("mpc.version = '2';\n")
    f.write(f'mpc.baseMVA = {baseMVA};\n')
    f.write('\nmpc.bus = [\n' + '\n'.join(all_bus_lines) + '\n];\n')
    f.write('\nmpc.gen = [\n' + '\n'.join(all_gen_lines) + '\n];\n')
    if all_gencost_lines:
        f.write('\nmpc.gencost = [\n' + '\n'.join(all_gencost_lines) + '\n];\n')
    f.write('\nmpc.branch = [\n' + '\n'.join(all_branch_lines) + '\n];\n')

file_mb = os.path.getsize(OUTPUT_FILE) / 1024 / 1024
print(f'Output: {OUTPUT_FILE} ({file_mb:.1f} MB)')
