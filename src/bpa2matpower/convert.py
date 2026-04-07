# -*- coding: utf-8 -*-
"""
BPA转MATPOWER主转换模块

提供简单的API接口进行转换
"""

import sys
from pathlib import Path
from typing import Optional, Tuple, Callable
from dataclasses import dataclass

from .parser.reader import BPAReader
from .parser.cards import CardParser
from .parser.streaming import StreamingParser, ProgressReporter, count_lines
from .exporter.matpower_writer import savecase
from .models.mpc import MATPOWERCase
from .validator.connectivity import check_connectivity, ConnectivityResult
from .validator.ranges import check_parameter_ranges, RangeCheckResult
from .report import generate_report, ConversionReport


@dataclass
class ConversionResult:
    """转换结果"""
    mpc: MATPOWERCase
    report: ConversionReport
    connectivity: ConnectivityResult
    parameters: RangeCheckResult


class ConversionError(Exception):
    """转换错误"""
    pass


class ValidationError(Exception):
    """校验错误"""
    pass


def convert(filepath: str, base_mva: Optional[float] = None,
           validate: bool = True, show_progress: bool = False) -> MATPOWERCase:
    """
    将BPA格式文件转换为MATPOWER Case

    Args:
        filepath: BPA数据文件路径 (.dat)
        base_mva: 可选的基准容量覆盖值
        validate: 是否执行数据校验
        show_progress: 是否显示进度

    Returns:
        MATPOWERCase对象

    Raises:
        FileNotFoundError: 文件不存在
        ConversionError: 转换过程出错

    Example:
        >>> mpc = convert('ieee30.dat')
        >>> print(mpc.summary())
    """
    # 检查文件存在
    path = Path(filepath)
    if not path.exists():
        raise FileNotFoundError(f"BPA文件不存在: {filepath}")

    # 读取BPA文件
    try:
        reader = BPAReader(filepath)
        lines = reader.read()
    except UnicodeDecodeError as e:
        raise ConversionError(f"文件编码错误，请检查是否为GBK编码: {e}")
    except Exception as e:
        raise ConversionError(f"读取文件失败: {e}")

    # 使用文件中的baseMVA或覆盖值
    if base_mva is not None:
        reader.base_mva = base_mva

    # 解析卡片（支持进度显示）
    try:
        parser = CardParser(reader.base_mva)

        if show_progress:
            reporter = ProgressReporter(len(lines), report_interval=max(1, len(lines) // 20))
            # 分阶段解析，显示进度
            print("解析节点卡...")
            for i, line in enumerate(lines):
                card_type = parser._identify_card_type(line)
                if card_type.startswith('B'):
                    parser._parse_bus_card(line)
                if i % reporter.report_interval == 0:
                    reporter.print_progress(i, "节点卡: ")
            reporter.finish(f"节点卡解析完成，共{len(parser.buses)}个节点")

            reporter = ProgressReporter(len(lines), report_interval=max(1, len(lines) // 20))
            print("解析支路卡...")
            for i, line in enumerate(lines):
                card_type = parser._identify_card_type(line)
                if card_type == 'L':
                    parser._parse_line_card(line)
                elif card_type == 'T':
                    parser._parse_transformer_card(line)
                elif card_type == 'E':
                    parser._parse_shunt_card(line)
                if i % reporter.report_interval == 0:
                    reporter.print_progress(i, "支路卡: ")
            reporter.finish(f"支路卡解析完成，共{len(parser.branches)}条支路")

            # 解析+A卡和P卡
            for line in lines:
                if parser._identify_card_type(line) == '+A':
                    parser._parse_add_card(line)
            for line in lines:
                card_type = parser._identify_card_type(line)
                if card_type.startswith('P'):
                    parser._parse_modify_card(line)
                    parser._apply_modifications()

            mpc = MATPOWERCase(
                baseMVA=parser.base_mva,
                buses=parser.buses,
                generators=parser.generators,
                branches=parser.branches,
                bus_names=parser.bus_names,
            )
            mpc.dc_lines = list(parser.dc_lines)
            mpc.r_cards = list(parser.r_cards)
            mpc.line_plus_cards = list(parser.line_plus_cards)
            mpc.dc_bus_cards = list(parser.dc_bus_cards)
        else:
            mpc = parser.parse_all(lines)

    except Exception as e:
        raise ConversionError(f"解析BPA数据失败: {e}")

    # 设置元数据
    mpc.case_name = reader.case_id
    mpc.project_name = reader.project_name

    # 校验（可选）
    if validate:
        connectivity_result = _validate_connectivity(mpc)
        range_result = _validate_parameters(mpc)

        # 检查严重错误
        if not connectivity_result.is_connected:
            # 允许但不推荐
            pass
        if not range_result.is_valid:
            raise ValidationError(f"参数校验失败: {'; '.join(range_result.errors)}")

    return mpc


def convert_with_report(filepath: str, output_file: str,
                        base_mva: Optional[float] = None) -> ConversionResult:
    """
    转换BPA文件并生成详细报告

    Args:
        filepath: 输入BPA文件路径
        output_file: 输出MATPOWER文件路径
        base_mva: 可选的基准容量覆盖值

    Returns:
        ConversionResult对象（包含mpc、report、校验结果）
    """
    # 检查文件存在
    path = Path(filepath)
    if not path.exists():
        raise FileNotFoundError(f"BPA文件不存在: {filepath}")

    # 读取并解析
    reader = BPAReader(filepath)
    lines = reader.read()

    if base_mva is not None:
        reader.base_mva = base_mva

    parser = CardParser(reader.base_mva)
    mpc = parser.parse_all(lines)
    mpc.case_name = reader.case_id
    mpc.project_name = reader.project_name

    # 校验
    connectivity_result = _validate_connectivity(mpc)
    range_result = _validate_parameters(mpc)

    # 生成报告
    report = generate_report(
        input_file=filepath,
        output_file=output_file,
        buses=mpc.buses,
        generators=mpc.generators,
        branches=mpc.branches,
        connectivity_result=connectivity_result,
        range_result=range_result
    )

    return ConversionResult(
        mpc=mpc,
        report=report,
        connectivity=connectivity_result,
        parameters=range_result
    )


def _validate_connectivity(mpc: MATPOWERCase) -> ConnectivityResult:
    """校验连通性"""
    buses = [b.bus_i for b in mpc.buses]
    branches = [(br.fbus, br.tbus) for br in mpc.branches]
    return check_connectivity(buses, branches)


def _validate_parameters(mpc: MATPOWERCase) -> RangeCheckResult:
    """校验参数范围"""
    return check_parameter_ranges(mpc.buses, mpc.branches, mpc.generators)


def convert_and_save(input_file: str, output_file: str,
                     base_mva: Optional[float] = None,
                     include_bus_names: bool = True,
                     generate_report_file: bool = False) -> MATPOWERCase:
    """
    转换BPA文件并保存为MATPOWER格式

    Args:
        input_file: 输入BPA文件路径
        output_file: 输出MATPOWER文件路径
        base_mva: 可选的基准容量覆盖值
        include_bus_names: 是否包含节点名称
        generate_report_file: 是否生成报告文件

    Returns:
        MATPOWERCase对象

    Example:
        >>> mpc = convert_and_save('ieee30.dat', 'case30.m')
    """
    mpc = convert(input_file, base_mva)
    savecase(mpc, output_file, include_bus_names)

    # 可选：生成报告文件
    if generate_report_file:
        report_file = str(Path(output_file).with_suffix('.report.txt'))
        result = convert_with_report(input_file, output_file, base_mva)
        with open(report_file, 'w', encoding='utf-8') as f:
            f.write(result.report.to_string())

    return mpc


def main():
    """命令行入口"""
    import argparse
    import sys

    parser = argparse.ArgumentParser(
        description='Convert BPA power flow data to MATPOWER case format'
    )
    parser.add_argument('input', help='Input BPA file (.dat)')
    parser.add_argument('-o', '--output', help='Output MATPOWER file (.m)')
    parser.add_argument('--base-mva', type=float, help='Override base MVA')
    parser.add_argument('--no-bus-names', action='store_true',
                        help='Exclude bus names from output')
    parser.add_argument('--report', action='store_true',
                        help='Generate conversion report')
    parser.add_argument('--validate', action='store_true', default=True,
                        help='Validate data after conversion (default: True)')
    parser.add_argument('--no-validate', action='store_true',
                        help='Skip data validation')

    args = parser.parse_args()

    # 确定输出文件名
    if args.output:
        output_file = args.output
    else:
        input_path = Path(args.input)
        output_file = str(input_path.with_suffix('.m'))

    # 执行转换
    try:
        if args.report:
            result = convert_with_report(args.input, output_file, args.base_mva)
            mpc = result.mpc
            print(result.report.to_string())
        else:
            mpc = convert(
                args.input,
                args.base_mva,
                validate=not args.no_validate
            )
            savecase(mpc, output_file, not args.no_bus_names)

            # 打印摘要
            summary = mpc.summary()
            print(f"\nConversion successful!")
            print(f"  Input:  {args.input}")
            print(f"  Output: {output_file}")
            print(f"\nSystem Summary:")
            print(f"  Buses:       {summary['bus_count']}")
            print(f"  Generators:  {summary['gen_count']}")
            print(f"  Branches:    {summary['branch_count']}")
            print(f"  Total Load:  {summary['total_load_MW']:.2f} MW")
            print(f"  Total Gen:   {summary['total_generation_MW']:.2f} MW")

    except FileNotFoundError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
    except (ConversionError, ValidationError) as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == '__main__':
    main()
