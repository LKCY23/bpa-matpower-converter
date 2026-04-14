# 2016FD MATPOWER MVP 当前状态总结

## 日期
2026-04-14

## 最终测试结果

### PF (FDXB solver)
- `success = 0` (未收敛)
- `iterations = 60`
- `Vm_min = 0.9000`
- `Vm_max = 1.0500`
- `NaN generators = 1` (从原始18降到1)

### OPF
- 数值失败（雅可比矩阵接近奇异，RCOND ~ 1e-17）

## 已完成的修复

### 1. Qmax/Qmin顺序颠倒修复
在 `feasibility.py` 的 `fill_matpower_defaults()` 中添加逻辑：
- 当 Qmax < Qmin 时，自动交换两者
- 确保 Qmax > 0, Qmin < 0

### 2. Near-zero PV pair 电压控制冲突修复
新增 `resolve_near_zero_pv_pairs()` 函数：
- 检测阻抗 x <= 0.001 的分支连接的两个 PV bus
- 将发电量较小的 PV bus 转换为 PQ bus
- 共转换约90个冲突 PV bus

### 3. 紧Q限制扩展
- 对 Qmax < 2*Pg 或 Qmin > -0.5*Pg 的 PV bus 扩展 Q 限制
- 确保足够的无功调节能力

## 剩余问题

### bus9051 NaN 问题
- bus9050 和 bus9051 都是 PV bus，设定相同 Vg=0.99
- 通过阻抗 x=0.078 的分支连接
- MATPOWER Q限制执行时产生 NaN
- 无法将任一转换为 PQ（会导致区域失去电压控制）

### 不收敛问题
- 即使电压稳定 (0.9-1.05)，功率失配仍未收敛
- 可能是：
  - 系统存在局部静态等值不自洽
  - DC line 功率与网络功率平衡冲突
  - 某些节点承受过大 P/Q mismatch

## 下一步可能的尝试

1. **bus9051 深入分析**：检查其网络拓扑，是否有其他连接点可支持电压
2. **功率平衡分析**：识别最大 P/Q mismatch 节点
3. **dcline 参数微调**：尝试调整 Loss0/Loss1 或 Pmin/Pmax
4. **solver 参数**：尝试不同的收敛容差或步长控制
5. **分区求解**：将网络分区，分别求解后再合并

## 文件位置

- Case: `output/case2016fd_matpower_mvp.m`
- Audit: `output/case2016fd_matpower_mvp_audit.txt`
- Summary: `output/case2016fd_matpower_mvp_summary.txt`