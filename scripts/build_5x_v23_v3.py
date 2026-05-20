#!/usr/bin/env python3
"""
V3: Each chunk gets its own slack bus (type=3) for self-balancing.
This eliminates cross-chunk power transfer, keeping losses near the base case level.
"""
import re
import random
import os

BASE_FILE = 'G:/Large-scale Grid Power Flow Calculation Example Project/output/case2016fd_v23.m'
OUTPUT_FILE = 'G:/Large-scale Grid Power Flow Calculation Example Project/output/case2016fd_v23_x5.m'
NUM_COPIES = 5
PERTURB_RATIO = 0.10
PERTURB_MAG = 0.10
TIE_R = 0.01
TIE_X = 5.0  # very weak ties - just enough for numerical connectivity
TIES_PER_CHUNK = 50  # fewer ties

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

# Find the original slack bus and the first PV bus that can become slack in other chunks
orig_slack_idx = None
first_pv_idx = None
for i, line in enumerate(bus_lines):
    parts = line.replace(';', '').split()
    if parts[1] == '3' and orig_slack_idx is None:
        orig_slack_idx = i
    if parts[1] == '2' and first_pv_idx is None:
        first_pv_idx = i

print(f'Original slack bus: idx={orig_slack_idx}, first PV: idx={first_pv_idx}')
print(f'Base: {base_bus_count} buses, {len(gen_lines)} gens')

all_bus_lines = []
all_gen_lines = []
all_gencost_lines = []
all_branch_lines = []

for c in range(NUM_COPIES):
    offset = c * base_bus_count

    for i, line in enumerate(bus_lines):
        parts = line.replace(';', '').split()
        parts[0] = str(i + 1 + offset)

        # Each chunk keeps its own slack: bus at orig_slack_idx stays type=3
        # (no conversion to type=2 for any chunk)
        # Actually, keep the original types as-is - this means each chunk has
        # its own slack bus automatically since we're replicating the base case exactly

        if random.random() < PERTURB_RATIO:
            for col in [2, 3]:
                val = float(parts[col])
                if abs(val) > 1e-6:
                    val *= 1.0 + random.uniform(-PERTURB_MAG, PERTURB_MAG)
                    parts[col] = f'{val:.2f}'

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
        all_gen_lines.append('\t' + '\t'.join(parts) + ';')

    for line in gencost_lines:
        all_gencost_lines.append('\t' + line.strip().replace(';', '') + ';')

    for line in branch_lines:
        parts = line.replace(';', '').split()
        orig_fbus, orig_tbus = int(parts[0]), int(parts[1])
        parts[0] = str(id_map[orig_fbus] + offset)
        parts[1] = str(id_map[orig_tbus] + offset)
        all_branch_lines.append('\t' + '\t'.join(parts) + ';')

# Inter-chunk ties: weak, just for numerical stability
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
print(f'Slack buses (type=3): {slack_count}')
print(f'Inter-chunk ties: {len(inter_lines)}')
print(f'Total: {len(all_bus_lines)} buses, {len(all_gen_lines)} gens, {len(all_branch_lines)} branches')

# Write
with open(OUTPUT_FILE, 'w', encoding='utf-8') as f:
    f.write('function mpc = case2016fd_v23_x5\n')
    f.write(f'% 5x replicated v23 case - each chunk self-balanced with own slack\n')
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
