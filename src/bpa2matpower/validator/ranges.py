# -*- coding: utf-8 -*-
"""
参数范围检查模块

检查电网参数是否在合理范围内
"""

from typing import List, Tuple, Any
from dataclasses import dataclass


@dataclass
class RangeCheckResult:
    """参数范围检查结果"""
    is_valid: bool
    errors: List[str]
    warnings: List[str]


# 参数范围定义
PARAMETER_RANGES = {
    'voltage_pu': (0.9, 1.1),      # 电压标幺值范围
    'voltage_kv_min': 0.38,         # 最低电压等级 kV
    'voltage_kv_max': 1000.0,       # 最高电压等级 kV
    'r_pu_max': 2.0,               # 最大电阻标幺值
    'x_pu_max': 5.0,               # 最大电抗标幺值
    'b_pu_max': 5.0,               # 最大电纳标幺值
    'ratio_min': 0.8,              # 最小变比
    'ratio_max': 1.2,              # 最大变比
    'pd_max': 10000.0,             # 最大有功负荷 MW
    'qd_max': 5000.0,              # 最大无功负荷 MVAr
    'pg_max': 10000.0,             # 最大有功出力 MW
}


def check_parameter_ranges(buses: List[Any], branches: List[Any],
                           generators: List[Any]) -> RangeCheckResult:
    """检查参数范围

    Args:
        buses: 节点列表（需有bus_i, Vm, baseKV, Pd, Qd属性）
        branches: 支路列表（需有r, x, b, ratio属性）
        generators: 发电机列表（需有Pg, Pmax, Qmax, Qmin属性）

    Returns:
        RangeCheckResult对象
    """
    errors = []
    warnings = []

    # 检查节点参数
    for bus in buses:
        # 电压检查
        if hasattr(bus, 'Vm'):
            vmin, vmax = PARAMETER_RANGES['voltage_pu']
            if bus.Vm < vmin or bus.Vm > vmax:
                warnings.append(f"节点{bus.bus_i}电压{bus.Vm:.3f}p.u.超出正常范围[{vmin},{vmax}]")

        # 电压等级检查
        if hasattr(bus, 'baseKV'):
            if bus.baseKV < PARAMETER_RANGES['voltage_kv_min']:
                warnings.append(f"节点{bus.bus_i}电压等级{bus.baseKV}kV低于常见最低值")
            if bus.baseKV > PARAMETER_RANGES['voltage_kv_max']:
                warnings.append(f"节点{bus.bus_i}电压等级{bus.baseKV}kV超出常见最高值")

        # 负荷检查
        if hasattr(bus, 'Pd') and abs(bus.Pd) > PARAMETER_RANGES['pd_max']:
            warnings.append(f"节点{bus.bus_i}有功负荷{bus.Pd}MW异常大")

        if hasattr(bus, 'Qd') and abs(bus.Qd) > PARAMETER_RANGES['qd_max']:
            warnings.append(f"节点{bus.bus_i}无功负荷{bus.Qd}MVAr异常大")

    # 检查支路参数
    for i, branch in enumerate(branches):
        # 阻抗检查
        if hasattr(branch, 'r'):
            if branch.r < 0:
                warnings.append(f"支路{i+1}电阻为负值{branch.r}")
            if abs(branch.r) > PARAMETER_RANGES['r_pu_max']:
                warnings.append(f"支路{i+1}电阻{branch.r}异常大")

        if hasattr(branch, 'x'):
            if branch.x == 0:
                # 零电抗可能导致计算问题
                pass  # 警告可选
            if abs(branch.x) > PARAMETER_RANGES['x_pu_max']:
                warnings.append(f"支路{i+1}电抗{branch.x}异常大")

        if hasattr(branch, 'b'):
            if abs(branch.b) > PARAMETER_RANGES['b_pu_max']:
                warnings.append(f"支路{i+1}电纳{branch.b}异常大")

        # 变比检查
        if hasattr(branch, 'ratio') and branch.ratio != 0:
            rmin, rmax = PARAMETER_RANGES['ratio_min'], PARAMETER_RANGES['ratio_max']
            if branch.ratio < rmin or branch.ratio > rmax:
                warnings.append(f"支路{i+1}变比{branch.ratio:.3f}超出正常范围[{rmin},{rmax}]")

    # 检查发电机参数
    for gen in generators:
        if hasattr(gen, 'Pg') and abs(gen.Pg) > PARAMETER_RANGES['pg_max']:
            warnings.append(f"发电机(节点{gen.bus})出力{gen.Pg}MW异常大")

        # 检查Qmin < Qmax
        if hasattr(gen, 'Qmin') and hasattr(gen, 'Qmax'):
            if gen.Qmin > gen.Qmax:
                errors.append(f"发电机(节点{gen.bus})Qmin({gen.Qmin}) > Qmax({gen.Qmax})")

        # 检查Pmin < Pmax
        if hasattr(gen, 'Pmin') and hasattr(gen, 'Pmax'):
            if gen.Pmin > gen.Pmax:
                errors.append(f"发电机(节点{gen.bus})Pmin({gen.Pmin}) > Pmax({gen.Pmax})")

    return RangeCheckResult(
        is_valid=len(errors) == 0,
        errors=errors,
        warnings=warnings
    )