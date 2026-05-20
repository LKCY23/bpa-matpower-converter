#!/usr/bin/env python3
"""
分析BPA节点卡的字段位置（使用GBK编码）
"""

import sys
from pathlib import Path

project_root = Path.cwd()

# Read specific lines
bpa_file = project_root / 'data' / '2016fd.dat'
with open(bpa_file, 'r', encoding='gbk', errors='replace') as f:
    lines = f.readlines()

# Show examples
test_lines = [
    (1916, "LALANG1 - abnormal KV from earlier"),
    (30170, "锦屏4L - abnormal KV example"),
    (30171, "锦屏1G - abnormal KV example"),
    (64, "MW-HLZ - normal KV example"),
]

print('BPA节点卡字段位置分析')
print('='*80)

for line_num, description in test_lines:
    line = lines[line_num - 1]
    raw_bytes = line.rstrip('\n\r').encode('gbk', errors='replace')

    print(f'\nLine {line_num}: {description}')
    print(f'  Raw line: {line[:60]}')
    print(f'  Byte length: {len(raw_bytes)}')

    # Extract fields by byte positions
    # Position 1-2: Card type (Python index 0-1)
    # Position 3-6: Zone/blank (Python index 2-5)
    # Position 7-14: Name (Python index 6-13, 8 bytes)
    # Position 15-18: KV (Python index 14-17, 4 bytes)
    # Position 19-20: Zone code (Python index 18-19, 2 bytes)

    if len(raw_bytes) >= 20:
        card_type = raw_bytes[0:2].decode('gbk', errors='replace').strip()
        zone1 = raw_bytes[2:6].decode('gbk', errors='replace').strip()
        name_bytes = raw_bytes[6:14]
        name = name_bytes.decode('gbk', errors='replace').strip()
        kv_bytes = raw_bytes[14:18]
        kv_raw = kv_bytes.decode('gbk', errors='replace').strip()
        zone2_bytes = raw_bytes[18:20]
        zone2 = zone2_bytes.decode('gbk', errors='replace').strip()

        print(f'  Card type (pos 1-2): "{card_type}"')
        print(f'  Zone1 (pos 3-6): "{zone1}"')
        print(f'  Name (pos 7-14, 8 bytes): "{name}" (bytes: {name_bytes.hex()})')
        print(f'  KV (pos 15-18, 4 bytes): "{kv_raw}" (bytes: {kv_bytes.hex()})')
        print(f'  Zone2 (pos 19-20, 2 bytes): "{zone2}" (bytes: {zone2_bytes.hex()})')

        # Try to parse KV
        try:
            kv_parsed = float(kv_raw) if kv_raw else 110.0
            print(f'  KV parsed: {kv_parsed}')
        except ValueError:
            print(f'  KV parsed: FAILED (unparseable)')

        # Extract full identifier (pos 7-18)
        if len(raw_bytes) >= 18:
            full_id_bytes = raw_bytes[6:18]
            full_id = full_id_bytes.decode('gbk', errors='replace')
            print(f'  Full ID (pos 7-18, 12 bytes): "{full_id}" (bytes: {full_id_bytes.hex()})')

print('\n分析结论:')
print('  对于含中文的节点名，8字节可能不够容纳完整名称')
print('  KV字段位置可能与名称字段重叠')
print('  需要检查CardParser如何处理这种情况')