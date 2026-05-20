#!/usr/bin/env python3
"""
从BPA求解输出文件提取节点电压，用于初始化MATPOWER
"""

import sys
import re
from pathlib import Path

project_root = Path.cwd()
sys.path.insert(0, str(project_root / 'src'))

from bpa2matpower.parser.cards import CardParser

print('='*80)
print('从BPA输出文件提取节点电压')
print('='*80)

# Parse BPA input file
bpa_file = project_root / 'data' / '2016fd.dat'
with open(bpa_file, 'r', encoding='gbk', errors='replace') as f:
    bpa_lines = f.readlines()

parser = CardParser(base_mva=100.0)
mpc = parser.parse_all(bpa_lines)

print(f'\nMATPOWER母线总数: {len(mpc.buses)}')

# Parse BPA output file for solved voltages
pfo_file = project_root / 'data' / '2016FD.pfo'
with open(pfo_file, 'r', encoding='gbk', errors='replace') as f:
    pfo_lines = f.readlines()

print(f'BPA输出文件总行数: {len(pfo_lines)}')

# Extract node voltages from BPA output
# Pattern: NodeName KV ActualKV/AngleDeg Zone ... VoltagePU NodeType
print('\n提取节点电压...')

voltage_data = {}
bus_by_name_kv = {}

# Build lookup dictionary
for bus in mpc.buses:
    key = (bus.name, round(bus.baseKV, 1))
    bus_by_name_kv[key] = bus

# Parse BPA output - look for lines with voltage info
for line in pfo_lines:
    # Pattern:  NodeName KV ActualKV/AngleDeg
    # Example: TSQM220  230.0  229.36kV/ -3.8°
    match = re.search(r'([A-Za-z0-9_\-]+)\s+(\d+\.\d+)\s+(\d+\.\d+)kV/\s*([+-]?\d+\.\d+)', line)

    if match:
        name = match.group(1).strip()
        base_kv = float(match.group(2))
        actual_kv = float(match.group(3))
        angle_deg = float(match.group(4))

        # Calculate Vm in p.u.
        vm_pu = actual_kv / base_kv if base_kv > 0 else 1.0

        # Find corresponding MATPOWER bus
        key = (name, round(base_kv, 1))
        bus = bus_by_name_kv.get(key)

        if bus:
            voltage_data[bus.bus_i] = {
                'name': name,
                'base_kv': base_kv,
                'actual_kv': actual_kv,
                'vm_pu': vm_pu,
                'va_deg': angle_deg
            }

print(f'提取到 {len(voltage_data)} 个节点电压')

# Show examples
print('\n前20个节点电压:')
print('Bus_i | Name            | Base KV | Actual KV | VM (p.u.) | VA (deg)')
print('------|-----------------|---------|-----------|-----------|---------')
for bus_i in sorted(voltage_data.keys())[:20]:
    data = voltage_data[bus_i]
    print(f'{bus_i:5d} | {data["name"]:15s} | {data["base_kv"]:7.1f} | {data["actual_kv"]:9.2f} | {data["vm_pu"]:9.3f} | {data["va_deg"]:8.2f}')

# Check abnormal buses
print('\n检查异常低压母线（KV<10kV）的电压:')
abnormal_buses = [(bus_i, bus_by_name_kv.get((bus.name, round(bus.baseKV, 1))))
                  for bus_i, data in voltage_data.items()
                  if data['base_kv'] < 10]

print(f'  找到 {len(abnormal_buses)} 个异常低压母线有电压数据')

if len(abnormal_buses) > 0:
    print('\n前10个示例:')
    for bus_i, bus in abnormal_buses[:10]:
        if bus and bus_i in voltage_data:
            data = voltage_data[bus_i]
            print(f'  Bus {bus_i}: {data["name"]} ({data["base_kv"]:.2f}kV)')
            print(f'    Actual KV: {data["actual_kv"]:.2f}, VM(p.u.): {data["vm_pu"]:.3f}, VA: {data["va_deg"]:.2f}°')

# Apply voltages to MATPOWER case
print('\n应用电压初始化MATPOWER case...')
initialized_count = 0
for bus in mpc.buses:
    if bus.bus_i in voltage_data:
        data = voltage_data[bus.bus_i]
        bus.Vm = data['vm_pu']
        bus.Va = data['va_deg']
        initialized_count += 1

print(f'  初始化了 {initialized_count} 个母线电压')
print(f'  未初始化母线: {len(mpc.buses) - initialized_count}')

# Save initialized case
from bpa2matpower import savecase

output_file = project_root / 'output' / 'case2016fd_bpa_initialized.m'
output_file.parent.mkdir(parents=True, exist_ok=True)

mpc.case_name = '2016FD_BPA_initialized'
savecase(mpc, str(output_file))

print(f'\n初始化后的case已保存到: {output_file}')

# Summary
print('\n电压初始化统计:')
print(f'  总母线数: {len(mpc.buses)}')
print(f'  已初始化: {initialized_count}')
print(f'  未初始化: {len(mpc.buses) - initialized_count}')
print(f'  异常低压母线有电压数据: {len(abnormal_buses)}')

print('\n下一步: 测试MATPOWER收敛性')
print('  MATLAB命令:')
print('    cd(\'G:\\Large-scale Grid Power Flow Calculation Example Project\')')
print('    addpath(\'output\')')
print('    mpc = case2016fd_bpa_initialized')
print('    results = runpf(mpc, mpoption(\'verbose\', 2, \'pf.alg\', \'NR\'))')