#!/usr/bin/env python3
"""
逐母线对比分析：追踪每个异常低压母线的来源
"""

import sys
from pathlib import Path

project_root = Path.cwd()
sys.path.insert(0, str(project_root / 'src'))

from bpa2matpower.parser.cards import CardParser

print('='*80)
print('逐母线对比分析：追踪异常低压母线来源')
print('='*80)

# Read BPA data
bpa_file = project_root / 'data' / '2016fd.dat'
with open(bpa_file, 'r', encoding='gbk', errors='replace') as f:
    lines = f.readlines()

# Manual parse: extract all BPA bus cards
print('\n手动提取所有BPA节点卡...')
bpa_cards = []
bus_count_manual = 0

for i, line in enumerate(lines):
    if line.startswith('B') and not line.startswith('BD') and not line.startswith('BM'):
        bus_count_manual += 1
        # Extract name and baseKV
        name_raw = line[6:14] if len(line) >= 14 else ''
        name = name_raw.strip()
        kv_raw = line[14:18] if len(line) >= 18 else ''
        kv_clean = kv_raw.strip()

        # Try to parse KV
        try:
            if kv_clean:
                base_kv = float(kv_clean)
            else:
                base_kv = 110.0  # default
        except ValueError:
            base_kv = 110.0  # unparseable, should be default

        bpa_cards.append({
            'bus_num': bus_count_manual,
            'name': name,
            'baseKV': base_kv,
            'kv_raw': kv_raw,
            'line': line[:80],
            'line_num': i+1
        })

print(f'BPA节点卡总数（手动统计）: {len(bpa_cards)}')

# Count abnormal KV in BPA (manual)
bpa_abnormal_manual = [card for card in bpa_cards if card['baseKV'] < 10]
print(f'BPA异常低压节点（手动统计，<10kV）: {len(bpa_abnormal_manual)}')

# Parse with CardParser
print('\n使用CardParser解析...')
parser = CardParser(base_mva=100.0)
mpc = parser.parse_all(lines)

print(f'CardParser母线总数: {len(mpc.buses)}')

# Find abnormal buses in MATPOWER
mpc_abnormal = [(bus.bus_i, bus.name, bus.baseKV) for bus in mpc.buses if bus.baseKV < 10]
print(f'MATPOWER异常低压母线: {len(mpc_abnormal)}')

print(f'\n差异分析:')
print(f'  母线总数差异: {len(mpc.buses) - len(bpa_cards)}')
print(f'  异常KV差异: {len(mpc_abnormal) - len(bpa_abnormal_manual)}')

# Detailed comparison: match buses by sequential numbering
print('\n逐母线对比（前100个异常母线）:')
print('Bus_i | MPC Name | MPC KV | BPA Name | BPA KV | Match Status')
print('------|----------|--------|----------|--------|-------------')

mismatch_count = 0
kv_diff_count = 0

for bus_i, mpc_name, mpc_kv in mpc_abnormal[:100]:
    # Try to match by sequential bus number
    if bus_i <= len(bpa_cards):
        bpa_card = bpa_cards[bus_i - 1]  # bus_i starts from 1, index from 0
        bpa_name = bpa_card['name']
        bpa_kv = bpa_card['baseKV']

        # Check match
        if mpc_name != bpa_name:
            mismatch_count += 1
            status = f'NAME MISMATCH (BPA: {bpa_name})'
        elif abs(mpc_kv - bpa_kv) > 0.1:
            kv_diff_count += 1
            status = f'KV DIFF (BPA: {bpa_kv:.1f}, diff: {mpc_kv - bpa_kv:.1f})'
        else:
            status = 'MATCH OK'

        print(f'{bus_i} | {mpc_name} | {mpc_kv:.1f} | {bpa_name} | {bpa_kv:.1f} | {status}')
    else:
        print(f'{bus_i} | {mpc_name} | {mpc_kv:.1f} | N/A | N/A | EXTRA BUS')

print(f'\n统计:')
print(f'  名称不匹配: {mismatch_count}')
print(f'  KV值差异: {kv_diff_count}')

# Find specific mismatches where KV changes from normal to abnormal
print('\nKV值异常变化分析:')
print('  查找BPA正常KV但MATPOWER异常KV的母线')

kv_changed_buses = []
for bus in mpc.buses:
    if bus.baseKV < 10:
        # Check corresponding BPA card
        if bus.bus_i <= len(bpa_cards):
            bpa_card = bpa_cards[bus.bus_i - 1]
            if bpa_card['baseKV'] >= 10:
                # KV changed from normal to abnormal
                kv_changed_buses.append({
                    'bus_i': bus.bus_i,
                    'mpc_name': bus.name,
                    'mpc_kv': bus.baseKV,
                    'bpa_name': bpa_card['name'],
                    'bpa_kv': bpa_card['baseKV'],
                    'bpa_kv_raw': bpa_card['kv_raw'],
                    'line_num': bpa_card['line_num']
                })

print(f'  发现 {len(kv_changed_buses)} 个母线KV从正常变为异常')

if len(kv_changed_buses) > 0:
    print('\n前20个示例:')
    for item in kv_changed_buses[:20]:
        print(f"  Bus {item['bus_i']}: BPA KV={item['bpa_kv']:.1f} -> MPC KV={item['mpc_kv']:.1f}")
        print(f"    BPA raw KV field: {item['bpa_kv_raw']}")
        print(f"    BPA line #{item['line_num']}: {item['bpa_name']}")

# Save detailed analysis
output_file = project_root / 'output' / 'analysis' / 'bus_kv_source_tracking.txt'
output_file.parent.mkdir(parents=True, exist_ok=True)

with open(output_file, 'w', encoding='utf-8') as f:
    f.write('逐母线KV来源追踪\n')
    f.write('='*80 + '\n\n')

    f.write(f'总异常低压母线: {len(mpc_abnormal)}\n')
    f.write(f'KV从正常变为异常: {len(kv_changed_buses)}\n\n')

    f.write('KV变化详细列表:\n')
    f.write('-'*80 + '\n')
    for item in kv_changed_buses:
        f.write(f"Bus {item['bus_i']}: {item['bpa_kv']:.1f} -> {item['mpc_kv']:.1f}\n")
        f.write(f"  BPA raw: \"{item['bpa_kv_raw']}\"\n")
        f.write(f"  BPA line #{item['line_num']}: {item['bpa_name']}\n")
        f.write(f"  MPC name: {item['mpc_name']}\n\n")

print(f'\n详细分析已保存到: {output_file}')
print('\n下一步: 检查KV变化母线的原始BPA行，确定解析差异原因')