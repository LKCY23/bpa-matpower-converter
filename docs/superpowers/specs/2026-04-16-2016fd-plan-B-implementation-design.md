# 2016FD Plan B实施设计：物理准确性优先的转换器修正策略

## 设计日期
2026-04-16

## 背景：Plan A失败教训

### Plan A执行结果

**测试历程：**
| 测试 | 阻抗阈值 | x<0.01分支 | NR收敛 | 电压范围 | 状态 |
|------|----------|------------|--------|----------|------|
| 原始 | 0.0001 | 4,789 | ✗ | 0-16,483V | 初始问题 |
| Task14(冲突) | 0.01 | 1,185 | ✗ | 0-25,981V | 发现bug |
| Task14(修复后) | 0.01统一 | 0 | ✗ | 0-832,338V | 失败更严重 |
| Task11测试 | 0.05 | 修改8,499 | ✗ | 1.05-1.28pu | 失败 |
| Task11测试 | 0.10 | 修改10,440 | ✗ | 1.05-1.64pu | 失败 |
| Task11测试 | 0.50 | 修改13,279 | ✗ | 0.21-1.05pu | 失败 |

### Plan A失败的根本原因

**核心矛盾：数值稳定 ≠ 物理正确**

Plan A证明了：
- ✓ 数值问题解决了（x<0.01从4,789降到0）
- ✗ 但物理拓扑被破坏（修改8,000-13,000条分支）
- ✗ 导致雅可比病态更严重（RCOND从1e-17降到1e-52）
- ✗ 收敛失败反而更严重（电压爆炸从16kV到832kV）

**关键教训：**
- 阻抗patch无法解决建模语义错误
- 提高阈值反而破坏功率流物理路径
- 问题不是"数值太小"，而是"ratio语义错误"

### 根本问题：转换器的变压器建模错误

**实际数据证据：**

从诊断脚本发现：
- **1,183条跨电压分支ratio错误**
  - 611条T卡ratio≈1.0（应该是电压比）
  - 572条L卡ratio=0（跨电压分支未设置ratio）

**具体例子：**
- 分支11-7：525kV→210kV变压器
  - 实际ratio：1.0014 ✗
  - 正确ratio：2.50 ✓
  - 错误量：1.50（MATPOWER认为电压等级等价）

- 分支9044-9047：38.5kV→115kV变压器
  - 实际ratio：0.9825 ✗
  - 正确ratio：3.0 ✓
  - 错误量：2.02

**207条极端KV ratio分支：**
- 115.0kV→1.0kV：157条（ratio=115）
- 0.7kV→230kV：3条（ratio=328.6）
- 115kV→0.1kV：1条（ratio=1150）
- **所有这些分支ratio=0.0000**（未设置）

**ratio错误的后果：**
- MATPOWER误认为不同电压等级电气等价
- 电压计算混乱（525kV侧和210kV侧被视为同电压）
- 导致雅可比矩阵病态（电压对功率流极度敏感）

---

## Plan B目标

### 核心目标

**修正转换器的ratio计算错误，保持完整拓扑，明确区分"转换器bug"和"拓扑问题"**

### 与老师需求的关系

老师要求："需要将算法结果和BPA结果对比，所以需要一个尽可能接近原始完整电网的case"

**Plan B如何满足：**
- ✓ 修正转换器bug（ratio错误）→ 与BPA保持物理一致性
- ✓ 保留全部11,639节点 → 拓扑完整
- ✓ 不合并、不删除任何节点 → 与BPA结构一致
- ✓ ratio基于实际电压等级 → 物理准确性保证

### 设计原则

1. **最小修改原则**
   - 仅修正ratio计算（转换器bug）
   - 不改变其他转换逻辑
   - 不修改拓扑结构

2. **物理准确性优先**
   - ratio必须基于实际电压等级差异
   - 不能数值patch（Plan A失败教训）
   - 保持变压器物理建模正确性

3. **完整保留拓扑**
   - 保持全部11,639节点
   - 不合并任何节点
   - 不删除任何节点

4. **诊断清晰原则**
   - 明确区分ratio修正vs拓扑问题
   - 如果失败，能诊断具体原因
   - 为后续决策（Plan C）提供依据

---

## Plan B架构：三层次设计

