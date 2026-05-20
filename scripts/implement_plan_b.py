#!/usr/bin/env python3
"""
方案B：删除KV<10kV的极低压母线，合并负载发电到高压侧连接点
"""

import sys
from pathlib import Path
import re
from copy import deepcopy

project_root = Path.cwd()
sys.path.insert(0, str(project_root / 'src'))

from bpa2matpower.parser.cards import CardParser
from bpa2matpower.models.mpc import Bus, Branch, Generator
from bpa2matpower import savecase

print('='*80)
print('方案B：删除极低压母线，合并负载发电')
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

# Identify ultra-low buses
ultra_low_threshold = 10.0  # kV
ultra_low_buses = [bus for bus in mpc_original.buses if bus.baseKV < ultra_low_threshold]

print(f'\n极低压母线（<{ultra_low_threshold}kV）: {len(ultra_low_buses)}')

# Build lookup
bus_by_id_original = {bus.bus_i: bus for bus in mpc_original.buses}
ultra_low_bus_ids = {bus.bus_i for bus in ultra_low_buses}

# Find branches connecting ultra-low buses
branches_to_remove = []
branches_to_modify = []
transfer_data = {}  # Map ultra-low bus -> high-side bus for load/gen transfer

for br in mpc_original.branches:
    fbus = bus_by_id_original.get(br.fbus)
    tbus = bus_by_id_original.get(br.tbus)

    if fbus and tbus:
        # Check if one end is ultra-low
        f_is_ultra_low = br.fbus in ultra_low_bus_ids
        t_is_ultra_low = br.tbus in ultra_low_bus_ids

        if f_is_ultra_low and not t_is_ultra_low:
            # From ultra-low to high-side
            branches_to_remove.append(br)
            transfer_data[br.fbus] = br.tbus  # Transfer load/gen from fbus to tbus

        elif t_is_ultra_low and not f_is_ultra_low:
            # From high-side to ultra-low
            branches_to_remove.append(br)
            transfer_data[br.tbus] = br.fbus  # Transfer load/gen from tbus to fbus

        elif f_is_ultra_low and t_is_ultra_low:
            # Both ends ultra-low - remove
            branches_to_remove.append(br)
        else:
            # Normal branch - keep
            branches_to_modify.append(br)

print(f'需删除分支: {len(branches_to_remove)}')
print(f'保留分支: {len(branches_to_modify)}')

# Transfer loads/generators
print('\n合并负载发电到高压侧母线...')

load_transfer_count = 0
gen_transfer_count = 0

# Create modified buses
buses_modified = deepcopy([bus for bus in mpc_original.buses if bus.bus_i not in ultra_low_bus_ids])

bus_id_map = {}  # Map old bus_id -> new bus_id
for i, bus in enumerate(buses_modified):
    bus_id_map[bus.bus_i] = i + 1  # New bus_i starts from 1
    bus.bus_i = i + 1

# Build lookup for modified buses
bus_by_id_modified = {bus.bus_i: bus for bus in buses_modified}

# Transfer loads from ultra-low buses
for ultra_low_bus in ultra_low_buses:
    target_original_id = transfer_data.get(ultra_low_bus.bus_i)

    if target_original_id:
        # Find target bus in modified list
        target_new_id = bus_id_map.get(target_original_id)
        target_bus = bus_by_id_modified.get(target_new_id)

        if target_bus:
            # Transfer load
            target_bus.Pd += ultra_low_bus.Pd
            target_bus.Qd += ultra_low_bus.Qd
            load_transfer_count += 1

print(f'负载合并: {load_transfer_count} 个')

# Transfer generators from ultra-low buses
generators_modified = []
for gen in mpc_original.generators:
    if gen.bus in ultra_low_bus_ids:
        # Transfer to high-side
        target_original_id = transfer_data.get(gen.bus)

        if target_original_id:
            target_new_id = bus_id_map.get(target_original_id)
            if target_new_id:
                gen_modified = deepcopy(gen)
                gen_modified.bus = target_new_id
                generators_modified.append(gen_modified)
                gen_transfer_count += 1
    else:
        # Keep original generator, update bus ID
        gen_modified = deepcopy(gen)
        gen_modified.bus = bus_id_map.get(gen.bus, gen.bus)
        generators_modified.append(gen_modified)

print(f'发电机合并: {gen_transfer_count} 个')

# Rebuild branches with new bus IDs
branches_rebuilt = []
for br in branches_to_modify:
    br_modified = deepcopy(br)
    br_modified.fbus = bus_id_map.get(br.fbus, br.fbus)
    br_modified.tbus = bus_id_map.get(br.tbus, br.tbus)
    branches_rebuilt.append(br_modified)

print(f'重建分支: {len(branches_rebuilt)}')

