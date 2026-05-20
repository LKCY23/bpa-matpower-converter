#!/usr/bin/env python3
"""
验证实验2：同时删除负阻抗和极端KV比例分支
"""

import sys
from pathlib import Path
from copy import deepcopy

project_root = Path.cwd()
sys.path.insert(0, str(project_root / 'src'))

from bpa2matpower.parser.cards import CardParser
from bpa2matpower import savecase

print('='*80)
print('验证实验2：删除负阻抗+极端KV比例分支')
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

# Identify problems
neg_x_branches = [br for br in mpc_original.branches if br.x < 0]
print(f'  负阻抗分支: {len(neg_x_branches)}')

# Build bus lookup
bus_by_id = {bus.bus_i: bus for bus in mpc_original.buses}

# Identify extreme KV ratio branches (ratio > 50)
extreme_kv_branches = []
kv_threshold = 50.0

for br in mpc_original.branches:
    fbus = bus_by_id.get(br.fbus)
    tbus = bus_by_id.get(br.tbus)

    if fbus and tbus and fbus.baseKV > 0 and tbus.baseKV > 0:
        kv_ratio = max(fbus.baseKV, tbus.baseKV) / min(fbus.baseKV, tbus.baseKV)
        if kv_ratio > kv_threshold and br.x >= 0:  # Don't double-count neg X
            extreme_kv_branches.append((br, kv_ratio))

print(f'  极端KV比例分支（ratio>{kv_threshold}）: {len(extreme_kv_branches)}')

# Remove both types - track by index to avoid unhashable object error
removed_indices = set()

# Add negative X branch indices
for i, br in enumerate(mpc_original.branches):
    if br.x < 0:
        removed_indices.add(i)

# Add extreme KV ratio branch indices
for i, br in enumerate(mpc_original.branches):
    if i in removed_indices:
        continue  # Already marked for removal

    fbus = bus_by_id.get(br.fbus)
    tbus = bus_by_id.get(br.tbus)

    if fbus and tbus and fbus.baseKV > 0 and tbus.baseKV > 0:
        kv_ratio = max(fbus.baseKV, tbus.baseKV) / min(fbus.baseKV, tbus.baseKV)
        if kv_ratio > kv_threshold:
            removed_indices.add(i)

branches_modified = [br for i, br in enumerate(mpc_original.branches) if i not in removed_indices]

print(f'\n删除后:')
print(f'  分支数: {len(branches_modified)}')
print(f'  删除负阻抗: {sum(1 for i, br in enumerate(mpc_original.branches) if br.x < 0)}')
print(f'  删除极端KV比例: {sum(1 for i, br in enumerate(mpc_original.branches) if i in removed_indices and br.x >= 0)}')
print(f'  总删除: {len(removed_indices)}')

# Check remaining impedance
print('\n剩余阻抗统计:')
x_values = [br.x for br in branches_modified]
print(f'  X范围: [{min(x_values):.4f}, {max(x_values):.4f}]')
print(f'  小阻抗（X<0.01）: {sum(1 for x in x_values if abs(x) < 0.01)} 分支')

# Check remaining KV ratios
print('\n剩余KV比例:')
max_kv_ratio = 0
extreme_kv_count = 0

for br in branches_modified:
    fbus = bus_by_id.get(br.fbus)
    tbus = bus_by_id.get(br.tbus)

    if fbus and tbus and fbus.baseKV > 0 and tbus.baseKV > 0:
        kv_ratio = max(fbus.baseKV, tbus.baseKV) / min(fbus.baseKV, tbus.baseKV)
        max_kv_ratio = max(max_kv_ratio, kv_ratio)
        if kv_ratio > 10:
            extreme_kv_count += 1

print(f'  最大KV比例: {max_kv_ratio:.1f}')
print(f'  KV比例>10: {extreme_kv_count} 分支')

# Create new MATPOWER case
mpc_new = deepcopy(mpc_original)
mpc_new.branches = branches_modified
mpc_new.case_name = '2016FD_no_neg_x_no_extreme_kv'

# Save case
output_file = project_root / 'output' / 'case2016fd_no_neg_x_no_extreme_kv.m'
savecase(mpc_new, str(output_file))

print(f'\nCase已保存到: {output_file}')

print('\n预期:')
print('  如果收敛 → 验证诊断：负阻抗+极端KV比例是两大根本原因')
print('  如果仍不收敛 → 可能还有其他数值问题（小阻抗、孤岛等）')