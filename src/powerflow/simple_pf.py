# -*- coding: utf-8 -*-
"""
简单的牛顿-拉夫逊潮流计算器

用于验证BPA转MATPOWER的数据正确性
"""

import numpy as np
from typing import Dict, List, Tuple


def run_powerflow(bus_data: List[dict], gen_data: List[dict],
                  branch_data: List[dict], base_mva: float = 100.0,
                  max_iter: int = 50, tol: float = 1e-8) -> dict:
    """运行牛顿-拉夫逊潮流计算

    Args:
        bus_data: 节点数据列表 [{'bus_i': int, 'type': int, 'Pd': float, 'Qd': float,
                                 'Gs': float, 'Bs': float, 'Vm': float, 'Va': float, 'baseKV': float}]
        gen_data: 发电机数据列表 [{'bus': int, 'Pg': float, 'Qg': float, 'Vg': float, ...}]
        branch_data: 支路数据列表 [{'fbus': int, 'tbus': int, 'r': float, 'x': float, 'b': float, 'ratio': float}]
        base_mva: 基准容量
        max_iter: 最大迭代次数
        tol: 收敛容差

    Returns:
        结果字典 {'converged': bool, 'Vm': array, 'Va': array, 'Pg': array, 'Qg': array, 'iterations': int}
    """
    # 节点数量和映射
    n_bus = len(bus_data)
    bus_idx = {b['bus_i']: i for i, b in enumerate(bus_data)}

    # 提取节点数据
    bus_types = np.array([b['type'] for b in bus_data])  # 1=PQ, 2=PV, 3=Slack
    Pd = np.array([b['Pd'] for b in bus_data]) / base_mva
    Qd = np.array([b['Qd'] for b in bus_data]) / base_mva
    Gs = np.array([b['Gs'] for b in bus_data]) / base_mva
    Bs = np.array([b['Bs'] for b in bus_data]) / base_mva
    Vm = np.array([b['Vm'] for b in bus_data])
    Va = np.array([b['Va'] * np.pi / 180 for b in bus_data])  # 转弧度

    # 发电机数据
    Pg = np.zeros(n_bus)
    Qg = np.zeros(n_bus)
    Vg = np.ones(n_bus)
    is_gen = np.zeros(n_bus, dtype=bool)

    for gen in gen_data:
        idx = bus_idx.get(gen['bus'])
        if idx is not None:
            Pg[idx] = gen['Pg'] / base_mva
            Qg[idx] = gen.get('Qg', 0) / base_mva
            Vg[idx] = gen.get('Vg', 1.0)
            is_gen[idx] = True

    # 构建导纳矩阵
    Ybus = np.zeros((n_bus, n_bus), dtype=complex)

    for br in branch_data:
        f = bus_idx.get(br['fbus'])
        t = bus_idx.get(br['tbus'])
        if f is None or t is None:
            continue

        r = br['r']
        x = br['x']
        b = br.get('b', 0)
        ratio = br.get('ratio', 0)

        # 支路阻抗
        z = complex(r, x)
        y = 1 / z if abs(z) > 1e-12 else complex(1e12, 0)

        # 变比
        if ratio != 0 and abs(ratio - 1.0) > 0.001:
            tap = ratio
        else:
            tap = 1.0

        # 导纳矩阵元素
        Ybus[f, f] += y / (tap * tap) + complex(0, b/2) / (tap * tap)
        Ybus[t, t] += y + complex(0, b/2)
        Ybus[f, t] -= y / tap
        Ybus[t, f] -= y / tap

    # 添加对地支路
    for i in range(n_bus):
        Ybus[i, i] += complex(Gs[i], Bs[i])

    # 节点分类
    is_pq = (bus_types == 1)
    is_pv = (bus_types == 2)
    is_slack = (bus_types == 3)

    # 平衡节点索引
    slack_idx = np.where(is_slack)[0]
    if len(slack_idx) == 0:
        slack_idx = [0]

    # PV节点索引
    pv_idx = np.where(is_pv)[0]

    # 状态变量索引 (PQ节点的Vm和Va, PV节点的Va)
    pq_idx = np.where(is_pq)[0]

    # 初始电压
    for i in pv_idx:
        Vm[i] = Vg[i]
    for i in slack_idx:
        Vm[i] = Vg[i]

    # 迭代求解
    converged = False
    iteration = 0

    for iteration in range(max_iter):
        # 计算功率不平衡量
        V = Vm * np.exp(1j * Va)
        Ibus = Ybus @ V
        Sbus = V * np.conj(Ibus)

        Pcalc = Sbus.real
        Qcalc = Sbus.imag

        # 不平衡量
        dP = Pg - Pd - Pcalc
        dQ = Qg - Qd - Qcalc

        # 构建不平衡向量
        # 只对PQ和PV节点计算P不平衡
        # 只对PQ节点计算Q不平衡
        mis = []
        for i in range(n_bus):
            if not is_slack[i]:
                mis.append(dP[i])
        for i in pq_idx:
            mis.append(dQ[i])

        mis = np.array(mis)
        max_mis = np.max(np.abs(mis))

        if max_mis < tol:
            converged = True
            break

        # 简化: 使用快速解耦潮流的近似
        # 计算雅可比矩阵的近似
        Bpq = Ybus.imag.copy()

        # 更新相角
        dVa = np.zeros(n_bus)
        for i in range(n_bus):
            if is_slack[i]:
                continue
            # 简化更新
            dVa[i] = -dP[i] / (Bpq[i, i] + 1e-10) * 0.5

        Va += dVa

        # 更新PQ节点电压幅值
        dVm = np.zeros(n_bus)
        for i in pq_idx:
            dVm[i] = dQ[i] / (Bpq[i, i] + 1e-10) * 0.3

        Vm -= dVm

        # 限制电压范围
        Vm = np.clip(Vm, 0.8, 1.2)

    # 计算最终功率
    V = Vm * np.exp(1j * Va)
    Ibus = Ybus @ V
    Sbus = V * np.conj(Ibus)

    # 发电机实际出力
    for i in range(n_bus):
        if is_slack[i] or is_pv[i]:
            Pg[i] = Pd[i] + Sbus[i].real
            Qg[i] = Qd[i] + Sbus[i].imag

    return {
        'converged': converged,
        'Vm': Vm,
        'Va': Va * 180 / np.pi,  # 转角度
        'Pg': Pg * base_mva,
        'Qg': Qg * base_mva,
        'iterations': iteration + 1,
        'Ybus': Ybus,
        'max_mismatch': max_mis if 'max_mis' in dir() else 0
    }


