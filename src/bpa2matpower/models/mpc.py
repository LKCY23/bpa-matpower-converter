# -*- coding: utf-8 -*-
"""
MATPOWER数据模型

定义MATPOWER case格式的数据结构
"""

from dataclasses import dataclass, field
from typing import List, Optional, Dict, Any
import numpy as np


@dataclass
class Bus:
    """节点数据

    MATPOWER bus矩阵列定义:
    bus_i type Pd Qd Gs Bs area Vm Va baseKV zone Vmax Vmin
    """
    bus_i: int              # 节点编号
    type: int               # 节点类型: 1=PQ, 2=PV, 3=平衡节点
    Pd: float = 0.0         # 有功负荷 (MW)
    Qd: float = 0.0         # 无功负荷 (MVAr)
    Gs: float = 0.0         # 对地电导 (MW, 额定电压下)
    Bs: float = 0.0         # 对地电纳 (MVAr, 额定电压下)
    area: int = 1           # 区域编号
    Vm: float = 1.0         # 电压幅值 (p.u.)
    Va: float = 0.0         # 电压相角 (度)
    baseKV: float = 110.0   # 电压等级 (kV)
    zone: int = 1           # 分区编号
    Vmax: float = 1.1       # 最大电压 (p.u.)
    Vmin: float = 0.9       # 最小电压 (p.u.)

    name: str = ""          # 节点名称 (扩展字段)

    def to_array(self) -> np.ndarray:
        """转换为MATPOWER格式数组"""
        return np.array([
            self.bus_i, self.type, self.Pd, self.Qd, self.Gs, self.Bs,
            self.area, self.Vm, self.Va, self.baseKV, self.zone,
            self.Vmax, self.Vmin
        ])


@dataclass
class Generator:
    """发电机数据

    MATPOWER gen矩阵列定义:
    bus Pg Qg Qmax Qmin Vg mBase status Pmax Pmin
    Pc1 Pc2 Qc1min Qc1max Qc2min Qc2max ramp_agc ramp_10 ramp_30 ramp_q apf
    """
    bus: int                # 节点编号
    Pg: float = 0.0         # 有功出力 (MW)
    Qg: float = 0.0         # 无功出力 (MVAr)
    Qmax: float = 9999.0    # 最大无功 (MVAr)
    Qmin: float = -9999.0   # 最小无功 (MVAr)
    Vg: float = 1.0         # 电压设定值 (p.u.)
    mBase: float = 100.0    # 基准容量 (MVA)
    status: int = 1         # 运行状态: 1=运行, 0=停运
    Pmax: float = 9999.0    # 最大有功 (MW)
    Pmin: float = 0.0       # 最小有功 (MW)
    # 以下为OPF参数，默认值
    Pc1: float = 0.0
    Pc2: float = 0.0
    Qc1min: float = 0.0
    Qc1max: float = 0.0
    Qc2min: float = 0.0
    Qc2max: float = 0.0
    ramp_agc: float = 0.0
    ramp_10: float = 0.0
    ramp_30: float = 0.0
    ramp_q: float = 0.0
    apf: float = 0.0

    def to_array(self) -> np.ndarray:
        """转换为MATPOWER格式数组"""
        return np.array([
            self.bus, self.Pg, self.Qg, self.Qmax, self.Qmin, self.Vg,
            self.mBase, self.status, self.Pmax, self.Pmin,
            self.Pc1, self.Pc2, self.Qc1min, self.Qc1max,
            self.Qc2min, self.Qc2max, self.ramp_agc, self.ramp_10,
            self.ramp_30, self.ramp_q, self.apf
        ])


@dataclass
class Branch:
    """支路数据

    MATPOWER branch矩阵列定义:
    fbus tbus r x b rateA rateB rateC ratio angle status angmin angmax
    """
    fbus: int               # 送端节点编号
    tbus: int               # 受端节点编号
    r: float = 0.0          # 电阻 (p.u.)
    x: float = 0.0          # 电抗 (p.u.)
    b: float = 0.0          # 电纳 (p.u.)
    rateA: float = 0.0      # 额定容量A (MVA)
    rateB: float = 0.0      # 额定容量B (MVA)
    rateC: float = 0.0      # 额定容量C (MVA)
    ratio: float = 0.0      # 变比 (0表示无变压器)
    angle: float = 0.0      # 相角偏移 (度)
    status: int = 1         # 运行状态: 1=运行, 0=停运
    angmin: float = -360.0  # 最小相角差 (度)
    angmax: float = 360.0   # 最大相角差 (度)

    # 扩展字段
    name: str = ""          # 支路名称
    branch_type: str = "L"  # L=线路, T=变压器

    def to_array(self) -> np.ndarray:
        """转换为MATPOWER格式数组"""
        return np.array([
            self.fbus, self.tbus, self.r, self.x, self.b,
            self.rateA, self.rateB, self.rateC, self.ratio,
            self.angle, self.status, self.angmin, self.angmax
        ])


