#!/usr/bin/env python3
"""
验证实验：删除所有负阻抗分支，测试MATPOWER能否收敛
（这会破坏原始拓扑，仅用于验证诊断）
"""

import sys
from pathlib import Path
from copy import deepcopy

project_root = Path.cwd()
sys.path.insert(0, str(project_root / 'src'))

from bpa2matpower.parser.cards import CardParser
from bpa2matpower import savecase

print('='*80)
print('验证实验：删除所有负阻抗分支')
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

# Identify negative impedance branches
neg_x_branches = [br for br in mpc_original.branches if br.x < 0]
print(f'\n负阻抗分支: {len(neg_x_branches)}')

# Remove negative impedance branches
branches_modified = [br for br in mpc_original.branches if br.x >= 0]

print(f'\n删除负阻抗分支后:')
print(f'  分支数: {len(branches_modified)} (删除了 {len(mpc_original.branches) - len(branches_modified)} 个)')

# Create new MATPOWER case
mpc_new = deepcopy(mpc_original)
mpc_new.branches = branches_modified

# Check impedance statistics
print('\n阻抗统计（删除负阻抗后）:')
x_values = [br.x for br in branches_modified]
print(f'  X范围: [{min(x_values):.4f}, {max(x_values):.4f}]')
print(f'  负阻抗: {sum(1 for x in x_values if x < 0)} 分支（应为0）')
print(f'  零阻抗: {sum(1 for x in x_values if abs(x) < 0.001)} 分支')
print(f'  小阻抗: {sum(1 for x in x_values if abs(x) < 0.01)} 分支')

# Check KV ratios
print('\nKV比例分析:')
bus_by_id = {bus.bus_i: bus for bus in mpc_original.buses}
max_kv_ratio = 0
extreme_kv_count = 0

for br in branches_modified:
    fbus = bus_by_id.get(br.fbus)
    tbus = bus_by_id.get(br.tbus)

    if fbus and tbus and fbus.baseKV > 0 and tbus.baseKV > 0:
        kv_ratio = max(fbus.baseKV, tbus.baseKV) / min(fbus.baseKV, tbus.baseKV)
        max_kv_ratio = max(max_kv_ratio, kv_ratio)
        if kv_ratio > 100:
            extreme_kv_count += 1

print(f'  最大KV比例: {max_kv_ratio:.1f}')
print(f'  极端KV比例（>100）: {extreme_kv_count} 分支')

# Save case
output_file = project_root / 'output' / 'case2016fd_no_neg_x.m'
mpc_new.case_name = '2016FD_no_neg_X'
savecase(mpc_new, str(output_file))

print(f'\nCase已保存到: {output_file}')

print('\n下一步: 测试MATPOWER收敛性')
print('  MATLAB命令:')
print('    cd(\'G:\\Large-scale Grid Power Flow Calculation Example Project\')')
print('    addpath(\'output\')')
print('    mpc = case2016fd_no_neg_x')
print('    results = runpf(mpc, mpoption(\'verbose\', 2))')

print('\n预期:')
print('  - 如果收敛 → 验证诊断正确（负阻抗是根本原因）')
print('  - 如果仍不收敛 → 可能是极端KV比例的问题')