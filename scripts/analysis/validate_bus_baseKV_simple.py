#!/usr/bin/env python3
"""
validate_bus_baseKV_simple.py

简化版本：直接解析MATPOWER .m文件验证bus.baseKV

运行方式：
  python scripts/analysis/validate_bus_baseKV_simple.py
"""

import re
from pathlib import Path

def parse_matpower_case(case_file):
    """直接解析MATPOWER .m文件"""

    with open(case_file, 'r', encoding='utf-8') as f:
        content = f.read()

    # 解析bus数据
    bus_match = re.search(r'mpc\.bus\s*=\s*\[([\s\S]*?)\];', content)
    if not bus_match:
        raise ValueError("无法找到mpc.bus数据")

    bus_data = []
    for line in bus_match.group(1).split('\n'):
        line = line.strip()
        if not line or line.startswith('%'):
            continue

        # 解析每行数据
        values = re.findall(r'[-+]?\d*\.?\d+', line)
        if len(values) >= 10:
            bus_i = int(float(values[0]))
            base_kv = float(values[9])  # baseKV在第10列（索引9）
            bus_data.append({
                'bus_i': bus_i,
                'baseKV': base_kv
            })

    # 解析branch数据
    branch_match = re.search(r'mpc\.branch\s*=\s*\[([\s\S]*?)\];', content)
    if not branch_match:
        raise ValueError("无法找到mpc.branch数据")

    branch_data = []
    for line in branch_match.group(1).split('\n'):
        line = line.strip()
        if not line or line.startswith('%'):
            continue

        # 解析每行数据
        values = re.findall(r'[-+]?\d*\.?\d+', line)
        if len(values) >= 2:
            fbus = int(float(values[0]))
            tbus = int(float(values[1]))
            branch_data.append({
                'fbus': fbus,
                'tbus': tbus
            })

    return bus_data, branch_data

def validate_bus_baseKV():
    """验证bus.baseKV分布和跨电压分支"""

    print('加载MATPOWER case...')
    project_root = Path(__file__).parent.parent.parent
    case_file = project_root / 'output' / 'case2016fd_matpower_mvp.m'

    bus_data, branch_data = parse_matpower_case(case_file)

    print(f'MATPOWER case信息:')
    print(f'  - 母线数: {len(bus_data)}')
    print(f'  - 分支数: {len(branch_data)}')

    # 统计baseKV分布
    print('\n统计baseKV分布...')
    base_kv_values = [bus['baseKV'] for bus in bus_data]
    unique_kv = sorted(set(base_kv_values))
    print(f'唯一baseKV数量: {len(unique_kv)}')

    print('\nbaseKV分布统计:')
    for kv in unique_kv:
        count = sum(1 for v in base_kv_values if v == kv)
        percentage = count / len(base_kv_values) * 100
        print(f'  {kv:8.1f} kV: {count:5d} 母线 ({percentage:5.2f}%)')

    # 检查异常baseKV值
    print('\n检查异常baseKV值...')
    normal_kv_threshold = 10.0  # 正常电压等级应该 >= 10kV
    abnormal_buses = [bus for bus in bus_data if bus['baseKV'] < normal_kv_threshold]
    print(f'异常母线数量（baseKV < {normal_kv_threshold} kV）: {len(abnormal_buses)}')

    if len(abnormal_buses) > 0:
        print('\n异常母线详情:')
        for i, bus in enumerate(abnormal_buses[:20]):  # 只显示前20个
            print(f'  Bus {bus["bus_i"]:5d}: baseKV = {bus["baseKV"]:.1f} kV')
        if len(abnormal_buses) > 20:
            print(f'  ... 还有 {len(abnormal_buses) - 20} 个异常母线')

    # 检查跨电压分支的baseKV差异
    print('\n检查跨电压分支...')

    # 创建bus_id到baseKV的映射
    bus_to_kv = {bus['bus_i']: bus['baseKV'] for bus in bus_data}

    kv_diff_count = 0
    extreme_kv_diff_count = 0
    extreme_kv_branches = []

    for branch in branch_data:
        fbus_kv = bus_to_kv.get(branch['fbus'], 0)
        tbus_kv = bus_to_kv.get(branch['tbus'], 0)

        kv_diff = abs(fbus_kv - tbus_kv)
        min_kv = min(fbus_kv, tbus_kv)
        max_kv = max(fbus_kv, tbus_kv)

        if min_kv > 0:
            kv_ratio = max_kv / min_kv
        else:
            kv_ratio = 0

        if kv_diff > 1.0:
            kv_diff_count += 1

            if kv_ratio > 50:
                extreme_kv_diff_count += 1
                extreme_kv_branches.append({
                    'idx': extreme_kv_diff_count,
                    'fbus': branch['fbus'],
                    'tbus': branch['tbus'],
                    'fbus_kv': fbus_kv,
                    'tbus_kv': tbus_kv,
                    'kv_ratio': kv_ratio
                })

    print(f'跨电压分支数量（KV差异 > 1 kV）: {kv_diff_count}')
    print(f'极端KV ratio分支数量（ratio > 50）: {extreme_kv_diff_count}')

    if extreme_kv_diff_count > 0:
        print('\n极端KV ratio分支详情（前20条）:')
        print('编号 | from母线 | to母线 | from_KV | to_KV | KV_ratio')
        print('-----|----------|--------|---------|-------|---------')
        for br in extreme_kv_branches[:20]:
            print(f'{br["idx"]:4d} | {br["fbus"]:8d} | {br["tbus"]:6d} | {br["fbus_kv"]:7.1f} | {br["tbus_kv"]:5.1f} | {br["kv_ratio"]:7.2f}')
        if len(extreme_kv_branches) > 20:
            print(f'... 还有 {len(extreme_kv_branches) - 20} 条极端KV ratio分支')

    # 生成总结报告
    print('\n========================================')
    print('验证完成！')
    print('========================================')
    print('\n关键发现:')
    print(f'1. 唯一baseKV数量: {len(unique_kv)}')
    print(f'2. 异常baseKV母线数量: {len(abnormal_buses)}')
    print(f'3. 跨电压分支数量: {kv_diff_count}')
    print(f'4. 极端KV ratio分支数量: {extreme_kv_diff_count}')

    print('\n建议:')
    if len(abnormal_buses) > 0:
        print('- 存在异常baseKV值，需要检查BPA原始数据中的节点电压等级')
    if extreme_kv_diff_count > 200:
        print('- 存在大量极端KV ratio分支，需要深入诊断其物理意义')

if __name__ == '__main__':
    validate_bus_baseKV()