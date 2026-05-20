#!/usr/bin/env python3
"""
build_2016fd_matpower_mvp_with_logging.py

重新生成MATPOWER case，添加详细日志追踪异常baseKV的来源

日志策略：
- 记录每个节点的解析过程
- 特别记录baseKV < 10的节点
- 记录节点名、原始行内容、解析位置、最终baseKV

输出：
- output/case2016fd_matpower_mvp.m（新的case）
- output/analysis/baseKV_parse_log.txt（详细日志）
"""

import sys
import os
from pathlib import Path

# 添加项目路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root / 'src'))

from bpa2matpower.parser.cards import CardParser
from bpa2matpower.parser.matpower_case_writer import write_matpower_case_file

def build_case_with_logging():
    """重新生成case并记录详细日志"""

    print('='*60)
    print('重新生成MATPOWER case（带详细日志）')
    print('='*60)

    # 读取BPA数据
    bpa_file = project_root / 'data' / '2016fd.dat'
    print(f'\n读取BPA数据: {bpa_file}')

    with open(bpa_file, 'r', encoding='gbk') as f:
        lines = f.readlines()

    print(f'BPA数据行数: {len(lines)}')

    # 解析（使用CardParser）
    print('\n开始解析...')
    parser = CardParser(base_mva=100.0)

    # 修改CardParser添加日志功能
    log_file = project_root / 'output' / 'analysis' / 'baseKV_parse_log.txt'
    log_file.parent.mkdir(parents=True, exist_ok=True)

    with open(log_file, 'w', encoding='utf-8') as log:
        log.write('='*80 + '\n')
        log.write('baseKV解析详细日志\n')
        log.write('='*80 + '\n\n')

        # 添加解析钩子：在每个节点解析后记录日志
        original_parse_bus = parser._parse_bus_card

        def parse_bus_with_logging(line):
            """带日志的节点解析"""
            bus = original_parse_bus(line)

            if bus is not None:
                # 记录所有节点的解析
                bus_name = bus.name
                base_kv = bus.baseKV

                # 解析原始值（位置14-18）
                try:
                    raw_kv_text = line[14:18] if len(line) >= 18 else ''
                except:
                    raw_kv_text = ''

                # 记录到日志
                log.write(f'节点: {bus_name}, bus_i: {bus.bus_i}\n')
                log.write(f'  位置14-18内容: "{raw_kv_text}"\n')
                log.write(f'  解析baseKV: {base_kv:.1f} kV\n')

                # 特别标记异常baseKV
                if base_kv < 10.0:
                    log.write(f'  **异常baseKV (< 10kV)**\n')
                    log.write(f'  原始行（前80字符）: {line[:80]}\n')
                    log.write(f'  原始行（完整）: {line}\n')

                log.write('\n')

            return bus

        # 临时替换解析函数
        parser._parse_bus_card = parse_bus_with_logging

        # 执行解析
        mpc = parser.parse_all(lines)

        # 恢复原始函数
        parser._parse_bus_card = original_parse_bus

    print(f'解析完成')
    print(f'母线数: {len(mpc.buses)}')
    print(f'发电机数: {len(mpc.generators)}')
    print(f'分支数: {len(mpc.branches)}')

    # 统计异常baseKV
    abnormal_count = 0
    abnormal_kv_dist = {}

    for bus in mpc.buses:
        if bus.baseKV < 10.0:
            abnormal_count += 1
            kv_key = bus.baseKV
            abnormal_kv_dist[kv_key] = abnormal_kv_dist.get(kv_key, 0) + 1

    print(f'\n异常母线数（baseKV < 10kV）: {abnormal_count}')
    print('异常baseKV分布:')
    for kv, count in sorted(abnormal_kv_dist.items()):
        print(f'  {kv:.1f} kV: {count}个')

    # 写入MATPOWER case
    output_file = project_root / 'output' / 'case2016fd_matpower_mvp.m'
    print(f'\n写入MATPOWER case: {output_file}')

    write_matpower_case_file(mpc, output_file)

    print('\n完成！')
    print(f'详细日志已保存到: {log_file}')
    print('\n建议：')
    print('  1. 查看日志文件 output/analysis/baseKV_parse_log.txt')
    print('  2. 搜索 "**异常baseKV" 标记')
    print('  3. 检查这些节点的原始行内容')
    print('  4. 确定异常baseKV的精确来源')

if __name__ == '__main__':
    build_case_with_logging()