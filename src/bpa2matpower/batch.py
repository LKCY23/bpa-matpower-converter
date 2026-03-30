# -*- coding: utf-8 -*-
"""
批量转换模块

支持多文件批量转换
"""

import os
import time
from pathlib import Path
from typing import List, Optional, Callable, Dict, Any
from dataclasses import dataclass
from concurrent.futures import ThreadPoolExecutor, as_completed

from .convert import convert, savecase
from .report import generate_report, ConversionReport


@dataclass
class BatchResult:
    """批量转换结果"""
    input_file: str
    output_file: str
    success: bool
    error_message: str = ""
    duration: float = 0.0
    report: ConversionReport = None


@dataclass
class BatchSummary:
    """批量转换汇总"""
    total_files: int
    success_count: int
    fail_count: int
    total_duration: float
    results: List[BatchResult]

    def print_summary(self):
        """打印汇总信息"""
        print("\n" + "=" * 60)
        print("批量转换汇总")
        print("=" * 60)
        print(f"总文件数: {self.total_files}")
        print(f"成功: {self.success_count}")
        print(f"失败: {self.fail_count}")
        print(f"总耗时: {self.total_duration:.2f} 秒")

        if self.fail_count > 0:
            print("\n失败文件:")
            for r in self.results:
                if not r.success:
                    print(f"  - {r.input_file}: {r.error_message}")

        print("=" * 60)


def batch_convert(input_files: List[str], output_dir: str,
                  base_mva: Optional[float] = None,
                  parallel: bool = False,
                  max_workers: int = 4,
                  progress_callback: Optional[Callable[[int, int, str], None]] = None) -> BatchSummary:
    """批量转换BPA文件

    Args:
        input_files: 输入文件路径列表
        output_dir: 输出目录
        base_mva: 可选的基准容量覆盖值
        parallel: 是否并行处理
        max_workers: 并行工作线程数
        progress_callback: 进度回调函数，参数为(当前索引, 总数, 文件名)

    Returns:
        BatchSummary对象
    """
    start_time = time.time()

    # 确保输出目录存在
    os.makedirs(output_dir, exist_ok=True)

    results = []

    if parallel:
        # 并行处理
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = {}
            for i, input_file in enumerate(input_files):
                output_file = _get_output_path(input_file, output_dir)
                future = executor.submit(
                    _convert_single,
                    input_file,
                    output_file,
                    base_mva
                )
                futures[future] = (i, input_file)

            for future in as_completed(futures):
                i, input_file = futures[future]
                try:
                    result = future.result()
                    results.append(result)
                except Exception as e:
                    results.append(BatchResult(
                        input_file=input_file,
                        output_file=_get_output_path(input_file, output_dir),
                        success=False,
                        error_message=str(e)
                    ))

                if progress_callback:
                    progress_callback(len(results), len(input_files), input_file)
    else:
        # 串行处理
        for i, input_file in enumerate(input_files):
            output_file = _get_output_path(input_file, output_dir)

            if progress_callback:
                progress_callback(i, len(input_files), input_file)

            result = _convert_single(input_file, output_file, base_mva)
            results.append(result)

    total_duration = time.time() - start_time
    success_count = sum(1 for r in results if r.success)

    return BatchSummary(
        total_files=len(input_files),
        success_count=success_count,
        fail_count=len(input_files) - success_count,
        total_duration=total_duration,
        results=results
    )


def _convert_single(input_file: str, output_file: str,
                    base_mva: Optional[float] = None) -> BatchResult:
    """转换单个文件"""
    start_time = time.time()

    try:
        mpc = convert(input_file, base_mva, validate=False)
        savecase(mpc, output_file)

        duration = time.time() - start_time

        return BatchResult(
            input_file=input_file,
            output_file=output_file,
            success=True,
            duration=duration
        )

    except Exception as e:
        duration = time.time() - start_time
        return BatchResult(
            input_file=input_file,
            output_file=output_file,
            success=False,
            error_message=str(e),
            duration=duration
        )


def _get_output_path(input_file: str, output_dir: str) -> str:
    """获取输出文件路径"""
    input_path = Path(input_file)
    output_path = Path(output_dir) / input_path.with_suffix('.m').name
    return str(output_path)


def find_bpa_files(directory: str, recursive: bool = True) -> List[str]:
    """查找目录中的BPA文件

    Args:
        directory: 目录路径
        recursive: 是否递归搜索子目录

    Returns:
        BPA文件路径列表
    """
    directory = Path(directory)
    patterns = ['*.dat', '*.DAT']

    files = []
    for pattern in patterns:
        if recursive:
            files.extend(directory.rglob(pattern))
        else:
            files.extend(directory.glob(pattern))

    return [str(f) for f in sorted(files)]