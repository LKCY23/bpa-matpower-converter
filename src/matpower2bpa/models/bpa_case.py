"""
BPA data models for MATPOWER to BPA conversion.
"""

from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class BpaBus:
    """BPA节点卡数据

    对应BPA格式中的 B/BQ/BS/BE/BD/BM 卡
    """
    name: str                   # 节点名（8字符，如 BUS001）
    base_kv: float              # 基准电压 (kV)
    zone: str = '01'            # 分区编号（2字符）
    pd: float = 0.0             # 有功负荷 (MW)
    qd: float = 0.0             # 无功负荷 (MVAr)
    gs: float = 0.0             # 并联电导 (MW)
    bs: float = 0.0             # 并联电纳 (MVAr)
    bus_type: str = 'B'         # 节点类型: B/BQ/BS/BE/BD/BM
    pg: float = 0.0             # 发电有功 (MW)
    qg: float = 0.0             # 发电无功 (MVAr)
    qmax: float = 999.0         # 无功上限 (MVAr)
    qmin: float = -999.0        # 无功下限 (MVAr)
    vset: float = 1.0           # 电压设定值 (p.u.)
    pmax: float = 999.0         # 有功上限 (MW)
    pmin: float = 0.0           # 有功下限 (MW)
    status: int = 1             # 运行状态 (1=运行, 0=停运)
    bus_i: int = 0              # 原始节点编号（用于映射）

    def __post_init__(self):
        """验证和规范化数据"""
        # 确保节点名长度合适
        if len(self.name) > 8:
            self.name = self.name[:8]
        # 确保分区为2字符
        if len(self.zone) < 2:
            self.zone = self.zone.zfill(2)
        if len(self.zone) > 2:
            self.zone = self.zone[:2]


@dataclass
class BpaBranch:
    """BPA支路卡数据

    对应BPA格式中的 L卡(线路) 或 T卡(变压器)
    """
    from_bus: str               # 送端节点名
    to_bus: str                 # 受端节点名
    from_kv: float              # 送端基准电压 (kV)
    to_kv: float                # 受端基准电压 (kV)
    r: float = 0.0              # 电阻 (p.u.)
    x: float = 0.0              # 电抗 (p.u.)
    b: float = 0.0              # 电纳 (p.u.) - BPA存储B/2
    is_transformer: bool = False  # 是否为变压器
    tap: float = 1.0            # 变比
    status: int = 1             # 运行状态
    from_bus_i: int = 0         # 原始送端节点编号
    to_bus_i: int = 0           # 原始受端节点编号

    # 线路额定参数
    rate_a: float = 0.0         # 额定电流/容量
    rate_b: float = 0.0         # 短时额定
    rate_c: float = 0.0         # 紧急额定


@dataclass
class BpaCase:
    """BPA完整算例

    包含一个完整的BPA潮流计算算例的所有数据
    """
    case_id: str = 'CASE'           # 算例标识
    project: str = 'PROJECT'        # 工程名称
    base_mva: float = 100.0         # 基准容量 (MVA)
    buses: List[BpaBus] = field(default_factory=list)
    branches: List[BpaBranch] = field(default_factory=list)

    def summary(self) -> str:
        """返回算例摘要信息"""
        n_gen = sum(1 for b in self.buses if b.bus_type in ('BQ', 'BS', 'BE', 'BG', 'BL'))
        n_load = sum(1 for b in self.buses if b.pd > 0 or b.qd > 0)
        n_transformer = sum(1 for br in self.branches if br.is_transformer)
        n_line = len(self.branches) - n_transformer

        total_pd = sum(b.pd for b in self.buses)
        total_qd = sum(b.qd for b in self.buses)
        total_pg = sum(b.pg for b in self.buses)
        total_qg = sum(b.qg for b in self.buses)

        return f"""BPA Case Summary:
  Case ID: {self.case_id}
  Project: {self.project}
  Base MVA: {self.base_mva}

  Buses: {len(self.buses)}
    Generators: {n_gen}
    Load buses: {n_load}

  Branches: {len(self.branches)}
    Lines: {n_line}
    Transformers: {n_transformer}

  Total Load: P={total_pd:.2f} MW, Q={total_qd:.2f} MVAr
  Total Generation: P={total_pg:.2f} MW, Q={total_qg:.2f} MVAr"""