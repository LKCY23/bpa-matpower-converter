# -*- coding: utf-8 -*-
"""
BPA文件读取器

处理GBK编码、行预处理、中文节点名对齐
"""

import re
from typing import List, Tuple, Optional
from pathlib import Path


class BPAReader:
    """BPA数据文件读取器"""

    def __init__(self, filepath: str, encoding: str = 'gbk'):
        """
        初始化读取器

        Args:
            filepath: BPA数据文件路径
            encoding: 文件编码，默认GBK
        """
        self.filepath = Path(filepath)
        self.encoding = encoding
        self.lines: List[str] = []
        self.raw_lines: List[str] = []

        # 元数据
        self.case_id: str = ""
        self.project_name: str = ""
        self.base_mva: float = 100.0

    def read(self) -> List[str]:
        """
        读取并预处理BPA文件

        Returns:
            预处理后的行列表
        """
        # 读取原始文件
        with open(self.filepath, 'r', encoding=self.encoding, errors='replace') as f:
            self.raw_lines = f.readlines()

        # 预处理
        self.lines = self._preprocess(self.raw_lines)

        # 提取元数据
        self._extract_metadata()

        return self.lines

    def _preprocess(self, lines: List[str]) -> List[str]:
        """
        预处理行数据

        - 删除注释行（以.开头）
        - 删除空行
        - 处理中文节点名的列对齐
        - 识别并标记数据区
        """
        processed = []
        in_network_data = False

        for line in lines:
            original_line = line.rstrip('\n\r')

            # 跳过空行
            if not original_line.strip():
                continue

            # 跳过注释行（以.开头，但不是数据区的分隔线）
            if original_line.startswith('.'):
                # 检查是否是数据区分隔线
                if '节点数据' in original_line or '线路数据' in original_line or '变压器数据' in original_line:
                    in_network_data = True
                continue

            # 检测网络数据区开始
            if '/NETWORK_DATA' in original_line:
                in_network_data = True
                continue

            # 检测结束标记
            if '/SOLUTION' in original_line or original_line.strip() == '(END)':
                break

            # 跳过控制命令行（以/开头）
            if original_line.startswith('/'):
                # 提取基准容量
                if '/MVA_BASE' in original_line:
                    self._parse_mva_base(original_line)
                continue

            # 跳过头部标识
            if original_line.startswith('(POWERFLOW'):
                continue

            # 处理中文节点名的对齐问题
            processed_line = original_line

            processed.append(processed_line)

        return processed

    def _adjust_chinese_bus_name(self, line: str) -> str:
        """
        调整中文节点名的列对齐

        BPA格式中，1个中文字符占2个字节，但Python字符串中占1个字符位置。
        需要根据中文字符数量调整后续列的位置。

        Args:
            line: 原始行

        Returns:
            调整后的行
        """
        if len(line) < 15:
            return line

        if line[0] in ('L', 'T', 'E', 'R'):
            return self._adjust_branch_line(line)

        # 检查是否是节点卡(B开头)
        if line[0] != 'B':
            return line

        # 检查是否是支路卡(L/T开头)
        if line[0] in ('L', 'T', 'E', 'R'):
            # 支路卡的节点名在位置7-14和20-27
            return self._adjust_branch_line(line)

        # 节点名在位置6-13 (0-indexed: 6:14)
        bus_name_section = line[6:14] if len(line) >= 14 else line[6:]

        # 计算中文字符数
        chinese_count = self._count_chinese_chars(bus_name_section)

        if chinese_count > 0:
            # 需要在节点名后补充空格
            # 原始: 位置6-14是节点名，15开始是电压等级
            # BPA: 节点名8字节，中文占2字节/个
            # 调整: 在位置14后插入chinese_count个空格
            adjusted = line[:14] + ' ' * chinese_count + line[14:]
            return adjusted

        return line

    def _adjust_branch_line(self, line: str) -> str:
        """调整支路卡的中文节点名"""
        if len(line) < 28:
            return line

        # 第一个节点名在位置6-13 (0-indexed)
        bus1_name = line[6:14] if len(line) >= 14 else line[6:]
        chinese1 = self._count_chinese_chars(bus1_name)

        if chinese1 > 0:
            line = line[:14] + ' ' * chinese1 + line[14:]

        # 第二个节点名在位置19-26 (调整后的位置)
        if len(line) >= 27 + chinese1:
            bus2_start = 19 + chinese1
            bus2_end = 27 + chinese1
            bus2_name = line[bus2_start:bus2_end] if len(line) >= bus2_end else line[bus2_start:]
            chinese2 = self._count_chinese_chars(bus2_name)

            if chinese2 > 0:
                line = line[:bus2_end] + ' ' * chinese2 + line[bus2_end:]

        return line

    @staticmethod
    def _count_chinese_chars(s: str) -> int:
        """
        计算字符串中的中文字符数量

        Args:
            s: 输入字符串

        Returns:
            中文字符数量
        """
        count = 0
        for char in s:
            # 判断是否为中文字符 (Unicode范围)
            if '\u4e00' <= char <= '\u9fff':
                count += 1
        return count

    def _parse_mva_base(self, line: str) -> None:
        """解析基准容量"""
        # 格式: /MVA_BASE=100\
        match = re.search(r'/MVA_BASE\s*=\s*(\d+)', line, re.IGNORECASE)
        if match:
            self.base_mva = float(match.group(1))

    def _extract_metadata(self) -> None:
        """从原始行中提取元数据"""
        for line in self.raw_lines:
            # 提取CASEID
            if 'CASEID=' in line:
                match = re.search(r'CASEID\s*=\s*(\w+)', line)
                if match:
                    self.case_id = match.group(1)

            # 提取PROJECT
            if 'PROJECT=' in line:
                match = re.search(r'PROJECT\s*=\s*(\w+)', line)
                if match:
                    self.project_name = match.group(1)

    def get_card_lines(self, card_type: str) -> List[Tuple[int, str]]:
        """
        获取指定类型卡片的所有行

        Args:
            card_type: 卡片类型，如 'B', 'L', 'T', '+A', 'P'

        Returns:
            [(行号, 行内容), ...]
        """
        cards = []
        for idx, line in enumerate(self.lines):
            if not line.strip():
                continue

            # 检查卡片类型
            line_card_type = self._identify_card_type(line)

            if line_card_type == card_type:
                cards.append((idx, line))
            elif card_type == 'B' and line_card_type in ('BS', 'BQ', 'B', 'BD', 'BM'):
                # B卡包含多种类型
                cards.append((idx, line))

        return cards

    @staticmethod
    def _identify_card_type(line: str) -> str:
        """
        识别卡片类型

        Args:
            line: 行内容

        Returns:
            卡片类型标识
        """
        if not line or len(line) < 2:
            return ""

        first_char = line[0]
        second_char = line[1] if len(line) > 1 else ' '

        # 节点卡
        if first_char == 'B':
            if second_char in 'SDQMTEVCFJ':
                return 'B' + second_char  # BS, BQ, BD, BM, BT, BV, BC, BF, BJ
            return 'B'

        # 线路卡
        if first_char == 'L':
            return 'L'

        # 变压器卡
        if first_char == 'T':
            return 'T'

        # 对地支路卡
        if first_char == 'E':
            return 'E'

        # 增加卡
        if first_char == '+' and second_char == 'A':
            return '+A'

        # 修改卡
        if first_char == 'P':
            if second_char in 'AZ':
                return 'P' + second_char  # PA, PZ
            return 'P'

        return first_char

    def __repr__(self) -> str:
        return f"BPAReader(file='{self.filepath}', lines={len(self.lines)})"
