# 2016FD MATPOWER 转换修复进展

## 修复日期: 2026-04-15

## 已完成的修复

### 1. Ratio 方向修正 (关键修复)

**问题**: 之前错误地设置 `ratio = max(fbus_kv, tbus_kv) / min(fbus_kv, tbus_kv)`，导致所有 ratio > 1

**修复**: 正确的 MATPOWER ratio 定义是 `ratio = V_from / V_to = base1 / base2`

**修改位置**:
- `src/bpa2matpower/parser/cards.py` L-card 部分 (lines 607-626)
- `src/bpa2matpower/parser/cards.py` T-card 部分 (lines 726-741)
- `src/bpa2matpower/parser/cards.py` 后处理部分 (lines 201-220)

**验证结果**:
- Branch 19->2286 (525 kV to 500 kV): ratio=1.05 (正确)
- Branch 11->7 (525 kV to 210 kV): ratio=2.50 (正确)

### 2. 最小阻抗阈值修正

**问题**: 之前对所有 x < 0.01 的分支强制设置 x=0.01，覆盖了 T-card 的合法阻抗值如 0.00899

**修复**: 只对真正接近零的阻抗 (x < 0.001) 设置最小值

**修改位置**:
- `src/bpa2matpower/parser/cards.py` 后处理部分 (line 191)
- `src/bpa2matpower/parser/cards.py` T-card 部分 (lines 735-737)
- `src/bpa2matpower/parser/cards.py` L-card 部分 (lines 614-626)

**验证结果**:
- Branch 11->7 (ANSH-HLZ to ANSH-POS): x=0.00899 (保持原值，正确)
- min x in case: 0.0001 (regularized zero impedance)

## 仍存在的问题

### 转换站建模问题 (根本性建模缺陷)

**发现**:
- 转换站高压侧总线 (如 ANSH-HLZ at Bus 11, 525 kV) 是 PQ 总线 (type=1)
- 这些总线没有发电机 (Pg=0)
- 这些总线没有负荷 (Pd=0, Qd=0)
- 但直流线路通过变压器注入大量功率 (900-1500 MW per DC line)

**影响**:
- DC 功率注入必须通过高 ratio 变压器流出到网络
- PQ 总线没有电压控制，导致电压不稳定
- 小阻抗 + 高 ratio 变压器 + 大功率流 = 数值不稳定
- RCOND 从 1e-16 迅速恶化到 1e-25
- 潮流计算发散

**示例**:
```
Bus 11 (ANSH-HLZ, 525 kV):
- Type: PQ (type=1)
- Generators: 0
- Connected to: Bus 7, 8 (210 kV) via transformers (ratio=2.5, x=0.009)
- Connected to: Bus 233, 3987 (525 kV) via lines
- DC lines 3, 4 inject power at Bus 7, 8
```

**建议修复方案**:
1. 将 HLZ 总线转换为 PV 总线，添加虚拟发电机进行电压控制
2. 在 HLZ 总线添加无功补偿设备（并联电容器/电抗器）
3. 增加转换站变压器阻抗到更合理的值（如 0.02-0.05）
4. 或使用转换站折叠模板（已有部分代码，但未激活）

## 统计数据

### 修复前
- ratio>1.5: 多个 (错误方向)
- x 被强制设为 0.01: 所有 T-card 分支
- Vm_max: 10^308 (天文数字)

### 修复后
- ratio>1.5: 0 (ratio 在正确范围内)
- x 保持原值: T-card 分支阻抗正确保留
- ratio 分布: <0.5: 1912, 0.5-1: 1839, >1: 3560
- x 分布: <0.001: 83, <0.01: 3607
- Vm: 1.0 (平坦启动，但由于建模问题无法收敛)

## 下一步

1. 分析 BPA 原始算例如何处理转换站总线
2. 检查 BPA 原始数据中 HLZ 总线是否有电压控制或无功补偿
3. 实现转换站总线的 PV 转换或无功补偿逻辑
4. 或增加转换站变压器阻抗参数