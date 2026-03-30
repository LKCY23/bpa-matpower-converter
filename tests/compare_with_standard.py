# -*- coding: utf-8 -*-
"""
对比BPA转换结果与MATPOWER标准IEEE30数据
"""

import sys
import os
import re

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from bpa2matpower import convert


def parse_matpower_case(filepath):
    """解析MATPOWER case文件"""
    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()

    result = {
        'baseMVA': 100.0,
        'bus': [],
        'gen': [],
        'branch': [],
        'bus_name': []
    }

    # 提取baseMVA
    match = re.search(r'mpc\.baseMVA\s*=\s*([\d.]+)', content)
    if match:
        result['baseMVA'] = float(match.group(1))

    # 提取bus矩阵
    bus_match = re.search(r'mpc\.bus\s*=\s*\[(.*?)\];', content, re.DOTALL)
    if bus_match:
        for line in bus_match.group(1).strip().split('\n'):
            line = line.strip()
            if line and not line.startswith('%'):
                parts = line.rstrip(';').split()
                if len(parts) >= 13:
                    result['bus'].append([float(x) for x in parts])

    # 提取gen矩阵
    gen_match = re.search(r'mpc\.gen\s*=\s*\[(.*?)\];', content, re.DOTALL)
    if gen_match:
        for line in gen_match.group(1).strip().split('\n'):
            line = line.strip()
            if line and not line.startswith('%'):
                parts = line.rstrip(';').split()
                if len(parts) >= 10:
                    result['gen'].append([float(x) for x in parts])

    # 提取branch矩阵
    branch_match = re.search(r'mpc\.branch\s*=\s*\[(.*?)\];', content, re.DOTALL)
    if branch_match:
        for line in branch_match.group(1).strip().split('\n'):
            line = line.strip()
            if line and not line.startswith('%'):
                parts = line.rstrip(';').split()
                if len(parts) >= 13:
                    result['branch'].append([float(x) for x in parts])

    # 提取bus_name
    name_match = re.search(r"mpc\.bus_name\s*=\s*\{(.*?)\};", content, re.DOTALL)
    if name_match:
        for line in name_match.group(1).strip().split('\n'):
            line = line.strip()
            if line and line.startswith("'"):
                name = line.strip("',;")
                result['bus_name'].append(name)

    return result


def compare_buses(our_mpc, std_mpc):
    """对比节点数据"""
    print('\n' + '=' * 70)
    print('节点数据对比 (Bus Data)')
    print('=' * 70)

    our_buses = our_mpc.buses
    std_buses = std_mpc['bus']

    print(f'\n节点数量: 我们的={len(our_buses)}, 标准的={len(std_buses)}')

    # 对比关键字段
    print('\n逐节点对比:')
    print(f'{"节点":>4} {"类型":>4} {"我们的Pd":>10} {"标准Pd":>10} {"我们的Vm":>10} {"标准Vm":>10} {"状态":>6}')
    print('-' * 70)

    differences = []
    for i, (our, std) in enumerate(zip(our_buses, std_buses)):
        our_pd = our.Pd
        our_vm = our.Vm
        std_pd = std[2]   # Pd是第3列
        std_vm = std[7]   # Vm是第8列

        pd_diff = abs(our_pd - std_pd)
        vm_diff = abs(our_vm - std_vm)

        if pd_diff > 0.1 or vm_diff > 0.01:
            status = 'DIFF'
            differences.append(i + 1)
        else:
            status = 'OK'

        print(f'{our.bus_i:>4} {our.type:>4} {our_pd:>10.2f} {std_pd:>10.2f} {our_vm:>10.4f} {std_vm:>10.4f} {status:>6}')

    if differences:
        print(f'\n有差异的节点: {differences}')
    else:
        print('\n所有节点数据一致!')

    return differences


