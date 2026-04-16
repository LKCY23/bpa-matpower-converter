# 2016FD 方案A实施计划：参数修复优先策略

## 设计日期
2026-04-16

## 目标

**渐进式策略的第一阶段：通过参数修复实现完整11639节点网络的收敛**

保留所有原始拓扑连接，只修改参数，不删除或合并节点。

---

## 问题诊断

### 当前case状态（case2016fd_matpower_mvp.m）

| 指标 | 数值 | 状态 |
|------|------|------|
| 总母线数 | 11,639 | ✓ 保留完整 |
| 总分支数 | 14,110 | ✓ 保留完整 |
| 雅可比RCOND | ~1e-20 | ✗ 奇异 |
| NR收敛 | success=0, iter=10 | ✗ 失败 |
| 电压范围 | 0.0-16483 | ✗ 爆炸 |

### 已定位的根本问题

#### 问题1：阻抗阈值不统一

**代码层面：**
- `cards.py`的`get_mpc()`：min_x=0.001（第191-195行）
- `dc_heuristic.py`的`regularize_zero_impedance_branches()`：x_pu=1e-4（第343-356行）
- `build_matpower_ready_case()`调用参数：zero_branch_x_pu=1e-4（第407行）

**实际数据：**
- 最小阻抗：0.0001（而非预期的0.001）
- x<0.001的分支：1185条
- x<0.01的分支：4789条

**影响：**
- 雅可比矩阵元素接近无穷大
- RCOND ~1e-20，矩阵数值奇异

#### 问题2：207条极端KV ratio分支

**典型例子：**
- Branch 5124: 0.7kV → 38.5kV (ratio=55)
- Branch 6266: 115kV → 1kV (ratio=115)
- Branch 6335-6338: 1kV连接230kV (ratio=230)

**问题分析：**
- 这些分支连接极端电压等级差异的母线
- 即使设置ratio=0（MATPOWER用baseKV处理），仍导致数值不稳定
- 可能的原因：
  - BPA原始数据中的站连接/变压器建模
  - 极小阻抗导致功率流对电压极度敏感
  - 0.7kV/1kV可能是虚拟节点或站内过渡节点

**影响：**
- 电压爆炸到16483 pu
- 9239个母线电压偏离正常范围（0.5-1.5）

#### 问题3：ratio处理逻辑可能不完整

**当前代码（cards.py）：**
- 第205-219行：跨电压分支ratio强制设为0
- 第728-735行：T卡跨电压ratio设为0
- 第609-617行：L卡跨电压ratio设为0

**疑问：**
- 这些修复是否覆盖所有跨电压分支？
- 1060条ratio>0的分支是否都正确？
- ratio=0是否足够解决极端KV ratio问题？

---

## 实施方案

### 修复策略1：统一并提高阻抗阈值

**目标：**
- 统一阻抗处理逻辑，避免阈值不一致
- 提高最小阻抗阈值，防止雅可比奇异

**方案A选项：**

| 阈值 | 预期效果 | 风险 |
|------|----------|------|
| **x_min=0.001** | 1185条分支提高到0.001 | 可能仍不够稳定 |
| **x_min=0.01** | 4789条分支提高到0.01 | 更稳定，但可能改变物理特性 |
| **x_min=0.1** | 10455条分支提高到0.1 | 最稳定，但大幅改变阻抗 |

**推荐：渐进式阈值测试**

阶段1：先测试x_min=0.01（中等阈值）
- 如果成功：得到收敛case
- 如果失败：继续提高到x_min=0.05或0.1

**实施位置：**

统一修改`dc_heuristic.py`的`regularize_zero_impedance_branches()`：

```python
def regularize_zero_impedance_branches(case: MATPOWERCase, x_pu: float = 0.01) -> MATPOWERCase:
    """
    Build a copy with zero-impedance branches regularized for MATPOWER.

    提高阈值到x_pu=0.01以防止雅可比矩阵奇异。
    """
    patched = deepcopy(case)
    for branch in patched.branches:
        # 扩展条件：abs(branch.x) < x_pu时都设置最小值
        if abs(branch.x) < x_pu:
            branch.x = x_pu
    patched.case_name = f"{patched.case_name}_reg" if patched.case_name else "reg"
    return patched
```

同步修改`build_matpower_ready_case()`默认参数：

