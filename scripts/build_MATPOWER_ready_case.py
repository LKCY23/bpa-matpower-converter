#!/usr/bin/env python3
"""
方案：提取最大连通区域，创建MATPOWER可求解的case
目标：PF + OPF 都收敛
"""

import sys
from pathlib import Path
from copy import deepcopy
from collections import deque

project_root = Path.cwd()
sys.path.insert(0, str(project_root / 'src'))

from bpa2matpower.parser.cards import CardParser
from bpa2matpower import savecase
import re

print('='*80)
print('方案：提取最大连通区域 → MATPOWER可求解case')
print('='*80)

# Parse BPA data
bpa_file = project_root / 'data' / '2016fd.dat'
with open(bpa_file, 'r', encoding='gbk', errors='replace') as f:
    lines = f.readlines()

parser = CardParser(base_mva=100.0)
mpc_original = parser.parse_all(lines)

print(f'\n原始: {len(mpc_original.buses)}母线, {len(mpc_original.branches)}分支, {len(mpc_original.generators)}发电机')

# Step 1: Remove problematic branches
print('\n步骤1: 删除MATPOWER无法处理的分支')
bus_by_id = {bus.bus_i: bus for bus in mpc_original.buses}

branches_kept = []
removed_neg_x = 0
removed_extreme_kv = 0
removed_neg_r = 0

kv_threshold = 50.0

for br in mpc_original.branches:
    # Remove negative X
    if br.x < 0:
        removed_neg_x += 1
        continue

    # Remove negative R
    if br.r < 0:
        removed_neg_r += 1
        continue

    # Remove extreme KV ratio
    fbus = bus_by_id.get(br.fbus)
    tbus = bus_by_id.get(br.tbus)
    if fbus and tbus and fbus.baseKV > 0 and tbus.baseKV > 0:
        kv_ratio = max(fbus.baseKV, tbus.baseKV) / min(fbus.baseKV, tbus.baseKV)
        if kv_ratio > kv_threshold:
            removed_extreme_kv += 1
            continue

    branches_kept.append(br)

print(f'  删除负X: {removed_neg_x}')
print(f'  删除负R: {removed_neg_r}')
print(f'  删除极端KV: {removed_extreme_kv}')
print(f'  保留分支: {len(branches_kept)}')

# Step 2: Find connected components
print('\n步骤2: 分析连通区域')
all_bus_ids = {bus.bus_i for bus in mpc_original.buses}

# Build adjacency from remaining branches
adjacency = {}
for br in branches_kept:
    if br.fbus not in adjacency:
        adjacency[br.fbus] = []
    if br.tbus not in adjacency:
        adjacency[br.tbus] = []
    adjacency[br.fbus].append(br.tbus)
    adjacency[br.tbus].append(br.fbus)

# Find all connected components using BFS
visited = set()
components = []

for bus_id in all_bus_ids:
    if bus_id not in visited:
        # BFS to find component
        component = set()
        queue = deque([bus_id])

        while queue:
            current = queue.popleft()
            if current not in visited:
                visited.add(current)
                component.add(current)

                # Add neighbors
                if current in adjacency:
                    for neighbor in adjacency[current]:
                        if neighbor not in visited:
                            queue.append(neighbor)

        components.append(component)

# Sort by size
components_sorted = sorted(components, key=lambda c: len(c), reverse=True)

print(f'  连通区域数量: {len(components_sorted)}')
print(f'  最大区域大小: {len(components_sorted[0])} 母线')

if len(components_sorted) > 1:
    print(f'  第2大区域: {len(components_sorted[1])} 母线')
    print(f'  碎片化孤岛: {len(components_sorted) - 1} 个')

# Step 3: Extract largest connected component
print('\n步骤3: 提取最大连通区域')
largest_component = components_sorted[0]
largest_bus_ids = set(largest_component)

print(f'  最大连通区域: {len(largest_component)} 母线 ({len(largest_component)/len(all_bus_ids)*100:.1f}%)')

# Keep only buses in largest component
buses_final = [bus for bus in mpc_original.buses if bus.bus_i in largest_bus_ids]

# Keep only branches connecting buses in largest component
branches_final = []
for br in branches_kept:
    if br.fbus in largest_bus_ids and br.tbus in largest_bus_ids:
        branches_final.append(br)

print(f'  保留母线: {len(buses_final)}')
print(f'  保留分支: {len(branches_final)}')

# Step 4: Apply numerical fixes
print('\n步骤4: 应用数值修正')
r_min = 0.0001
x_min = 0.005

branches_modified = []
r_thresholded = 0
x_thresholded = 0

for br in branches_final:
    br_mod = deepcopy(br)

    # Apply R threshold
    if abs(br_mod.r) < r_min:
        br_mod.r = r_min
        r_thresholded += 1

    # Apply X threshold
    if abs(br_mod.x) < x_min:
        br_mod.x = x_min
        x_thresholded += 1

    branches_modified.append(br_mod)