def compare_generators(our_mpc, std_mpc):
    """对比发电机数据"""
    print('\n' + '=' * 70)
    print('发电机数据对比 (Generator Data)')
    print('=' * 70)

    our_gens = our_mpc.generators
    std_gens = std_mpc['gen']

    print(f'\n发电机数量: 我们的={len(our_gens)}, 标准的={len(std_gens)}')

    print('\n逐发电机对比:')
    print(f'{"节点":>4} {"我们的Pg":>10} {"标准Pg":>10} {"我们的Qmax":>10} {"标准Qmax":>10} {"状态":>6}')
    print('-' * 70)

    differences = []
    for i, (our, std) in enumerate(zip(our_gens, std_gens)):
        std_pg = std[1]
        std_qmax = std[3]

        pg_diff = abs(our.Pg - std_pg)
        qmax_diff = abs(our.Qmax - std_qmax)

        if pg_diff > 0.1 or qmax_diff > 1:
            status = 'DIFF'
            differences.append(i + 1)
        else:
            status = 'OK'

        print(f'{our.bus:>4} {our.Pg:>10.2f} {std_pg:>10.2f} {our.Qmax:>10.1f} {std_qmax:>10.1f} {status:>6}')

    return differences


def compare_branches(our_mpc, std_mpc):
    """对比支路数据"""
    print('\n' + '=' * 70)
    print('支路数据对比 (Branch Data)')
    print('=' * 70)

    our_branches = our_mpc.branches
    std_branches = std_mpc['branch']

    print(f'\n支路数量: 我们的={len(our_branches)}, 标准的={len(std_branches)}')

    # 统计
    our_lines = [b for b in our_branches if b.ratio == 0]
    our_trans = [b for b in our_branches if b.ratio != 0]
    print(f'  我们的结果: {len(our_lines)}线路 + {len(our_trans)}变压器')

    # 检查标准数据中的变压器（ratio != 0）
    std_trans = [b for b in std_branches if b[8] != 0]
    std_lines = [b for b in std_branches if b[8] == 0]
    print(f'  标准数据: {len(std_lines)}线路 + {len(std_trans)}变压器')

    print('\n支路阻抗对比 (前10条):')
    print(f'{"从":>4} {"到":>4} {"我们的r":>12} {"标准r":>12} {"我们的x":>12} {"标准x":>12} {"状态":>6}')
    print('-' * 80)

    differences = []
    for i in range(min(10, len(our_branches), len(std_branches))):
        our = our_branches[i]
        std = std_branches[i]

        r_diff = abs(our.r - std[2])
        x_diff = abs(our.x - std[3])

        if r_diff > 0.001 or x_diff > 0.001:
            status = 'DIFF'
            differences.append(i + 1)
        else:
            status = 'OK'

        print(f'{our.fbus:>4} {our.tbus:>4} {our.r:>12.6f} {std[2]:>12.6f} {our.x:>12.6f} {std[3]:>12.6f} {status:>6}')

    return differences


def compare_power_balance(our_mpc, std_mpc):
    """对比功率平衡"""
    print('\n' + '=' * 70)
    print('功率平衡对比')
    print('=' * 70)

    # 我们的结果
    our_load_p = sum(b.Pd for b in our_mpc.buses)
    our_load_q = sum(b.Qd for b in our_mpc.buses)
    our_gen_p = sum(g.Pg for g in our_mpc.generators)

    # 标准数据
    std_load_p = sum(b[2] for b in std_mpc['bus'])
    std_load_q = sum(b[3] for b in std_mpc['bus'])
    std_gen_p = sum(g[1] for g in std_mpc['gen'])

    print(f'\n{"项目":<20} {"我们的结果":>15} {"标准数据":>15} {"差异":>15}')
    print('-' * 70)
    print(f'{"总负荷P (MW)":<20} {our_load_p:>15.2f} {std_load_p:>15.2f} {our_load_p-std_load_p:>15.2f}')
    print(f'{"总负荷Q (MVAr)":<20} {our_load_q:>15.2f} {std_load_q:>15.2f} {our_load_q-std_load_q:>15.2f}')
    print(f'{"总发电P (MW)":<20} {our_gen_p:>15.2f} {std_gen_p:>15.2f} {our_gen_p-std_gen_p:>15.2f}')


