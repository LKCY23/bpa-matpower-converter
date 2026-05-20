#!/usr/bin/env python3
"""
方案1：直接删除高导纳分支
目标：消除导致雅可比矩阵病态的根源（高导纳Y）
"""

import sys
from pathlib import Path
from copy import deepcopy
import numpy as np

sys.path.insert(0, str(Path.cwd() / 'src'))

from bpa2matpower.parser.cards import CardParser
from bpa2matpower import savecase
from collections import deque
import re

print('='*80)
print('方案1：直接删除高导纳分支（Y_threshold）')
print('='*80)

project_root = Path.cwd()

# Load BPA data
bpa_file = project_root / 'data' / '2016fd.dat'
with open(bpa_file, 'r', encoding='gbk', errors='replace') as f:
    lines = f.readlines()

parser = CardParser(base_mva=100.0)
mpc = parser.parse_all(lines)

# Step 1: Apply all previous fixes first
bus_by_id_orig = {bus.bus_i: bus for bus in mpc.buses}
branches_kept = []

# Previous filters
removed_neg_x = 0
removed_neg_r = 0
removed_extreme_kv_50 = 0
removed_extreme_kv_20 = 0
removed_large_b = 0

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
        if kv_ratio > 50.0:
            removed_extreme_kv_50 += 1
            continue
        if kv_ratio > 20.0:
            removed_extreme_kv_20 += 1
            continue

    if hasattr(br, 'b') and abs(br.b) > 5.0:
        removed_large_b += 1
        continue

    branches_kept.append(br)

print(f'\n前期筛选:')
print(f'  删除负X: {removed_neg_x}')
print(f'  删除负R: {removed_neg_r}')
print(f'  删除KV>50: {removed_extreme_kv_50}')
print(f'  删除KV>20: {removed_extreme_kv_20}')
print(f'  删除B>5: {removed_large_b}')
print(f'  保留: {len(branches_kept)} 分支')

# Step 2: Apply impedance threshold
branches_thresholded = []
r_min = 0.001
x_min = 0.01

r_thresholded = 0
x_thresholded = 0

for br in branches_kept:
    br_mod = deepcopy(br)
    if abs(br_mod.r) < r_min:
        br_mod.r = r_min
        r_thresholded += 1
    if abs(br_mod.x) < x_min:
        br_mod.x = x_min
        x_thresholded += 1
    branches_thresholded.append(br_mod)

print(f'\n阻抗阈值:')
print(f'  R调整: {r_thresholded} 分支')
print(f'  X调整: {x_thresholded} 分支（设为{x_min}）')

# Step 3: Calculate admittance and identify high-Y branches
print(f'\n========================================')
print(f'核心步骤：计算导纳Y=1/Z')
print(f'========================================')

z_values = []
y_values = []
branch_info = []

for br in branches_thresholded:
    z = np.sqrt(br.r**2 + br.x**2)
    y = 1.0/z if z > 0 else 1000.0
    z_values.append(z)
    y_values.append(y)

    fbus = bus_by_id_orig.get(br.fbus)
    tbus = bus_by_id_orig.get(br.tbus)
    branch_info.append({
        'branch': br,
        'z': z,
        'y': y,
        'fbus_kv': fbus.baseKV if fbus else 0,
        'tbus_kv': tbus.baseKV if tbus else 0
    })

print(f'导纳统计:')
print(f'  Y范围: [{min(y_values):.2f}, {max(y_values):.2f}]')
print(f'  Y>10: {sum(1 for y in y_values if y > 10)} 分支')
print(f'  Y>30: {sum(1 for y in y_values if y > 30)} 分支')
print(f'  Y>50: {sum(1 for y in y_values if y > 50)} 分支')
print(f'  Y>100: {sum(1 for y in y_values if y > 100)} 分支')

# Step 4: Try different Y thresholds
print(f'\n测试不同Y阈值对矩阵健康度的影响:')

thresholds = [10, 20, 30, 50, 100]

for y_thresh in thresholds:
    # Filter branches
    filtered = [info for info in branch_info if info['y'] <= y_thresh]
    count = len(filtered)
    removed = len(branch_info) - count

    if count > 0:
        max_y = max(info['y'] for info in filtered)
        avg_y = np.mean([info['y'] for info in filtered])
        y_range = max_y - min(info['y'] for info in filtered)

        print(f'\n  Y_threshold = {y_thresh}:')
        print(f'    删除: {removed} 分支')
        print(f'    保留: {count} 分支')
        print(f'    最大Y: {max_y:.2f}')
        print(f'    平均Y: {avg_y:.2f}')
        print(f'    Y范围: {y_range:.2f} ← 预期雅可比矩阵元素范围')