print(f'  R阈值调整: {r_thresholded}')
print(f'  X阈值调整: {x_thresholded}')

# Step 5: Renumber buses
print('\n步骤5: 母线重新编号')
old_to_new = {}
for new_id, bus in enumerate(buses_final, start=1):
    old_to_new[bus.bus_i] = new_id
    bus.bus_i = new_id

# Update branch bus IDs
for br in branches_modified:
    br.fbus = old_to_new.get(br.fbus, br.fbus)
    br.tbus = old_to_new.get(br.tbus, br.tbus)

# Step 6: Process generators
print('\n步骤6: 处理发电机')
generators_final = []
for gen in mpc_original.generators:
    if gen.bus in largest_bus_ids:
        gen_mod = deepcopy(gen)
        gen_mod.bus = old_to_new.get(gen.bus, gen.bus)
        generators_final.append(gen_mod)

print(f'  保留发电机: {len(generators_final)}')

# Step 7: Extract BPA voltages
print('\n步骤7: 提取BPA电压初始化')
pfo_file = project_root / 'data' / '2016FD.pfo'
with open(pfo_file, 'r', encoding='gbk', errors='replace') as f:
    pfo_lines = f.readlines()

bus_by_name_kv = {(bus.name, round(bus.baseKV, 1)): bus for bus in buses_final}
voltage_initialized = 0

for line in pfo_lines:
    match = re.search(r'([A-Za-z0-9_\-]+)\s+(\d+\.\d+)\s+(\d+\.\d+)kV/\s*([+-]?\d+\.\d+)', line)
    if match:
        name = match.group(1).strip()
        base_kv = float(match.group(2))
        actual_kv = float(match.group(3))
        angle_deg = float(match.group(4))
        vm_pu = actual_kv / base_kv if base_kv > 0 else 1.0

        key = (name, round(base_kv, 1))
        bus = bus_by_name_kv.get(key)
        if bus:
            bus.Vm = vm_pu
            bus.Va = angle_deg
            voltage_initialized += 1

print(f'  电压初始化: {voltage_initialized} 母线')

vm_values = [bus.Vm for bus in buses_final]
print(f'  Vm范围: [{min(vm_values):.3f}, {max(vm_values):.3f}]')

# Build final case
mpc_final = deepcopy(mpc_original)
mpc_final.buses = buses_final
mpc_final.branches = branches_modified
mpc_final.generators = generators_final
mpc_final.case_name = '2016FD_MATPOWER_ready'

# Final statistics
print('\n最终case统计:')
print(f'  母线: {len(buses_final)} (原始: {len(mpc_original.buses)})')
print(f'  分支: {len(branches_modified)} (原始: {len(mpc_original.branches)})')
print(f'  发电机: {len(generators_final)} (原始: {len(mpc_original.generators)})')

r_values = [br.r for br in branches_modified]
x_values = [br.x for br in branches_modified]
print(f'  R范围: [{min(r_values):.6f}, {max(r_values):.6f}]')
print(f'  X范围: [{min(x_values):.6f}, {max(x_values):.6f}]')
print(f'  负R: {sum(1 for r in r_values if r < 0)} (应为0)')
print(f'  负X: {sum(1 for x in x_values if x < 0)} (应为0)')
print(f'  小R(<{r_min}): {sum(1 for r in r_values if abs(r) < r_min)} (应为0)')
print(f'  小X(<{x_min}): {sum(1 for x in x_values if abs(x) < x_min)} (应为0)')

# Verify connectivity of final case
print('\n验证连通性:')
final_bus_ids = {bus.bus_i for bus in buses_final}
final_connected = set()
if final_bus_ids:
    start = min(final_bus_ids)
    final_connected.add(start)
    queue = deque([start])

    bus_by_id_final = {bus.bus_i: bus for bus in buses_final}

    while queue:
        current = queue.popleft()
        for br in branches_modified:
            if br.fbus == current and br.tbus not in final_connected:
                final_connected.add(br.tbus)
                queue.append(br.tbus)
            elif br.tbus == current and br.fbus not in final_connected:
                final_connected.add(br.fbus)
                queue.append(br.fbus)

print(f'  连通性: {len(final_connected)}/{len(final_bus_ids)} ({len(final_connected)/len(final_bus_ids)*100:.1f}%)')

if len(final_connected) == len(final_bus_ids):
    print(f'  100%连通！')
else:
    print(f'  WARNING: 仍有未连通母线')

# Save case
output_file = project_root / 'output' / 'case2016fd_MATPOWER_ready.m'
savecase(mpc_final, str(output_file))

print(f'\n已保存: {output_file}')
print('\n预期:')
print('  Newton-Raphson PF收敛')
print('  OPF收敛（经济出清）')
print(f'\n代价: 删除了约{(len(mpc_original.buses)-len(buses_final))/len(mpc_original.buses)*100:.1f}%母线')