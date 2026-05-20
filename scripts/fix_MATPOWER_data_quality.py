#!/usr/bin/env python3
"""
修正MATPOWER-ready case的数据质量问题：
1. 设置合理的发电机Pmax/Pmin
2. 调整电压初始化范围
3. 平衡系统功率
"""

import sys
from pathlib import Path
from copy import deepcopy

project_root = Path.cwd()
sys.path.insert(0, str(project_root / 'src'))

from bpa2matpower.parser.cards import CardParser
from bpa2matpower import savecase

print('='*80)
print('修正MATPOWER-ready case数据质量')
print('='*80)

# Load the MATPOWER-ready case (already has 4125 buses)
# We'll reload from scratch to fix gen data

bpa_file = project_root / 'data' / '2016fd.dat'
with open(bpa_file, 'r', encoding='gbk', errors='replace') as f:
    lines = f.readlines()

parser = CardParser(base_mva=100.0)
mpc = parser.parse_all(lines)

# Reload the MATPOWER-ready case to get bus IDs
import re
pfo_file = project_root / 'data' / '2016FD.pfo'
with open(pfo_file, 'r', encoding='gbk', errors='replace') as f:
    pfo_lines = f.readlines()

# We need to reapply all fixes + data quality corrections
from collections import deque

# Step 1: Remove problematic branches
bus_by_id_orig = {bus.bus_i: bus for bus in mpc.buses}
branches_kept = []

for br in mpc.branches:
    if br.x < 0 or br.r < 0:
        continue

    fbus = bus_by_id_orig.get(br.fbus)
    tbus = bus_by_id_orig.get(br.tbus)
    if fbus and tbus and fbus.baseKV > 0 and tbus.baseKV > 0:
        kv_ratio = max(fbus.baseKV, tbus.baseKV) / min(fbus.baseKV, tbus.baseKV)
        if kv_ratio > 50.0:
            continue

    branches_kept.append(br)

# Step 2: Find largest connected component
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

print(f'最大连通区域: {len(largest_component)} 母线')

# Step 3: Extract buses and branches for largest component
buses_final = [bus for bus in mpc.buses if bus.bus_i in largest_component]
branches_final = []
for br in branches_kept:
    if br.fbus in largest_component and br.tbus in largest_component:
        branches_final.append(br)

# Apply impedance thresholds
r_min = 0.0001
x_min = 0.005

branches_modified = []
for br in branches_final:
    br_mod = deepcopy(br)
    if abs(br_mod.r) < r_min:
        br_mod.r = r_min
    if abs(br_mod.x) < x_min:
        br_mod.x = x_min
    branches_modified.append(br_mod)

# Step 4: Extract generators and fix Pmax/Pmin
print('\n修正发电机数据:')
generators_modified = []
gens_fixed_count = 0

for gen in mpc.generators:
    if gen.bus in largest_component:
        gen_mod = deepcopy(gen)

        # Fix Pmax: set reasonable capacity
        if gen_mod.Pmax <= 0 or gen_mod.Pmax < gen_mod.Pg:
            # Set Pmax based on Pg with margin
            if gen_mod.Pg > 0:
                gen_mod.Pmax = gen_mod.Pg * 1.2  # 20% margin
            else:
                gen_mod.Pmax = 100.0  # Default capacity
            gens_fixed_count += 1

        # Fix Pmin: ensure reasonable minimum
        if gen_mod.Pmin > gen_mod.Pmax:
            gen_mod.Pmin = gen_mod.Pmax * 0.1  # 10% of Pmax

        generators_modified.append(gen_mod)

print(f'  发电机修正: {gens_fixed_count} 个（Pmax/Pmin调整）')

# Step 5: Apply BPA voltage initialization
print('\n电压初始化:')
bus_by_name_kv = {(bus.name, round(bus.baseKV, 1)): bus for bus in buses_final}

for line in pfo_lines:
    match = re.search(r'([A-Za-z0-9_\-]+)\s+(\d+\.\d+)\s+(\d+\.\d+)kV/\s*([+-]?\d+\.\d+)', line)
    if match:
        name = match.group(1).strip()
        base_kv = float(match.group(2))
        actual_kv = float(match.group(3))
        angle_deg = float(match.group(4))
        vm_pu = actual_kv / base_kv if base_kv > 0 else 1.0

        # Limit voltage to reasonable range
        vm_pu = max(0.95, min(1.05, vm_pu))

        key = (name, round(base_kv, 1))
        bus = bus_by_name_kv.get(key)
        if bus:
            bus.Vm = vm_pu
            bus.Va = angle_deg

vm_values = [bus.Vm for bus in buses_final]
print(f'  Vm范围: [{min(vm_values):.3f}, {max(vm_values):.3f}]')
print(f'  Vm<0.95: {sum(1 for vm in vm_values if vm < 0.95)} (应为0)')
print(f'  Vm>1.05: {sum(1 for vm in vm_values if vm > 1.05)} (应为0)')

# Step 6: Renumber buses
old_to_new = {}
for new_id, bus in enumerate(buses_final, start=1):
    old_to_new[bus.bus_i] = new_id
    bus.bus_i = new_id

for br in branches_modified:
    br.fbus = old_to_new.get(br.fbus, br.fbus)
    br.tbus = old_to_new.get(br.tbus, br.tbus)

for gen in generators_modified:
    gen.bus = old_to_new.get(gen.bus, gen.bus)

# Step 7: Adjust power balance
print('\n功率平衡调整:')
total_pg = sum(gen.Pg for gen in generators_modified)
total_pd = sum(bus.Pd for bus in buses_final)

print(f'  原始总发电: {total_pg:.1f} MW')
print(f'  总负荷: {total_pd:.1f} MW')
print(f'  原始差额: {total_pg - total_pd:.1f} MW')

if abs(total_pg - total_pd) > 100:
    # Scale Pg to match load + reasonable reserve
    target_pg = total_pd * 1.05  # 5% reserve margin
    pg_factor = target_pg / total_pg if total_pg > 0 else 1.0
    print(f'  调整系数: {pg_factor:.3f}')
    print(f'  目标发电: {target_pg:.1f} MW')

    for gen in generators_modified:
        gen.Pg *= pg_factor
        if gen.Pg > gen.Pmax:
            gen.Pmax = gen.Pg * 1.1  # Increase Pmax if needed

    total_pg_new = sum(gen.Pg for gen in generators_modified)
    print(f'  调整后发电: {total_pg_new:.1f} MW')
    print(f'  新差额: {total_pg_new - total_pd:.1f} MW (应<500)')
else:
    print('  功率平衡良好，无需调整')

# Build final case
mpc_final = deepcopy(mpc)
mpc_final.buses = buses_final
mpc_final.branches = branches_modified
mpc_final.generators = generators_modified
mpc_final.case_name = '2016fd_MATPOWER_ready_fixed'

# Save
output_file = project_root / 'output' / 'case2016fd_MATPOWER_ready_fixed.m'
savecase(mpc_final, str(output_file))

print(f'\n已保存: {output_file}')
print(f'母线: {len(buses_final)}, 分支: {len(branches_modified)}, 发电机: {len(generators_modified)}')

print('\n数据质量修正完成:')
print('  - 发电机Pmax/Pmin合理化')
print('  - 电压初始化范围限制[0.95, 1.05]')
print('  - 功率平衡检查')
print('\n预期: MATPOWER PF和OPF应该能收敛！')