# Create new MATPOWER case
mpc_new = deepcopy(mpc_original)
mpc_new.buses = buses_modified
mpc_new.branches = branches_rebuilt
mpc_new.generators = generators_modified

# Preserve bus_names
if hasattr(mpc_original, 'bus_names'):
    bus_names_modified = []
    bus_names_original = {bus.bus_i: name for bus, name in zip(mpc_original.buses, mpc_original.bus_names)}

    for bus in buses_modified:
        # Find original bus_i (before renumbering)
        # We need to reverse lookup from modified bus to original
        original_bus = None
        for orig_bus in mpc_original.buses:
            if orig_bus.name == bus.name and abs(orig_bus.baseKV - bus.baseKV) < 0.1:
                original_bus = orig_bus
                break

        if original_bus:
            original_name = bus_names_original.get(original_bus.bus_i, bus.name)
            bus_names_modified.append(original_name)
        else:
            bus_names_modified.append(bus.name)

    mpc_new.bus_names = bus_names_modified
    print(f'  bus_names: {len(bus_names_modified)}')

print(f'\n简化后case:')
print(f'  母线数: {len(mpc_new.buses)} (删除了 {len(mpc_original.buses) - len(mpc_new.buses)} 个)')
print(f'  分支数: {len(mpc_new.branches)} (删除了 {len(mpc_original.branches) - len(mpc_new.branches)} 个)')
print(f'  发电机数: {len(mpc_new.generators)}')

# Extract BPA voltages for remaining buses
print('\n提取BPA电压初始化...')
pfo_file = project_root / 'data' / '2016FD.pfo'
with open(pfo_file, 'r', encoding='gbk', errors='replace') as f:
    pfo_lines = f.readlines()

bus_by_name_kv_modified = {(bus.name, round(bus.baseKV, 1)): bus for bus in buses_modified}
voltage_data = {}

for line in pfo_lines:
    match = re.search(r'([A-Za-z0-9_\-]+)\s+(\d+\.\d+)\s+(\d+\.\d+)kV/\s*([+-]?\d+\.\d+)', line)
    if match:
        name = match.group(1).strip()
        base_kv = float(match.group(2))
        actual_kv = float(match.group(3))
        angle_deg = float(match.group(4))
        vm_pu = actual_kv / base_kv if base_kv > 0 else 1.0

        key = (name, round(base_kv, 1))
        bus = bus_by_name_kv_modified.get(key)
        if bus:
            bus.Vm = vm_pu
            bus.Va = angle_deg

print(f'电压初始化完成')

# Check voltage range
vm_values = [bus.Vm for bus in buses_modified]
print(f'电压范围: [{min(vm_values):.3f}, {max(vm_values):.3f}] p.u.')

# Check impedance
print('\n阻抗统计（简化后）:')
x_values = [br.x for br in branches_rebuilt]
neg_x_count = sum(1 for x in x_values if x < 0)
print(f'  X范围: [{min(x_values):.4f}, {max(x_values):.4f}]')
print(f'  负阻抗: {neg_x_count} 分支（删除超低压连接后）')

# Check KV ratios
print('\nKV比例分析（简化后）:')
bus_by_id_new = {bus.bus_i: bus for bus in buses_modified}
max_kv_ratio = 0
extreme_kv_count = 0

for br in branches_rebuilt:
    fbus = bus_by_id_new.get(br.fbus)
    tbus = bus_by_id_new.get(br.tbus)

    if fbus and tbus and fbus.baseKV > 0 and tbus.baseKV > 0:
        kv_ratio = max(fbus.baseKV, tbus.baseKV) / min(fbus.baseKV, tbus.baseKV)
        max_kv_ratio = max(max_kv_ratio, kv_ratio)
        if kv_ratio > 100:
            extreme_kv_count += 1

print(f'  最大KV比例: {max_kv_ratio:.1f}')
print(f'  极端KV比例（>100）: {extreme_kv_count} 分支')

# Save case
output_file = project_root / 'output' / 'case2016fd_simplified.m'
mpc_new.case_name = '2016FD_simplified'
savecase(mpc_new, str(output_file))

print(f'\n简化case已保存到: {output_file}')

print('\n下一步: 测试MATPOWER收敛性')
print('  MATLAB命令:')
print('    cd(\'G:\\Large-scale Grid Power Flow Calculation Example Project\')')
print('    addpath(\'output\')')
print('    mpc = case2016fd_simplified')
print('    results = runpf(mpc, mpoption(\'verbose\', 2))')

print('\n预期:')
print('  - 删除857个极低压母线')
print('  - KV比例恢复正常（最大约2-3）')
print('  - 标幺值系统稳定')
print('  - MATPOWER应该能收敛！')