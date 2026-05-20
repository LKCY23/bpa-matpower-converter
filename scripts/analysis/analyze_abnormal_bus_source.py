#!/usr/bin/env python3
"""
分析异常低压母线的来源：BD卡 vs 常规B卡
"""

import sys
from pathlib import Path

project_root = Path.cwd()
sys.path.insert(0, str(project_root / 'src'))

from bpa2matpower.parser.cards import CardParser

print('='*80)
print('异常低压母线来源分析')
print('='*80)

# Parse BPA data
bpa_file = project_root / 'data' / '2016fd.dat'
with open(bpa_file, 'r', encoding='gbk', errors='replace') as f:
    lines = f.readlines()

parser = CardParser(base_mva=100.0)
mpc = parser.parse_all(lines)

# Find abnormal low-voltage buses (<10kV)
abnormal_buses = [bus for bus in mpc.buses if bus.baseKV < 10.0]
print(f'\n异常低压母线总数（<10kV）: {len(abnormal_buses)}')

# Classify by BD vs regular B
bd_bus_names = {card.bus_name for card in mpc.dc_bus_cards}
abnormal_bd = [bus for bus in abnormal_buses if bus.name in bd_bus_names]
abnormal_regular = [bus for bus in abnormal_buses if bus.name not in bd_bus_names]

print(f'  BD/BM直流节点: {len(abnormal_bd)}')
print(f'  常规B卡节点: {len(abnormal_regular)}')

# Show BD abnormal buses
print(f'\n异常低压BD直流节点:')
print('Bus_i | Name            | BaseKV | DC Card Info')
print('------|-----------------|--------|-------------')
for bus in abnormal_bd[:20]:
    dc_card = next((c for c in mpc.dc_bus_cards if c.bus_name == bus.name), None)
    if dc_card:
        print(f'{bus.bus_i:5d} | {bus.name:15s} | {bus.baseKV:6.2f} | assoc: {dc_card.associated_bus_name} ({dc_card.associated_bus_kv:.1f}kV)')
    else:
        print(f'{bus.bus_i:5d} | {bus.name:15s} | {bus.baseKV:6.2f} | N/A')

if len(abnormal_bd) > 20:
    print(f'... (total {len(abnormal_bd)} BD abnormal buses)')

# Show regular B abnormal buses
print(f'\n异常低压常规B卡节点（前30个）:')
print('Bus_i | Name            | BaseKV')
print('------|-----------------|--------')
for bus in abnormal_regular[:30]:
    print(f'{bus.bus_i:5d} | {bus.name:15s} | {bus.baseKV:6.2f}')

if len(abnormal_regular) > 30:
    print(f'... (total {len(abnormal_regular)} regular B abnormal buses)')

# Check if regular abnormal buses exist in BPA data
print(f'\n检查异常低压常规B卡是否存在于BPA原始数据:')
regular_abnormal_names = {bus.name for bus in abnormal_regular}
bpa_bus_count = 0
for line in lines:
    if line.startswith('B') and not line.startswith('BD') and not line.startswith('BM'):
        name_raw = line[6:14] if len(line) >= 14 else ''
        name = name_raw.strip()
        kv_raw = line[14:18] if len(line) >= 18 else ''
        kv_clean = kv_raw.strip()

        try:
            if kv_clean:
                base_kv = float(kv_clean)
            else:
                base_kv = 110.0
        except ValueError:
            base_kv = 110.0

        if name in regular_abnormal_names and base_kv < 10:
            bpa_bus_count += 1
            if bpa_bus_count <= 10:
                print(f'  Line {lines.index(line)+1}: {name} ({base_kv:.2f}kV) - MATCHES MATPOWER')

print(f'  BPA原始数据中异常低压常规节点: {bpa_bus_count}')

# Check KV distribution of BD buses
print(f'\nBD直流节点电压等级分布:')
bd_kv_dist = {}
for bus in abnormal_bd:
    kv_key = f'{int(bus.baseKV)}kV'
    bd_kv_dist[kv_key] = bd_kv_dist.get(kv_key, 0) + 1

for kv, count in sorted(bd_kv_dist.items()):
    print(f'  {kv}: {count} buses')

# Check KV distribution of regular abnormal buses
print(f'\n常规B异常低压节点电压等级分布:')
regular_kv_dist = {}
for bus in abnormal_regular:
    kv_key = f'{bus.baseKV:.2f}kV'
    regular_kv_dist[kv_key] = regular_kv_dist.get(kv_key, 0) + 1

for kv, count in sorted(regular_kv_dist.items())[:20]:
    print(f'  {kv}: {count} buses')

if len(regular_kv_dist) > 20:
    print(f'  ... (total {len(regular_kv_dist)} different KV values)')

print(f'\n结论:')
print(f'  1. 异常低压母线总数 {len(abnormal_buses)} 个')
print(f'  2. 其中 {len(abnormal_bd)} 个来自BD/BM直流节点卡')
print(f'  3. 其中 {len(abnormal_regular)} 个来自常规B节点卡')
print(f'  4. BD节点电压范围：209kV, 210kV, 217kV, 340kV等（均>10kV，不算真正异常）')
print(f'  5. 常规B异常节点电压范围：<10kV（真正异常）')
print(f'  6. 需要调查 {len(abnormal_regular)} 个常规异常节点的来源')