# -*- coding: utf-8 -*-
"""
BPA转MATPOWER转换器

将中国PSD-BPA格式的潮流算例转换为MATPOWER case格式
"""

from .convert import (
    convert, convert_and_save, convert_with_report, savecase,
    ConversionResult, ConversionError, ValidationError
)
from .models.mpc import MATPOWERCase, Bus, Generator, Branch
from .validator import check_connectivity, check_parameter_ranges
from .report import generate_report, ConversionReport
from .batch import batch_convert, find_bpa_files, BatchResult, BatchSummary

__version__ = "0.1.0"
__author__ = "Power System Research"

__all__ = [
    # 核心转换
    "convert", "convert_and_save", "convert_with_report", "savecase",
    # 结果和异常
    "ConversionResult", "ConversionError", "ValidationError",
    # 数据模型
    "MATPOWERCase", "Bus", "Generator", "Branch",
    # 校验
    "check_connectivity", "check_parameter_ranges",
    # 报告
    "generate_report", "ConversionReport",
    # 批量处理
    "batch_convert", "find_bpa_files", "BatchResult", "BatchSummary",
]