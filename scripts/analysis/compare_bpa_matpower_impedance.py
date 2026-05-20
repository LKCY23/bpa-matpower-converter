#!/usr/bin/env python3
"""
对比BPA原始阻抗与MATPOWER阻抗的差异
找出导致MATPOWER无法收敛的根本原因
"""

import sys
from pathlib import Path

project_root = Path.cwd()
sys.path.insert(0, str(project_root / 'src'))

from bpa2matpower.parser.cards import CardParser

print('='*80)
print('BPA原始阻抗 vs MATPOWER阻抗对比分析')
print('='*80)

# Parse BPA data WITHOUT regularization
bpa_file = project_root / 'data' / '2016fd.dat'
with open(bpa_file, 'r', encoding='gbk', errors='replace') as f:
    lines = f.readlines()

parser = CardParser(base_mva=100.0)
mpc_original = parser.parse_all(lines)

print(f'\n解析完成（未应用正则化）')
print(f'  母线数: {len(mpc_original.buses)}')
print(f'  分支数: {len(mpc_original.branches)}')

# Build bus lookup
bus_by_id = {bus.bus_i: bus for bus in mpc_original.buses}

# Check negative impedance branches
print('\n=== 负阻抗分支分析 ===')
neg_x_branches = [(i, br) for i, br in enumerate(mpc_original.branches) if br.x < 0]
print(f'负阻抗分支总数: {len(neg_x_branches)}')

print('\n前20个负阻抗分支:')
print('Idx | From Bus -> To Bus | KV Ratio | X (orig) | R (orig) | Impedance Type')
print('----|--------------------|----------|----------|----------|---------------')
for idx, br in neg_x_branches[:20]:
    fbus = bus_by_id.get(br.fbus)
    tbus = bus_by_id.get(br.tbus)
    if fbus and tbus:
        kv_ratio = max(fbus.baseKV, tbus.baseKV) / min(fbus.baseKV, tbus.baseKV) if min(fbus.baseKV, tbus.baseKV) > 0 else 0
        imp_type = 'Series Cap' if br.x < 0 else 'Inductive'
        print(f'{idx:4d} | {fbus.name:8s} -> {tbus.name:8s} | {kv_ratio:8.2f} | {br.x:8.4f} | {br.r:8.4f} | {imp_type}')

# Check impedance distribution
print('\n=== 阻抗分布统计 ===')
x_values = [br.x for br in mpc_original.branches]
print(f'X范围: [{min(x_values):.4f}, {max(x_values):.4f}]')
print(f'X<0 (负阻抗): {len([x for x in x_values if x < 0])} 分支')
print(f'X<0.001 (接近零): {len([x for x in x_values if abs(x) < 0.001])} 分支')
print(f'X<0.01 (小阻抗): {len([x for x in x_values if abs(x) < 0.01])} 分支')
print(f'X>1.0 (大阻抗): {len([x for x in x_values if abs(x) > 1.0])} 分支')

# Check extreme KV ratio branches
print('\n=== 极端KV比例分支分析 ===')
extreme_kv_branches = []
for idx, br in enumerate(mpc_original.branches):
    fbus = bus_by_id.get(br.fbus)
    tbus = bus_by_id.get(br.tbus)
    if fbus and tbus and fbus.baseKV > 0 and tbus.baseKV > 0:
        kv_ratio = max(fbus.baseKV, tbus.baseKV) / min(fbus.baseKV, tbus.baseKV)
        if kv_ratio > 100:
            extreme_kv_branches.append({
                'idx': idx,
                'fbus_name': fbus.name,
                'fbus_kv': fbus.baseKV,
                'tbus_name': tbus.name,
                'tbus_kv': tbus.baseKV,
                'kv_ratio': kv_ratio,
                'x_orig': br.x,
                'r_orig': br.r,
                'ratio': br.ratio if br.ratio else 0.0
            })

print(f'极端KV比例分支（ratio>100）: {len(extreme_kv_branches)}')

if len(extreme_kv_branches) > 0:
    extreme_kv_branches.sort(key=lambda x: x['kv_ratio'], reverse=True)
    print('\n前20个极端KV比例分支:')
    print('Idx | From -> To | KV Ratio | X (orig) | R (orig) | Ratio | Note')
    print('----|------------|----------|----------|----------|-------|------')
    for item in extreme_kv_branches[:20]:
        note = 'Neg X' if item['x_orig'] < 0 else ''
        print(f'{item["idx"]:4d} | {item["fbus_name"]:6s}({item["fbus_kv"]:5.1f}) -> {item["tbus_name"]:6s}({item["tbus_kv"]:5.1f}) | {item["kv_ratio"]:8.1f} | {item["x_orig"]:8.4f} | {item["r_orig"]:8.4f} | {item["ratio"]:6.3f} | {note}')

