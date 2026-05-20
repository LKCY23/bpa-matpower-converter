#!/usr/bin/env python3
"""
Build 5x replicated case from case2016fd_v23.m with 10% perturbation.
V23 has sf=10 impedance scaling (3.8% losses, baseMVA=100000).
"""
import re
import random
import os

random.seed(42)

BASE_FILE = 'G:/Large-scale Grid Power Flow Calculation Example Project/output/case2016fd_v23.m'
OUTPUT_FILE = 'G:/Large-scale Grid Power Flow Calculation Example Project/output/case2016fd_v23_x5.m'
NUM_COPIES = 5
PERTURB_RATIO = 0.10  # 10% probability
PERTURB_MAG = 0.10     # +/-10% magnitude

# Read base case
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

# Parse gencost if exists
gencost_lines = []
if gencost_match:
    gencost_lines = [l.strip() for l in gencost_match.group(1).split('\n') if l.strip() and not l.strip().startswith('%')]

print(f'Base case: {len(bus_lines)} buses, {len(gen_lines)} gens, {len(branch_lines)} branches, baseMVA={baseMVA}')

# Build ID mapping: original bus ID -> sequential index (1-based)
orig_ids = []
for line in bus_lines:
    orig_id = int(line.replace(';', '').split()[0])
    orig_ids.append(orig_id)
id_map = {orig_id: i+1 for i, orig_id in enumerate(orig_ids)}
base_bus_count = len(orig_ids)
print(f'Original ID range: {min(orig_ids)}-{max(orig_ids)}, remapped to 1-{base_bus_count}')

all_bus_lines = []
all_gen_lines = []
all_gencost_lines = []
all_branch_lines = []

for c in range(NUM_COPIES):
    offset = c * base_bus_count

    # --- Buses ---
    for i, line in enumerate(bus_lines):
        parts = line.replace(';', '').split()
        new_id = i + 1 + offset
        parts[0] = str(new_id)

        # Random perturbation on Pd, Qd (10% prob, +/-10%)
        if random.random() < PERTURB_RATIO:
            for col in [2, 3]:  # Pd, Qd
                val = float(parts[col])
                if abs(val) > 1e-6:
                    val *= 1.0 + random.uniform(-PERTURB_MAG, PERTURB_MAG)
                    if col == 2:
                        parts[col] = f'{val:.2f}'
                    else:
                        parts[col] = f'{val:.2f}'

        # Non-first copies: convert slack (type=3) to PV (type=2)
        if c > 0 and parts[1] == '3':
            parts[1] = '2'

        all_bus_lines.append('\t' + '\t'.join(parts) + ';')

    # --- Generators ---
    for i, line in enumerate(gen_lines):
        parts = line.replace(';', '').split()
        orig_gen_bus = int(parts[0])
        new_gen_bus = id_map[orig_gen_bus] + offset
        parts[0] = str(new_gen_bus)

        # Random perturbation on Pg, Qg (10% prob, +/-10%)
        if random.random() < PERTURB_RATIO:
            for col in [1, 2]:  # Pg, Qg
                val = float(parts[col])
                if abs(val) > 1e-6:
                    val *= 1.0 + random.uniform(-PERTURB_MAG, PERTURB_MAG)
                    parts[col] = f'{val:.2f}'

        all_gen_lines.append('\t' + '\t'.join(parts) + ';')

    # --- Gencost (1:1 with gens) ---
    for line in gencost_lines:
        all_gencost_lines.append('\t' + line.strip().replace(';', '') + ';')

    # --- Branches ---
    for line in branch_lines:
        parts = line.replace(';', '').split()
        orig_fbus = int(parts[0])
        orig_tbus = int(parts[1])
        new_fbus = id_map[orig_fbus] + offset
        new_tbus = id_map[orig_tbus] + offset
        parts[0] = str(new_fbus)
        parts[1] = str(new_tbus)
        all_branch_lines.append('\t' + '\t'.join(parts) + ';')

