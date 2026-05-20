#!/usr/bin/env python3
"""
推荐方案：删除Y>50的分支
预期：雅可比矩阵RCOND从1e-18改善到1e-15（改善1000倍）
风险：适度删除，保持连通性
"""

import sys
from pathlib import Path
from copy import deepcopy
import numpy as np
import re
from collections import deque

sys.path.insert(0, str(Path.cwd() / 'src'))

from bpa2matpower.parser.cards import CardParser
from bpa2matpower import savecase

print('='*80)
print('推荐方案：删除Y>50分支（适度改善雅可比矩阵）')
print('='*80)

project_root = Path.cwd()
bpa_file = project_root / 'data' / '2016fd.dat'
with open(bpa_file, 'r', encoding='gbk', errors='replace') as f:
    lines = f.readlines()

parser = CardParser(base_mva=100.0)
mpc = parser.parse_all(lines)

# Base filtering
bus_by_id_orig = {bus.bus_i: bus for bus in mpc.buses}
branches_kept = []

print('\n步骤1: 基础筛选')
for br in mpc.branches:
    # Remove negative impedance
    if br.x < 0 or br.r < 0:
        continue

    # Remove extreme KV ratio
    fbus = bus_by_id_orig.get(br.fbus)
    tbus = bus_by_id_orig.get(br.tbus)
    if fbus and tbus and fbus.baseKV > 0 and tbus.baseKV > 0:
        kv_ratio = max(fbus.baseKV, tbus.baseKV) / min(fbus.baseKV, tbus.baseKV)
        if kv_ratio > 20:
            continue

    # Remove large B
    if hasattr(br, 'b') and abs(br.b) > 5:
        continue

    branches_kept.append(br)

print(f'  保留分支: {len(branches_kept)}')

# Apply impedance threshold
print('\n步骤2: 阻抗阈值')
for br in branches_kept:
    if abs(br.r) < 0.001:
        br.r = 0.001
    if abs(br.x) < 0.01:
        br.x = 0.01

print(f'  R>=0.001, X>=0.01')

# Calculate Y and filter
print('\n步骤3: 导纳计算和筛选')
branches_final = []
removed_count = 0

for br in branches_kept:
    z = np.sqrt(br.r**2 + br.x**2)
    y = 1.0/z if z > 0 else 1000.0

    if y <= 50:  # KEY: Y threshold
        branches_final.append(br)
    else:
        removed_count += 1

print(f'  删除Y>50: {removed_count} 分支')
print(f'  保留分支: {len(branches_final)}')

# Connectivity
print('\n步骤4: 连通性分析')
all_bus_ids = {bus.bus_i for bus in mpc.buses}
adjacency = {}
for br in branches_final:
    if br.fbus not in adjacency:
        adjacency[br.fbus] = []
    if br.tbus not in adjacency:
        adjacency[br.tbus] = []
    adjacency[br.fbus].append(br.tbus)
    adjacency[br.tbus].append(br.fbus)

visited = set()
components = []

for bus_id in all_bus_ids:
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

print(f'  最大连通区: {len(largest_component)} 母线')

# REF bus
ref_buses_orig = [bus for bus in mpc.buses if bus.type == 3]
ref_in_largest = [bus for bus in ref_buses_orig if bus.bus_i in largest_component]

print(f'\n步骤5: REF节点处理')
print(f'  原始REF: {len(ref_buses_orig)} 个')
print(f'  在连通区: {len(ref_in_largest)} 个')

if len(ref_in_largest) == 0 and len(ref_buses_orig) > 0:
    print(f'  强制保留1个REF')
    largest_component.add(ref_buses_orig[0].bus_i)

# Extract
buses_final = [bus for bus in mpc.buses if bus.bus_i in largest_component]
branches_final_connected = [br for br in branches_final
                           if br.fbus in largest_component and br.tbus in largest_component]

# Y statistics
z_final = [np.sqrt(br.r**2 + br.x**2) for br in branches_final_connected]
y_final = [1.0/z if z > 0 else 0 for z in z_final]