# Check ultra-low voltage branches
print('\n=== 超低压母线连接分支分析 ===')
ultra_low_buses = [bus for bus in mpc_original.buses if bus.baseKV < 1.0]
print(f'超低压母线（<1kV）: {len(ultra_low_buses)}')

ultra_low_branches = []
for idx, br in enumerate(mpc_original.branches):
    fbus = bus_by_id.get(br.fbus)
    tbus = bus_by_id.get(br.tbus)
    if fbus and tbus:
        min_kv = min(fbus.baseKV, tbus.baseKV)
        max_kv = max(fbus.baseKV, tbus.baseKV)
        if min_kv < 1.0 and max_kv > 100:
            ultra_low_branches.append({
                'idx': idx,
                'fbus_name': fbus.name,
                'fbus_kv': fbus.baseKV,
                'tbus_name': tbus.name,
                'tbus_kv': tbus.baseKV,
                'kv_ratio': max_kv / min_kv,
                'x_orig': br.x,
                'r_orig': br.r,
                'ratio': br.ratio if br.ratio else 0.0
            })

print(f'超低压到高压连接分支: {len(ultra_low_branches)}')

if len(ultra_low_branches) > 0:
    ultra_low_branches.sort(key=lambda x: x['kv_ratio'], reverse=True)
    print('\n前15个示例:')
    print('Idx | From -> To | KV Ratio | X (orig) | R (orig) | Ratio')
    print('----|------------|----------|----------|----------|-------')
    for item in ultra_low_branches[:15]:
        print(f'{item["idx"]:4d} | {item["fbus_name"]:6s}({item["fbus_kv"]:6.2f}) -> {item["tbus_name"]:6s}({item["tbus_kv"]:6.1f}) | {item["kv_ratio"]:8.1f} | {item["x_orig"]:8.4f} | {item["r_orig"]:8.4f} | {item["ratio"]:6.3f}')

# Check BPA output for actual impedance values used in solution
print('\n=== 检查BPA求解输出中的阻抗信息 ===')
pfo_file = project_root / 'data' / '2016FD.pfo'
with open(pfo_file, 'r', encoding='gbk', errors='replace') as f:
    pfo_lines = f.readlines()

# Search for transformer/branch impedance in BPA output
# Look for lines containing impedance info
impedance_lines = []
for i, line in enumerate(pfo_lines):
    if '阻抗' in line or 'R =' in line or 'X =' in line:
        impedance_lines.append((i+1, line[:120]))

print(f'发现 {len(impedance_lines)} 行包含阻抗信息')
if len(impedance_lines) > 0:
    print('\n前5个示例:')
    for line_num, line_text in impedance_lines[:5]:
        print(f'  Line {line_num}: {line_text[:100]}')

# Summary
print('\n=== 总结 ===')
print('原始BPA数据特征:')
print(f'  1. 负阻抗分支: {len(neg_x_branches)} 个（串联电容补偿）')
print(f'  2. 极端KV比例分支: {len(extreme_kv_branches)} 个')
print(f'  3. 超低压母线: {len(ultra_low_buses)} 个')
print(f'  4. 超低压连接分支: {len(ultra_low_branches)} 个')

print('\nMATPOWER正则化影响:')
print('  - 强制取绝对值: 所有负阻抗分支改为正阻抗')
print('  - 阻抗正则化: 极端KV比例分支阻抗调整')
print('\n问题:')
print('  - BPA能处理负阻抗（串联电容补偿）')
print('  - BPA能处理极端KV比例（可能使用特殊算法）')
print('  - MATPOWER正则化可能破坏了原始建模的物理意义')

print('\n建议:')
print('  1. 尝试保留原始阻抗（不正则化），用BPA电压初始化')
print('  2. 如果仍不收敛，说明MATPOWER算法无法处理BPA的特殊建模')
print('  3. 最终方案：删除极低压母线，简化网络')

print('\n下一步行动:')
print('  测试不应用正则化的MATPOWER case（仅用BPA电压初始化）')