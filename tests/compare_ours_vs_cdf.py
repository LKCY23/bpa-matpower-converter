# -*- coding: utf-8 -*-
"""
对比我们的BPA转换结果与标准IEEE30 CDF数据的潮流结果
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from bpa2matpower import convert, savecase


def parse_cdf_bus_data(filepath):
    """解析IEEE CDF格式的节点数据"""
    buses = []
    with open(filepath, 'r') as f:
        in_bus = False
        for line in f:
            if 'BUS DATA FOLLOWS' in line:
                in_bus = True
                continue
            if in_bus:
                if line.startswith('-999'):
                    break
                if line.strip():
                    parts = line.split()
                    if len(parts) >= 7:
                        try:
                            bus_num = int(parts[0])
                            # 找type (0=PQ, 2=PV, 3=Slack)
                            bus_type = 1  # 默认PQ
                            for i, p in enumerate(parts):
                                if p in ['0', '2', '3'] and i+1 < len(parts):
                                    try:
                                        float(parts[i+1])
                                        bus_type = int(p)
                                        if bus_type == 0:
                                            bus_type = 1  # CDF的0是PQ
                                        break
                                    except:
                                        pass

                            # 解析其他字段
                            name = parts[1] if len(parts) > 1 else f"BUS{bus_num}"

                            # CDF格式字段位置（近似）
                            # 负荷在位置 33-40, 41-48
                            pd = 0.0
                            qd = 0.0
                            vm = 1.0
                            base_kv = 132.0

                            # 尝试从行中提取数值
                            # 格式: bus name baseKV area zone type Vm Va Pd Qd ...
                            line_values = []
                            for p in parts:
                                try:
                                    line_values.append(float(p))
                                except:
                                    pass

                            if len(line_values) >= 5:
                                # 找到Vm
                                for i, v in enumerate(line_values):
                                    if 0.9 < v < 1.2:  # Vm范围
                                        vm = v
                                        if i+2 < len(line_values):
                                            pd = line_values[i+2] if line_values[i+2] > 0 else 0
                                        break

                            buses.append({
                                'bus_num': bus_num,
                                'name': name,
                                'type': bus_type,
                                'pd': pd,
                                'qd': qd,
                                'vm': vm,
                                'base_kv': base_kv
                            })
                        except Exception as e:
                            pass
    return buses


def main():
    output_lines = []

    def log(text=''):
        output_lines.append(text)
        print(text)

    log('=' * 70)
    log('BPA转换结果 vs 标准IEEE30 CDF 潮流对比')
    log('=' * 70)

    # 1. 加载我们的BPA转换结果
    log('\n[1] 我们的BPA转换结果:')
    mpc = convert('data/ieee30.dat')

    log(f'  节点数: {len(mpc.buses)}')
    log(f'  发电机数: {len(mpc.generators)}')
    log(f'  支路数: {len(mpc.branches)}')

    # 统计
    gen_buses = [g.bus for g in mpc.generators]
    log(f'  发电机位置: {sorted(gen_buses)}')

    total_load_p = sum(b.Pd for b in mpc.buses)
    total_load_q = sum(b.Qd for b in mpc.buses)
    log(f'  总负荷: P={total_load_p:.2f} MW, Q={total_load_q:.2f} MVAr')

    # 2. 保存我们的结果用于MATLAB潮流
    savecase(mpc, 'output/case30_ours.m')
    log('  已保存到 output/case30_ours.m')

    # 3. 对比节点数据
    log('\n[2] 节点数据对比:')
    log(f'{"节点":>4} {"类型(我们)":>8} {"Pd(我们)":>10} {"Qd(我们)":>10} {"Vm(我们)":>8}')
    log('-' * 50)

    for bus in mpc.buses[:10]:  # 只显示前10个
        type_name = {1: 'PQ', 2: 'PV', 3: 'Slack'}.get(bus.type, '?')
        log(f'{bus.bus_i:>4} {type_name:>8} {bus.Pd:>10.2f} {bus.Qd:>10.2f} {bus.Vm:>8.4f}')
    log('...')

    # 4. 对比发电机
    log('\n[3] 发电机数据对比:')
    log(f'{"节点":>4} {"Pg":>10} {"Qmax":>10} {"Vg":>8}')
    log('-' * 35)
    for g in mpc.generators:
        log(f'{g.bus:>4} {g.Pg:>10.2f} {g.Qmax:>10.2f} {g.Vg:>8.4f}')

    # 5. 对比支路
    log('\n[4] 支路数据统计:')
    lines = [b for b in mpc.branches if b.ratio == 0]
    trans = [b for b in mpc.branches if b.ratio != 0]
    log(f'  线路: {len(lines)}条')
    log(f'  变压器: {len(trans)}条')

    if trans:
        log('  变压器详情:')
        for t in trans:
            log(f'    {t.fbus}->{t.tbus}: ratio={t.ratio:.4f}')

    # 6. 生成MATLAB对比脚本
    log('\n[5] 生成MATLAB潮流对比脚本...')

    matlab_script = '''% compare_ours_vs_cdf.m
% 对比我们的BPA转换结果与标准IEEE30 CDF数据的潮流结果

cd('G:/大规模电网潮流算例项目');

fid = fopen('output/powerflow_comparison.txt', 'w', 'n', 'UTF-8');
fprintf(fid, 'BPA转换结果 vs 标准IEEE30 CDF 潮流对比\\n');
fprintf(fid, '========================================\\n\\n');

mpopt = mpoption('verbose', 0);

%% [1] 我们的BPA转换结果
fprintf(fid, '[1] BPA转换结果:\\n');
case_ours = struct();
case_ours.version = '2';
case_ours.baseMVA = 100;

% 直接从转换结果构建case
case_ours.bus = [
'''

    # 写入节点数据
    for bus in mpc.buses:
        matlab_script += f"    {bus.bus_i:3d}  {bus.type:1d}  {bus.Pd:8.2f}  {bus.Qd:8.2f}  {bus.Gs:6.2f}  {bus.Bs:6.2f}  1  {bus.Vm:8.4f}  {bus.Va:6.2f}  {bus.baseKV:6.1f}  1  1.1  0.9;\n"

    matlab_script += '''];

% Generator data
case_ours.gen = [
'''

    # 写入发电机数据
    for g in mpc.generators:
        matlab_script += f"    {g.bus:3d}  {g.Pg:8.2f}  0  {g.Qmax:8.2f}  {g.Qmin:8.2f}  {g.Vg:8.4f}  100  1  {g.Pmax:8.2f}  0;\n"

    matlab_script += '''];

% Branch data
case_ours.branch = [
'''

    # 写入支路数据
    for b in mpc.branches:
        matlab_script += f"    {b.fbus:3d}  {b.tbus:3d}  {b.r:10.6f}  {b.x:10.6f}  {b.b:10.6f}  0  0  0  {b.ratio:10.4f}  0  1  -360  360;\n"

    matlab_script += '''];

fprintf(fid, '  节点数: %d, 发电机数: %d, 支路数: %d\\n', size(case_ours.bus,1), size(case_ours.gen,1), size(case_ours.branch,1));

% 运行潮流
results_ours = runpf(case_ours, mpopt);
fprintf(fid, '  收敛: %s, 迭代: %d次\\n', mat2str(results_ours.success), results_ours.iterations);
if results_ours.success
    fprintf(fid, '  总发电: %.2f MW\\n', sum(results_ours.gen(:,2)));
    fprintf(fid, '  网损: %.2f MW\\n', sum(results_ours.gen(:,2))-sum(results_ours.bus(:,3)));
    fprintf(fid, '  电压范围: %.4f - %.4f p.u.\\n', min(results_ours.bus(:,8)), max(results_ours.bus(:,8)));
end

%% [2] 标准IEEE30 CDF数据（从CDF文件手动构建）
fprintf(fid, '\\n[2] 标准IEEE30 CDF数据:\\n');
case_cdf = struct();
case_cdf.version = '2';
case_cdf.baseMVA = 100;

% 从标准CDF文件构建（使用相同的负荷和发电机数据）
case_cdf.bus = [
    1   3   0       0       0   0   1   1.060   0   132  1   1.1  0.9;
    2   2   21.7    12.7    0   0   1   1.043   0   132  1   1.1  0.9;
    3   1   2.4     1.2     0   0   1   1.021   0   132  1   1.1  0.9;
    4   1   7.6     1.6     0   0   1   1.012   0   132  1   1.1  0.9;
    5   2   94.2    19.0    0   0   1   1.010   0   132  1   1.1  0.9;
    6   1   0       0       0   0   1   1.010   0   132  1   1.1  0.9;
    7   1   22.8    10.9    0   0   1   1.002   0   132  1   1.1  0.9;
    8   2   30.0    30.0    0   0   1   1.010   0   132  1   1.1  0.9;
    9   1   0       0       0   0   1   1.051   0   1    1   1.1  0.9;
   10   1   5.8     2.0     0   0   1   1.045   0   33   1   1.1  0.9;
   11   2   0       0       0   0   1   1.082   0   11   1   1.1  0.9;
   12   1  11.2     7.5     0   0   1   1.057   0   33   1   1.1  0.9;
   13   2   0       0       0   0   1   1.071   0   11   1   1.1  0.9;
   14   1   6.2     1.6     0   0   1   1.042   0   33   1   1.1  0.9;
   15   1   8.2     2.5     0   0   1   1.038   0   33   1   1.1  0.9;
   16   1   3.5     1.8     0   0   1   1.045   0   33   1   1.1  0.9;
   17   1   9.0     5.8     0   0   1   1.040   0   33   1   1.1  0.9;
   18   1   3.2     0.9     0   0   1   1.028   0   33   1   1.1  0.9;
   19   1   9.5     3.4     0   0   1   1.026   0   33   1   1.1  0.9;
   20   1   2.2     0.7     0   0   1   1.030   0   33   1   1.1  0.9;
   21   1  17.5    11.2     0   0   1   1.033   0   33   1   1.1  0.9;
   22   1   0       0       0   0   1   1.033   0   33   1   1.1  0.9;
   23   1   3.2     1.6     0   0   1   1.027   0   33   1   1.1  0.9;
   24   1   8.7     6.7     0   0   1   1.021   0   33   1   1.1  0.9;
   25   1   0       0       0   0   1   1.017   0   33   1   1.1  0.9;
   26   1   3.5     2.3     0   0   1   1.000   0   33   1   1.1  0.9;
   27   1   0       0       0   0   1   1.023   0   33   1   1.1  0.9;
   28   1   0       0       0   0   1   1.007   0   132  1   1.1  0.9;
   29   1   2.4     0.9     0   0   1   1.003   0   33   1   1.1  0.9;
   30   1  10.6     1.9     0   0   1   0.992   0   33   1   1.1  0.9;
];

case_cdf.gen = [
    1   0      0  260.2  -16.1  1.060  100  1  0  0;
    2  40.0    0   40.0   50.0  1.043  100  1  80  0;
    5   0      0    0     37.0  1.010  100  1  0  0;
    8   0      0    0     37.3  1.010  100  1  0  0;
   11   0      0    0     16.2  1.082  100  1  0  0;
   13   0      0    0     10.6  1.071  100  1  0  0;
];

case_cdf.branch = [
    1   2  0.0192  0.0575  0.0528  0  0  0  0       0  1  -360 360;
    1   3  0.0452  0.1652  0.0408  0  0  0  0       0  1  -360 360;
    2   4  0.0570  0.1737  0.0368  0  0  0  0       0  1  -360 360;
    3   4  0.0132  0.0379  0.0084  0  0  0  0       0  1  -360 360;
    2   5  0.0472  0.1983  0.0418  0  0  0  0       0  1  -360 360;
    2   6  0.0581  0.1763  0.0374  0  0  0  0       0  1  -360 360;
    4   6  0.0119  0.0414  0.0090  0  0  0  0       0  1  -360 360;
    5   7  0.0460  0.1160  0.0204  0  0  0  0       0  1  -360 360;
    6   7  0.0267  0.0820  0.0170  0  0  0  0       0  1  -360 360;
    6   8  0.0120  0.0420  0.0090  0  0  0  0       0  1  -360 360;
    6   9  0       0.2080  0       0  0  0  0.978   0  1  -360 360;
    6  10  0       0.5560  0       0  0  0  0.969   0  1  -360 360;
    9  11  0       0.2080  0       0  0  0  0       0  1  -360 360;
    9  10  0       0.1100  0       0  0  0  0       0  1  -360 360;
    4  12  0       0.2560  0       0  0  0  0.932   0  1  -360 360;
   12  13  0       0.1400  0       0  0  0  0       0  1  -360 360;
   12  14  0.1231  0.2559  0       0  0  0  0       0  1  -360 360;
   12  15  0.0662  0.1304  0       0  0  0  0       0  1  -360 360;
   12  16  0.0945  0.1987  0       0  0  0  0       0  1  -360 360;
   14  15  0.2210  0.1997  0       0  0  0  0       0  1  -360 360;
   16  17  0.0524  0.1923  0       0  0  0  0       0  1  -360 360;
   15  18  0.1073  0.2185  0       0  0  0  0       0  1  -360 360;
   18  19  0.0639  0.1292  0       0  0  0  0       0  1  -360 360;
   19  20  0.0340  0.0680  0       0  0  0  0       0  1  -360 360;
   10  20  0.0936  0.2090  0       0  0  0  0       0  1  -360 360;
   10  17  0.0324  0.0845  0       0  0  0  0       0  1  -360 360;
   10  21  0.0348  0.0749  0       0  0  0  0       0  1  -360 360;
   10  22  0.0727  0.1499  0       0  0  0  0       0  1  -360 360;
   21  22  0.0116  0.0236  0       0  0  0  0       0  1  -360 360;
   15  23  0.1000  0.2020  0       0  0  0  0       0  1  -360 360;
   22  24  0.1150  0.1790  0       0  0  0  0       0  1  -360 360;
   23  24  0.1320  0.2700  0       0  0  0  0       0  1  -360 360;
   24  25  0.1885  0.3292  0       0  0  0  0       0  1  -360 360;
   25  26  0.2544  0.3800  0       0  0  0  0       0  1  -360 360;
   25  27  0.1093  0.2087  0       0  0  0  0       0  1  -360 360;
   28  27  0       0.3960  0       0  0  0  0.968   0  1  -360 360;
   27  29  0.2198  0.4153  0       0  0  0  0       0  1  -360 360;
   27  30  0.3202  0.6027  0       0  0  0  0       0  1  -360 360;
   29  30  0.2399  0.4533  0       0  0  0  0       0  1  -360 360;
    8  28  0.0636  0.2000  0.0428  0  0  0  0       0  1  -360 360;
    6  28  0.0169  0.0599  0.0130  0  0  0  0       0  1  -360 360;
];

fprintf(fid, '  节点数: %d, 发电机数: %d, 支路数: %d\\n', size(case_cdf.bus,1), size(case_cdf.gen,1), size(case_cdf.branch,1));

results_cdf = runpf(case_cdf, mpopt);
fprintf(fid, '  收敛: %s, 迭代: %d次\\n', mat2str(results_cdf.success), results_cdf.iterations);
if results_cdf.success
    fprintf(fid, '  总发电: %.2f MW\\n', sum(results_cdf.gen(:,2)));
    fprintf(fid, '  网损: %.2f MW\\n', sum(results_cdf.gen(:,2))-sum(results_cdf.bus(:,3)));
    fprintf(fid, '  电压范围: %.4f - %.4f p.u.\\n', min(results_cdf.bus(:,8)), max(results_cdf.bus(:,8)));
end

%% [3] 详细对比
fprintf(fid, '\\n[3] 电压对比:\\n');
fprintf(fid, 'Bus   Vm(ours)  Vm(CDF)   Diff      Va(ours)  Va(CDF)   Diff\\n');
fprintf(fid, '----  --------  --------  --------  --------  --------  --------\\n');
if results_ours.success && results_cdf.success
    for i = 1:size(case_ours.bus,1)
        vm_diff = results_ours.bus(i,8) - results_cdf.bus(i,8);
        va_diff = results_ours.bus(i,9) - results_cdf.bus(i,9);
        fprintf(fid, '%4d  %8.4f  %8.4f  %8.4f  %8.2f  %8.2f  %8.2f\\n', ...
            i, results_ours.bus(i,8), results_cdf.bus(i,8), vm_diff, ...
            results_ours.bus(i,9), results_cdf.bus(i,9), va_diff);
    end
end

fprintf(fid, '\\n[4] 结论:\\n');
if results_ours.success && results_cdf.success
    vm_max_diff = max(abs(results_ours.bus(:,8) - results_cdf.bus(:,8)));
    va_max_diff = max(abs(results_ours.bus(:,9) - results_cdf.bus(:,9)));
    fprintf(fid, '  电压最大差异: %.6f p.u.\\n', vm_max_diff);
    fprintf(fid, '  相角最大差异: %.4f 度\\n', va_max_diff);
    if vm_max_diff < 0.001
        fprintf(fid, '\\n  结论: BPA转换结果与标准CDF数据潮流结果一致!\\n');
    else
        fprintf(fid, '\\n  结论: 存在差异，需进一步分析\\n');
    end
end

fclose(fid);
fprintf('结果已保存到: output/powerflow_comparison.txt\\n');
'''

    with open('tests/compare_ours_vs_cdf.m', 'w', encoding='utf-8') as f:
        f.write(matlab_script)

    log('  MATLAB脚本已保存')

    # 保存对比结果
    with open('output/comparison_summary.txt', 'w', encoding='utf-8') as f:
        f.write('\n'.join(output_lines))

    log('\n对比摘要已保存到 output/comparison_summary.txt')


if __name__ == '__main__':
    main()