```python
def build_matpower_ready_case(
    case: MATPOWERCase,
    *,
    ...
    regularize_zero_branches: bool = True,
    zero_branch_x_pu: float = 0.01,  # 从1e-4提高到0.01
    ...
) -> MATPOWERCase:
```

**验证步骤：**
1. 重新生成case
2. 统计阻抗分布：x<0.01的分支应减少到0或接近0
3. 测试NR收敛
4. 检查雅可比RCOND是否改善

---

### 修复策略2：处理极端KV ratio分支

**诊断步骤：**

首先需要明确这些极端KV ratio分支的来源：

```matlab
% 分析脚本：identify_extreme_kv_ratio_branches.m
% 输出207条分支的详细信息：
% - 分支编号、两端母线编号、电压等级、阻抗、ratio
% - 检查是否为站连接、变压器抽头、或异常数据
```

**处理方案（待诊断后确定）：**

#### 选项A：提高这些分支的阻抗

如果是站连接或变压器抽头导致的极小阻抗：

```python
# 在regularize_zero_impedance_branches()中增加逻辑
for branch in patched.branches:
    fbus_kv = bus_by_id[branch.fbus].baseKV
    tbus_kv = bus_by_id[branch.tbus].baseKV
    kv_ratio = max(fbus_kv, tbus_kv) / min(fbus_kv, tbus_kv) if min(fbus_kv, tbus_kv) > 0 else 1.0

    # 极端KV ratio分支设置更高阻抗
    if kv_ratio > 50 and abs(branch.x) < 0.1:
        branch.x = max(0.1, kv_ratio / 100.0)  # 根据KV ratio调整阻抗
```

**原理：**
- KV ratio越大，功率流对电压越敏感
- 需要更高的阻抗来缓冲这种敏感性
- 例如：ratio=55 → x=0.55，ratio=230 → x=2.3

#### 选项B：删除或合并极端节点

如果诊断发现这些是虚拟节点或站内过渡节点：

```python
# 合理合并0.7kV/1kV等极端低压节点到相邻高压节点
# 但保留物理意义的发电机和负荷节点
```

**风险：**
- 改变拓扑结构，偏离"方案A：只改参数"的目标
- 需要谨慎判断哪些节点可以合并

#### 选项C：设置专门的ratio值

尝试为极端KV ratio分支设置非零ratio：

```python
if kv_ratio > 50:
    # 设置ratio补偿KV差异
    branch.ratio = kv_ratio / 10.0  # 例如ratio=5.5，23.0
```

**问题：**
- MATPOWER的ratio是tap微调（接近1.0），不是电压比
- 设置大ratio可能导致其他问题

**推荐：先用选项A测试阻抗提高**

---

### 修复策略3：验证并完善ratio处理

**目标：**
- 确保1060条ratio>0的分支都正确
- 验证ratio=0处理是否覆盖所有跨电压分支

**验证步骤：**

```matlab
% 分析脚本：validate_ratio_handling.m
% 检查：
% 1. 所有ratio>0的分支是否在同电压等级内（KV差异<1kV）
% 2. 所有跨电压分支是否ratio=0
% 3. ratio near 1的分支是否合理（tap微调）
```

**完善代码（如果需要）：**

```python
# 在cards.py的get_mpc()中增加更严格的检查
for br in mpc.branches:
    fbus_kv = None
    tbus_kv = None
    for bus in mpc.buses:
        if bus.bus_i == br.fbus:
            fbus_kv = bus.baseKV
        if bus.bus_i == br.tbus:
            tbus_kv = bus.baseKV

    if fbus_kv and tbus_kv:
        kv_diff = abs(fbus_kv - tbus_kv)
        kv_ratio = max(fbus_kv, tbus_kv) / min(fbus_kv, tbus_kv)

        # 更严格的ratio检查
        if kv_diff > 1.0:  # 跨电压分支
            if abs(br.ratio) > 0.001:  # 应该是ratio=0
                br.ratio = 0.0
                # 记录修复日志
        else:  # 同电压等级
            if abs(br.ratio) > 0.001 and abs(br.ratio - 1.0) > 0.2:
                # ratio偏离1.0太大，可能是错误
                br.ratio = 0.0  # 或者设置为合理值
```

---

### 修复策略4：Q限制和PV-PV冲突（已完成）

**当前状态：**
- Qmax/Qmin顺序修复已生效（feasibility.py第469-491行）
- 测试显示Q限制无问题

**无需进一步修复。**

---

## 实施步骤