@dataclass
class DCLine:
    """MATPOWER dcline data."""
    fbus: int
    tbus: int
    br_status: int = 1
    Pf: float = 0.0
    Pt: float = 0.0
    Qf: float = 0.0
    Qt: float = 0.0
    Vf: float = 1.0
    Vt: float = 1.0
    Pmin: float = 0.0
    Pmax: float = 0.0
    QminF: float = -9999.0
    QmaxF: float = 9999.0
    QminT: float = -9999.0
    QmaxT: float = 9999.0
    Loss0: float = 0.0
    Loss1: float = 0.0
    name: str = ""

    def to_array(self) -> np.ndarray:
        return np.array([
            self.fbus, self.tbus, self.br_status, self.Pf, self.Pt,
            self.Qf, self.Qt, self.Vf, self.Vt, self.Pmin, self.Pmax,
            self.QminF, self.QmaxF, self.QminT, self.QmaxT, self.Loss0,
            self.Loss1
        ])


@dataclass
class MATPOWERCase:
    """MATPOWER Case数据结构"""

    version: str = "2"
    baseMVA: float = 100.0

    buses: List[Bus] = field(default_factory=list)
    generators: List[Generator] = field(default_factory=list)
    branches: List[Branch] = field(default_factory=list)
    dclines: List[DCLine] = field(default_factory=list)
    bus_names: List[str] = field(default_factory=list)
    gencost: Optional[np.ndarray] = None

    # 元数据
    case_name: str = ""
    project_name: str = ""

    @property
    def bus_count(self) -> int:
        return len(self.buses)

    @property
    def gen_count(self) -> int:
        return len(self.generators)

    @property
    def branch_count(self) -> int:
        return len(self.branches)

    def get_bus_matrix(self) -> np.ndarray:
        """获取bus矩阵"""
        if not self.buses:
            return np.array([]).reshape(0, 13)
        return np.array([bus.to_array() for bus in self.buses])

    def get_gen_matrix(self) -> np.ndarray:
        """获取gen矩阵"""
        if not self.generators:
            return np.array([]).reshape(0, 21)
        return np.array([gen.to_array() for gen in self.generators])

    def get_branch_matrix(self) -> np.ndarray:
        """获取branch矩阵"""
        if not self.branches:
            return np.array([]).reshape(0, 13)
        return np.array([br.to_array() for br in self.branches])

    def get_dcline_matrix(self) -> np.ndarray:
        """Get dcline matrix."""
        if not self.dclines:
            return np.array([]).reshape(0, 17)
        return np.array([dc.to_array() for dc in self.dclines])

    def get_slack_bus(self) -> Optional[Bus]:
        """获取平衡节点"""
        for bus in self.buses:
            if bus.type == 3:
                return bus
        return None

    def get_pv_buses(self) -> List[Bus]:
        """获取PV节点列表"""
        return [bus for bus in self.buses if bus.type == 2]

    def get_pq_buses(self) -> List[Bus]:
        """获取PQ节点列表"""
        return [bus for bus in self.buses if bus.type == 1]

    def summary(self) -> Dict[str, Any]:
        """返回系统摘要"""
        slack = self.get_slack_bus()
        return {
            "case_name": self.case_name,
            "project_name": self.project_name,
            "baseMVA": self.baseMVA,
            "bus_count": self.bus_count,
            "gen_count": self.gen_count,
            "branch_count": self.branch_count,
            "dcline_count": len(self.dclines),
            "slack_bus": slack.name if slack else "None",
            "pv_buses": len(self.get_pv_buses()),
            "pq_buses": len(self.get_pq_buses()),
            "total_load_MW": sum(bus.Pd for bus in self.buses),
            "total_load_MVAr": sum(bus.Qd for bus in self.buses),
            "total_generation_MW": sum(gen.Pg for gen in self.generators),
        }