print(f'After copying: {len(all_bus_lines)} buses, {len(all_gen_lines)} gens, {len(all_branch_lines)} branches')

# --- Inter-chunk connections ---
# Connect copies 1-4 to copy 0 via moderate-impedance ties
# Use X=0.1 pu (at baseMVA=100000) instead of 0.01 to avoid singularity
inter_lines = []
TIES_PER_CHUNK = 100
for c in range(1, NUM_COPIES):
    offset = c * base_bus_count
    for _ in range(TIES_PER_CHUNK):
        src_idx = random.randint(1, base_bus_count) + offset
        dst_idx = random.randint(1, base_bus_count)  # chunk 0
        inter_lines.append(
            f'\t{src_idx}\t{dst_idx}\t0.01\t0.1\t0.0\t9999.0\t9999.0\t9999.0\t0.0000\t0.00\t1\t-360.0\t360.0;'
        )

all_branch_lines.extend(inter_lines)
print(f'After inter-chunk ties: {len(all_branch_lines)} branches ({len(inter_lines)} inter-chunk)')

# --- Write output ---
with open(OUTPUT_FILE, 'w', encoding='utf-8') as f:
    f.write('function mpc = case2016fd_v23_x5\n')
    f.write('%CASE2016FD_V23_X5 - 5x replicated case from case2016fd_v23.m\n')
    f.write(f'%   Base case: {base_bus_count} buses, {len(gen_lines)} gens, {len(branch_lines)} branches\n')
    f.write(f'%   Replicated: {NUM_COPIES} copies with {PERTURB_RATIO*100:.0f}% perturbation +/-{PERTURB_MAG*100:.0f}%\n')
    f.write(f'%   Total: {len(all_bus_lines)} buses, {len(all_gen_lines)} gens, {len(all_branch_lines)} branches\n')
    f.write('\n%% MATPOWER Case Format : Version 2\n')
    f.write("mpc.version = '2';\n")
    f.write(f'\n%% system MVA base\nmpc.baseMVA = {baseMVA};\n')

    f.write('\n%% bus data\n')
    f.write('%	bus_i	type	Pd	Qd	Gs	Bs	area	Vm	Va	baseKV	zone	Vmax	Vmin\n')
    f.write('mpc.bus = [\n')
    f.write('\n'.join(all_bus_lines) + '\n')
    f.write('];\n')

    f.write('\n%% generator data\n')
    f.write('%	bus	Pg	Qg	Qmax	Qmin	Vg	mBase	status	Pmax	Pmin	Pc1	Pc2	Qc1min	Qc1max	Qc2min	Qc2max	ramp_agc	ramp_10	ramp_30	ramp_q	apf\n')
    f.write('mpc.gen = [\n')
    f.write('\n'.join(all_gen_lines) + '\n')
    f.write('];\n')

    if all_gencost_lines:
        f.write('\n%% generator cost data\n')
        f.write('%	model	startup	shutdown	n	c(n-1)	...	c0\n')
        f.write('mpc.gencost = [\n')
        f.write('\n'.join(all_gencost_lines) + '\n')
        f.write('];\n')

    f.write('\n%% branch data\n')
    f.write('%	fbus	tbus	r	x	b	rateA	rateB	rateC	ratio	angle	status	angmin	angmax\n')
    f.write('mpc.branch = [\n')
    f.write('\n'.join(all_branch_lines) + '\n')
    f.write('];\n')

# Verify
bus_ids = [int(l.strip().split()[0]) for l in all_bus_lines]
unique = len(set(bus_ids))
print(f'\nVerification: {len(bus_ids)} bus entries, {unique} unique IDs')
if unique == len(bus_ids):
    print('All bus IDs unique!')
else:
    print(f'WARNING: {len(bus_ids) - unique} duplicates!')

file_mb = os.path.getsize(OUTPUT_FILE) / 1024 / 1024
print(f'Output: {OUTPUT_FILE} ({file_mb:.1f} MB)')
