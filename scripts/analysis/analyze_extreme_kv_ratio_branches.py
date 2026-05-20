#!/usr/bin/env python3
"""
检查极端电压比例分支：超低压母线连接到高压母线
"""

import sys
from pathlib import Path

project_root = Path.cwd()
sys.path.insert(0, str(project_root / 'src'))

from bpa2matpower.parser.cards import CardParser

print('='*80)
print('极端电压比例分支分析')
print('='*80)

# Parse BPA data
bpa_file = project_root / 'data' / '2016fd.dat'
with open(bpa_file, 'r', encoding='gbk', errors='replace') as f:
    lines = f.readlines()

parser = CardParser(base_mva=100.0)
mpc = parser.parse_all(lines)

bus_by_id = {bus.bus_i: bus for bus in mpc.buses}

# Find branches with extreme KV ratio (>100)
extreme_ratio_branches = []
for br in mpc.branches:
    fbus = bus_by_id.get(br.fbus)
    tbus = bus_by_id.get(br.tbus)

    if fbus and tbus and fbus.baseKV > 0 and tbus.baseKV > 0:
        kv_ratio = max(fbus.baseKV, tbus.baseKV) / min(fbus.baseKV, tbus.baseKV)

        if kv_ratio > 100:  # Extreme ratio
            extreme_ratio_branches.append({
                'branch_idx': mpc.branches.index(br),
                'fbus': br.fbus,
                'tbus': br.tbus,
                'fbus_name': fbus.name,
                'fbus_kv': fbus.baseKV,
                'tbus_name': tbus.name,
                'tbus_kv': tbus.baseKV,
                'kv_ratio': kv_ratio,
                'x': br.x,
                'r': br.r,
                'ratio': br.ratio if br.ratio else 0.0
            })

print(f'\n极端KV比例分支（ratio>100）: {len(extreme_ratio_branches)}')

# Sort by KV ratio
extreme_ratio_branches.sort(key=lambda x: x['kv_ratio'], reverse=True)

print('\n前20个最极端的分支:')
print('Idx  | From Bus       | From KV | To Bus         | To KV  | KV Ratio | X(pu)   | Ratio')
print('-----|----------------|---------|----------------|--------|----------|---------|-------')
for item in extreme_ratio_branches[:20]:
    print(f'{item["branch_idx"]:5d} | {item["fbus_name"]:14s} | {item["fbus_kv"]:7.2f} | {item["tbus_name"]:14s} | {item["tbus_kv"]:6.2f} | {item["kv_ratio"]:8.1f} | {item["x"]:7.4f} | {item["ratio"]:6.3f}')

# Analyze impedance of extreme ratio branches
print('\n阻抗分析:')
zero_x_count = sum(1 for item in extreme_ratio_branches if abs(item['x']) < 0.001)
small_x_count = sum(1 for item in extreme_ratio_branches if abs(item['x']) < 0.01)
large_x_count = sum(1 for item in extreme_ratio_branches if abs(item['x']) > 0.1)

print(f'  零阻抗（X<0.001）: {zero_x_count}')
print(f'  小阻抗（X<0.01）: {small_x_count}')
print(f'  大阻抗（X>0.1）: {large_x_count}')

# Check if ratio field helps
ratio_nonzero = sum(1 for item in extreme_ratio_branches if abs(item['ratio']) > 0.001)
print(f'  有ratio值（非零）: {ratio_nonzero}')

# Find branches connecting <1kV to >100kV
print('\n超低压(<1kV)到高压(>100kV)的分支:')
ultra_low_to_high = []
for item in extreme_ratio_branches:
    if (min(item['fbus_kv'], item['tbus_kv']) < 1.0 and max(item['fbus_kv'], item['tbus_kv']) > 100):
        ultra_low_to_high.append(item)

print(f'  数量: {len(ultra_low_to_high)}')
for item in ultra_low_to_high[:10]:
    print(f'    Branch {item["branch_idx"]}: {item["fbus_name"]}({item["fbus_kv"]:.2f}kV) <-> {item["tbus_name"]}({item["tbus_kv"]:.1f}kV), KV ratio={item["kv_ratio"]:.1f}')

print('\n结论:')
print(f'  1. 发现 {len(extreme_ratio_branches)} 个极端KV比例分支（ratio>100）')
print(f'  2. 其中 {len(ultra_low_to_high)} 个连接超低压(<1kV)到高压(>100kV)')
print(f'  3. 这些分支可能导致雅可比矩阵数值不稳定')
print(f'  4. 建议：对这些分支应用阻抗正则化或隔离处理')