### 步骤1：统一阻抗阈值

**修改文件：**
- `src/bpa2matpower/dc_heuristic.py`
  - `regularize_zero_impedance_branches()`函数
  - `build_matpower_ready_case()`默认参数

**阈值：x_min=0.01**

**验证：**
```matlab
% 运行analyze_impedance_after_fix.m
% 统计阻抗分布变化
```

### 步骤2：诊断极端KV ratio分支

**创建诊断脚本：**
```matlab
% identify_extreme_kv_ratio_branches.m
% 输出207条分支的详细信息
```

**决策：**
- 根据诊断结果选择处理方案（A/B/C）
- 推荐先用方案A（提高阻抗）测试

### 步骤3：处理极端KV ratio分支

**根据诊断结果实施：**
- 如果是极小阻抗问题：实施策略2选项A
- 如果是虚拟节点：谨慎考虑选项B
- 如果ratio逻辑有问题：完善策略3

### 步骤4：重新生成case并测试

**命令：**
```bash
python tools/build_2016fd_matpower_mvp_case.py
matlab -batch "run('analyze_current_case.m')"
```

**测试指标：**
- NR收敛（success=1?）
- 迭代次数（<20?）
- 电压范围（0.5-1.5?）
- 雅可比RCOND（>1e-10?）

### 步骤5：渐进式提高阈值（如果步骤4失败）

**如果x_min=0.01仍失败：**
- 测试x_min=0.05
- 测试x_min=0.1
- 测试x_min=0.5

**记录每次测试结果，选择最优阈值。**

---

## 成功标准

### 方案A阶段1成功标准

| 指标 | 目标 | 可接受 |
|------|------|---------|
| **NR收敛** | success=1 | success=1 |
| **迭代次数** | <20 | <50 |
| **电压范围** | 0.8-1.2 | 0.5-1.5 |
| **雅可比RCOND** | >1e-10 | >1e-15 |
| **母线数** | 11639（完整） | >10000 |
| **拓扑修改** | 无（只改参数） | <100节点合并 |

### 如果阶段1失败

进入方案B阶段：
- 节点过滤策略
- 渐进式扩展

---

## 风险评估

### 风险1：阻抗阈值过高改变物理特性

**问题：**
- x_min=0.01可能改变4789条分支的阻抗
- 影响功率流分布和损耗计算

**缓解：**
- 记录所有修改的原始值和修改值
- 对比修改前后的功率流结果
- 如果偏差过大，降低阈值

### 风险2：极端KV ratio分支处理不当

**问题：**
- 可能误删或误合并重要节点
- 可能掩盖原始数据中的真实问题

**缓解：**
- 详细诊断207条分支的来源
- 优先用阻抗调整而非删除节点
- 记录所有处理决策和理由

### 风险3：参数修复仍无法收敛

**问题：**
- 方案A可能仍然失败
- 需要退回到方案B（节点过滤）

**缓解：**
- 渐进式阈值测试
- 记录每次测试结果
- 如果阈值提高到极限仍失败，承认方案A不足，转向方案B

---

## 实施时间估算

| 步骤 | 工作量 | 时间 |
|------|--------|------|
| 步骤1：统一阻抗阈值 | 修改2个函数 | 1小时 |
| 步骤2：诊断极端KV分支 | 编写诊断脚本 | 2小时 |
| 步骤3：处理极端KV分支 | 根据诊断实施 | 3-5小时 |
| 步骤4：测试验证 | 运行并分析 | 1小时 |
| 步骤5：渐进式测试（如果需要） | 多次测试 | 2-3小时 |
| **总计** | | **7-12小时** |

---

## 下一步行动

**立即开始：**
1. 修改`dc_heuristic.py`统一阻抗阈值到x_min=0.01
2. 创建诊断脚本分析207条极端KV ratio分支
3. 根据诊断结果选择处理方案

**预期：**
- 如果阻抗阈值和极端KV分支处理得当
- 可能直接得到11639节点的收敛case
- 完成方案A阶段1目标

---

## 文档和审计

**需要生成的文档：**
- 参数修复审计报告（记录所有修改）
- 测试结果报告（每次阈值测试）
- 最终case总结（成功或失败原因）

**如果成功：**
- 得到完整网络的收敛case
- 可用于与BPA结果对比
- 达成项目目标

**如果失败：**
- 明确失败原因和修复尝试
- 退回到方案B（节点过滤）
- 继续渐进式策略