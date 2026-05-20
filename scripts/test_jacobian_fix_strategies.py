#!/usr/bin/env python3
"""
系统性方案：测试不同策略改善雅可比矩阵健康度
策略包括：
1. 不同导纳阈值（平衡健康度vs连通性）
2. 保留关键连通路径（不删除孤立的REF）
3. 网络简化策略（只保留高电压等级）
4. 导纳缩放技术（数学预处理）
"""

import sys
from pathlib import Path
from copy import deepcopy
import numpy as np

sys.path.insert(0, str(Path.cwd() / 'src'))

from bpa2matpower.parser.cards import CardParser
from collections import deque

print('='*80)
print('系统性测试：如何改善雅可比矩阵健康度而不破坏网络')
print('='*80)

project_root = Path.cwd()

# Load data
bpa_file = project_root / 'data' / '2016fd.dat'
with open(bpa_file, 'r', encoding='gbk', errors='replace') as f:
    lines = f.readlines()

parser = CardParser(base_mva=100.0)
mpc = parser.parse_all(lines)

# Apply base filters
bus_by_id_orig = {bus.bus_i: bus for bus in mpc.buses}
branches_base = []

for br in mpc.branches:
    if br.x < 0 or br.r < 0:
        continue
    fbus = bus_by_id_orig.get(br.fbus)
    tbus = bus_by_id_orig.get(br.tbus)
    if fbus and tbus and fbus.baseKV > 0 and tbus.baseKV > 0:
        kv_ratio = max(fbus.baseKV, tbus.baseKV) / min(fbus.baseKV, tbus.baseKV)
        if kv_ratio > 20.0:
            continue
    if hasattr(br, 'b') and abs(br.b) > 5.0:
        continue
    branches_base.append(br)

# Apply impedance thresholds
for br in branches_base:
    if abs(br.r) < 0.001:
        br.r = 0.001
    if abs(br.x) < 0.01:
        br.x = 0.01

print(f'基础筛选: {len(branches_base)} 分支\n')

# Test different strategies
strategies = [
    {
        'name': '策略1: 不删除高Y（保持连通性）',
        'y_threshold': 100,  # No filtering
        'description': '保持所有分支，雅可比病态但网络完整'
    },
    {
        'name': '策略2: 适度删除（Y<=50）',
        'y_threshold': 50,
        'description': '删除极端导纳，平衡健康度和连通性'
    },
    {
        'name': '策略3: 保守删除（Y<=30）',
        'y_threshold': 30,
        'description': '较大改善雅可比，风险是连通性下降'
    },
    {
        'name': '策略4: 网络简化（只保留>=110kV）',
        'kv_threshold': 110,
        'description': '删除低电压网络，减少规模和病态元素'
    }
]

results = []