```
┌─────────────────────────────────────────────────────┐
│  Layer 1: 转换器修正（核心层）                         │
│                                                       │
│  修正对象：cards.py的ratio计算逻辑                    │
│  - T卡ratio计算修正（611条变压器）                    │
│  - L卡跨电压ratio处理（572条跨电压线路）              │
│  - 保持其他转换逻辑不变                               │
│                                                       │
│  修正策略：                                           │
│  - ratio = V_from / V_to (基于bus baseKV)            │
│  - 不是基于tap字段解析（已证明错误）                  │
│  - 使用高压侧/低压侧的baseKV比值                      │
│                                                       │
│  验证方法：                                           │
│  - 检查跨电压分支ratio分布                           │
│  - ratio应该等于电压比（如525/210=2.5）              │
│  - T卡ratio>1，L卡跨电压ratio=0（MATPOWER标准）      │
└─────────────────────────────────────────────────────┘
                        ↓
┌─────────────────────────────────────────────────────┐
│  Layer 2: 拓扑保持（保守策略层）                       │
│                                                       │
│  执行策略：                                           │
│  - 不合并任何节点                                     │
│  - 不删除任何节点                                     │
│  - 保持所有11,639节点完整                            │
│  - 保持所有14,110分支连接                            │
│                                                       │
│  与Plan A区别：                                       │
│  - Plan A：修改4,789-13,279条分支阻抗（破坏拓扑）    │
│  - Plan B：仅修正1,183条ratio（保持拓扑）            │
│                                                       │
│  物理一致性保证：                                     │
│  - 每个节点的baseKV不变                              │
│  - 每条分支的连接关系不变                            │
│  - 仅ratio值根据电压等级重新计算                      │
└─────────────────────────────────────────────────────┘
                        ↓
┌─────────────────────────────────────────────────────┐
│  Layer 3: 测试验证和诊断（决策层）                     │
│                                                       │
│  验证步骤：                                           │
│  1. ratio分布验证                                    │
│     - 跨电压分支ratio = voltage_ratio                │
│     - T卡ratio>1（变压器建模正确）                   │
│     - L卡ratio=0（MATPOWER用baseKV处理）            │
│                                                       │
│  2. 拓扑完整性验证                                   │
│     - bus count = 11,639                             │
│     - branch count = 14,110                          │
│     - 所有连接关系保留                               │
│                                                       │
│  3. NR收敛测试                                       │
│     - runpf success=1?                              │
│     - iterations < 50?                              │
│     - Vm range 0.5-1.5?                             │
│                                                       │
│  诊断决策：                                           │
│  - 成功：Plan B完成，交付case                        │
│  - 失败+电压爆炸：触发Plan C（拓扑问题）             │
│  - 失败+电压正常：可能是Q限制等其他问题              │
└─────────────────────────────────────────────────────┘
```

---

## Layer 1详细设计：转换器修正

### 问题定位：ratio计算错误的具体位置

**从之前分析已知：**

**T卡解析（cards.py）：**
- 位置：`_parse_transformer_card()`函数（约第667-750行）
- 错误代码段：
  ```python
  # 第706-724行：ratio计算逻辑
  if len(line) >= 72:
      tap1 = self._safe_float(line, 62, 67, base1)
      tap2 = self._safe_float(line, 67, 72, base2)

      # BPA格式：tap字段存储的是实际电压值(kV)
      if 0 < tap1 < 2 and base1 > 10:
          tap1 = tap1 * base1  # 标幺值转kV
      if 0 < tap2 < 2 and base2 > 10:
          tap2 = tap2 * base2

      if base1 > 0 and base2 > 0 and tap1 > 0 and tap2 > 0:
          ratio = (tap1 / base1) / (tap2 / base2)
  ```

**错误分析：**
- 问题1：tap字段解析可能错误（为什么tap≈base导致ratio≈1.0？）
- 问题2：跨电压变压器ratio强制设为0（第728-735行）
- 问题3：同电压变压器ratio≈1.0正确，但跨电压ratio应该是电压比

