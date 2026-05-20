#!/usr/bin/env python3
"""
修正方案：确保保留REF节点
"""

import sys
from pathlib import Path
from copy import deepcopy
import re
from collections import deque
import numpy as np

sys.path.insert(0, str(Path.cwd() / 'src'))

from bpa2matpower.parser.cards import CardParser
from bpa2matpower import savecase

print('='*80)
print('修正方案：确保保留REF节点（不删除孤立母线中的REF）')
print('='*80)

project_root = Path.cwd()

bpa_file = project_root / 'data' / '2016fd.dat'
with open(bpa_file, 'r', encoding='gbk', errors='replace') as f:
    lines = f.readlines()

parser = CardParser(base_mva=100.0)
mpc = parser.parse_all(lines)

# Find REF buses BEFORE deleting isolated buses
bus_by_id_orig = {bus.bus_i: bus for bus in mpc.buses}
ref_buses_orig = [bus for bus in mpc.buses if bus.type == 3]

print(f'\n原始REF节点: {len(ref_buses_orig)} 个')
for bus in ref_buses_orig:
    print(f'  Bus {bus.bus_i}: {bus.name}, KV={bus.baseKV:.1f}kV, type={bus.type}')

# Apply branch filtering
branches_kept = []
removed_neg_x = 0
removed_neg_r = 0
removed_extreme_kv_50 = 0
removed_extreme_kv_20 = 0
removed_large_b = 0

kv_threshold_50 = 50.0
kv_threshold_20 = 20.0
b_threshold = 5.0

for br in mpc.branches:
    if br.x < 0:
        removed_neg_x += 1
        continue
    if br.r < 0:
        removed_neg_r += 1
        continue

    fbus = bus_by_id_orig.get(br.fbus)
    tbus = bus_by_id_orig.get(br.tbus)

    if fbus and tbus and fbus.baseKV > 0 and tbus.baseKV > 0:
        kv_ratio = max(fbus.baseKV, tbus.baseKV) / min(fbus.baseKV, tbus.baseKV)
        if kv_ratio > kv_threshold_50:
            removed_extreme_kv_50 += 1
            continue
        if kv_ratio > kv_threshold_20:
            removed_extreme_kv_20 += 1
            continue

    if hasattr(br, 'b') and abs(br.b) > b_threshold:
        removed_large_b += 1
        continue

    branches_kept.append(br)

print(f'\n分支筛选:')
print(f'  保留: {len(branches_kept)}')

# Find largest connected component
all_bus_ids_orig = {bus.bus_i for bus in mpc.buses}
adjacency = {}
for br in branches_kept:
    if br.fbus not in adjacency:
        adjacency[br.fbus] = []
    if br.tbus not in adjacency:
        adjacency[br.tbus] = []
    adjacency[br.fbus].append(br.tbus)
    adjacency[br.tbus].append(br.fbus)

visited = set()
components = []

for bus_id in all_bus_ids_orig:
    if bus_id not in visited:
        component = set()
        queue = deque([bus_id])
        while queue:
            current = queue.popleft()
            if current not in visited:
                visited.add(current)
                component.add(current)
                if current in adjacency:
                    for neighbor in adjacency[current]:
                        if neighbor not in visited:
                            queue.append(neighbor)
        components.append(component)

components_sorted = sorted(components, key=lambda c: len(c), reverse=True)
largest_component = set(components_sorted[0])

print(f'\n连通性:')
print(f'  最大连通区: {len(largest_component)} 母线')

# CRITICAL: Check if REF buses are in largest component
ref_in_largest = [bus for bus in ref_buses_orig if bus.bus_i in largest_component]
ref_not_in_largest = [bus for bus in ref_buses_orig if bus.bus_i not in largest_component]

print(f'\nREF节点状态:')
print(f'  在最大连通区: {len(ref_in_largest)} 个')
print(f'  不在最大连通区: {len(ref_not_in_largest)} 个')

if len(ref_in_largest) == 0 and len(ref_not_in_largest) > 0:
    print(f'\nWARNING: REF节点不在最大连通区！')
    print(f'策略: 强制保留至少1个REF节点')
    # Keep one REF bus even if it's isolated
    forced_ref_bus = ref_not_in_largest[0]
    largest_component.add(forced_ref_bus.bus_i)
    print(f'  强制保留: Bus {forced_ref_bus.bus_i} ({forced_ref_bus.name})')
    ref_in_largest = [forced_ref_bus]

# Extract buses and branches
buses_final = [bus for bus in mpc.buses if bus.bus_i in largest_component]
branches_final = [br for br in branches_kept if br.fbus in largest_component and br.tbus in largest_component]