def run_matlab_powerflow():
    """运行MATLAB潮流计算"""
    print('\n' + '=' * 70)
    print('MATLAB潮流计算验证')
    print('=' * 70)

    matlab_script = '''
% 对比潮流计算结果
cd('G:/大规模电网潮流算例项目');

% 加载我们的转换结果
run('output/case30.m');
fprintf('\\n=== 我们的转换结果 ===\\n');
fprintf('节点数: %d, 发电机数: %d, 支路数: %d\\n', size(mpc.bus,1), size(mpc.gen,1), size(mpc.branch,1));

% 运行潮流
results_ours = runpf(mpc, mpoption('verbose', 0));

% 加载标准case30
run('data/case30_standard.m');
fprintf('\\n=== 标准case30 ===\\n');
fprintf('节点数: %d, 发电机数: %d, 支路数: %d\\n', size(mpc.bus,1), size(mpc.gen,1), size(mpc.branch,1));

% 运行潮流
results_std = runpf(mpc, mpoption('verbose', 0));

% 对比结果
fprintf('\\n=== 潮流计算对比 ===\\n');
fprintf('我们的结果: 收敛=%s, 迭代次数=%d\\n', mat2str(results_ours.success), results_ours.iterations);
fprintf('标准结果: 收敛=%s, 迭代次数=%d\\n', mat2str(results_std.success), results_std.iterations);

if results_ours.success && results_std.success
    % 对比电压
    vm_ours = results_ours.bus(:,8);
    vm_std = results_std.bus(:,8);
    vm_diff = max(abs(vm_ours - vm_std));
    fprintf('电压最大差异: %.6f p.u.\\n', vm_diff);

    % 对比相角
    va_ours = results_ours.bus(:,9);
    va_std = results_std.bus(:,9);
    va_diff = max(abs(va_ours - va_std));
    fprintf('相角最大差异: %.4f 度\\n', va_diff);

    % 对比发电
    pg_ours = results_ours.gen(:,2);
    pg_std = results_std.gen(:,2);
    pg_diff = max(abs(pg_ours - pg_std));
    fprintf('发电Pg最大差异: %.2f MW\\n', pg_diff);
end
'''

    script_path = 'G:/大规模电网潮流算例项目/tests/compare_powerflow.m'
    with open(script_path, 'w', encoding='utf-8') as f:
        f.write(matlab_script)

    print(f'\nMATLAB脚本已生成: {script_path}')
    print('运行命令: matlab -batch "run(\'tests/compare_powerflow.m\')"')

    # 尝试运行MATLAB
    import subprocess
    try:
        result = subprocess.run(
            ['/e/MATLAB/R2024a/bin/matlab', '-batch', 'run(\'G:/大规模电网潮流算例项目/tests/compare_powerflow.m\')'],
            capture_output=True,
            text=True,
            timeout=120,
            cwd='G:/大规模电网潮流算例项目'
        )
        print('\nMATLAB输出:')
        print(result.stdout)
        if result.stderr:
            print('错误:', result.stderr)
        return result.returncode == 0
    except Exception as e:
        print(f'\n无法运行MATLAB: {e}')
        print('请手动运行MATLAB脚本进行验证')
        return False


def main():
    print('=' * 70)
    print('BPA转MATPOWER - IEEE30数据对比验证')
    print('=' * 70)

    # 转换我们的结果
    print('\n加载我们的转换结果...')
    our_mpc = convert('data/ieee30.dat')

    # 加载标准case30
    print('加载MATPOWER标准case30...')
    std_mpc = parse_matpower_case('data/case30_standard.m')

    # 对比
    bus_diff = compare_buses(our_mpc, std_mpc)
    gen_diff = compare_generators(our_mpc, std_mpc)
    branch_diff = compare_branches(our_mpc, std_mpc)
    compare_power_balance(our_mpc, std_mpc)

    # 汇总
    print('\n' + '=' * 70)
    print('验证汇总')
    print('=' * 70)
    print(f'节点差异: {len(bus_diff)}个')
    print(f'发电机差异: {len(gen_diff)}个')
    print(f'支路差异: {len(branch_diff)}条')

    # MATLAB验证
    run_matlab_powerflow()


if __name__ == '__main__':
    main()