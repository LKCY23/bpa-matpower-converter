#!/usr/bin/env python3
"""
战略转向：净化case策略
目标：删除MATPOWER不支持的特殊元件，保留核心拓扑，然后测试收敛性

策略：
1. 系统性识别MATPOWER不支持的元件类型
2. 删除这些元件，评估对连通性的影响
3. 保留最大连通区域（核心拓扑）
4. 测试MATPOWER能否求解净化后的case
"""

import sys
from pathlib import Path
from copy import deepcopy
import numpy as np
import re
from collections import deque

sys.path.insert(0, str(Path.cwd() / 'src'))

from bpa2matpower.parser.cards import CardParser
from bpa2matpower import savecase

print('='*80)
print('战略转向：净化case - 删除MATPOWER不支持的特殊元件')
print('='*80)

project_root = Path.cwd()

# Load BPA data
bpa_file = project_root / 'data' / '2016fd.dat'
with open(bpa_file, 'r', encoding='gbk', errors='replace') as f:
    lines = f.readlines()

parser = CardParser(base_mva=100.0)
mpc = parser.parse_all(lines)

bus_by_id = {bus.bus_i: bus for bus in mpc.buses}

print('\n原始数据:')
print(f'  母线: {len(mpc.buses)} 个')
print(f'  分支: {len(mpc.branches)} 个')
print(f'  发电机: {len(mpc.generators)} 个')

# ========================================
# 步骤1：系统性识别MATPOWER不支持的元件
# ========================================

print('\n' + '='*80)
print('步骤1：识别MATPOWER不支持的元件类型')
print('='*80)

unsupported_branches = {
    'negative_X': [],
    'negative_R': [],
    'extreme_KV_ratio': [],
    'large_charging_B': [],
    'description': []
}

supported_branches = []

for br in mpc.branches:
    fbus = bus_by_id.get(br.fbus)
    tbus = bus_by_id.get(br.tbus)

    reason = None

    # Check 1: Negative X (series capacitor compensation)
    if br.x < 0:
        unsupported_branches['negative_X'].append(br)
        reason = '负电抗X<0（串联电容补偿）'
        unsupported_branches['description'].append({
            'branch': br,
            'reason': reason,
            'fbus': fbus,
            'tbus': tbus,
            'x': br.x,
            'r': br.r
        })

    # Check 2: Negative R (unusual)
    elif br.r < 0:
        unsupported_branches['negative_R'].append(br)
        reason = '负电阻R<0（非物理）'
        unsupported_branches['description'].append({
            'branch': br,
            'reason': reason,
            'fbus': fbus,
            'tbus': tbus
        })

    # Check 3: Extreme KV ratio (unrealistic transformer)
    elif fbus and tbus and fbus.baseKV > 0 and tbus.baseKV > 0:
        kv_ratio = max(fbus.baseKV, tbus.baseKV) / min(fbus.baseKV, tbus.baseKV)
        if kv_ratio > 50:
            unsupported_branches['extreme_KV_ratio'].append(br)
            reason = f'极端KV比例{kv_ratio:.0f}>50'
            unsupported_branches['description'].append({
                'branch': br,
                'reason': reason,
                'fbus': fbus,
                'tbus': tbus,
                'kv_ratio': kv_ratio
            })
        elif kv_ratio > 20:
            # Moderately extreme, might still keep
            unsupported_branches['extreme_KV_ratio'].append(br)
            reason = f'中等极端KV比例{kv_ratio:.0f}>20'
            unsupported_branches['description'].append({
                'branch': br,
                'reason': reason,
                'fbus': fbus,
                'tbus': tbus,
                'kv_ratio': kv_ratio
            })
        else:
            # KV ratio OK, check other issues
            if hasattr(br, 'b') and abs(br.b) > 10:
                unsupported_branches['large_charging_B'].append(br)
                reason = f'大充电电纳B={br.b:.1f}>10'
                unsupported_branches['description'].append({
                    'branch': br,
                    'reason': reason,
                    'fbus': fbus,
                    'tbus': tbus
                })
            else:
                # All checks passed
                supported_branches.append(br)
    else:
        # Missing bus data, conservative: keep it
        supported_branches.append(br)

print('\nMATPOWER不支持的元件统计:')
print(f'  负电抗X<0: {len(unsupported_branches["negative_X"])} 分支')
print(f'  负电阻R<0: {len(unsupported_branches["negative_R"])} 分支')
print(f'  极端KV比例>20: {len(unsupported_branches["extreme_KV_ratio"])} 分支')
print(f'  大充电电纳B>10: {len(unsupported_branches["large_charging_B"])} 分支')
print(f'  总计删除: {len(unsupported_branches["description"])} 分支')
print(f'  支持的分支: {len(supported_branches)} 分支')

# ========================================
# 步骤2：分析删除对连通性的影响
# ========================================