**L卡解析（cards.py）：**
- 位置：`_parse_line_card()`函数（约第560-640行）
- 错误代码段：
  ```python
  # 第609-617行：ratio设置逻辑
  ratio = 0.0
  if abs(base1 - base2) > 1.0:  # 不同电压等级
      # 跨电压线路 - ratio=0，让MATPOWER用baseKV处理
      if abs(x) < 0.1:
          ratio = 0.0
          if abs(x) < 0.001:
              x = 0.001
          branch_type = "T"
  ```

**错误分析：**
- L卡跨电压分支ratio=0是MATPOWER标准做法 ✓
- 但需要识别这些是变压器（branch_type="T"），不是普通线路
- 需要确保这些分支在MATPOWER中被正确处理

### 修正策略：基于bus baseKV重新计算ratio

**核心思路：**

不是依赖tap字段解析（已证明不可靠），而是直接基于bus的baseKV计算ratio。

**修正方案：**

**对于T卡（变压器）：**

```python
def _parse_transformer_card(self, line: str) -> Optional[Branch]:
    """
    解析变压器卡（T卡）- 修正版
    """
    # ... [现有解析逻辑保持不变，到ratio计算部分]

    # === 修正：ratio计算逻辑 ===
    ratio = 0.0

    # 策略：基于bus baseKV计算ratio，不依赖tap字段
    if abs(base1 - base2) > 1.0:  # 跨电压变压器
        # 跨电压变压器：ratio = 高压侧baseKV / 低压侧baseKV
        # MATPOWER标准：ratio>1表示降压变压器
        if base1 > base2:
            ratio = base1 / base2  # 例如：525/210 = 2.5
        else:
            ratio = base2 / base1  # 例如：210/525 = 4.0

        # 记录修正信息用于审计
        self._log_ratio_fix(bus1_key, bus2_key, original_ratio, ratio, "T卡跨电压修正")

    else:  # 同电压等级变压器
        # 尝试从tap字段读取微调值
        if len(line) >= 72:
            tap1 = self._safe_float(line, 62, 67, base1)
            tap2 = self._safe_float(line, 67, 72, base2)

            # tap接近base时，计算相对偏移
            if tap1 > 0 and tap2 > 0:
                if abs(tap1 - base1) < 10 and abs(tap2 - base2) < 10:
                    # tap在base附近，这是tap微调
                    ratio = (tap1 / base1) / (tap2 / base2)
                    # ratio应该接近1.0（±10%范围内）
                    if abs(ratio - 1.0) > 0.2:
                        ratio = 1.0  # 异常值修正为标准值
                else:
                    # tap远离base，可能是电压值但解析错误
                    ratio = 1.0  # 保守策略：同电压变压器ratio=1.0

        # 如果ratio解析失败，设置为1.0（同电压变压器标准值）
        if ratio == 0.0:
            ratio = 1.0

    # === 保持最小阻抗逻辑 ===
    if abs(x) < 0.001:
        x = 0.001  # 防止雅可比奇异（保留Plan A的正确部分）
```

**对于L卡（线路）：**

```python
def _parse_line_card(self, line: str) -> Optional[Branch]:
    """
    解析线路卡（L卡）- 修正版
    """
    # ... [现有解析逻辑保持不变，到ratio设置部分]

    # === 修正：跨电压L卡识别和ratio处理 ===
    ratio = 0.0
    branch_type = "L"  # 默认线路类型

    if abs(base1 - base2) > 1.0:  # 跨电压等级
        # 检查阻抗：极小阻抗的跨电压分支可能是站连接或变压器
        if abs(x) < 0.001:
            # 极小阻抗的跨电压分支 -> 标记为变压器
            branch_type = "T"
            ratio = 0.0  # MATPOWER用baseKV处理电压转换

            # 设置最小阻抗（防止雅可比奇异）
            x = 0.001

            # 记录分类信息用于审计
            self._log_branch_type_fix(bus1_key, bus2_key, "L->T", "跨电压极小阻抗分支重新分类")

        elif abs(x) < 0.1:
            # 较小阻抗的跨电压分支 -> 可能是站连接
            branch_type = "T"
            ratio = 0.0

            # 记录分类信息
            self._log_branch_type_fix(bus1_key, bus2_key, "L->T", "跨电压小阻抗分支重新分类")
```

### 审计和日志机制

**新增功能：ratio修正审计**