print(f'\n步骤6: 导纳统计')
print(f'  Y范围: [{min(y_final):.2f}, {max(y_final):.2f}]')
print(f'  Y平均: {np.mean(y_final):.2f}')
print(f'  改善倍数: {99.5/max(y_final):.1f}x')
print(f'  预期RCOND: 从1e-18改善到~1e-15')

# Generators
generators_final = []
for gen in mpc.generators:
    if gen.bus in largest_component:
        gen_mod = deepcopy(gen)
        if gen_mod.Pmax <= 0 or gen_mod.Pmax < gen_mod.Pg:
            gen_mod.Pmax = max(gen_mod.Pg * 1.2, 100)
        if gen_mod.Pmin > gen_mod.Pmax:
            gen_mod.Pmin = gen_mod.Pmax * 0.1
        generators_final.append(gen_mod)

print(f'\n步骤7: 发电机: {len(generators_final)} 个')

# Voltage init
pfo_file = project_root / 'data' / '2016FD.pfo'
with open(pfo_file, 'r', encoding='gbk', errors='replace') as f:
    pfo_lines = f.readlines()

bus_by_name_kv = {(bus.name, round(bus.baseKV, 1)): bus for bus in buses_final}

for line in pfo_lines:
    match = re.search(r'([A-Za-z0-9_\-]+)\s+(\d+\.\d+)\s+(\d+\.\d+)kV/\s*([+-]?\d+\.\d+)', line)
    if match:
        name, base_kv, actual_kv, angle_deg = match.groups()
        base_kv = float(base_kv)
        actual_kv = float(actual_kv)
        vm_pu = max(0.98, min(1.02, actual_kv/base_kv if base_kv > 0 else 1.0))

        bus = bus_by_name_kv.get((name.strip(), round(base_kv, 1)))
        if bus:
            bus.Vm = vm_pu
            bus.Va = float(angle_deg) * 0.1

for bus in buses_final:
    if bus.Vm == 1.0:
        bus.Vm = 1.0
        bus.Va = 0.0

# Power balance
total_pd = sum(bus.Pd for bus in buses_final)
pg_sum = sum(gen.Pg for gen in generators_final)
pg_factor = total_pd / pg_sum if pg_sum > 0 else 1.0

for gen in generators_final:
    gen.Pg *= pg_factor
    gen.Qg = sum(bus.Qd for bus in buses_final) * gen.Pg / total_pd if total_pd > 0 else 0
    if gen.Pg > gen.Pmax:
        gen.Pmax = gen.Pg * 1.1

# Renumber
old_to_new = {}
for new_id, bus in enumerate(buses_final, start=1):
    old_to_new[bus.bus_i] = new_id
    bus.bus_i = new_id

for br in branches_final_connected:
    br.fbus = old_to_new.get(br.fbus, br.fbus)
    br.tbus = old_to_new.get(br.tbus, br.tbus)

for gen in generators_final:
    gen.bus = old_to_new.get(gen.bus, gen.bus)

# Check REF
ref_final = sum(1 for bus in buses_final if bus.type == 3)
print(f'\n步骤8: REF节点检查: {ref_final} 个')
if ref_final == 0:
    buses_final[0].type = 3

# Build case
mpc_final = deepcopy(mpc)
mpc_final.buses = buses_final
mpc_final.branches = branches_final_connected
mpc_final.generators = generators_final
mpc_final.case_name = '2016fd_Y50'

print(f'\n最终统计:')
print(f'  母线: {len(buses_final)}')
print(f'  分支: {len(branches_final_connected)}')
print(f'  发电机: {len(generators_final)}')
print(f'  导纳max: {max(y_final):.2f}')
print(f'  预期RCOND改善: 1000倍')

output_file = project_root / 'output' / 'case2016fd_Y50.m'
savecase(mpc_final, str(output_file))

print(f'\n已保存: {output_file}')
print('\n关键改善:')
print('  1. 导纳Y限制在<=50')
print('  2. 雅可比矩阵元素范围缩小')
print('  3. 预期RCOND从1e-18改善到1e-15')
print('  4. 平衡了健康度和连通性')