print('\n' + '='*80)
print('步骤2：评估删除后的网络连通性')
print('='*80)

# Build adjacency with supported branches only
adjacency_supported = {}
for br in supported_branches:
    if br.fbus not in adjacency_supported:
        adjacency_supported[br.fbus] = []
    if br.tbus not in adjacency_supported:
        adjacency_supported[br.tbus] = []
    adjacency_supported[br.fbus].append(br.tbus)
    adjacency_supported[br.tbus].append(br.fbus)

# Find components
visited = set()
components_supported = []

for bus_id in bus_by_id.keys():
    if bus_id not in visited:
        component = set()
        queue = deque([bus_id])
        while queue:
            current = queue.popleft()
            if current not in visited:
                visited.add(current)
                component.add(current)
                if current in adjacency_supported:
                    for neighbor in adjacency_supported[current]:
                        if neighbor not in visited:
                            queue.append(neighbor)
        components_supported.append(component)

components_sorted = sorted(components_supported, key=lambda c: len(c), reverse=True)
largest_component_supported = set(components_sorted[0])

print(f'\n连通性分析（删除特殊元件后）:')
print(f'  最大连通区: {len(largest_component_supported)} 母线')
print(f'  占原始网络: {len(largest_component_supported)/len(mpc.buses)*100:.1f}%')
print(f'  连通分量数: {len(components_supported)} 个')
print(f'  分支保留: {len(supported_branches)} 个')

# ========================================
# 步骤3：分析哪些删除的分支是关键连通路径
# ========================================

print('\n' + '='*80)
print('步骤3：识别关键连通路径（删除后导致碎片化的分支）')
print('='*80)

# Check connectivity impact of each deleted branch type
print('\n关键发现：')

# How many buses were in largest component before deletion?
adjacency_all = {}
for br in mpc.branches:
    if br.fbus not in adjacency_all:
        adjacency_all[br.fbus] = []
    if br.tbus not in adjacency_all:
        adjacency_all[br.tbus] = []
    adjacency_all[br.fbus].append(br.tbus)
    adjacency_all[br.tbus].append(br.fbus)

visited_all = set()
components_all = []

for bus_id in bus_by_id.keys():
    if bus_id not in visited_all:
        component = set()
        queue = deque([bus_id])
        while queue:
            current = queue.popleft()
            if current not in visited_all:
                visited_all.add(current)
                component.add(current)
                if current in adjacency_all:
                    for neighbor in adjacency_all[current]:
                        if neighbor not in visited_all:
                            queue.append(neighbor)
        components_all.append(component)

largest_component_all = max(components_all, key=len)

print(f'  删除前最大连通区: {len(largest_component_all)} 母线')
print(f'  删除后最大连通区: {len(largest_component_supported)} 母线')
print(f'  连通性损失: {len(largest_component_all) - len(largest_component_supported)} 母线')

# Analyze negative X branches' role in connectivity
negative_x_connecting_main = 0
for desc in unsupported_branches['description']:
    if desc['reason'].startswith('负电抗'):
        # Check if this branch connects buses in the largest component
        if desc['fbus'] and desc['tbus']:
            if desc['fbus'].bus_i in largest_component_all and desc['tbus'].bus_i in largest_component_all:
                negative_x_connecting_main += 1

print(f'\n负电抗分支的作用:')
print(f'  连接主干网的负X分支: {negative_x_connecting_main} 个')
print(f'  这些是关键连通路径!')
print(f'  删除它们会导致网络碎片化')

# ========================================
# 步骤4：策略选择
# ========================================

print('\n' + '='*80)
print('步骤4：净化策略选择')
print('='*80)

print('\n选项A：激进净化（删除所有不支持元件）')
print(f'  保留: {len(largest_component_supported)} 母线')
print(f'  分支: {len(supported_branches)} 个')
print(f'  优点: MATPOWER标准模型')
print(f'  缺点: 网络规模小，拓扑不完整')

print('\n选项B：保守净化（保留关键负X分支，用等效替代）')
print('  方案: 将负X用等效正阻抗替代')
print('  例如: X=-0.01 → X=+0.01 (取绝对值)')
print('  保留拓扑完整性')
print('  需要测试等效是否影响结果')

print('\n选项C：分层净化（先激进，再修复连通性）')
print('  步骤:')
print('  1. 删除所有不支持元件')
print('  2. 识别孤立的主干网节点')
print('  3. 添加虚拟分支恢复连通')
print('  4. 设置虚拟分支阻抗很大（不影响潮流）')

# ========================================
# 执行选项A：激进净化
# ========================================

print('\n' + '='*80)
print('执行选项A：激进净化（标准MATPOWER模型）')
print('='*80)

# Extract buses and branches for largest component
buses_cleaned = [bus for bus in mpc.buses if bus.bus_i in largest_component_supported]
branches_cleaned_connected = [br for br in supported_branches
                              if br.fbus in largest_component_supported and br.tbus in largest_component_supported]

