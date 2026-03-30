# -*- coding: utf-8 -*-
"""
数据校验模块

提供BPA转换后数据的校验功能
"""

from .connectivity import check_connectivity
from .ranges import check_parameter_ranges

__all__ = ['check_connectivity', 'check_parameter_ranges', 'ValidationResult']