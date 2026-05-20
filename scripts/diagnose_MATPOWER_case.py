#!/usr/bin/env python3
"""
深度诊断MATPOWER case的数值问题
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path.cwd() / 'src'))

from bpa2matpower.parser.cards import CardParser
import numpy as np

project_root = Path.cwd()

# Parse final case
case_file = project_root / 'output' / 'case2016fd_final.m'

# Instead, reload from BPA with all fixes to analyze
bpa_file = project_root / 'data' / '2016fd.dat'
with open(bpa_file, 'r', encoding='gbk', errors='replace') as f:
    lines = f.readlines()

parser = CardParser(base_mva=100.0)
mpc = parser.parse_all(lines)

# Apply fixes to get the final case
from copy import deepcopy
from collections import deque
import re

bus_by_id_orig = {bus.bus_i: bus for bus in mpc.buses}
branches_kept = []

for br in mpc.branches:
    if br.x < 0 or br.r < 0:
        continue
    fbus = bus_by_id_orig.get(br.fbus)
    tbus = bus_by_id_orig.get(br.tbus)
    if fbus and tbus and fbus.baseKV > 0 and tbus.baseKV > 0:
        kv_ratio = max(fbus.baseKV, tbus.baseKV) / min(fbus.baseKV, tbus.baseKV)
        if kv_ratio > 50.0:
            continue
    branches_kept.append(br)

all_bus_ids_orig = {bus.bus_i for bus in mpc.buses}
adjacency = {}
for br in branches_kept:
    if br.fbus not in adjacency:
        adjacency[br.fbus] = []
    if br.tbus not in adjacency:
        adjacency[br.tbus] = []
    adjacency[br.fbus].append(br.tbus)
    adjacency[br.tbus].append(br.fbus)

visited = set()
components = []

for bus_id in all_bus_ids_orig:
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

buses_final = [bus for bus in mpc.buses if bus.bus_i in largest_component]
branches_final = [br for br in branches_kept if br.fbus in largest_component and br.tbus in largest_component]

print('='*80)
print('MATPOWER Case深度诊断')
print('='*80)

print(f'\n基本统计:')
print(f'  母线: {len(buses_final)}')
print(f'  分支: {len(branches_final)}')

# 问题1：阻抗分布分析
print('\n问题1：阻抗分布分析')

r_values = [br.r for br in branches_final]
x_values = [br.x for br in branches_final]

print(f'  R分布:')
print(f'    范围: [{min(r_values):.6f}, {max(r_values):.6f}]')
print(f'    均值: {np.mean(r_values):.6f}')
print(f'    标准差: {np.std(r_values):.6f}')
print(f'    <0.001: {sum(1 for r in r_values if r < 0.001)} 分支')
print(f'    <0.01: {sum(1 for r in r_values if r < 0.01)} 分支')

print(f'  X分布:')
print(f'    范围: [{min(x_values):.6f}, {max(x_values):.6f}]')
print(f'    均值: {np.mean(x_values):.6f}')
print(f'    标准差: {np.std(x_values):.6f}')
print(f'    <0.01: {sum(1 for x in x_values if x < 0.01)} 分支')
print(f'    <0.1: {sum(1 for x in x_values if x < 0.1)} 分支')

# R/X比值分析
r_x_ratios = [abs(r_values[i])/abs(x_values[i]) if abs(x_values[i]) > 0 else 0 for i in range(len(r_values))]
print(f'  R/X比值:')
print(f'    范围: [{min(r_x_ratios):.6f}, {max(r_x_ratios):.6f}]')
print(f'    >10: {sum(1 for ratio in r_x_ratios if ratio > 10)} 分支 (R主导，数值问题)')
print(f'    <0.01: {sum(1 for ratio in r_x_ratios if ratio < 0.01)} 分支 (X主导，正常)')

# 问题2：导纳值分析（关键！）
print('\n问题2：导纳矩阵元素分析')

# 计算导纳 Y = 1/(R + jX) = G + jB
# |Y| = 1/|Z| where Z = sqrt(R^2 + X^2)

z_values = [np.sqrt(r_values[i]**2 + x_values[i]**2) for i in range(len(r_values))]
y_values = [1.0/z if z > 0 else 1000.0 for z in z_values]

print(f'  阻抗|Z|:')
print(f'    范围: [{min(z_values):.6f}, {max(z_values):.6f}]')
print(f'    <0.01: {sum(1 for z in z_values if z < 0.01)} 分支')
print(f'    <0.1: {sum(1 for z in z_values if z < 0.1)} 分支')

print(f'  导纳|Y| = 1/|Z|:')
print(f'    范围: [{min(y_values):.2f}, {max(y_values):.2f}]')
print(f'    >10: {sum(1 for y in y_values if y > 10)} 分支 (导纳过大)')
print(f'    >100: {sum(1 for y in y_values if y > 100)} 分支 (极端导纳)')
print(f'    >500: {sum(1 for y in y_values if y > 500)} 分支')

if max(y_values) > 100:
    print(f'  WARNING: 最大导纳{max(y_values):.2f}会导致雅可比矩阵元素过大')

# 问题3：充电电纳B分析
print('\n问题3：线路充电电纳B')

b_values = [br.b for br in branches_final if hasattr(br, 'b')]
if b_values:
    print(f'  B范围: [{min(b_values):.6f}, {max(b_values):.6f}]')
    print(f'  B>1: {sum(1 for b in b_values if b > 1)} 分支')
    print(f'  B>10: {sum(1 for b in b_values if b > 10)} 分支')
    if max(b_values) > 10:
        print(f'  WARNING: 大充电电纳{max(b_values):.2f}可能导致数值问题')

# 问题4：变压器变比tap分析
print('\n问题4：变压器变比tap')

tap_values = [br.tap for br in branches_final if hasattr(br, 'tap')]
tap_non_unit = [tap for tap in tap_values if tap != 1.0]

if tap_non_unit:
    print(f'  非单位变比分支: {len(tap_non_unit)} 个')
    print(f'  Tap范围: [{min(tap_non_unit):.3f}, {max(tap_non_unit):.3f}]')
    if min(tap_non_unit) < 0.8 or max(tap_non_unit) > 1.2:
        print(f'  WARNING: 极端变比范围导致数值问题')
else:
    print(f'  所有变压器变比=1.0')

# 问题5：KV比例分析
print('\n问题5：KV比例分布（已删除ratio>50）')

bus_by_id = {bus.bus_i: bus for bus in buses_final}
kv_ratios_final = []

for br in branches_final:
    fbus = bus_by_id.get(br.fbus)
    tbus = bus_by_id.get(br.tbus)
    if fbus and tbus and fbus.baseKV > 0 and tbus.baseKV > 0:
        kv_ratio = max(fbus.baseKV, tbus.baseKV) / min(fbus.baseKV, tbus.baseKV)
        kv_ratios_final.append(kv_ratio)

print(f'  KV比例范围: [{min(kv_ratios_final):.2f}, {max(kv_ratios_final):.2f}]')
print(f'  ratio>10: {sum(1 for r in kv_ratios_final if r > 10)} 分支')
print(f'  ratio>20: {sum(1 for r in kv_ratios_final if r > 20)} 分支')
print(f'  ratio>50: {sum(1 for r in kv_ratios_final if r > 50)} (应为0)')

if max(kv_ratios_final) > 20:
    print(f'  WARNING: 大KV比例{max(kv_ratios_final):.1f}仍存在，标幺值可能不稳定')

# 问题6：母线电压范围分析
print('\n问题6：母线电压范围')

# Load BPA voltages
pfo_file = project_root / 'data' / '2016FD.pfo'
with open(pfo_file, 'r', encoding='gbk', errors='replace') as f:
    pfo_lines = f.readlines()

bus_by_name_kv = {(bus.name, round(bus.baseKV, 1)): bus for bus in buses_final}

for line in pfo_lines:
    match = re.search(r'([A-Za-z0-9_\-]+)\s+(\d+\.\d+)\s+(\d+\.\d+)kV/\s*([+-]?\d+\.\d+)', line)
    if match:
        name = match.group(1).strip()
        base_kv = float(match.group(2))
        actual_kv = float(match.group(3))
        angle_deg = float(match.group(4))
        vm_pu = actual_kv / base_kv if base_kv > 0 else 1.0

        key = (name, round(base_kv, 1))
        bus = bus_by_name_kv.get(key)
        if bus:
            bus.Vm = vm_pu
            bus.Va = angle_deg

vm_values = [bus.Vm for bus in buses_final]

print(f'  BPA求解电压Vm:')
print(f'    范围: [{min(vm_values):.3f}, {max(vm_values):.3f}]')
print(f'    <0.90: {sum(1 for vm in vm_values if vm < 0.90)} 母线')
print(f'    >1.10: {sum(1 for vm in vm_values if vm > 1.10)} 母线')
print(f'    >1.15: {sum(1 for vm in vm_values if vm > 1.15)} 母线')

if max(vm_values) > 1.15 or min(vm_values) < 0.85:
    print(f'  WARNING: 极端电压初始化导致收敛困难')

# 问题7：发电机数据
print('\n问题7：发电机调度')

gens_final = [gen for gen in mpc.generators if gen.bus in largest_component]
pg_values = [gen.Pg for gen in gens_final]
qg_values = [gen.Qg for gen in gens_final]

print(f'  发电机数: {len(gens_final)}')
print(f'  Pg范围: [{min(pg_values):.1f}, {max(pg_values):.1f}] MW')
print(f'  总Pg: {sum(pg_values):.1f} MW')
print(f'  Qg范围: [{min(qg_values):.1f}, {max(qg_values):.1f}] MVAr')

pd_values = [bus.Pd for bus in buses_final]
qd_values = [bus.Qd for bus in buses_final]

print(f'  总Pd: {sum(pd_values):.1f} MW')
print(f'  总Qd: {sum(qd_values):.1f} MVAr')
print(f'  P平衡: {sum(pg_values) - sum(pd_values):.1f} MW')
print(f'  Q平衡: {sum(qg_values) - sum(qd_values):.1f} MVAr')

print('\n='*80)
print('诊断总结')
print('='*80)

problems = []

if max(y_values) > 100:
    problems.append(f'导纳过大(max={max(y_values):.2f}>100)')

if sum(1 for z in z_values if z < 0.01) > 0:
    problems.append(f'阻抗过小(z<0.01: {sum(1 for z in z_values if z < 0.01)}分支)')

if sum(1 for ratio in r_x_ratios if ratio > 10) > 0:
    problems.append(f'R/X比值异常(ratio>10: {sum(1 for ratio in r_x_ratios if ratio > 10)}分支)')

if max(kv_ratios_final) > 20:
    problems.append(f'KV比例偏大(max={max(kv_ratios_final):.1f}>20)')

if max(vm_values) > 1.15 or min(vm_values) < 0.85:
    problems.append(f'电压初始化极端(vm=[{min(vm_values):.3f}, {max(vm_values):.3f}])')

if len(problems) > 0:
    print('\n发现的数值问题:')
    for i, prob in enumerate(problems, 1):
        print(f'  {i}. {prob}')
else:
    print('\n无明显数值问题')

print('\n根本原因推测:')
print('  可能是多个小问题叠加导致雅可比矩阵病态')
print('  建议: 更保守的数值处理策略')

print('\n推荐解决方案:')
print('  1. 提高阻抗阈值（X>=0.01而非0.005）')
print('  2. 限制电压初始化范围[0.98, 1.02]而非BPA求解值')
print('  3. 删除KV比例>20的分支（更严格）')
print('  4. 删除大充电电纳分支（B>5）')
print('  5. 使用平启动而非BPA电压')