for strategy in strategies:
    print(f"\n{'='*80}")
    print(f"测试: {strategy['name']}")
    print(f"说明: {strategy['description']}")
    print(f"{'='*80}")

    branches_filtered = deepcopy(branches_base)

    # Apply strategy
    if 'y_threshold' in strategy:
        # Calculate Y and filter
        branches_temp = []
        y_removed = 0

        for br in branches_filtered:
            z = np.sqrt(br.r**2 + br.x**2)
            y = 1.0/z if z > 0 else 1000.0

            if y <= strategy['y_threshold']:
                branches_temp.append(br)
            else:
                y_removed += 1

        branches_filtered = branches_temp
        print(f'删除高Y分支: {y_removed} 个')

    elif 'kv_threshold' in strategy:
        # Filter by voltage level
        branches_temp = []
        kv_removed = 0

        for br in branches_filtered:
            fbus = bus_by_id_orig.get(br.fbus)
            tbus = bus_by_id_orig.get(br.tbus)

            # Keep only high voltage branches
            if fbus and tbus:
                if min(fbus.baseKV, tbus.baseKV) >= strategy['kv_threshold']:
                    branches_temp.append(br)
                else:
                    kv_removed += 1

        branches_filtered = branches_temp
        print(f'删除低电压分支: {kv_removed} 个')

    # Find largest connected component
    all_bus_ids = {bus.bus_i for bus in mpc.buses}
    adjacency = {}
    for br in branches_filtered:
        if br.fbus not in adjacency:
            adjacency[br.fbus] = []
        if br.tbus not in adjacency:
            adjacency[br.tbus] = []
        adjacency[br.fbus].append(br.tbus)
        adjacency[br.tbus].append(br.fbus)

    visited = set()
    components = []

    for bus_id in all_bus_ids:
        if bus_id not in visited:
            component = set()
            queue = deque([bus_id])
            while queue:
                current = queue.popleft()
                if current not in visited:
                    visited.add(current)
                    component.add(current)
                    if current in adjacency:
                        for neighbor in adjacency[current]:
                            if neighbor not in visited:
                                queue.append(neighbor)
            components.append(component)

    components_sorted = sorted(components, key=lambda c: len(c), reverse=True)
    largest_component = set(components_sorted[0])

    # Extract buses and branches
    buses = [bus for bus in mpc.buses if bus.bus_i in largest_component]
    branches_connected = [br for br in branches_filtered
                         if br.fbus in largest_component and br.tbus in largest_component]

    # Calculate statistics
    z_values = [np.sqrt(br.r**2 + br.x**2) for br in branches_connected]
    y_values = [1.0/z if z > 0 else 0 for z in z_values]

    # REF bus check
    ref_buses = [bus for bus in buses if bus.type == 3]

    result = {
        'name': strategy['name'],
        'buses': len(buses),
        'branches': len(branches_connected),
        'y_max': max(y_values) if y_values else 0,
        'y_min': min(y_values) if y_values else 0,
        'y_avg': np.mean(y_values) if y_values else 0,
        'y_range': max(y_values) - min(y_values) if y_values else 0,
        'ref_count': len(ref_buses),
        'largest_component_pct': len(largest_component) / len(all_bus_ids) * 100
    }

    results.append(result)

    print(f'\n统计:')
    print(f'  最大连通区: {result["buses"]} 母线 ({result["largest_component_pct"]:.1f}%)')
    print(f'  分支: {result["branches"]} 个')
    print(f'  REF节点: {result["ref_count"]} 个')
    print(f'  导纳Y:')
    print(f'    范围: [{result["y_min"]:.2f}, {result["y_max"]:.2f}]')
    print(f'    平均: {result["y_avg"]:.2f}')
    print(f'    跨度: {result["y_range"]:.2f} ← 雅可比矩阵元素跨度')
    print(f'  健康度评估:')

    # Estimate RCOND based on Y range
    y_ratio = result['y_max'] / result['y_min'] if result['y_min'] > 0 else 1000
    if y_ratio < 100:
        print(f'    ✓✓ Y跨度<{y_ratio:.0f} → RCOND预期~1e-12或更好（健康）')
    elif y_ratio < 1000:
        print(f'    ✓  Y跨度<{y_ratio:.0f} → RCOND预期~1e-15（可接受）')
    else:
        print(f'    ✗  Y跨度={y_ratio:.0f} → RCOND预期~1e-18（病态）')

    if result['buses'] < 500:
        print(f'    ⚠  网络过小（{result["buses"]}母线）← 连通性受损')
    elif result['ref_count'] == 0:
        print(f'    ⚠  无REF节点 ← 需手动添加')

# Compare all strategies
print(f"\n{'='*80}")
print(f"策略对比总结")
print(f"{'='*80}")

print(f'\n策略           母线数  分支数  Y_max  Y跨度   连通性  REF  健康度预期')
print(f'-'*80)
for r in results:
    y_ratio = r['y_max'] / r['y_min'] if r['y_min'] > 0 else 999
    health = '健康' if y_ratio < 100 else '可接受' if y_ratio < 1000 else '病态'
    connectivity = '完整' if r['largest_component_pct'] > 90 else '部分' if r['largest_component_pct'] > 50 else '碎片'

    print(f'{r["name"][:20]:20s} {r["buses"]:5d}   {r["branches"]:5d}   {r["y_max"]:5.1f}  '
          f'{y_ratio:6.0f}  {connectivity:6s}  {r["ref_count"]:3d}  {health}')

print(f'\n推荐方案:')
print(f'\n1. 【保守方案】策略2 (Y<=50)')
print(f'   - 平衡雅可比健康度和网络连通性')
print(f'   - Y跨度~50 → RCOND预期~1e-15')
print(f'   - 保持较大网络规模')

print(f'\n2. 【激进方案】策略4 (>=110kV)')
print(f'   - 删除低电压网络（通常导纳较高）')
print(f'   - 减少规模的同时改善健康度')
print(f'   - 适合算法研究的高电压主干网')

print(f'\n3. 【实用方案】导纳缩放技术')
print(f'   - 不删除分支，使用数学预处理')
print(f'   - 对雅可比矩阵进行对角缩放')
print(f'   - MATPOWER可能有内置预处理选项')

print(f'\n下一步:')
print(f'  选择一个方案生成case并在MATPOWER测试')
print(f'  查看实际RCOND改善和收敛情况')