```python
class CardParser:
    def __init__(self):
        self.ratio_fixes = []  # 记录所有ratio修正
        self.branch_type_fixes = []  # 记录所有分支类型修正

    def _log_ratio_fix(self, bus1, bus2, original, corrected, reason):
        """
        记录ratio修正信息
        """
        self.ratio_fixes.append({
            'bus1': bus1,
            'bus2': bus2,
            'original_ratio': original,
            'corrected_ratio': corrected,
            'kv1': self._get_bus_kv(bus1),
            'kv2': self._get_bus_kv(bus2),
            'kv_ratio': max(kv1, kv2) / min(kv1, kv2),
            'reason': reason
        })

    def _log_branch_type_fix(self, bus1, bus2, type_change, reason):
        """
        记录分支类型修正
        """
        self.branch_type_fixes.append({
            'bus1': bus1,
            'bus2': bus2,
            'original_type': 'L',
            'corrected_type': 'T',
            'reason': reason
        })

    def export_fix_audit(self, filepath: str):
        """
        导出修正审计报告
        """
        report = []
        report.append("=== Ratio修正审计报告 ===\n")
        report.append(f"总计修正：{len(self.ratio_fixes)}条\n\n")

        for fix in self.ratio_fixes:
            report.append(f"{fix['bus1']}({fix['kv1']}kV) -> {fix['bus2']}({fix['kv2']}kV)\n")
            report.append(f"  原ratio: {fix['original_ratio']:.4f}\n")
            report.append(f"  新ratio: {fix['corrected_ratio']:.4f}\n")
            report.append(f"  KV ratio: {fix['kv_ratio']:.1f}\n")
            report.append(f"  原因: {fix['reason']}\n\n")

        Path(filepath).write_text('\n'.join(report), encoding='utf-8')
```

### 验证方法

**ratio验证脚本：**

```matlab
% 验证ratio修正效果
addpath(genpath('C:/Users/admin/Downloads/matpower8.1/matpower8.1'));
mpc = loadcase('G:/Large-scale Grid Power Flow Calculation Example Project/output/case2016fd_planb.m');

fprintf('=== Plan B Ratio修正验证 ===\n\n');

% 检查跨电压分支ratio
ratio_errors = 0;
for i = 1:size(mpc.branch,1)
    fbus = mpc.branch(i,1);
    tbus = mpc.branch(i,2);
    fkv = mpc.bus(fbus,10);
    tkv = mpc.bus(tbus,10);

    if fkv > 0 && tkv > 0 && abs(fkv - tkv) > 1.0
        % 跨电压分支
        kv_ratio = max(fkv, tkv) / min(fkv, tkv);
        branch_ratio = mpc.branch(i,9);

        % 检查ratio正确性
        if branch_ratio > 0.001
            % T卡：ratio应该等于KV ratio
            if abs(branch_ratio - kv_ratio) > 0.1
                ratio_errors = ratio_errors + 1;
                fprintf('错误：Branch %d: %d(%dkV)->%d(%dkV), ratio=%.2f (应为%.2f)\n',
                    i, fbus, fkv, tbus, tkv, branch_ratio, kv_ratio);
            end
        else
            % L卡：ratio=0是MATPOWER标准
            % 检查是否是极小阻抗（应标记为T）
            x = mpc.branch(i,4);
            if abs(x) < 0.001
                fprintf('警告：Branch %d: 跨电压L卡但x=%.4f (应标记为T卡)\n', i, x);
            end
        end
    end
end

fprintf('\n总跨电压分支：%d\n', sum(abs(mpc.bus(:,10) - mpc.bus(mpc.branch(:,1),10)) > 1.0));
fprintf('ratio错误数：%d\n', ratio_errors);
fprintf('ratio正确率：%d%%\n', (1 - ratio_errors/total_cross_kv)*100);
```

---

## Layer 2详细设计：拓扑保持

### 拓扑完整性保证

**与Plan A的关键区别：**

| 策略 | Plan A | Plan B |
|------|---------|---------|
| **节点处理** | 保持完整（理论） | 严格保持完整（执行） |
| **分支处理** | 修改4,789-13,279条阻抗 | 仅修正1,183条ratio |
| **连接关系** | 连接保留，但阻抗改变 | 连接完全保留 |
| **物理拓扑** | 破坏（高阻抗线路替代变压器） | 保持（ratio修正，拓扑不变） |

