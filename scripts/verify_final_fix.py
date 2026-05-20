#!/usr/bin/env python3
"""
最终验证：删除孤立母线 + 负阻抗分支 + 极端KV比例分支
"""

import sys
from pathlib import Path
from copy import deepcopy
from collections import deque

project_root = Path.cwd()
sys.path.insert(0, str(project_root / 'src'))

from bpa2matpower.parser.cards import CardParser
from bpa2matpower import savecase

print('='*80)
print('最终验证：删除孤立母线 + 负阻抗 + 极端KV比例')
print('='*80)

# Parse BPA data
bpa_file = project_root / 'data' / '2016fd.dat'
with open(bpa_file, 'r', encoding='gbk', errors='replace') as f:
    lines = f.readlines()

parser = CardParser(base_mva=100.0)
mpc_original = parser.parse_all(lines)

print(f'\n原始case:')
print(f'  母线数: {len(mpc_original.buses)}')
print(f'  分支数: {len(mpc_original.branches)}')
print(f'  发电机数: {len(mpc_original.generators)}')

# Step 1: Find isolated buses
print('\n步骤1: 识别孤立母线...')
bus_ids = {bus.bus_i for bus in mpc_original.buses}
connected_buses = set()

if bus_ids:
    start_bus = min(bus_ids)
    connected_buses.add(start_bus)

    queue = deque([start_bus])
    bus_by_id = {bus.bus_i: bus for bus in mpc_original.buses}

    while queue:
        current_bus = queue.popleft()
        for br in mpc_original.branches:
            if br.fbus == current_bus and br.tbus not in connected_buses:
                connected_buses.add(br.tbus)
                queue.append(br.tbus)
            elif br.tbus == current_bus and br.fbus not in connected_buses:
                connected_buses.add(br.fbus)
                queue.append(br.fbus)

isolated_bus_ids = bus_ids - connected_buses
isolated_buses = [bus for bus in mpc_original.buses if bus.bus_i in isolated_bus_ids]

print(f'  孤立母线数: {len(isolated_buses)}')
for bus in isolated_buses:
    print(f'    Bus {bus.bus_i}: {bus.name}, KV={bus.baseKV:.1f}kV')

# Step 2: Identify negative impedance branches
print('\n步骤2: 识别负阻抗分支...')
neg_x_branches = [br for br in mpc_original.branches if br.x < 0]
print(f'  负阻抗分支: {len(neg_x_branches)}')

# Step 3: Identify extreme KV ratio branches
print('\n步骤3: 识别极端KV比例分支...')
kv_threshold = 50.0
extreme_kv_branch_indices = []

for i, br in enumerate(mpc_original.branches):
    if br.x < 0:  # Already counted in neg_x
        continue

    fbus = bus_by_id.get(br.fbus)
    tbus = bus_by_id.get(br.tbus)

    if fbus and tbus and fbus.baseKV > 0 and tbus.baseKV > 0:
        kv_ratio = max(fbus.baseKV, tbus.baseKV) / min(fbus.baseKV, tbus.baseKV)
        if kv_ratio > kv_threshold:
            extreme_kv_branch_indices.append(i)

print(f'  极端KV比例分支（ratio>{kv_threshold}）: {len(extreme_kv_branch_indices)}')

# Step 4: Build modified case
print('\n步骤4: 构建修正case...')

# Remove isolated buses
buses_modified = [bus for bus in mpc_original.buses if bus.bus_i not in isolated_bus_ids]
isolated_bus_ids_set = isolated_bus_ids

# Remove branches connected to isolated buses OR negative impedance OR extreme KV
removed_branch_indices = set()

# Mark isolated bus branches
for i, br in enumerate(mpc_original.branches):
    if br.fbus in isolated_bus_ids_set or br.tbus in isolated_bus_ids_set:
        removed_branch_indices.add(i)

# Mark negative impedance branches
for i, br in enumerate(mpc_original.branches):
    if br.x < 0:
        removed_branch_indices.add(i)

# Mark extreme KV ratio branches
removed_branch_indices.update(extreme_kv_branch_indices)

branches_modified = [br for i, br in enumerate(mpc_original.branches) if i not in removed_branch_indices]

print(f'\n删除统计:')
print(f'  孤立母线: {len(isolated_buses)}')
print(f'  删除分支总数: {len(removed_branch_indices)}')
print(f'  - 孤立母线连接: {sum(1 for i, br in enumerate(mpc_original.branches) if br.fbus in isolated_bus_ids_set or br.tbus in isolated_bus_ids_set)}')
print(f'  - 负阻抗: {len(neg_x_branches)}')
print(f'  - 极端KV比例: {len(extreme_kv_branch_indices)}')

# Renumber buses
old_to_new_bus_id = {}
for new_id, bus in enumerate(buses_modified, start=1):
    old_to_new_bus_id[bus.bus_i] = new_id
    bus.bus_i = new_id

# Update branch bus IDs
for br in branches_modified:
    br.fbus = old_to_new_bus_id.get(br.fbus, br.fbus)
    br.tbus = old_to_new_bus_id.get(br.tbus, br.tbus)

# Update generator bus IDs
generators_modified = []
for gen in mpc_original.generators:
    if gen.bus not in isolated_bus_ids_set:
        gen_modified = deepcopy(gen)
        gen_modified.bus = old_to_new_bus_id.get(gen.bus, gen.bus)
        generators_modified.append(gen_modified)

# Build new case
mpc_new = deepcopy(mpc_original)
mpc_new.buses = buses_modified
mpc_new.branches = branches_modified
mpc_new.generators = generators_modified
mpc_new.case_name = '2016FD_final_fixed'

print(f'\n修正后case:')
print(f'  母线数: {len(buses_modified)}')
print(f'  分支数: {len(branches_modified)}')
print(f'  发电机数: {len(generators_modified)}')

# Check impedance
print('\n阻抗统计:')
x_values = [br.x for br in branches_modified]
print(f'  X范围: [{min(x_values):.4f}, {max(x_values):.4f}]')
print(f'  负阻抗: {sum(1 for x in x_values if x < 0)} 分支')
print(f'  小阻抗（X<0.01）: {sum(1 for x in x_values if abs(x) < 0.01)} 分支')

# Check KV ratios
print('\nKV比例统计:')
bus_by_id_new = {bus.bus_i: bus for bus in buses_modified}
max_kv_ratio = 0
kv_10_count = 0
kv_50_count = 0

for br in branches_modified:
    fbus = bus_by_id_new.get(br.fbus)
    tbus = bus_by_id_new.get(br.tbus)

    if fbus and tbus and fbus.baseKV > 0 and tbus.baseKV > 0:
        kv_ratio = max(fbus.baseKV, tbus.baseKV) / min(fbus.baseKV, tbus.baseKV)
        max_kv_ratio = max(max_kv_ratio, kv_ratio)
        if kv_ratio > 10:
            kv_10_count += 1
        if kv_ratio > 50:
            kv_50_count += 1

print(f'  最大KV比例: {max_kv_ratio:.1f}')
print(f'  KV比例>10: {kv_10_count} 分支')
print(f'  KV比例>50: {kv_50_count} 分支（应为0）')

# Save case
output_file = project_root / 'output' / 'case2016fd_final_fixed.m'
savecase(mpc_new, str(output_file))

print(f'\nCase已保存到: {output_file}')
print('\n预期: 如果MATPOWER能收敛 → 成功！找到根本原因：孤立母线+负阻抗+极端KV比例')