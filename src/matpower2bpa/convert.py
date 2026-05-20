"""
MATPOWER to BPA conversion module.

Main conversion functions and CLI entry point.
"""

import argparse
import sys
from typing import Optional

from .parser.mpc_reader import MpcReader, read_mpc
from .models.bpa_case import BpaCase, BpaBus, BpaBranch
from .exporter.bpa_writer import write_bpa


def convert(mpc_data: dict) -> BpaCase:
    """将MATPOWER数据转换为BPA格式

    Args:
        mpc_data: MATPOWER数据字典（来自MpcReader.parse()）

    Returns:
        BpaCase对象
    """
    reader = MpcReader()
    reader.version = mpc_data.get('version', '2')
    reader.base_mva = mpc_data.get('base_mva', 100.0)
    reader.case_id = mpc_data.get('case_id', 'CASE')
    reader.bus = mpc_data.get('bus')
    reader.gen = mpc_data.get('gen')
    reader.branch = mpc_data.get('branch')
    reader.bus_name = mpc_data.get('bus_name', [])

    return _convert_from_reader(reader)


def convert_file(filepath: str) -> BpaCase:
    """从MATPOWER文件读取并转换为BPA格式

    Args:
        filepath: MATPOWER .m文件路径

    Returns:
        BpaCase对象
    """
    reader = MpcReader()
    mpc_data = reader.parse(filepath)
    return _convert_from_reader(reader)


def _convert_from_reader(reader: MpcReader) -> BpaCase:
    """从MpcReader对象转换为BpaCase

    Args:
        reader: 已解析的MpcReader对象

    Returns:
        BpaCase对象
    """
    # 获取数据
    bus_data = reader.get_bus_data()
    gen_data = reader.get_gen_data()
    branch_data = reader.get_branch_data()

    # 创建BPA Case
    case = BpaCase(
        case_id=reader.case_id,
        project=f'{reader.case_id}_CONVERTED',
        base_mva=reader.base_mva,
        buses=[],
        branches=[],
    )

    # 转换节点 (V7: BL策略 + 最优乘子组合)
    # BL节点: 每个area选最大Pmax发电机作为BL(改进牛顿临时Vθ)
    area_best_gen = {}
    for bus_i, data in bus_data.items():
        if bus_i in gen_data and data['type'] != 4:
            gen = gen_data[bus_i]
            area = data['area']
            if area not in area_best_gen or gen['pmax'] > area_best_gen[area][1]:
                area_best_gen[area] = (bus_i, gen['pmax'])

    slack_bus_i = None
    for bus_i, data in bus_data.items():
        if data['type'] == 3:
            slack_bus_i = bus_i
            break
    slack_area = bus_data[slack_bus_i]['area']

    bl_buses = set()
    for area, (bus_i, pmax) in area_best_gen.items():
        if area != slack_area and bus_i != slack_bus_i:
            bl_buses.add(bus_i)

    first_slack = True
    for bus_i, data in bus_data.items():
        if bus_i in gen_data:
            gen = gen_data[bus_i]
            if data['type'] == 3:  # Slack
                if first_slack:
                    bus_type = 'BS'
                    first_slack = False
                else:
                    bus_type = 'BQ'
            elif bus_i in bl_buses:
                bus_type = 'BL'
                # BL节点在改进牛顿阶段需要上调空间,Pmax >= Pg * 1.1
                if gen['pmax'] < gen['pg'] * 1.1:
                    gen['pmax'] = gen['pg'] * 1.1
            else:
                bus_type = 'BQ'
                # 放宽Qmax: 确保无功裕度 >= Pmax * 0.4
                qmax_floor = gen['pmax'] * 0.4
                if gen['qmax'] < qmax_floor:
                    gen['qmax'] = qmax_floor
                qmin_floor = -gen['pmax'] * 0.4
                if gen['qmin'] > qmin_floor:
                    gen['qmin'] = qmin_floor

            bus = BpaBus(
                name=_generate_bus_name(bus_i, reader.bus_name),
                base_kv=data['base_kv'],
                zone=f"{data['zone']:02d}",
                pd=data['pd'],
                qd=data['qd'],
                gs=data['gs'],
                bs=data['bs'],
                bus_type=bus_type,
                pg=gen['pg'],
                qg=gen['qg'],
                qmax=gen['qmax'],
                qmin=gen['qmin'],
                vset=gen['vg'],
                pmax=gen['pmax'],
                pmin=gen['pmin'],
                status=data['type'] != 4,  # type=4是隔离节点
                bus_i=bus_i,
            )
        else:
            # PQ节点
            bus = BpaBus(
                name=_generate_bus_name(bus_i, reader.bus_name),
                base_kv=data['base_kv'],
                zone=f"{data['zone']:02d}",
                pd=data['pd'],
                qd=data['qd'],
                gs=data['gs'],
                bs=data['bs'],
                bus_type='B',
                status=data['type'] != 4,
                bus_i=bus_i,
            )

        case.buses.append(bus)

    # 按节点编号排序
    case.buses.sort(key=lambda b: b.bus_i)

    # 转换支路
    for i, data in enumerate(branch_data):
        fbus_i = data['fbus']
        tbus_i = data['tbus']

        # 获取电压等级
        from_kv = bus_data.get(fbus_i, {}).get('base_kv', 138.0)
        to_kv = bus_data.get(tbus_i, {}).get('base_kv', 138.0)

        # 判断是否为变压器
        tap = data['tap'] if data['tap'] != 0 else 1.0
        is_transformer = _is_transformer(tap, from_kv, to_kv)

        branch = BpaBranch(
            from_bus=_generate_bus_name(fbus_i, reader.bus_name),
            to_bus=_generate_bus_name(tbus_i, reader.bus_name),
            from_kv=from_kv,
            to_kv=to_kv,
            r=data['r'],
            x=data['x'],
            b=data['b'],
            is_transformer=is_transformer,
            tap=tap,
            status=data['status'],
            from_bus_i=fbus_i,
            to_bus_i=tbus_i,
            rate_a=data['rate_a'],
            rate_b=data['rate_b'],
            rate_c=data['rate_c'],
        )

        case.branches.append(branch)

    return case


