# -*- coding: utf-8 -*-
"""
Fast Decoupled Power Flow (P-Q分解法)

BPA潮流程序使用的P-Q分解法实现
"""

import numpy as np
from typing import Dict, List, Tuple, Optional


def build_ybus(bus_data, branch_data, base_mva=100.0):
    """构建节点导纳矩阵"""
    n_bus = len(bus_data)
    bus_idx = {b['bus_i']: i for i, b in enumerate(bus_data)}

    Ybus = np.zeros((n_bus, n_bus), dtype=complex)

    # 支路导纳
    for br in branch_data:
        f = bus_idx.get(br['fbus'])
        t = bus_idx.get(br['tbus'])
        if f is None or t is None:
            continue

        r = br.get('r', 0)
        x = br.get('x', 0)
        b = br.get('b', 0)  # 全线充电电容B，存储时是B/2
        ratio = br.get('ratio', 0)

        # 支路阻抗
        z = complex(r, x)
        if abs(z) < 1e-10:
            z = complex(0.0001, 0.01)  # 处理零阻抗（开关支路）
        y = 1.0 / z

        # 变比
        tap = ratio if abs(ratio) > 0.001 and abs(ratio - 1.0) > 0.001 else 1.0

        # 线路充电电容（B是全线B，需要B/2）
        b_half = b / 2.0

        # 导纳矩阵
        yff = (y + complex(0, b_half)) / (tap * tap)
        ytt = y + complex(0, b_half)
        yft = -y / tap
        ytf = -y / tap

        Ybus[f, f] += yff
        Ybus[t, t] += ytt
        Ybus[f, t] += yft
        Ybus[t, f] += ytf

    # 对地支路
    for i, b in enumerate(bus_data):
        Gs = b.get('Gs', 0) / base_mva
        Bs = b.get('Bs', 0) / base_mva
        Ybus[i, i] += complex(Gs, Bs)

    return Ybus, bus_idx


