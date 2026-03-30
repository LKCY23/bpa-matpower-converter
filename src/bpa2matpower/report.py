# -*- coding: utf-8 -*-
"""
转换报告生成模块

生成BPA到MATPOWER转换的详细报告
"""

from typing import List, Optional, Any
from dataclasses import dataclass
from datetime import datetime


@dataclass
class ConversionReport:
    """转换报告"""
    # 基本信息
    input_file: str
    output_file: str
    conversion_time: datetime

    # 数据统计
    num_buses: int = 0
    num_generators: int = 0
    num_branches: int = 0
    num_transformers: int = 0
    num_pq_buses: int = 0
    num_pv_buses: int = 0
    num_slack_buses: int = 0

    # 功率统计
    total_load_pd: float = 0.0
    total_load_qd: float = 0.0
    total_generation_pg: float = 0.0

    # 校验结果
    connectivity_ok: bool = True
    parameters_ok: bool = True
    warnings: List[str] = None
    errors: List[str] = None

    # 处理统计
    lines_processed: int = 0
    lines_skipped: int = 0
    cards_parsed: dict = None

    def __post_init__(self):
        if self.warnings is None:
            self.warnings = []
        if self.errors is None:
            self.errors = []
        if self.cards_parsed is None:
            self.cards_parsed = {}

    def to_string(self) -> str:
        """生成报告文本"""
        lines = [
            "=" * 60,
            "BPA → MATPOWER 转换报告",
            "=" * 60,
            "",
            f"输入文件: {self.input_file}",
            f"输出文件: {self.output_file}",
            f"转换时间: {self.conversion_time.strftime('%Y-%m-%d %H:%M:%S')}",
            "",
            "-" * 40,
            "数据统计",
            "-" * 40,
            f"节点总数: {self.num_buses}",
            f"  - PQ节点: {self.num_pq_buses}",
            f"  - PV节点: {self.num_pv_buses}",
            f"  - 平衡节点: {self.num_slack_buses}",
            f"发电机数: {self.num_generators}",
            f"支路总数: {self.num_branches}",
            f"  - 线路: {self.num_branches - self.num_transformers}",
            f"  - 变压器: {self.num_transformers}",
            "",
            "-" * 40,
            "功率统计",
            "-" * 40,
            f"总有功负荷: {self.total_load_pd:.2f} MW",
            f"总无功负荷: {self.total_load_qd:.2f} MVAr",
            f"总有功出力: {self.total_generation_pg:.2f} MW",
            "",
            "-" * 40,
            "校验结果",
            "-" * 40,
            f"连通性检查: {'通过' if self.connectivity_ok else '失败'}",
            f"参数检查: {'通过' if self.parameters_ok else '失败'}",
        ]

        if self.warnings:
            lines.append("")
            lines.append("-" * 40)
            lines.append(f"警告 ({len(self.warnings)})")
            lines.append("-" * 40)
            for w in self.warnings[:20]:  # 最多显示20条
                lines.append(f"  - {w}")
            if len(self.warnings) > 20:
                lines.append(f"  ... 还有 {len(self.warnings) - 20} 条警告")

        if self.errors:
            lines.append("")
            lines.append("-" * 40)
            lines.append(f"错误 ({len(self.errors)})")
            lines.append("-" * 40)
            for e in self.errors:
                lines.append(f"  [X] {e}")

        if self.cards_parsed:
            lines.append("")
            lines.append("-" * 40)
            lines.append("卡片解析统计")
            lines.append("-" * 40)
            for card_type, count in sorted(self.cards_parsed.items()):
                lines.append(f"  {card_type}: {count}")

        lines.append("")
        lines.append("=" * 60)

        return "\n".join(lines)


def generate_report(input_file: str, output_file: str,
                   buses: List[Any], generators: List[Any],
                   branches: List[Any],
                   connectivity_result: Any = None,
                   range_result: Any = None,
                   cards_parsed: dict = None) -> ConversionReport:
    """生成转换报告

    Args:
        input_file: 输入BPA文件路径
        output_file: 输出MATPOWER文件路径
        buses: 节点列表
        generators: 发电机列表
        branches: 支路列表
        connectivity_result: 连通性检查结果
        range_result: 参数范围检查结果
        cards_parsed: 卡片解析统计

    Returns:
        ConversionReport对象
    """
    # 统计节点类型
    num_pq = sum(1 for b in buses if getattr(b, 'type', 1) == 1)
    num_pv = sum(1 for b in buses if getattr(b, 'type', 1) == 2)
    num_slack = sum(1 for b in buses if getattr(b, 'type', 1) == 3)

    # 统计变压器
    num_transformers = sum(1 for br in branches
                          if getattr(br, 'ratio', 0) != 0 or
                          getattr(br, 'branch_type', 'L') == 'T')

    # 统计功率
    total_pd = sum(getattr(b, 'Pd', 0) for b in buses)
    total_qd = sum(getattr(b, 'Qd', 0) for b in buses)
    total_pg = sum(getattr(g, 'Pg', 0) for g in generators)

    # 整合警告和错误
    warnings = []
    errors = []
    connectivity_ok = True
    parameters_ok = True

    if connectivity_result:
        connectivity_ok = connectivity_result.is_connected
        warnings.extend(connectivity_result.warnings)

    if range_result:
        parameters_ok = range_result.is_valid
        warnings.extend(range_result.warnings)
        errors.extend(range_result.errors)

    return ConversionReport(
        input_file=input_file,
        output_file=output_file,
        conversion_time=datetime.now(),
        num_buses=len(buses),
        num_generators=len(generators),
        num_branches=len(branches),
        num_transformers=num_transformers,
        num_pq_buses=num_pq,
        num_pv_buses=num_pv,
        num_slack_buses=num_slack,
        total_load_pd=total_pd,
        total_load_qd=total_qd,
        total_generation_pg=total_pg,
        connectivity_ok=connectivity_ok,
        parameters_ok=parameters_ok,
        warnings=warnings,
        errors=errors,
        cards_parsed=cards_parsed or {}
    )