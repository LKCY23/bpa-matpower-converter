#!/usr/bin/env python3
"""
对比BPA原始数据与MATPOWER case的异常低压节点
找出额外异常母线的来源
"""

import sys
from pathlib import Path

project_root = Path.cwd()
sys.path.insert(0, str(project_root / 'src'))

from bpa2matpower.parser.cards import CardParser

print('='*80)
print('对比BPA与MATPOWER异常低压节点')
print('='*80)

# 读取BPA数据
bpa_file = project_root / 'data' / '2016fd.dat'
with open(bpa_file, 'r', encoding='gbk', errors='replace') as f:
    lines = f.readlines()

# 解析BPA（手动提取每个节点卡）
print('\n手动解析BPA节点卡...')
bpa_bus_count = 0
bpa_nodes = []  # (count, name, baseKV, raw_kv, position)

for line in lines:
    if line.startswith('B') and not line.startswith('BD') and not line.startswith('BM'):
        bpa_bus_count += 1
        # 提取节点名（Python index 6-13 → BPA position 7-14）
        name_raw = line[6:14] if len(line) >= 14 else ''
        name = name_raw.strip()

        # 提取baseKV原始字段（Python index 14-18 → BPA position 15-18）
        kv_raw = line[14:18] if len(line) >= 18 else ''

        # 尝试解析baseKV
        kv_clean = kv_raw.strip()
        try:
            if kv_clean:
                base_kv = float(kv_clean)
                bpa_nodes.append((bpa_bus_count, name, base_kv, kv_raw, bpa_bus_count))
        except ValueError:
            # 无法解析，记录为None（应返回default 110.0）
            bpa_nodes.append((bpa_bus_count, name, None, kv_raw, bpa_bus_count))

print(f'BPA节点卡总数: {bpa_bus_count}')

# 找出BPA异常低压节点（baseKV < 10）
bpa_abnormal = [(cnt, nm, kv, raw, pos) for cnt, nm, kv, raw, pos in bpa_nodes if kv is not None and kv < 10]
bpa_abnormal_none = [(cnt, nm, kv, raw, pos) for cnt, nm, kv, raw, pos in bpa_nodes if kv is None]

print(f'BPA异常低压节点（<10kV）: {len(bpa_abnormal)}')
print(f'BPA无法解析节点（应返回default 110.0）: {len(bpa_abnormal_none)}')

# 统计BPA异常低压分布
bpa_dist = {}
for cnt, nm, kv, raw, pos in bpa_abnormal:
    kv_key = round(kv, 1)
    bpa_dist[kv_key] = bpa_dist.get(kv_key, 0) + 1

print('\nBPA异常低压分布:')
for kv, count in sorted(bpa_dist.items()):
    print(f'  {kv:.1f}kV: {count}个')

# 解析MATPOWER case（使用CardParser）
print('\n解析MATPOWER case（使用CardParser）...')
parser = CardParser(base_mva=100.0)
mpc = parser.parse_all(lines)

print(f'MATPOWER母线总数: {len(mpc.buses)}')

# 找出MATPOWER异常低压母线
mpc_abnormal = []
for bus in mpc.buses:
    if bus.baseKV < 10:
        mpc_abnormal.append((bus.bus_i, bus.name, bus.baseKV))

print(f'MATPOWER异常低压母线（<10kV）: {len(mpc_abnormal)}')

# 统计MATPOWER异常低压分布
mpc_dist = {}
for bus_i, nm, kv in mpc_abnormal:
    kv_key = round(kv, 1)
    mpc_dist[kv_key] = mpc_dist.get(kv_key, 0) + 1

print('\nMATPOWER异常低压分布:')
for kv, count in sorted(mpc_dist.items()):
    print(f'  {kv:.1f}kV: {count}个')

# 对比差异
print('\n' + '='*80)
print('差异分析')
print('='*80)

print('\n数量差异:')
print(f'  BPA异常节点: {len(bpa_abnormal)}')
print(f'  MATPOWER异常母线: {len(mpc_abnormal)}')
print(f'  差异: {len(mpc_abnormal) - len(bpa_abnormal)}')

# 详细对比：查找MATPOWER中的额外异常母线
print('\n查找MATPOWER中的额外异常母线...')

# 建立BPA异常节点集合（按name+baseKV）
bpa_abnormal_set = set()
for cnt, nm, kv, raw, pos in bpa_abnormal:
    bpa_abnormal_set.add((nm, round(kv, 1)))

# 找出MATPOWER中不在BPA异常集合中的母线
extra_abnormal = []
for bus_i, nm, kv in mpc_abnormal:
    if (nm, round(kv, 1)) not in bpa_abnormal_set:
        extra_abnormal.append((bus_i, nm, kv))

print(f'\nMATPOWER额外异常母线数: {len(extra_abnormal)}')
if len(extra_abnormal) > 0:
    print('\n前20个额外异常母线:')
    print('Bus ID | Name | baseKV | 可能来源')
    print('-------|------|--------|----------')
    for bus_i, nm, kv in extra_abnormal[:20]:
        # 检查是否在BPA中存在同名节点但不同baseKV
        bpa_versions = [(cnt, bkv, raw) for cnt, bnm, bkv, raw, pos in bpa_nodes if bnm == nm and bkv is not None]
        if bpa_versions:
            bpa_kv_values = [bkv for cnt, bkv, raw in bpa_versions]
            print(f'{bus_i} | {nm} | {kv:.1f}kV | BPA有同名节点: {[f"{bkv:.1f}kV" for bkv in bpa_kv_values]}')
        else:
            print(f'{bus_i} | {nm} | {kv:.1f}kV | BPA中无此节点名')

# 保存详细对比结果
output_file = project_root / 'output' / 'analysis' / 'abnormal_low_voltage_comparison.txt'
output_file.parent.mkdir(parents=True, exist_ok=True)

with open(output_file, 'w', encoding='utf-8') as f:
    f.write('BPA vs MATPOWER异常低压节点对比\n')
    f.write('='*80 + '\n\n')
    f.write(f'BPA异常节点数: {len(bpa_abnormal)}\n')
    f.write(f'MATPOWER异常母线数: {len(mpc_abnormal)}\n')
    f.write(f'差异: {len(mpc_abnormal) - len(bpa_abnormal)}\n\n')

    f.write('MATPOWER额外异常母线列表:\n')
    f.write('-'*80 + '\n')
    for bus_i, nm, kv in extra_abnormal:
        f.write(f'{bus_i} | {nm} | {kv:.1f}kV\n')

print(f'\n详细对比已保存到: {output_file}')
print('\n建议：检查额外异常母线的来源机制')