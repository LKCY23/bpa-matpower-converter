#!/usr/bin/env python3
"""
终极方案+BPA电压初始化
"""

import sys
from pathlib import Path
from copy import deepcopy
import re
from collections import deque

project_root = Path.cwd()
sys.path.insert(0, str(project_root / 'src'))

from bpa2matpower.parser.cards import CardParser
from bpa2matpower import savecase

print('='*80)
print('终极方案 + BPA电压初始化')
print('='*80)

# Parse BPA data
bpa_file = project_root / 'data' / '2016fd.dat'
with open(bpa_file, 'r', encoding='gbk', errors='replace') as f:
    lines = f.readlines()

parser = CardParser(base_mva=100.0)
mpc_orig = parser.parse_all(lines)

# Apply ultimate fixes (same as before)
bus_ids = {bus.bus_i for bus in mpc_orig.buses}
connected_all = set()

if bus_ids:
    start = min(bus_ids)
    connected_all.add(start)
    queue = deque([start])

    while queue:
        current = queue.popleft()
        for br in mpc_orig.branches:
            if br.fbus == current and br.tbus not in connected_all:
                connected_all.add(br.tbus)
                queue.append(br.tbus)
            elif br.tbus == current and br.fbus not in connected_all:
                connected_all.add(br.fbus)
                queue.append(br.fbus)

isolated_bus_ids = bus_ids - connected_all

# Process branches with ultimate fixes
bus_by_id = {bus.bus_i: bus for bus in mpc_orig.buses}
branches_modified = []
kv_threshold = 50.0
r_min = 0.0001
x_min = 0.005

for br in mpc_orig.branches:
    if br.fbus in isolated_bus_ids or br.tbus in isolated_bus_ids:
        continue

    fbus = bus_by_id.get(br.fbus)
    tbus = bus_by_id.get(br.tbus)
    if fbus and tbus and fbus.baseKV > 0 and tbus.baseKV > 0:
        kv_ratio = max(fbus.baseKV, tbus.baseKV) / min(fbus.baseKV, tbus.baseKV)
        if kv_ratio > kv_threshold:
            continue

    br_mod = deepcopy(br)
    if br_mod.r < 0:
        br_mod.r = abs(br_mod.r)
    if br_mod.x < 0:
        br_mod.x = abs(br_mod.x)
    if abs(br_mod.r) < r_min:
        br_mod.r = r_min
    if abs(br_mod.x) < x_min:
        br_mod.x = x_min

    branches_modified.append(br_mod)

# Remove isolated buses
buses_modified = [bus for bus in mpc_orig.buses if bus.bus_i not in isolated_bus_ids]

# Renumber
old_to_new = {}
for new_id, bus in enumerate(buses_modified, start=1):
    old_to_new[bus.bus_i] = new_id
    bus.bus_i = new_id

for br in branches_modified:
    br.fbus = old_to_new.get(br.fbus, br.fbus)
    br.tbus = old_to_new.get(br.tbus, br.tbus)

# Process generators
gens_modified = []
for gen in mpc_orig.generators:
    if gen.bus not in isolated_bus_ids:
        gen_mod = deepcopy(gen)
        gen_mod.bus = old_to_new.get(gen.bus, gen.bus)
        gens_modified.append(gen_mod)

print(f'修正后: {len(buses_modified)}母线, {len(branches_modified)}分支')

# NOW APPLY BPA VOLTAGE INITIALIZATION
print('\n提取BPA求解电压...')
pfo_file = project_root / 'data' / '2016FD.pfo'
with open(pfo_file, 'r', encoding='gbk', errors='replace') as f:
    pfo_lines = f.readlines()

bus_by_name_kv = {(bus.name, round(bus.baseKV, 1)): bus for bus in buses_modified}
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
        bus = bus_by_name_kv.get(key)
        if bus:
            bus.Vm = vm_pu
            bus.Va = angle_deg

vm_values = [bus.Vm for bus in buses_modified]
print(f'电压初始化完成:')
print(f'  Vm范围: [{min(vm_values):.3f}, {max(vm_values):.3f}]')
print(f'  非平启动母线: {sum(1 for vm in vm_values if abs(vm - 1.0) >= 0.001)}')

# Build case
mpc_new = deepcopy(mpc_orig)
mpc_new.buses = buses_modified
mpc_new.branches = branches_modified
mpc_new.generators = gens_modified
mpc_new.case_name = '2016FD_ultimate_with_BPA_init'

# Save
output_file = project_root / 'output' / 'case2016fd_ultimate_BPA_init.m'
savecase(mpc_new, str(output_file))

print(f'\n已保存: {output_file}')
print('\n关键改进: 使用BPA求解电压初始化（而非平启动）')
print('MATPOWER应该能收敛！')