### 拓扑完整性检查机制

**新增验证代码：**

```python
def verify_topology_integrity(original_case, modified_case):
    """
    验证拓扑完整性
    """
    # 检查节点数
    if len(modified_case.buses) != len(original_case.buses):
        raise ValueError(f"节点数不一致：原始{len(original_case.buses)}，修正{len(modified_case.buses)}")

    # 检查分支数
    if len(modified_case.branches) != len(original_case.branches):
        raise ValueError(f"分支数不一致：原始{len(original_case.branches)}，修正{len(modified_case.branches)}")

    # 检查每个节点的baseKV不变
    for orig_bus, mod_bus in zip(original_case.buses, modified_case.buses):
        if orig_bus.baseKV != mod_bus.baseKV:
            raise ValueError(f"节点{orig_bus.bus_i} baseKV改变：{orig_bus.baseKV}->{mod_bus.baseKV}")

    # 检查每个分支的连接关系不变
    for orig_br, mod_br in zip(original_case.branches, modified_case.branches):
        if orig_br.fbus != mod_br.fbus or orig_br.tbus != mod_br.tbus:
            raise ValueError(f"分支{orig_br.name}连接改变")

    return True
```

### 不合并节点的理由

**为什么Plan B不合并节点：**

**Plan A失败的教训：**
- 合理的拓扑修改（合并站连接）可能有效
- 但Plan A破坏了所有变压器的物理结构（强行提高阻抗）
- 无法判断拓扑修改是否有效

**Plan B的策略：**
- 先修正ratio（转换器bug），看是否能收敛
- 如果ratio修正后仍不收敛，**明确是拓扑问题**（不是转换器bug）
- 再进入Plan C（拓扑优化）
- 保持诊断清晰：ratio修正 vs 拓扑优化分离

**物理准确性保证：**
- 合并节点需要：
  1. 物理依据（确实是站连接，不是变压器）
  2. 验证不影响功率流路径
  3. 记录与BPA的差异
- Plan B阶段不做合并（保守策略）
- 如果需要合并，在Plan C中基于物理诊断进行

---

## Layer 3详细设计：测试验证和诊断

### 验证流程

**三阶段验证：**

```
阶段1：ratio分布验证
  ↓
阶段2：拓扑完整性验证
  ↓
阶段3：NR收敛测试
  ↓
决策：成功 → 完成 | 失败 → Plan C
```

### 验证脚本：Plan B专用

**创建：`output/verify_planb_results.m`**