def _generate_bus_name(bus_i: int, bus_names: list = None) -> str:
    """生成BPA节点名（PSD-BPA 6.006 格式）

    BPA 6.006格式中节点名(A8, 列7-14)紧跟电压等级(F4.0, 列15-18)。
    如果节点名正好8字符，会与KV字段粘连无法解析。

    命名规则（确保 ≤7 字符，留至少1字符空格分隔KV）:
    - 1~9999:      BUS0001 ~ BUS9999  (7字符)
    - 10000~69999: B10000 ~ B69999     (6字符)
    - 70000+:      B070000 ~ B999999   (7字符)

    Returns:
        ≤7字符节点名
    """
    if bus_i <= 9999:
        return f'BUS{bus_i:04d}'       # BUS0001 = 7 chars
    elif bus_i <= 99999:
        return f'B{bus_i:05d}'         # B28494 = 6 chars
    else:
        return f'B{bus_i:06d}'[:7]     # B100000 = 7 chars


def _is_transformer(tap: float, from_kv: float, to_kv: float) -> bool:
    """判断支路是否为变压器

    Args:
        tap: 变比
        from_kv: 送端电压等级
        to_kv: 受端电压等级

    Returns:
        True if transformer, False if line
    """
    # 条件1: 变比非1.0
    if abs(tap - 1.0) > 0.001:
        return True

    # 条件2: 两端电压等级不同（容差1kV）
    if abs(from_kv - to_kv) > 1.0:
        return True

    return False


def savebpa(case: BpaCase, filepath: str, encoding: str = 'utf-8'):
    """保存BPA格式文件

    Args:
        case: BPA算例对象
        filepath: 输出文件路径
        encoding: 文件编码
    """
    write_bpa(case, filepath, encoding)


def main():
    """命令行入口点"""
    parser = argparse.ArgumentParser(
        description='Convert MATPOWER case file to BPA format',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='''
Examples:
  mpc2bpa case30.m -o ieee30.dat
  mpc2bpa case118.m -o ieee118.dat --encoding gbk
        '''
    )

    parser.add_argument('input', help='Input MATPOWER .m file')
    parser.add_argument('-o', '--output', help='Output BPA .dat file')
    parser.add_argument('--encoding', default='utf-8',
                        help='Output file encoding (default: utf-8)')
    parser.add_argument('-v', '--verbose', action='store_true',
                        help='Print conversion summary')

    args = parser.parse_args()

    # 转换
    try:
        case = convert_file(args.input)
    except Exception as e:
        print(f"Error reading input file: {e}", file=sys.stderr)
        sys.exit(1)

    # 输出
    if args.output:
        try:
            savebpa(case, args.output, args.encoding)
            print(f"Output written to: {args.output}")
        except Exception as e:
            print(f"Error writing output file: {e}", file=sys.stderr)
            sys.exit(1)
    else:
        # 输出到stdout
        from .exporter.bpa_writer import BpaWriter
        import io
        output = io.StringIO()
        writer = BpaWriter()
        # 临时重定向
        old_write = writer.write
        writer.write = lambda c, f: output.write(f)
        # 直接生成内容
        output.write(f'(POWERFLOW,CASEID={case.case_id},PROJECT={case.project})\n')
        output.write(f'/MVA_BASE={case.base_mva}\\\n')
        output.write('/RPT_SORT=ZONE\\\n')
        output.write(f'/NEW_BASE,FILE={case.case_id}.BSE\\\n\n')
        output.write('.节点数据\n')
        for bus in case.buses:
            output.write(writer._format_bus_card(bus) + '\n')
        output.write('\n.支路数据\n')
        for branch in case.branches:
            if branch.is_transformer:
                output.write(writer._format_transformer_card(branch) + '\n')
            else:
                output.write(writer._format_line_card(branch) + '\n')
        output.write('\n(END)\n')
        print(output.getvalue())

    # 详细信息
    if args.verbose:
        print("\n" + case.summary())


if __name__ == '__main__':
    main()