# Apply impedance thresholds
r_min = 0.001
x_min = 0.01

branches_modified = []
for br in branches_final:
    br_mod = deepcopy(br)
    if abs(br_mod.r) < r_min:
        br_mod.r = r_min
    if abs(br_mod.x) < x_min:
        br_mod.x = x_min
    branches_modified.append(br_mod)

# Process generators
generators_modified = []
for gen in mpc.generators:
    if gen.bus in largest_component:
        gen_mod = deepcopy(gen)
        if gen_mod.Pmax <= 0 or gen_mod.Pmax < gen_mod.Pg:
            if gen_mod.Pg > 0:
                gen_mod.Pmax = gen_mod.Pg * 1.2
            else:
                gen_mod.Pmax = 100.0
        if gen_mod.Pmin > gen_mod.Pmax:
            gen_mod.Pmin = gen_mod.Pmax * 0.1
        generators_modified.append(gen_mod)

# BPA voltage initialization
pfo_file = project_root / 'data' / '2016FD.pfo'
with open(pfo_file, 'r', encoding='gbk', errors='replace') as f:
    pfo_lines = f.readlines()

bus_by_name_kv = {(bus.name, round(bus.baseKV, 1)): bus for bus in buses_final}

for line in pfo_lines:
    match = re.search(r'([A-Za-z0-9_\-]+)\s+(\d+\.\d+)\s+(\d+\.\d+)kV/\s*([+-]?\d+\.\d+)', line)
    if match:
        name = match.group(1).strip()
        base_kv = float(match.group(2))
        actual_kv = float(match.group(3))
        angle_deg = float(match.group(4))
        vm_pu = actual_kv / base_kv if base_kv > 0 else 1.0
        vm_pu = max(0.98, min(1.02, vm_pu))

        key = (name, round(base_kv, 1))
        bus = bus_by_name_kv.get(key)
        if bus:
            bus.Vm = vm_pu
            bus.Va = angle_deg * 0.1

for bus in buses_final:
    if bus.Vm == 1.0:
        bus.Vm = 1.0
        bus.Va = 0.0

# Power balance
total_pd = sum(bus.Pd for bus in buses_final)
total_qd = sum(bus.Qd for bus in buses_final)
pg_factor = total_pd / sum(gen.Pg for gen in generators_modified) if sum(gen.Pg for gen in generators_modified) > 0 else 1.0

for gen in generators_modified:
    gen.Pg *= pg_factor
    gen.Qg = total_qd * gen.Pg / total_pd if total_pd > 0 else 0
    if gen.Pg > gen.Pmax:
        gen.Pmax = gen.Pg * 1.1

# Renumber
old_to_new = {}
for new_id, bus in enumerate(buses_final, start=1):
    old_to_new[bus.bus_i] = new_id
    bus.bus_i = new_id

for br in branches_modified:
    br.fbus = old_to_new.get(br.fbus, br.fbus)
    br.tbus = old_to_new.get(br.tbus, br.tbus)

for gen in generators_modified:
    gen.bus = old_to_new.get(gen.bus, gen.bus)

# Check REF buses in final case
ref_buses_final = [bus for bus in buses_final if bus.type == 3]
print(f'\n最终REF节点: {len(ref_buses_final)} 个')
for bus in ref_buses_final:
    print(f'  Bus {bus.bus_i} (new ID): {bus.name}, type={bus.type}')

if len(ref_buses_final) == 0:
    print('ERROR: Still no REF bus! Forcing bus 1 as REF...')
    buses_final[0].type = 3
    ref_buses_final = [buses_final[0]]

# Build case
mpc_final = deepcopy(mpc)
mpc_final.buses = buses_final
mpc_final.branches = branches_modified
mpc_final.generators = generators_modified
mpc_final.case_name = '2016fd_with_REF'

# Final checks
print(f'\n最终统计:')
print(f'  母线: {len(buses_final)}')
print(f'  分支: {len(branches_modified)}')
print(f'  发电机: {len(generators_modified)}')
print(f'  REF节点: {len(ref_buses_final)} (必须有!)')

bus_types = {}
for bus in buses_final:
    bus_types[bus.type] = bus_types.get(bus.type, 0) + 1

print(f'\n节点类型分布:')
for type_id in sorted(bus_types.keys()):
    print(f'  Type {type_id}: {bus_types[type_id]}')

# Save
output_file = project_root / 'output' / 'case2016fd_with_REF.m'
savecase(mpc_final, str(output_file))

print(f'\n已保存: {output_file}')
print('\n关键改进: 确保保留REF节点！')