```matlab
% Plan B验证脚本：ratio修正、拓扑保持、收敛测试
addpath(genpath('C:/Users/admin/Downloads/matpower8.1/matpower8.1'));
mpc = loadcase('G:/Large-scale Grid Power Flow Calculation Example Project/output/case2016fd_planb.m');

fprintf('=== Plan B验证报告 ===\n\n');

%% 验证1：ratio分布
fprintf('--- Ratio分布验证 ---\n');
cross_kv_branches = 0;
ratio_correct_count = 0;
ratio_error_count = 0;
t_card_count = 0;
l_card_cross_kv_count = 0;

for i = 1:size(mpc.branch,1)
    fbus = mpc.branch(i,1);
    tbus = mpc.branch(i,2);
    fkv = mpc.bus(fbus,10);
    tkv = mpc.bus(tbus,10);

    if fkv > 0 && tkv > 0 && abs(fkv - tkv) > 1.0
        cross_kv_branches = cross_kv_branches + 1;
        kv_ratio = max(fkv, tkv) / min(fkv, tkv);
        branch_ratio = mpc.branch(i,9);
        x_val = mpc.branch(i,4);

        if branch_ratio > 0.001
            % T卡（变压器）
            t_card_count = t_card_count + 1;
            if abs(branch_ratio - kv_ratio) < 0.1
                ratio_correct_count = ratio_correct_count + 1;
            else
                ratio_error_count = ratio_error_count + 1;
                fprintf('  ✗ Branch %d: %d(%dkV)->%d(%dkV), ratio=%.2f (应为%.2f)\n',
                    i, fbus, fkv, tbus, tkv, branch_ratio, kv_ratio);
            end
        else
            % L卡跨电压（ratio=0）
            l_card_cross_kv_count = l_card_cross_kv_count + 1;
        end
    end
end

fprintf('总跨电压分支：%d\n', cross_kv_branches);
fprintf('T卡（ratio>0）：%d\n', t_card_count);
fprintf('  ratio正确：%d\n', ratio_correct_count);
fprintf('  ratio错误：%d\n', ratio_error_count);
fprintf('L卡跨电压（ratio=0）：%d\n', l_card_cross_kv_count);
fprintf('ratio正确率：%d%%\n', (ratio_correct_count/t_card_count)*100);

if ratio_error_count == 0
    fprintf('✓ Ratio验证通过\n\n');
else
    fprintf('✗ Ratio验证失败：%d条错误\n\n', ratio_error_count);
end

%% 验证2：拓扑完整性
fprintf('--- 拓扑完整性验证 ---\n');
fprintf('节点数：%d (目标：11639)\n', size(mpc.bus,1));
fprintf('分支数：%d (目标：14110)\n', size(mpc.branch,1));
fprintf('发电机：%d\n', size(mpc.gen,1));

if size(mpc.bus,1) == 11639 && size(mpc.branch,1) == 14110
    fprintf('✓ 拓扑完整性验证通过\n\n');
else
    fprintf('✗ 拓扑完整性验证失败\n\n');
end

%% 验证3：NR收敛测试
fprintf('--- NR收敛测试 ---\n');
opt = mpoption('verbose', 0, 'out.all', 0, 'pf.alg', 'NR');
results = runpf(mpc, opt);

fprintf('success：%d\n', results.success);
fprintf('iterations：%d\n', results.iterations);
fprintf('Vm range：%.4f - %.4f pu\n', min(results.bus(:,8)), max(results.bus(:,8)));
fprintf('Bus count：%d\n', size(results.bus,1));

if results.success == 1
    fprintf('✓ NR收敛成功！\n');
    fprintf('\n=== Plan B成功 ===\n');
    fprintf('Ratio修正有效，拓扑保持完整，NR收敛。\n');
    fprintf('可交付case用于与BPA对比。\n');
elseif results.success == 0 && (min(results.bus(:,8)) < 0.1 || max(results.bus(:,8)) > 10.0)
    fprintf('✗ NR失败：电压爆炸（%.0f - %.0f pu）\n', min(results.bus(:,8)), max(results.bus(:,8)));
    fprintf('\n=== Plan B失败：拓扑问题 ===\n');
    fprintf('Ratio修正正确，但拓扑本身有问题。\n');
    fprintf('触发Plan C：拓扑优化策略。\n');
elseif results.success == 0
    fprintf('✗ NR失败：电压正常但未收敛\n');
    fprintf('\n=== Plan B失败：其他问题 ===\n');
    fprintf('可能是Q限制、负荷平衡等其他参数问题。\n');
    fprintf('需进一步诊断。\n');
end

%% 保存验证结果
save('G:/Large-scale Grid Power Flow Calculation Example Project/output/planb_validation.mat',
    'cross_kv_branches', 't_card_count', 'ratio_correct_count', 'ratio_error_count',
    'results');
```

### 诊断决策逻辑

**基于测试结果的决策树：**

```
测试结果分析
    |
    ├─ success=1 → ✓ Plan B成功
    |              └→ 交付case
    |              └→ 记录ratio修正审计
    |              └→ 对比BPA结果
    |
    ├─ success=0 + Vm爆炸(>10pu) → ✗ 拓扑问题
    |                              └→ 触发Plan C
    |                              └→ 分析电压爆炸位置
    |                              └→ 识别拓扑问题节点
    |
    └─ success=0 + Vm正常(0.5-1.5) → ✗ 其他参数问题
                                      └→ 检查Q限制
                                      └→ 检查负荷平衡
                                      └→ 检查发电机配置
```

---

## 成功标准

### Plan B成功的定义

| 验证项目 | 成功标准 | 检验方法 |
|----------|----------|----------|
| **ratio准确性** | 跨电压T卡ratio=KV ratio | ratio分布验证脚本 |
| **ratio正确率** | >95% | 统计ratio_error_count |
| **拓扑完整性** | bus=11639, branch=14110 | 拓扑完整性检查 |
| **节点连接** | 所有连接关系不变 | 逐分支检查fbus/tbus |
| **NR收敛** | success=1 | runpf测试 |
| **迭代次数** | <50 | results.iterations |
| **电压范围** | 0.5-1.5 pu | Vm_min, Vm_max |
| **物理一致性** | 与BPA拓扑一致 | 对比原始case |

