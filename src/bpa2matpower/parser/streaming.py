# -*- coding: utf-8 -*-
"""
流式解析器

支持大文件的流式解析，避免全量加载内存
"""

import sys
from typing import Iterator, Optional, List, Callable
from pathlib import Path


class StreamingParser:
    """流式BPA文件解析器

    逐行读取大文件，避免内存溢出。
    支持进度回调。
    """

    def __init__(self, filepath: str, encoding: str = 'gbk'):
        """初始化流式解析器

        Args:
            filepath: BPA文件路径
            encoding: 文件编码，默认GBK
        """
        self.filepath = filepath
        self.encoding = encoding
        self.file_size = Path(filepath).stat().st_size if Path(filepath).exists() else 0
        self.bytes_read = 0
        self.line_count = 0

    def iter_lines(self, progress_callback: Optional[Callable[[float], None]] = None) -> Iterator[str]:
        """迭代文件行

        Args:
            progress_callback: 进度回调函数，参数为0.0-1.0的进度值

        Yields:
            每行文本（已去除换行符）
        """
        self.bytes_read = 0
        self.line_count = 0

        with open(self.filepath, 'r', encoding=self.encoding, errors='replace') as f:
            for line in f:
                self.bytes_read += len(line.encode(self.encoding, errors='replace'))
                self.line_count += 1

                # 去除换行符
                line = line.rstrip('\n\r')

                # 进度回调
                if progress_callback and self.file_size > 0:
                    progress = min(1.0, self.bytes_read / self.file_size)
                    progress_callback(progress)

                yield line

    def parse_streaming(self, progress_callback: Optional[Callable[[float, int], None]] = None):
        """流式解析（返回生成器）

        Args:
            progress_callback: 进度回调函数，参数为(进度, 行号)

        Yields:
            (card_type, line) 元组
        """
        for line in self.iter_lines():
            if not line or line.startswith('(') or line.startswith('/') or line.startswith('.'):
                continue

            # 识别卡片类型
            card_type = self._identify_card_type(line)
            if card_type:
                yield card_type, line

    @staticmethod
    def _identify_card_type(line: str) -> str:
        """识别卡片类型"""
        if len(line) < 2:
            return ""

        first, second = line[0], line[1] if len(line) > 1 else ' '

        if first == 'B':
            if second in 'SDQMTEVCFJ':
                return 'B' + second
            return 'B'
        if first == 'L':
            return 'L'
        if first == 'T':
            return 'T'
        if first == 'E':
            return 'E'
        if first == '+' and second == 'A':
            return '+A'
        if first == 'P':
            return 'P' + second if second in 'AZ' else 'P'
        return ""


class ProgressReporter:
    """进度报告器

    用于显示解析进度
    """

    def __init__(self, total_size: int, report_interval: int = 1000):
        """初始化进度报告器

        Args:
            total_size: 总大小（字节数或行数）
            report_interval: 报告间隔（行数）
        """
        self.total_size = total_size
        self.report_interval = report_interval
        self.current = 0
        self.last_reported = 0

    def update(self, current: int, message: str = "") -> bool:
        """更新进度

        Args:
            current: 当前进度值
            message: 附加消息

        Returns:
            是否需要报告（达到间隔）
        """
        self.current = current
        if current - self.last_reported >= self.report_interval:
            self.last_reported = current
            return True
        return False

    def get_progress_string(self, current: int = None) -> str:
        """获取进度字符串

        Args:
            current: 当前进度值（可选，默认使用self.current）

        Returns:
            进度字符串，如"[=====>    ] 50%"
        """
        if current is None:
            current = self.current

        if self.total_size <= 0:
            return f"已处理 {current} 行"

        percent = min(100, int(100 * current / self.total_size))
        bar_width = 20
        filled = int(bar_width * current / self.total_size)
        bar = '=' * filled + '>' + ' ' * (bar_width - filled - 1)

        return f"[{bar}] {percent:3d}% ({current}/{self.total_size})"

    def print_progress(self, current: int = None, prefix: str = ""):
        """打印进度（单行更新）

        Args:
            current: 当前进度值
            prefix: 前缀文本
        """
        progress_str = self.get_progress_string(current)
        message = f"\r{prefix}{progress_str}" if prefix else f"\r{progress_str}"
        sys.stdout.write(message)
        sys.stdout.flush()

    def finish(self, message: str = "完成"):
        """完成进度显示

        Args:
            message: 完成消息
        """
        sys.stdout.write(f"\r{message}" + " " * 30 + "\n")
        sys.stdout.flush()


def count_lines(filepath: str, encoding: str = 'gbk') -> int:
    """快速统计文件行数

    Args:
        filepath: 文件路径
        encoding: 文件编码

    Returns:
        行数
    """
    count = 0
    with open(filepath, 'r', encoding=encoding, errors='replace') as f:
        for _ in f:
            count += 1
    return count