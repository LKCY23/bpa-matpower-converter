#!/usr/bin/env python3
"""
Build a large case by replicating case2016fd_clean.m 5 times with random perturbations.
Key fix: renumber bus IDs to be consecutive starting from 1.
"""
import re
import random

random.seed(42)

# Read base case
with open('G:/Large-scale Grid Power Flow Calculation Example Project/output/case2016fd_clean.m', 'r') as f:
    content = f.read()

# Parse sections
bus_match = re.search(r'mpc\.bus\s*=\s*\[(.*?)\];', content, re.DOTALL)
gen_match = re.search(r'mpc\.gen\s*=\s*\[(.*?)\];', content, re.DOTALL)
branch_match = re.search(r'mpc\.branch\s*=\s*\[(.*?)\];', content, re.DOTALL)
baseMVA = float(re.search(r'mpc\.baseMVA\s*=\s*([\d.]+)', content).group(1))

bus_lines = [l.strip() for l in bus_match.group(1).split('\n') if l.strip() and not l.strip().startswith('%')]
gen_lines = [l.strip() for l in gen_match.group(1).split('\n') if l.strip() and not l.strip().startswith('%')]
branch_lines = [l.strip() for l in branch_match.group(1).split('\n') if l.strip() and not l.strip().startswith('%')]

print(f'Base case: {len(bus_lines)} buses, {len(gen_lines)} gens, {len(branch_lines)} branches')

# Parse original bus IDs and build mapping: orig_id -> 1-based index
orig_ids = []
for line in bus_lines:
    orig_id = int(line.replace(';', '').split()[0])
    orig_ids.append(orig_id)

# Build mapping: original ID -> new consecutive ID (1-based)
id_map = {orig_id: i+1 for i, orig_id in enumerate(orig_ids)}
base_bus_count = len(orig_ids)
print(f'Original ID range: {min(orig_ids)}-{max(orig_ids)}, remapped to 1-{base_bus_count}')

NUM_COPIES = 5
PERTURB_RATIO = 0.15

all_bus_lines = []
all_gen_lines = []
all_branch_lines = []

for c in range(NUM_COPIES):
    offset = c * base_bus_count

    # --- Buses: renumber with offset, add random perturbation ---
    for i, line in enumerate(bus_lines):
        parts = line.replace(';', '').split()
        new_id = i + 1 + offset  # consecutive ID for this copy
        parts[0] = str(new_id)

        # Random perturbation on Pd, Qd
        if random.random() < PERTURB_RATIO:
            pd = float(parts[2])
            qd = float(parts[3])
            if pd != 0:
                pd *= 1.0 + random.uniform(-0.2, 0.2)
                parts[2] = f'{pd:.2f}'
            if qd != 0:
                qd *= 1.0 + random.uniform(-0.2, 0.2)
                parts[3] = f'{qd:.2f}'

        # Non-first copies: convert slack (type=3) to PV (type=2)
        if c > 0 and parts[1] == '3':
            parts[1] = '2'

        all_bus_lines.append('\t' + '\t'.join(parts) + ';')

    # --- Generators: remap bus ID + offset ---
    for line in gen_lines:
        parts = line.replace(';', '').split()
        orig_gen_bus = int(parts[0])
        new_gen_bus = id_map[orig_gen_bus] + offset
        parts[0] = str(new_gen_bus)

        # Random perturbation on Pg
        if random.random() < PERTURB_RATIO:
            pg = float(parts[1])
            if pg != 0:
                pg *= 1.0 + random.uniform(-0.2, 0.2)
                parts[1] = f'{pg:.2f}'

        all_gen_lines.append('\t' + '\t'.join(parts) + ';')

    # --- Branches: remap fbus/tbus + offset ---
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
# Connect each chunk (1-4) to chunk 0 via zero-impedance ties
inter_lines = []
for c in range(1, NUM_COPIES):
    offset = c * base_bus_count
    num_ties = 100  # Reduce to 100 ties per chunk
    for _ in range(num_ties):
        src_idx = random.randint(1, base_bus_count) + offset
        dst_idx = random.randint(1, base_bus_count)  # chunk 0
        inter_lines.append(f'\t{src_idx}\t{dst_idx}\t0.01\t0.01\t0.0\t9999.0\t9999.0\t9999.0\t0.0000\t0.00\t1\t-360.0\t360.0;')

all_branch_lines.extend(inter_lines)
print(f'After inter-chunk ties: {len(all_branch_lines)} branches ({len(inter_lines)} inter-chunk)')

# --- Write output file ---
output_path = 'G:/Large-scale Grid Power Flow Calculation Example Project/output/case2016fd_clean_x5.m'
with open(output_path, 'w') as f:
    f.write('function mpc = case2016fd_clean_x5\n')
    f.write('%CASE2016FD_CLEAN_X5 - 5x replicated case from case2016fd_clean.m\n')
    f.write(f'%   Base case: {base_bus_count} buses, {len(gen_lines)} gens, {len(branch_lines)} branches\n')
    f.write(f'%   Replicated: {NUM_COPIES} copies with random perturbations\n')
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

    f.write('\n%% branch data\n')
    f.write('%	fbus	tbus	r	x	b	rateA	rateB	rateC	ratio	angle	status	angmin	angmax\n')
    f.write('mpc.branch = [\n')
    f.write('\n'.join(all_branch_lines) + '\n')
    f.write('];\n')

# Verify no duplicate IDs
bus_ids = [int(l.strip().split()[0]) for l in all_bus_lines]
unique = len(set(bus_ids))
print(f'\nVerification: {len(bus_ids)} bus entries, {unique} unique IDs')
if unique == len(bus_ids):
    print('All bus IDs are unique!')
else:
    print(f'WARNING: {len(bus_ids) - unique} duplicate IDs!')

print(f'\nOutput: {output_path}')
