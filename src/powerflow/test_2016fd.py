# -*- coding: utf-8 -*-
"""
测试2016fd.dat（11639节点）潮流计算
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent / 'src'))

from bpa2matpower import convert
from powerflow.fdpf import run_fdpf


def test_2016fd():
    """测试2016fd潮流计算"""
    print('=== 2016fd (11639节点) 快速解耦潮流测试 ===')

    # 转换数据
    dat_file = Path(__file__).parent.parent.parent / 'data' / '2016fd.dat'
    print(f'读取文件: {dat_file}')

    mpc = convert(str(dat_file), validate=False)

    print(f'节点数: {len(mpc.buses)}')
    print(f'支路数: {len(mpc.branches)}')
    print(f'发电机数: {len(mpc.generators)}')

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

    # 统计
    total_load = sum(b['Pd'] for b in bus_data)
    total_gen = sum(g['Pg'] for g in gen_data)
    print(f'总负荷: {total_load:.2f} MW')
    print(f'总发电: {total_gen:.2f} MW')
    print(f'发电-负荷: {total_gen - total_load:.2f} MW')

    # 检查数据质量
    zero_x_count = 0
    small_x_count = 0
    for br in branch_data:
        if abs(br['x']) < 1e-8:
            zero_x_count += 1
        elif abs(br['x']) < 0.001:
            small_x_count += 1

    print(f'零电抗支路: {zero_x_count}')
    print(f'小电抗支路(<0.001): {small_x_count}')

    if total_gen < total_load:
        print('警告: 发电不足负荷，潮流可能不收敛')

    # 运行潮流
    print('\n开始潮流计算...')
    result = run_fdpf(bus_data, gen_data, branch_data,
                      mpc.baseMVA, max_iter=100, tol=1e-4)

    print(f'\n收敛: {result["converged"]}')
    print(f'迭代次数: {result["iterations"]}')
    print(f'最大不平衡量: {result["max_mismatch"]:.4f} MW')

    if result['converged']:
        print(f'电压范围: {result["Vm"].min():.4f} - {result["Vm"].max():.4f} p.u.')
        print(f'总发电: {result["Pg"].sum():.2f} MW')
    else:
        print('潮流未收敛')
        if 'error' in result:
            print(f'错误: {result["error"]}')


if __name__ == '__main__':
    test_2016fd()