### Plan B失败的分类

**失败类型A：ratio验证失败**
- 定义：ratio_error_count > 0
- 原因：ratio修正逻辑仍有错误
- 后续：继续修正ratio计算逻辑

**失败类型B：拓扑验证失败**
- 定义：bus count或branch count不匹配
- 原因：转换器意外修改拓扑
- 后续：检查转换器拓扑处理逻辑

**失败类型C：NR失败+电压爆炸**
- 定义：success=0, Vm>10pu或Vm<0.1pu
- 原因：拓扑本身有问题（不是ratio）
- 后续：触发Plan C（拓扑优化）

**失败类型D：NR失败+电压正常**
- 定义：success=0, Vm 0.5-1.5pu
- 原因：其他参数问题（Q限制、负荷平衡等）
- 后续：检查其他MATPOWER参数

---

## 与Plan A的对比

### 关键区别

| 维度 | Plan A | Plan B |
|------|---------|---------|
| **修改对象** | 阻抗阈值（数值patch） | ratio计算（bug修复） |
| **修改范围** | 4,789-13,279条分支 | 1,183条跨电压分支 |
| **修改类型** | 阻抗强制改变（破坏物理） | ratio语义修正（恢复正确） |
| **拓扑处理** | 保持完整（理论）但物理破坏 | 严格保持完整且物理正确 |
| **物理准确性** | 低（阻抗被patch） | 高（ratio基于电压等级） |
| **失败诊断** | 困难（拓扑被破坏） | 清晰（ratio vs拓扑分离） |
| **与BPA一致性** | 低（阻抗改变） | 高（仅修正ratio错误） |

### Plan A失败的原因（技术层面）

**根本矛盾：**

Plan A试图用"数值稳定"解决"建模语义错误"：

1. **数值层面**：阻抗≥0.01 → 雅可比不奇异 ✓
2. **物理层面**：变压器变成高阻抗线路 → 功率流路径破坏 ✗
3. **结果**：数值改善，但物理破坏 → 收敛更失败

**关键洞察：**

- ratio≈1.0的错误不是数值小问题
- 而是MATPOWER认为不同电压等级电气等价
- 这导致电压计算语义错误（525kV侧和210kV侧被视为同电压）
- 简单提高阻抗无法解决语义错误

---

## 实施步骤

### 步骤1：诊断ratio错误的具体来源（关键）

**目标：** 定位cards.py中ratio≈1.0的具体原因

**方法：**
- 读取cards.py的T卡解析代码（第667-750行）
- 分析tap字段解析逻辑
- 检查为什么tap≈base导致ratio≈1.0
- 检查是否有字段解析错误（位置、格式、默认值）

**预期输出：**
- 具体的错误代码行
- 错误原因分析（字段解析？默认值？逻辑？）
- 修正方案（基于bus baseKV重新计算）

### 步骤2：修正转换器ratio计算

**目标：** 实施基于bus baseKV的ratio计算修正

**方法：**
- 修改`_parse_transformer_card()`的ratio计算逻辑
- 添加审计日志机制
- 保持最小阻抗逻辑（x≥0.001）
- 保持其他解析逻辑不变

**验证：**
- 单元测试：检查ratio计算正确性
- 对比：修改前后ratio分布

### 步骤3：重新转换case

**目标：** 用修正后的转换器重新转换2016FD

**方法：**
- 运行转换器：`python tools/build_2016fd_matpower_mvp_case.py`
- 检查转换日志：ratio修正记录
- 检查审计报告：ratio_fix_audit.txt

**验证：**
- ratio分布验证脚本
- 拓扑完整性检查

### 步骤4：收敛测试和诊断

**目标：** 测试NR收敛性，根据结果决策

**方法：**
- 运行验证脚本：`output/verify_planb_results.m`
- 分析测试结果
- 根据失败类型触发后续策略

**决策：**
- 成功 → 完成Plan B，交付case
- 失败类型C → 触发Plan C（拓扑优化）
- 失败类型D → 检查其他参数问题

