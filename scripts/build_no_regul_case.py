#!/usr/bin/env python3
"""
创建不应用正则化的MATPOWER case（保留原始阻抗）
用BPA求解电压初始化
"""

import sys
from pathlib import Path
import re

project_root = Path.cwd()
sys.path.insert(0, str(project_root / 'src'))

from bpa2matpower.parser.cards import CardParser
from bpa2matpower import savecase

print('='*80)
print('创建不应用正则化的MATPOWER case')
print('='*80)

# Parse BPA data (NO regularization applied in parser)
bpa_file = project_root / 'data' / '2016fd.dat'
with open(bpa_file, 'r', encoding='gbk', errors='replace') as f:
    lines = f.readlines()

parser = CardParser(base_mva=100.0)
mpc = parser.parse_all(lines)

print(f'\n解析完成（保留原始阻抗）')
print(f'  母线数: {len(mpc.buses)}')
print(f'  分支数: {len(mpc.branches)}')

# Check impedance before any modification
neg_x_count = sum(1 for br in mpc.branches if br.x < 0)
print(f'  负阻抗分支: {neg_x_count}')

# Extract BPA voltages
pfo_file = project_root / 'data' / '2016FD.pfo'
with open(pfo_file, 'r', encoding='gbk', errors='replace') as f:
    pfo_lines = f.readlines()

print('\n提取BPA求解电压...')
bus_by_name_kv = {(bus.name, round(bus.baseKV, 1)): bus for bus in mpc.buses}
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
            voltage_data[bus.bus_i] = {
                'vm_pu': vm_pu,
                'va_deg': angle_deg
            }

print(f'提取到 {len(voltage_data)} 个节点电压')

# Apply BPA voltages
initialized_count = 0
for bus in mpc.buses:
    if bus.bus_i in voltage_data:
        data = voltage_data[bus.bus_i]
        bus.Vm = data['vm_pu']
        bus.Va = data['va_deg']
        initialized_count += 1

print(f'初始化了 {initialized_count} 个母线电压')

# Save case WITHOUT any regularization
output_file = project_root / 'output' / 'case2016fd_no_regul_bpa_init.m'
output_file.parent.mkdir(parents=True, exist_ok=True)

mpc.case_name = '2016FD_no_regul_BPA_init'
savecase(mpc, str(output_file))

print(f'\nCase已保存到: {output_file}')

# Check impedance statistics
print('\n阻抗统计（保留原始值）:')
x_values = [br.x for br in mpc.branches]
print(f'  X范围: [{min(x_values):.4f}, {max(x_values):.4f}]')
print(f'  负阻抗: {sum(1 for x in x_values if x < 0)} 分支')
print(f'  零阻抗: {sum(1 for x in x_values if abs(x) < 0.001)} 分支')
print(f'  小阻抗: {sum(1 for x in x_values if abs(x) < 0.01)} 分支')

# Check ultra-low buses with voltage
print('\n超低压母线电压初始化:')
ultra_low_buses = [(bus, voltage_data.get(bus.bus_i)) for bus in mpc.buses if bus.baseKV < 1.0]
ultra_low_with_voltage = [(bus, data) for bus, data in ultra_low_buses if data]

print(f'  超低压母线总数: {len(ultra_low_buses)}')
print(f'  已初始化电压: {len(ultra_low_with_voltage)}')

if len(ultra_low_with_voltage) > 0:
    print('\n前5个示例:')
    for bus, data in ultra_low_with_voltage[:5]:
        print(f'    {bus.name} ({bus.baseKV:.2f}kV): Vm={data["vm_pu"]:.3f}, Va={data["va_deg"]:.2f}°')

print('\n下一步: 测试MATPOWER收敛性')
print('  MATLAB命令:')
print('    cd(\'G:\\Large-scale Grid Power Flow Calculation Example Project\')')
print('    addpath(\'output\')')
print('    mpc = case2016fd_no_regul_bpa_init')
print('    results = runpf(mpc, mpoption(\'verbose\', 2, \'pf.alg\', \'NR\'))')
print('\n关键:')
print('  - 保留所有原始阻抗（包括负阻抗）')
print('  - 使用BPA求解电压初始化')
print('  - 如果收敛 → 成功！保留原始建模')
print('  - 如果不收敛 → 说明MATPOWER无法处理BPA建模')