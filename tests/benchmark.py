# -*- coding: utf-8 -*-
"""
性能测试模块

测试BPA转换器的解析速度
"""

import time
import sys
from pathlib import Path
from typing import Dict, List, Tuple
from dataclasses import dataclass


@dataclass
class PerformanceResult:
    """性能测试结果"""
    file_name: str
    file_size_kb: float
    num_buses: int
    num_gens: int
    num_branches: int
    parse_time: float
    lines_per_second: float

    def to_dict(self) -> dict:
        return {
            'file': self.file_name,
            'size_kb': self.file_size_kb,
            'buses': self.num_buses,
            'gens': self.num_gens,
            'branches': self.num_branches,
            'time_s': self.parse_time,
            'lines/s': self.lines_per_second,
        }


def benchmark_file(filepath: str) -> PerformanceResult:
    """对单个文件进行性能测试

    Args:
        filepath: BPA文件路径

    Returns:
        PerformanceResult对象
    """
    # 动态导入以避免循环依赖
    sys.path.insert(0, str(Path(__file__).parent.parent.parent))
    from bpa2matpower import convert

    path = Path(filepath)
    file_size_kb = path.stat().st_size / 1024

    # 计时转换
    start_time = time.time()
    mpc = convert(filepath, validate=False)
    parse_time = time.time() - start_time

    # 估算行数（用于计算行/秒）
    with open(filepath, 'r', encoding='gbk', errors='replace') as f:
        line_count = sum(1 for _ in f)

    lines_per_second = line_count / parse_time if parse_time > 0 else 0

    return PerformanceResult(
        file_name=path.name,
        file_size_kb=file_size_kb,
        num_buses=len(mpc.buses),
        num_gens=len(mpc.generators),
        num_branches=len(mpc.branches),
        parse_time=parse_time,
        lines_per_second=lines_per_second,
    )


def run_benchmark(files: List[str]) -> List[PerformanceResult]:
    """运行多个文件的性能测试

    Args:
        files: 文件路径列表

    Returns:
        PerformanceResult列表
    """
    results = []

    print("=" * 70)
    print("BPA转换器性能测试")
    print("=" * 70)

    for filepath in files:
        if not Path(filepath).exists():
            print(f"跳过不存在的文件: {filepath}")
            continue

        print(f"\n测试: {Path(filepath).name}...")
        result = benchmark_file(filepath)
        results.append(result)

        print(f"  节点: {result.num_buses}")
        print(f"  发电机: {result.num_gens}")
        print(f"  支路: {result.num_branches}")
        print(f"  文件大小: {result.file_size_kb:.1f} KB")
        print(f"  解析时间: {result.parse_time:.3f} 秒")
        print(f"  处理速度: {result.lines_per_second:.0f} 行/秒")

    # 汇总
    print("\n" + "=" * 70)
    print("性能测试汇总")
    print("=" * 70)
    print(f"{'文件':<20} {'节点':>8} {'支路':>8} {'时间(s)':>10} {'速度':>12}")
    print("-" * 70)

    for r in results:
        print(f"{r.file_name:<20} {r.num_buses:>8} {r.num_branches:>8} "
              f"{r.parse_time:>10.3f} {r.lines_per_second:>10.0f} 行/s")

    print("=" * 70)

    return results


def check_performance_targets(results: List[PerformanceResult]) -> Dict[str, bool]:
    """检查是否达到性能目标

    性能目标：
    - IEEE30节点: <1秒
    - 500节点系统: <5秒
    - 5000节点系统: <30秒

    Args:
        results: 性能测试结果列表

    Returns:
        目标达成情况字典
    """
    targets = {
        'small (<500 nodes)': True,   # <1秒
        'medium (500-2000 nodes)': True,  # <5秒
        'large (>2000 nodes)': True,  # <30秒
    }

    for r in results:
        if r.num_buses < 500:
            if r.parse_time >= 1.0:
                targets['small (<500 nodes)'] = False
        elif r.num_buses < 2000:
            if r.parse_time >= 5.0:
                targets['medium (500-2000 nodes)'] = False
        else:
            if r.parse_time >= 30.0:
                targets['large (>2000 nodes)'] = False

    print("\n性能目标检查:")
    for target, achieved in targets.items():
        status = "PASS" if achieved else "FAIL"
        print(f"  {target}: {status}")

    return targets


if __name__ == '__main__':
    import argparse

    parser = argparse.ArgumentParser(description='BPA转换器性能测试')
    parser.add_argument('files', nargs='+', help='BPA文件路径')
    parser.add_argument('--check-targets', action='store_true',
                        help='检查是否达到性能目标')

    args = parser.parse_args()

    results = run_benchmark(args.files)

    if args.check_targets:
        check_performance_targets(results)