### 步骤5：文档和交付

**目标：** 完成Plan B文档，交付case

**内容：**
- Plan B实施报告
- ratio修正审计报告
- 验证结果报告
- 与BPA对比分析（如果成功）

---

## 风险评估

### 风险1：ratio修正逻辑仍有错误

**概率：** 中（ratio≈1.0的具体原因未明确）

**影响：** ratio_error_count>0，验证失败

**缓解措施：**
- 深入诊断tap字段解析逻辑
- 使用bus baseKV直接计算（不依赖tap）
- 完整的单元测试覆盖
- 审计日志记录所有修正

### 风险2：ratio修正后仍不收敛

**概率：** 中高（拓扑本身可能有问题）

**影响：** Plan B失败，需要Plan C

**缓解措施：**
- Plan B严格区分ratio修正vs拓扑问题
- 如果失败，明确诊断拓扑问题位置
- 为Plan C提供清晰的拓扑诊断依据
- 保持物理准确性优先策略

### 风险3：转换器其他部分被意外修改

**概率：** 低（仅修改ratio计算）

**影响：** 拓扑完整性验证失败

**缓解措施：**
- 严格最小修改原则（仅ratio计算）
- 拓扑完整性验证机制
- 逐分支检查连接关系不变
- 单元测试覆盖转换器其他逻辑

---

## 与Plan C的关系

### Plan C触发条件

**Plan B失败类型C：**
- ratio修正正确（ratio_error_count=0）
- 拓扑完整性验证通过（bus=11639）
- NR收敛失败，电压爆炸（Vm>10pu或<0.1pu）
- 结论：拓扑本身有问题（不是转换器bug）

### Plan C的内容（预设计）

**Plan C：拓扑优化策略**

**基于Plan B的诊断结果：**
- 识别电压爆炸位置
- 分析207条极端KV ratio分支
- 分类零阻抗分支（站连接、变压器、虚拟节点）
- 合理合并站连接节点（物理真实性）
- 删除虚拟节点（如果确认是站内过渡）

**Plan C原则：**
- 基于物理真实性（不是数值patch）
- 记录所有拓扑修改（与BPA对比）
- 保持物理准确性（雅可比健康）

---

## 预期成果

### 如果Plan B成功

**交付成果：**

1. **收敛的MATPOWER case**
   - 11,639节点完整拓扑
   - ratio正确（跨电压分支ratio=KV ratio）
   - NR收敛，迭代<50，电压0.5-1.5pu

2. **ratio修正审计报告**
   - 1,183条ratio修正详情
   - 原ratio vs新ratio对比
   - KV ratio验证
   - 与BPA一致性分析

3. **物理准确性保证**
   - 每条变压器ratio基于实际电压等级
   - 拓扑与BPA原始结构一致
   - 可用于与BPA结果对比

4. **转换器改进**
   - ratio计算逻辑修正
   - 防止未来转换出现类似错误
   - 提升转换器物理准确性

### 如果Plan B失败

**诊断成果：**

1. **明确的失败原因**
   - ratio修正正确 vs拓扑问题分离
   - 具体诊断报告（失败类型分类）

2. **为Plan C提供依据**
   - 拓扑问题位置明确
   - 电压爆炸节点识别
   - 极端KV ratio分支分析

3. **Plan A失败的根本原因确认**
   - 不是数值问题，而是ratio语义错误
   - 拓扑本身可能也有问题
   - 阻抗patch无效的证明

---

## 结论

**Plan B核心策略：**

- ✓ 修正转换器bug（ratio计算）
- ✓ 保持完整拓扑（物理准确性）
- ✓ 明确诊断（ratio vs拓扑分离）
- ✓ 为后续决策提供依据

**Plan B vs Plan A：**

- Plan A：数值patch（阻抗阈值）→ 破坏物理 → 失败
- Plan B：bug修复（ratio计算）→ 保持物理 → 成功可能性高

**Plan B的价值：**

- 如果成功：物理准确的收敛case，可用于BPA对比
- 如果失败：明确诊断拓扑问题，为Plan C提供依据
- 无论成功或失败，都能推动问题解决

**Plan B是"正确"的策略：物理准确性优先，最小修改，诊断清晰。**