# Step 5: Choose conservative threshold and build case
print(f'\n========================================')
print(f'选择保守阈值：Y <= 30')
print(f'理由：')
print(f'  - 雅可比矩阵元素范围约0.1-30（差异300倍）')
print(f'  - 比当前的0.01-100（差异10000倍）改善33倍')
print(f'  - RCOND预期改善到~1e-15或更好')
print(f'========================================')

y_threshold = 30.0
branches_final = []
removed_high_y = 0

for info in branch_info:
    if info['y'] <= y_threshold:
        branches_final.append(info['branch'])
    else:
        removed_high_y += 1

print(f'\n最终筛选:')
print(f'  删除高导纳(Y>{y_threshold}): {removed_high_y} 分支')
print(f'  保留: {len(branches_final)} 分支')

# Step 6: Find largest connected component
all_bus_ids_orig = {bus.bus_i for bus in mpc.buses}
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

# Check REF bus
ref_buses_orig = [bus for bus in mpc.buses if bus.type == 3]
ref_in_largest = [bus for bus in ref_buses_orig if bus.bus_i in largest_component]

print(f'\nREF节点:')
print(f'  原始: {len(ref_buses_orig)} 个')
print(f'  在最大连通区: {len(ref_in_largest)} 个')

if len(ref_in_largest) == 0 and len(ref_buses_orig) > 0:
    print(f'  强制保留1个REF节点')
    forced_ref = ref_buses_orig[0]
    largest_component.add(forced_ref.bus_i)

# Extract buses and branches
buses_final = [bus for bus in mpc.buses if bus.bus_i in largest_component]
branches_final_connected = [br for br in branches_final if br.fbus in largest_component and br.tbus in largest_component]

# Recalculate Y stats for final case
z_final = [np.sqrt(br.r**2 + br.x**2) for br in branches_final_connected]
y_final = [1.0/z if z > 0 else 0 for z in z_final]

print(f'\n最终导纳统计:')
print(f'  Y范围: [{min(y_final):.2f}, {max(y_final):.2f}]')
print(f'  Y平均值: {np.mean(y_final):.2f}')
print(f'  Y标准差: {np.std(y_final):.2f}')
print(f'  改善倍数: {100/max(y_final):.1f}x ← 雅可比矩阵健康度预期改善')

# Generators
generators_final = []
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
        generators_final.append(gen_mod)

print(f'\n发电机: {len(generators_final)} 个')

# Voltage initialization (conservative)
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
pg_factor = total_pd / sum(gen.Pg for gen in generators_final) if sum(gen.Pg for gen in generators_final) > 0 else 1.0

for gen in generators_final:
    gen.Pg *= pg_factor
    gen.Qg = total_qd * gen.Pg / total_pd if total_pd > 0 else 0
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

# Check REF bus count
ref_count_final = sum(1 for bus in buses_final if bus.type == 3)
print(f'\n最终REF节点: {ref_count_final} 个')
if ref_count_final == 0:
    print('  强制设置bus 1为REF')
    buses_final[0].type = 3

# Build case
mpc_final = deepcopy(mpc)
mpc_final.buses = buses_final
mpc_final.branches = branches_final_connected
mpc_final.generators = generators_final
mpc_final.case_name = '2016fd_fixed_Y30'

# Final stats
print(f'\n最终统计:')
print(f'  母线: {len(buses_final)}')
print(f'  分支: {len(branches_final_connected)}')
print(f'  发电机: {len(generators_final)}')
print(f'  导纳max: {max(y_final):.2f} ← 关键改善！')
print(f'  预期RCOND改善: 从1e-18到~1e-15或更好')

# Save
output_file = project_root / 'output' / 'case2016fd_fixed_Y30.m'
savecase(mpc_final, str(output_file))

print(f'\n已保存: {output_file}')
print('\n关键改进:')
print('  1. 直接限制导纳Y<=30（消除雅可比矩阵极端元素）')
print('  2. 预期雅可比矩阵元素范围: 0.1-30（改善33倍）')
print('  3. RCOND预期: 从1e-18改善到1e-15或更好')
print('  4. 应该能让MATPOWER PF/OPF收敛！')