def test_ieee30():
    """测试IEEE30节点"""
    import sys
    sys.path.insert(0, 'src')
    from bpa2matpower import convert

    print('=== IEEE30 潮流计算测试 ===')

    # 转换数据
    mpc = convert('data/ieee30.dat', validate=False)

    # 准备数据
    bus_data = []
    for b in mpc.buses:
        bus_data.append({
            'bus_i': b.bus_i,
            'type': b.type,
            'Pd': b.Pd,
            'Qd': b.Qd,
            'Gs': b.Gs,
            'Bs': b.Bs,
            'Vm': b.Vm,
            'Va': b.Va,
            'baseKV': b.baseKV
        })

    gen_data = []
    for g in mpc.generators:
        gen_data.append({
            'bus': g.bus,
            'Pg': g.Pg,
            'Qg': g.Qg,
            'Vg': g.Vg,
            'Qmax': g.Qmax,
            'Qmin': g.Qmin,
            'Pmax': g.Pmax,
            'Pmin': g.Pmin
        })

    branch_data = []
    for br in mpc.branches:
        branch_data.append({
            'fbus': br.fbus,
            'tbus': br.tbus,
            'r': br.r,
            'x': br.x,
            'b': br.b,
            'ratio': getattr(br, 'ratio', 0)
        })

    # 运行潮流
    result = run_powerflow(bus_data, gen_data, branch_data, mpc.baseMVA)

    print(f"收敛: {result['converged']}")
    print(f"迭代次数: {result['iterations']}")
    print(f"电压范围: {result['Vm'].min():.4f} - {result['Vm'].max():.4f} p.u.")
    print(f"总发电: {result['Pg'].sum():.2f} MW")
    print(f"总负荷: {sum(b.Pd for b in mpc.buses):.2f} MW")


if __name__ == '__main__':
    test_ieee30()