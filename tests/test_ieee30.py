# -*- coding: utf-8 -*-
"""
BPA转MATPOWER转换器测试

使用IEEE30节点数据进行验证
"""

import sys
import os

# 添加src目录到路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from bpa2matpower import convert, savecase


def test_ieee30():
    """测试IEEE30节点转换"""
    # 文件路径
    input_file = os.path.join(os.path.dirname(__file__), '..', 'data', 'ieee30.dat')
    output_file = os.path.join(os.path.dirname(__file__), '..', 'output', 'case30.m')

    print("=" * 60)
    print("BPA转MATPOWER转换器测试 - IEEE30节点")
    print("=" * 60)

    # 检查输入文件
    if not os.path.exists(input_file):
        print(f"错误: 输入文件不存在: {input_file}")
        return False

    print(f"\n输入文件: {input_file}")
    print(f"输出文件: {output_file}")

    # 执行转换
    print("\n正在转换...")
    try:
        mpc = convert(input_file)

        # 打印系统摘要
        summary = mpc.summary()
        print("\n" + "-" * 40)
        print("系统摘要:")
        print("-" * 40)
        print(f"  案例名称:     {summary['case_name']}")
        print(f"  项目名称:     {summary['project_name']}")
        print(f"  基准容量:     {summary['baseMVA']} MVA")
        print(f"  节点数量:     {summary['bus_count']}")
        print(f"  发电机数量:   {summary['gen_count']}")
        print(f"  支路数量:     {summary['branch_count']}")
        print(f"  平衡节点:     {summary['slack_bus']}")
        print(f"  PV节点数:     {summary['pv_buses']}")
        print(f"  PQ节点数:     {summary['pq_buses']}")
        print(f"  总负荷:       {summary['total_load_MW']:.2f} MW / {summary['total_load_MVAr']:.2f} MVAr")
        print(f"  总发电:       {summary['total_generation_MW']:.2f} MW")

        # 保存文件
        os.makedirs(os.path.dirname(output_file), exist_ok=True)
        savecase(mpc, output_file)
        print(f"\n[OK] 成功保存到: {output_file}")

        # 显示部分节点信息
        print("\n" + "-" * 40)
        print("前5个节点:")
        print("-" * 40)
        for i, bus in enumerate(mpc.buses[:5]):
            type_str = {1: 'PQ', 2: 'PV', 3: 'Slack'}[bus.type]
            print(f"  {i+1}. {bus.name:10s} {bus.baseKV:6.1f}kV [{type_str}] "
                  f"Pd={bus.Pd:.1f}MW, Vm={bus.Vm:.4f}pu")

        # 显示支路信息
        print("\n" + "-" * 40)
        print("前5条支路:")
        print("-" * 40)
        for i, branch in enumerate(mpc.branches[:5]):
            type_str = 'T' if branch.ratio != 0 else 'L'
            print(f"  {i+1}. {branch.fbus:3d} -> {branch.tbus:3d} [{type_str}] "
                  f"r={branch.r:.6f}, x={branch.x:.6f}")

        return True

    except Exception as e:
        import traceback
        print(f"\n错误: {e}")
        traceback.print_exc()
        return False


def test_bpa_reader():
    """测试BPA文件读取器"""
    from bpa2matpower.parser.reader import BPAReader

    input_file = os.path.join(os.path.dirname(__file__), '..', 'data', 'ieee30.dat')

    print("\n" + "=" * 60)
    print("测试BPA文件读取器")
    print("=" * 60)

    reader = BPAReader(input_file)
    lines = reader.read()

    print(f"读取行数: {len(lines)}")
    print(f"案例ID: {reader.case_id}")
    print(f"项目名: {reader.project_name}")
    print(f"基准容量: {reader.base_mva} MVA")

    # 统计各类卡片
    bus_cards = reader.get_card_lines('B')
    line_cards = reader.get_card_lines('L')
    trans_cards = reader.get_card_lines('T')

    print(f"\n卡片统计:")
    print(f"  节点卡(B): {len(bus_cards)}")
    print(f"  线路卡(L): {len(line_cards)}")
    print(f"  变压器卡(T): {len(trans_cards)}")

    # 显示前几个节点卡
    print("\n前3个节点卡:")
    for idx, line in bus_cards[:3]:
        print(f"  {line[:70]}...")

    return True


if __name__ == '__main__':
    # 测试读取器
    test_bpa_reader()

    # 测试完整转换
    success = test_ieee30()

    if success:
        print("\n" + "=" * 60)
        print("测试通过!")
        print("=" * 60)
    else:
        print("\n测试失败!")
        sys.exit(1)