def run_fdpf(bus_data, gen_data, branch_data, base_mva=100.0,
             max_iter=100, tol=1e-6, method='FDXB'):
    """运行快速解耦潮流计算

    FDXB方法（BPA默认）：
    - B'矩阵：忽略电阻，只用 -1/X
    - B''矩阵：使用完整的Ybus虚部

    Args:
        bus_data: 节点数据列表
        gen_data: 发电机数据列表
        branch_data: 支路数据列表
        base_mva: 基准容量
        max_iter: 最大迭代次数
        tol: 收敛容差
        method: 'FDXB' 或 'FDBX'

    Returns:
        结果字典
    """
    n_bus = len(bus_data)
    bus_idx = {b['bus_i']: i for i, b in enumerate(bus_data)}

    # 提取节点数据
    bus_type = np.array([b['type'] for b in bus_data])  # 1=PQ, 2=PV, 3=Slack
    Pd = np.array([b['Pd'] for b in bus_data]) / base_mva
    Qd = np.array([b['Qd'] for b in bus_data]) / base_mva

    # 初始电压
    Vm = np.array([b['Vm'] for b in bus_data])
    Va = np.array([b['Va'] * np.pi / 180.0 for b in bus_data])

    # 发电机数据
    Pg = np.zeros(n_bus)
    Qg = np.zeros(n_bus)
    Qmax = np.full(n_bus, 9999.0)
    Qmin = np.full(n_bus, -9999.0)
    Vg = np.ones(n_bus)

    for gen in gen_data:
        idx = bus_idx.get(gen['bus'])
        if idx is not None:
            Pg[idx] += gen['Pg'] / base_mva
            Qg[idx] = gen.get('Qg', 0) / base_mva
            Vg[idx] = gen.get('Vg', 1.0)
            Qmax[idx] = gen.get('Qmax', 9999) / base_mva
            Qmin[idx] = gen.get('Qmin', -9999) / base_mva

    # 节点分类
    is_slack = (bus_type == 3)
    is_pv = (bus_type == 2)
    is_pq = (bus_type == 1)

    slack_idx = np.where(is_slack)[0]
    if len(slack_idx) == 0:
        slack_idx = np.array([0])
        is_slack[0] = True

    pv_idx = np.where(is_pv)[0]
    pq_idx = np.where(is_pq)[0]

    # 设置PV和Slack节点电压
    Vm[pv_idx] = Vg[pv_idx]
    Vm[slack_idx] = Vg[slack_idx]

    # 构建导纳矩阵
    Ybus, _ = build_ybus(bus_data, branch_data, base_mva)

    # 构建B'和B''矩阵
    # B'：用于P-θ迭代（忽略电阻，只用电抗）
    # B''：用于Q-V迭代（使用Ybus虚部）
    Bp = np.zeros((n_bus, n_bus))
    Bpp = Ybus.imag.copy()

    # 构建B'：忽略电阻，只用1/X
    for br in branch_data:
        f = bus_idx.get(br['fbus'])
        t = bus_idx.get(br['tbus'])
        if f is None or t is None:
            continue

        r = br.get('r', 0)
        x = br.get('x', 0)
        ratio = br.get('ratio', 0)
        tap = ratio if abs(ratio) > 0.001 and abs(ratio - 1.0) > 0.001 else 1.0

        # 忽略电阻，只用电抗
        if abs(x) < 1e-10:
            x = 0.01  # 避免零电抗

        b_branch = -1.0 / x  # 负值

        # B'矩阵元素
        Bp[f, f] += b_branch / (tap * tap)
        Bp[t, t] += b_branch
        Bp[f, t] -= b_branch / tap
        Bp[t, f] -= b_branch / tap

    # 添加对地电纳到B'
    for i, b in enumerate(bus_data):
        Bs = b.get('Bs', 0) / base_mva
        Bp[i, i] += Bs

    # 构建缩减矩阵索引
    # P方程：去除平衡节点
    p_idx = [i for i in range(n_bus) if not is_slack[i]]
    # Q方程：去除平衡节点和PV节点（只有PQ节点）
    q_idx = list(pq_idx)

    if len(p_idx) == 0 or len(q_idx) == 0:
        return {
            'converged': False,
            'error': '没有P或Q方程的节点',
            'iterations': 0
        }

    # 提取缩减矩阵
    Bp_reduced = Bp[p_idx, :][:, p_idx]
    Bpp_reduced = Bpp[q_idx, :][:, q_idx]

    # 检查矩阵是否奇异
    try:
        Bp_inv = np.linalg.inv(Bp_reduced)
        Bpp_inv = np.linalg.inv(Bpp_reduced)
    except np.linalg.LinAlgError:
        # 使用伪逆
        Bp_inv = np.linalg.pinv(Bp_reduced)
        Bpp_inv = np.linalg.pinv(Bpp_reduced)
        print("警告：使用伪逆矩阵")

    # 检查并修复异常电压
    for i in range(n_bus):
        if abs(Vm[i]) < 0.1:
            Vm[i] = 1.0  # 设置为默认值
            print(f"警告: 节点{i+1}电压异常({Vm[i]:.4f})，设置为1.0")

    # 迭代求解
    converged = False
    iteration = 0
    max_mis = 0

    for iteration in range(1, max_iter + 1):
        # 计算功率注入
        V = Vm * np.exp(1j * Va)
        Ibus = Ybus @ V
        Sbus = V * np.conj(Ibus)

        Pcalc = Sbus.real
        Qcalc = Sbus.imag

        # 功率不平衡量
        dP = Pg - Pd - Pcalc
        dQ = Qg - Qd - Qcalc

        # 归一化（除以电压幅值，避免除零）
        Vm_safe = np.maximum(Vm, 0.1)  # 确保电压不小于0.1
        dP_norm = dP / Vm_safe
        dQ_norm = dQ / Vm_safe

        # P方程求解：更新相角
        dP_reduced = dP_norm[p_idx]
        dVa = -Bp_inv @ dP_reduced

        # 更新相角
        for k, i in enumerate(p_idx):
            Va[i] += dVa[k]

        # 重新计算功率（Q方程用）
        V = Vm * np.exp(1j * Va)
        Ibus = Ybus @ V
        Sbus = V * np.conj(Ibus)
        Qcalc = Sbus.imag

        # Q方程求解：更新电压幅值
        dQ = Qg - Qd - Qcalc
        dQ_reduced = dQ_norm[q_idx]
        dVm = -Bpp_inv @ dQ_reduced

        # 更新电压幅值
        for k, i in enumerate(q_idx):
            Vm[i] += dVm[k]

        # 检查收敛（使用功率不平衡量）
        max_dP = np.max(np.abs(dP[p_idx])) * base_mva
        max_dQ = np.max(np.abs(dQ[q_idx])) * base_mva
        max_mis = max(max_dP, max_dQ)

        if max_mis < tol * base_mva:
            converged = True
            break

        # PV节点电压恢复（如果偏离设定值）
        Vm[pv_idx] = Vg[pv_idx]

        # PV节点无功限制检查
        for i in pv_idx:
            Q_needed = Qd[i] + Qcalc[i]
            if Q_needed > Qmax[i]:
                Qg[i] = Qmax[i]
                # 转为PQ节点
            elif Q_needed < Qmin[i]:
                Qg[i] = Qmin[i]

    # 计算最终功率
    V = Vm * np.exp(1j * Va)
    Ibus = Ybus @ V
    Sbus = V * np.conj(Ibus)

    # 发电机实际出力
    Pg_final = Pg.copy()
    Qg_final = Qg.copy()
    for i in range(n_bus):
        if is_slack[i] or is_pv[i]:
            Pg_final[i] = Pd[i] + Sbus[i].real
            Qg_final[i] = Qd[i] + Sbus[i].imag

    return {
        'converged': converged,
        'Vm': Vm,
        'Va': Va * 180.0 / np.pi,
        'Pg': Pg_final * base_mva,
        'Qg': Qg_final * base_mva,
        'iterations': iteration,
        'max_mismatch': max_mis,
        'Ybus': Ybus,
        'Bp': Bp,
        'Bpp': Bpp
    }


def test_ieee30():
    """测试IEEE30节点"""
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).parent.parent.parent / 'src'))

    from bpa2matpower import convert

    print('=== IEEE30 快速解耦潮流测试 ===')

    # 转换数据
    dat_file = Path(__file__).parent.parent.parent / 'data' / 'ieee30.dat'
    mpc = convert(str(dat_file), validate=False)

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
            'Qmin': g.Qmin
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
    result = run_fdpf(bus_data, gen_data, branch_data,
                      mpc.baseMVA, max_iter=50, tol=1e-6)

    print(f"收敛: {result['converged']}")
    print(f"迭代次数: {result['iterations']}")
    print(f"最大不平衡量: {result['max_mismatch']:.4f} MW")
    print(f"电压范围: {result['Vm'].min():.4f} - {result['Vm'].max():.4f} p.u.")
    print(f"总发电: {result['Pg'].sum():.2f} MW")
    print(f"总负荷: {sum(b['Pd'] for b in bus_data):.2f} MW")

    return result


if __name__ == '__main__':
    test_ieee30()