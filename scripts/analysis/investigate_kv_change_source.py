#!/usr/bin/env python3
"""
深入调查：为什么MATPOWER有784个额外异常低压母线？
对比BPA原始数据的KV字段 vs MATPOWER解析结果
"""

import sys
from pathlib import Path

project_root = Path.cwd()
sys.path.insert(0, str(project_root / 'src'))

from bpa2matpower.parser.cards import CardParser

print('='*80)
print('深入调查：784个额外异常低压母线的来源')
print('='*80)

# Parse BPA data
bpa_file = project_root / 'data' / '2016fd.dat'
with open(bpa_file, 'r', encoding='gbk', errors='replace') as f:
    lines = f.readlines()

parser = CardParser(base_mva=100.0)
mpc = parser.parse_all(lines)

# Find buses where MATPOWER baseKV < 10 but BPA has different value
print('\n查找KV值变化的母线（MATPOWER异常 vs BPA正常）...')
kv_changes = []

for bus in mpc.buses:
    if bus.baseKV < 10:
        # Find corresponding BPA line
        # Note: bus numbering matches B-series card sequence
        b_series_count = 0
        target_idx = bus.bus_i - 1  # bus_i starts from 1, index from 0

        for line_num, line in enumerate(lines):
            if line.startswith('B') and len(line) >= 2:
                second_char = line[1] if len(line) > 1 else ' '
                card_type = line[:2].strip()
                valid_types = ['B', 'BS', 'BQ', 'BE', 'BG', 'BK', 'BL', 'BT', 'BV', 'BC', 'BF', 'BJ', 'BD', 'BM']

                if card_type in valid_types:
                    if b_series_count == target_idx:
                        # Found corresponding BPA card
                        name_raw = line[6:14] if len(line) >= 14 else ''
                        name = name_raw.strip()
                        kv_raw = line[14:18] if len(line) >= 18 else ''
                        kv_clean = kv_raw.strip()

                        # Manual parse KV
                        try:
                            if kv_clean:
                                bpa_kv = float(kv_clean)
                            else:
                                bpa_kv = 110.0
                        except ValueError:
                            # Check if contains alphabetic characters
                            if any(c.isalpha() for c in kv_clean):
                                bpa_kv = 'unparseable_alpha'
                            else:
                                bpa_kv = 'unparseable_other'

                        # Check if KV changed from normal to abnormal
                        kv_changed = False
                        if isinstance(bpa_kv, float):
                            if bpa_kv >= 10 and bus.baseKV < 10:
                                kv_changed = True  # Normal -> Abnormal
                            elif abs(bpa_kv - bus.baseKV) > 0.5:
                                kv_changed = True  # Significant difference
                        elif isinstance(bpa_kv, str):
                            kv_changed = True  # Unparseable BPA KV but MATPOWER parsed something

                        if kv_changed:
                            kv_changes.append({
                                'bus_i': bus.bus_i,
                                'mpc_name': bus.name,
                                'mpc_kv': bus.baseKV,
                                'bpa_name': name,
                                'bpa_kv': bpa_kv,
                                'kv_raw': kv_raw,
                                'line_num': line_num + 1,
                                'card_type': card_type,
                                'line_preview': line[:80]
                            })
                        break
                    b_series_count += 1

print(f'发现 {len(kv_changes)} 个母线KV从正常变为异常')
print(f'（MATPOWER异常 vs BPA正常或无法解析）')

# Show examples
print('\n前30个示例:')
print('Bus_i | MPC Name        | MPC KV  | BPA Name        | BPA KV  | KV Raw  | Line# | Card')
print('------|-----------------|---------|-----------------|---------|---------|-------|------')
for item in kv_changes[:30]:
    bpa_kv_str = f'{item["bpa_kv"]:.1f}' if isinstance(item["bpa_kv"], float) else str(item["bpa_kv"])
    print(f'{item["bus_i"]:5d} | {item["mpc_name"]:15s} | {item["mpc_kv"]:7.2f} | {item["bpa_name"]:15s} | {bpa_kv_str:7s} | {item["kv_raw"]:7s} | {item["line_num"]:5d} | {item["card_type"]:4s}')

# Analyze by BPA KV type
print('\n按BPA KV类型分类:')
alpha_count = sum(1 for item in kv_changes if isinstance(item['bpa_kv'], str) and 'alpha' in item['bpa_kv'])
empty_count = sum(1 for item in kv_changes if item['kv_raw'].strip() == '')
numeric_count = sum(1 for item in kv_changes if isinstance(item['bpa_kv'], float) and item['bpa_kv'] >= 10)

print(f'  BPA KV字段含字母（无法手动解析）: {alpha_count}')
print(f'  BPA KV字段为空: {empty_count}')
print(f'  BPA KV字段为数值且>=10: {numeric_count}')

# Show examples of each type
if alpha_count > 0:
    print('\nKV含字母示例（前10个）:')
    alpha_items = [item for item in kv_changes if isinstance(item['bpa_kv'], str) and 'alpha' in item['bpa_kv']]
    for item in alpha_items[:10]:
        print(f'  Bus {item["bus_i"]}: {item["mpc_name"]} -> MPC KV={item["mpc_kv"]:.2f}')
        print(f'    BPA raw KV: "{item["kv_raw"]}"')
        print(f'    Line {item["line_num"]}: {item["line_preview"][:60]}...')

if numeric_count > 0:
    print('\nKV数值>=10但MATPOWER解析异常示例（前10个）:')
    numeric_items = [item for item in kv_changes if isinstance(item['bpa_kv'], float) and item['bpa_kv'] >= 10]
    for item in numeric_items[:10]:
        print(f'  Bus {item["bus_i"]}: {item["mpc_name"]} -> MPC KV={item["mpc_kv"]:.2f}, BPA KV={item["bpa_kv"]:.1f}')
        print(f'    BPA raw KV: "{item["kv_raw"]}"')
        print(f'    Line {item["line_num"]}: {item["line_preview"][:60]}...')

# Save full report
output_file = project_root / 'output' / 'analysis' / 'kv_change_detailed_report.txt'
output_file.parent.mkdir(parents=True, exist_ok=True)

with open(output_file, 'w', encoding='utf-8') as f:
    f.write('784个额外异常低压母线详细报告\n')
    f.write('='*80 + '\n\n')

    f.write(f'总数: {len(kv_changes)}\n')
    f.write(f'  BPA KV含字母: {alpha_count}\n')
    f.write(f'  BPA KV为空: {empty_count}\n')
    f.write(f'  BPA KV>=10: {numeric_count}\n\n')

    f.write('详细列表:\n')
    f.write('-'*80 + '\n')
    for item in kv_changes:
        bpa_kv_str = f'{item["bpa_kv"]:.1f}' if isinstance(item["bpa_kv"], float) else str(item["bpa_kv"])
        f.write(f"Bus {item['bus_i']}: {item['mpc_name']}\n")
        f.write(f"  MATPOWER KV: {item['mpc_kv']:.2f}\n")
        f.write(f"  BPA KV: {bpa_kv_str}\n")
        f.write(f"  BPA raw: \"{item['kv_raw']}\"\n")
        f.write(f"  Line {item['line_num']}: {item['card_type']}\n")
        f.write(f"  Preview: {item['line_preview']}\n\n")

print(f'\n详细报告已保存到: {output_file}')

print('\n下一步: 检查CardParser._safe_float如何处理这些KV字段')