# Apply impedance thresholds
r_min = 0.001
x_min = 0.01

branches_final = []
for br in branches_cleaned_connected:
    br_mod = deepcopy(br)
    if abs(br_mod.r) < r_min:
        br_mod.r = r_min
    if abs(br_mod.x) < x_min:
        br_mod.x = x_min
    branches_final.append(br_mod)

print(f'\n激进净化结果:')
print(f'  母线: {len(buses_cleaned)}')
print(f'  分支: {len(branches_final)}')

# Check Y statistics
z_values = [np.sqrt(br.r**2 + br.x**2) for br in branches_final]
y_values = [1.0/z if z > 0 else 0 for z in z_values]

print(f'  导纳范围: [{min(y_values):.2f}, {max(y_values):.2f}]')
print(f'  预期雅可比健康度: Y跨度{max(y_values)-min(y_values):.1f}')

# REF bus
ref_buses_orig = [bus for bus in mpc.buses if bus.type == 3]
ref_in_cleaned = [bus for bus in ref_buses_orig if bus.bus_i in largest_component_supported]

print(f'\nREF节点:')
print(f'  原始: {len(ref_buses_orig)} 个')
print(f'  在净化case中: {len(ref_in_cleaned)} 个')

if len(ref_in_cleaned) == 0 and len(ref_buses_orig) > 0:
    print('  强制保留1个REF')
    largest_component_supported.add(ref_buses_orig[0].bus_i)
    buses_cleaned = [bus for bus in mpc.buses if bus.bus_i in largest_component_supported]
    branches_cleaned_connected = [br for br in supported_branches
                                  if br.fbus in largest_component_supported and br.tbus in largest_component_supported]

# Generators
generators_cleaned = []
for gen in mpc.generators:
    if gen.bus in largest_component_supported:
        gen_mod = deepcopy(gen)
        if gen_mod.Pmax <= 0 or gen_mod.Pmax < gen_mod.Pg:
            gen_mod.Pmax = max(gen_mod.Pg * 1.2, 100)
        if gen_mod.Pmin > gen_mod.Pmax:
            gen_mod.Pmin = gen_mod.Pmax * 0.1
        generators_cleaned.append(gen_mod)

print(f'发电机: {len(generators_cleaned)} 个')

# Voltage initialization (conservative)
for bus in buses_cleaned:
    bus.Vm = 1.0
    bus.Va = 0.0

# Power balance
total_pd = sum(bus.Pd for bus in buses_cleaned)
total_qd = sum(bus.Qd for bus in buses_cleaned)
pg_sum = sum(gen.Pg for gen in generators_cleaned)

if pg_sum > 0:
    pg_factor = total_pd / pg_sum
    for gen in generators_cleaned:
        gen.Pg *= pg_factor
        gen.Qg = total_qd * gen.Pg / total_pd if total_pd > 0 else 0
        if gen.Pg > gen.Pmax:
            gen.Pmax = gen.Pg * 1.1

# Renumber
old_to_new = {}
for new_id, bus in enumerate(buses_cleaned, start=1):
    old_to_new[bus.bus_i] = new_id
    bus.bus_i = new_id

for br in branches_final:
    br.fbus = old_to_new.get(br.fbus, br.fbus)
    br.tbus = old_to_new.get(br.tbus, br.tbus)

for gen in generators_cleaned:
    gen.bus = old_to_new.get(gen.bus, gen.bus)

# Check REF
ref_final = sum(1 for bus in buses_cleaned if bus.type == 3)
if ref_final == 0:
    buses_cleaned[0].type = 3
    print('设置bus 1为REF节点')

# Build case
mpc_cleaned = deepcopy(mpc)
mpc_cleaned.buses = buses_cleaned
mpc_cleaned.branches = branches_final
mpc_cleaned.generators = generators_cleaned
mpc_cleaned.case_name = '2016fd_cleaned'

# Save
output_file = project_root / 'output' / 'case2016fd_cleaned.m'
savecase(mpc_cleaned, str(output_file))

print(f'\n已保存激进净化case: {output_file}')
print('\n下一步:')
print('  1. 在MATPOWER测试此case能否收敛')
print('  2. 如果能收敛，记录规模和健康度')
print('  3. 然后考虑选项B（保留拓扑完整性）')

print('\n='*80)
print('净化策略总结')
print('='*80)
print('\n删除的MATPOWER不支持元件:')
print('  - 负电抗（串联电容补偿）')
print('  - 负电阻')
print('  - 极端变压器比例')
print('  - 极端充电电纳')
print('\n保留的元件:')
print('  - 所有标准阻抗分支')
print('  - 合理变压器比例')
print('  - 核心拓扑结构')
print('\n预期:')
print('  ✓ MATPOWER标准模型')
print('  ? 需测试雅可比健康度和收敛性')
print('  ? 可能需要选项B补充拓扑')