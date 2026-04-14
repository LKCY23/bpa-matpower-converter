# -*- coding: utf-8 -*-
"""
BPA转MATPOWER转换器

将中国PSD-BPA格式的潮流算例转换为MATPOWER case格式
"""

from .convert import (
    convert, convert_and_save, convert_with_report, savecase,
    ConversionResult, ConversionError, ValidationError
)
from .models.mpc import MATPOWERCase, Bus, Generator, Branch, DCLine
from .validator import check_connectivity, check_parameter_ranges
from .report import generate_report, ConversionReport
from .batch import batch_convert, find_bpa_files, BatchResult, BatchSummary
from .dc_heuristic import (
    apply_dc_ac_heuristic,
    build_matpower_ready_case,
    enforce_single_ref,
    regularize_zero_impedance_branches,
    apply_line_plus_shunt_heuristic,
    apply_matpower_dcline_heuristic,
    apply_bd_converter_losses,
    apply_bd_dcline_limits,
)
from .converter_transformer import (
    collect_converter_transformers,
    ConverterTransformerRecord,
    converter_family,
    apply_converter_transformer_tap_positions,
    fold_station_link_buses,
)
from .shunt_tuning import apply_bus_bs_offsets
from .feasibility import (
    AuditEntry,
    FeasibilityAudit,
    apply_ld_dcline_limits,
    backfill_from_solved_matpower_case,
    build_matpower_feasibility_case,
    fill_matpower_defaults,
    resolve_near_zero_pv_pairs,
    write_feasibility_audit,
)

__version__ = "0.1.0"
__author__ = "Power System Research"

__all__ = [
    # 核心转换
    "convert", "convert_and_save", "convert_with_report", "savecase",
    # 结果和异常
    "ConversionResult", "ConversionError", "ValidationError",
    # 数据模型
    "MATPOWERCase", "Bus", "Generator", "Branch", "DCLine",
    # 校验
    "check_connectivity", "check_parameter_ranges", "apply_dc_ac_heuristic", "apply_matpower_dcline_heuristic", "apply_bd_converter_losses", "apply_bd_dcline_limits", "apply_line_plus_shunt_heuristic", "regularize_zero_impedance_branches", "enforce_single_ref", "build_matpower_ready_case",
    "collect_converter_transformers", "ConverterTransformerRecord", "converter_family", "apply_converter_transformer_tap_positions", "fold_station_link_buses", "apply_bus_bs_offsets",
    "AuditEntry", "FeasibilityAudit", "apply_ld_dcline_limits", "backfill_from_solved_matpower_case", "build_matpower_feasibility_case", "fill_matpower_defaults", "resolve_near_zero_pv_pairs", "write_feasibility_audit",
    # 报告
    "generate_report", "ConversionReport",
    # 批量处理
    "batch_convert", "find_bpa_files", "BatchResult", "BatchSummary",
]
