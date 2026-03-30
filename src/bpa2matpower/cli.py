# -*- coding: utf-8 -*-
"""
命令行接口

提供bpa2mpc和mpc2bpa命令行工具
"""

import argparse
import sys
from pathlib import Path
from typing import Optional


def create_bpa2mpc_parser() -> argparse.ArgumentParser:
    """创建bpa2mpc命令行解析器"""
    parser = argparse.ArgumentParser(
        prog='bpa2mpc',
        description='Convert BPA power flow data to MATPOWER case format',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='''
Examples:
  bpa2mpc input.dat -o case.m           # Basic conversion
  bpa2mpc input.dat -o case.m --report  # With report
  bpa2mpc *.dat -o output/              # Batch conversion
  bpa2mpc input.dat --validate          # Validate only
        '''
    )

    parser.add_argument('input', nargs='+', help='Input BPA file(s) (.dat)')
    parser.add_argument('-o', '--output', help='Output MATPOWER file or directory')
    parser.add_argument('--base-mva', type=float, help='Override base MVA')
    parser.add_argument('--no-bus-names', action='store_true',
                        help='Exclude bus names from output')
    parser.add_argument('--report', action='store_true',
                        help='Generate conversion report')
    parser.add_argument('--validate', action='store_true',
                        help='Validate data only (no output file)')
    parser.add_argument('--no-validate', action='store_true',
                        help='Skip data validation')
    parser.add_argument('--progress', action='store_true',
                        help='Show progress for large files')
    parser.add_argument('--parallel', action='store_true',
                        help='Enable parallel processing for batch conversion')
    parser.add_argument('--workers', type=int, default=4,
                        help='Number of parallel workers (default: 4)')
    parser.add_argument('-v', '--verbose', action='store_true',
                        help='Verbose output')
    parser.add_argument('--version', action='version', version='%(prog)s 0.1.0')

    return parser


def create_mpc2bpa_parser() -> argparse.ArgumentParser:
    """创建mpc2bpa命令行解析器"""
    parser = argparse.ArgumentParser(
        prog='mpc2bpa',
        description='Convert MATPOWER case file to BPA format',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='''
Examples:
  mpc2bpa case30.m -o ieee30.dat        # Basic conversion
  mpc2bpa case118.m -o ieee118.dat      # Convert IEEE118
  mpc2bpa case.m --encoding gbk         # Specify encoding
        '''
    )

    parser.add_argument('input', help='Input MATPOWER file (.m)')
    parser.add_argument('-o', '--output', help='Output BPA file (.dat)')
    parser.add_argument('--encoding', default='utf-8',
                        help='Output file encoding (default: utf-8)')
    parser.add_argument('--base-mva', type=float, help='Override base MVA')
    parser.add_argument('-v', '--verbose', action='store_true',
                        help='Print conversion summary')
    parser.add_argument('--version', action='version', version='%(prog)s 0.1.0')

    return parser


def bpa2mpc_main(args: Optional[list] = None):
    """bpa2mpc命令行入口"""
    parser = create_bpa2mpc_parser()
    opts = parser.parse_args(args)

    # 动态导入
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from bpa2matpower import (
        convert, convert_and_save, convert_with_report,
        savecase, batch_convert, find_bpa_files
    )

    input_files = opts.input

    # 处理通配符和目录
    expanded_files = []
    for f in input_files:
        path = Path(f)
        if path.is_dir():
            expanded_files.extend(find_bpa_files(str(path)))
        elif '*' in f:
            expanded_files.extend([str(p) for p in Path().glob(f)])
        else:
            expanded_files.append(f)

    if not expanded_files:
        print("Error: No input files found", file=sys.stderr)
        sys.exit(1)

    # 单文件处理
    if len(expanded_files) == 1:
        input_file = expanded_files[0]

        if opts.output:
            output_file = opts.output
        else:
            output_file = str(Path(input_file).with_suffix('.m'))

        try:
            if opts.validate:
                # 仅验证
                from bpa2matpower import convert_with_report
                result = convert_with_report(input_file, output_file, opts.base_mva)
                print(result.report.to_string())
                if not result.connectivity.is_connected:
                    print("Warning: Network is not fully connected")
                if not result.parameters.is_valid:
                    print("Validation failed")
                    sys.exit(1)

            elif opts.report:
                result = convert_with_report(input_file, output_file, opts.base_mva)
                savecase(result.mpc, output_file, not opts.no_bus_names)
                print(result.report.to_string())

            else:
                mpc = convert(
                    input_file,
                    opts.base_mva,
                    validate=not opts.no_validate,
                    show_progress=opts.progress
                )
                savecase(mpc, output_file, not opts.no_bus_names)

                if opts.verbose:
                    summary = mpc.summary()
                    print(f"\nConversion successful!")
                    print(f"  Input:  {input_file}")
                    print(f"  Output: {output_file}")
                    print(f"  Buses:  {summary['bus_count']}")
                    print(f"  Gens:   {summary['gen_count']}")
                    print(f"  Branches: {summary['branch_count']}")
                    print(f"  Load:   {summary['total_load_MW']:.2f} MW")

        except FileNotFoundError as e:
            print(f"Error: {e}", file=sys.stderr)
            sys.exit(1)
        except Exception as e:
            print(f"Error: {e}", file=sys.stderr)
            sys.exit(1)

    else:
        # 批量处理
        output_dir = opts.output or 'output'

        def progress_cb(cur, total, name):
            if opts.verbose:
                print(f"  [{cur+1}/{total}] {Path(name).name}")

        summary = batch_convert(
            expanded_files,
            output_dir,
            opts.base_mva,
            parallel=opts.parallel,
            max_workers=opts.workers,
            progress_callback=progress_cb if opts.verbose else None
        )
        summary.print_summary()

        if summary.fail_count > 0:
            sys.exit(1)


def mpc2bpa_main(args: Optional[list] = None):
    """mpc2bpa命令行入口"""
    parser = create_mpc2bpa_parser()
    opts = parser.parse_args(args)

    # 动态导入
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from matpower2bpa import convert_file, savebpa

    input_file = opts.input

    if opts.output:
        output_file = opts.output
    else:
        output_file = str(Path(input_file).with_suffix('.dat'))

    try:
        case = convert_file(input_file)
        savebpa(case, output_file, opts.encoding)

        if opts.verbose:
            print(f"\nConversion successful!")
            print(f"  Input:  {input_file}")
            print(f"  Output: {output_file}")
            print(f"  Buses:  {len(case.buses)}")
            print(f"  Branches: {len(case.branches)}")

    except FileNotFoundError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == '__main__':
    bpa2mpc_main()