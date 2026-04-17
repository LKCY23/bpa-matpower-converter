# 2016FD BPA原始数据异常baseKV调查报告

## 调查完成时间
2026-04-17

## 调查目标
验证MATPOWER case中异常baseKV值（0.7kV、1.0kV、6.3kV）的来源，判断是否来自BPA原始数据还是转换器解析错误。

---

## 关键发现

### 1. BPA原始数据中确实存在部分异常电压等级节点

**统计数据：**

**6.3kV节点：**
- BPA原始数据中确认存在**28个**节点，电压等级确实是6.3kV
- 示例节点：
  ```
  B  yn LSH21G   6.3HH                  12.512.5 -4.1
  BQ yn LSH32G   6.3HH                  15. 15.  4.        1.00
  BQ yn YLH21G   6.3QJ                  8.75 8.75  6. -2.9 0.95
  BQ yn hedg11G 6.3 LC                  1.6 1.1  .1        1.
  BQ yn LCH1G   6.3 LC                  1.6 1.6  0.5  0.4  1.
  BQ yn nanlin1G6.3 LC                  4.  4.   1.        1.
  ```

**0.7kV节点：**
- BPA原始数据中**未找到**任何电压等级为0.7kV的节点
- 位置14-18提取后没有"0.7"值

**1.0kV节点：**
- BPA原始数据中**未找到**任何电压等级为1.0kV的节点
- BPA数据中行末尾的"1.0"是电压幅值VM（p.u.值），不是baseKV

---

### 2. 异常baseKV数量矛盾

**诊断结果（MATPOWER case）：**
- 0.7kV母线：80个
- 1.0kV母线：171个
- 6.3kV母线：601个
- 总异常母线：857个

**BPA原始数据：**
- 6.3kV节点：28个（真实存在）
- 0.7kV节点：0个（不存在）
- 1.0kV节点：0个（不存在）

**矛盾：**
- MATPOWER case中有601个6.3kV母线，但BPA只定义了28个
- MATPOWER case中有251个0.7kV和1.0kV母线，但BPA未定义

---

### 3. 异常baseKV来源分析

**可能的来源机制：**

**1. 转换器在某些处理步骤中错误修改了baseKV**

可能位置：
- 阻抗处理逻辑（cards.py第188-220行）
- ratio处理逻辑（cards.py第200-220行）
- 零阻抗分支处理（dc_heuristic.py）
- feasibility处理（feasibility.py）

需要检查是否有代码在某处修改了baseKV值。

**2. 特殊节点格式导致解析错误**

之前发现的特殊节点卡格式：
```
BQ    DGB1G   10.5HW0.9  0.5          ...
BQ    GEZ1G   10.5HW1.0                 ...
```

节点名后电压等级"10.5"，然后分区代码"HW"后有额外数值"0.9"、"1.0"。

转换器可能：
- 从错误位置提取了这些数值作为baseKV
- 或者在某个步骤中将这些数值设置为baseKV

**3. BPA节点卡解析逻辑问题**

检查cards.py第319行：
```python
base_kv = self._safe_float(line, 14, 18, 110.0)
```

- 位置14-18提取baseKV
- 如果解析失败，default=110.0kV
- 但实际结果有6.3、1.0、0.7等值，不是110.0

说明转换器在某处成功解析了这些异常值，或者在default之外有其他逻辑。

---

### 4. BPA节点卡格式检查

**标准BPA节点卡格式：**
```
位置 6-13: 节点名（8字符）
位置 14-17: 电压等级（4字符）
位置 18: 小数点（1字符）
位置 19-20: 分区（2字符）
```

**实际检查结果：**

大部分节点符合标准格式：
```
B  NF MW-HLZ  230.N6              720.
BQ    4NZHg1  10.5LP                  35. 25.  10.       1.00
```

部分节点格式有特殊值：
```
B  yn LSH21G   6.3HH                  12.512.5 -4.1
```

位置14-18确实是" 6.3H"，但转换为float时会失败（"6.3H"不能转为float）。

---

## 深入调查需要

### 紧急：检查转换器代码中所有可能修改baseKV的位置

**需要检查的代码位置：**

**1. cards.py解析阶段：**
- 第319行：`base_kv = self._safe_float(line, 14, 18, 110.0)`
- BD卡处理（第330-383行）
- 零阻抗处理（第188-220行）
- ratio处理（第200-220行）

**2. 后处理阶段：**
- `dc_heuristic.py`的`regularize_zero_impedance_branches()`
- `feasibility.py`的feasibility处理
- 是否有代码修改bus.baseKV

**3. MATPOWERCase数据结构：**
- 检查Branch和Bus对象是否有关联逻辑
- 是否有代码在修改Branch.ratio时影响了Bus.baseKV

---

### 建议：添加解析日志

**实现方式：**
1. 在转换器中添加详细日志，记录每个节点的baseKV解析过程
2. 特别记录异常baseKV（< 10kV）的节点：
   - 节点名、原始行内容、解析位置、解析值、最终baseKV
3. 重新运行转换器，生成详细日志
4. 分析日志确定异常baseKV的精确来源

---

## 当前结论

**异常baseKV来源部分已知：**

1. **28个6.3kV节点确实来自BPA原始数据** ✓
   - 这些节点真实存在，电压等级确实是6.3kV
   - 但MATPOWER case中有601个，来源不明

2. **0.7kV和1.0kV节点不存在于BPA原始数据** ✗
   - 这些异常值必然来自转换器处理
   - 需要深入调查转换器代码

3. **大量异常母线数量矛盾**
   - 857个异常母线 vs 28个真实异常节点
   - 说明转换器在某处生成了大量异常baseKV

---

## 下一步行动

### 优先级

**1. 检查转换器代码（最高优先级）**

系统检查所有可能修改baseKV的代码位置，找到异常baseKV的真正来源。

**2. 添加解析日志**

重新运行转换器，记录详细的解析过程，追踪异常baseKV。

**3. 修正转换器逻辑**

找到问题根源后，修正解析或处理逻辑。

**4. 重新生成MATPOWER case**

修正后重新生成case，预期baseKV异常问题解决。

---

## 文件和数据

**BPA原始数据文件：**
- `data/2016fd.dat` - 原始BPA格式数据

**MATPOWER case文件：**
- `output/case2016fd_matpower_mvp.m` - 转换后的MATPOWER case

**诊断结果文件：**
- `output/analysis/bus_baseKV_validation_results.txt` - baseKV验证结果

**调查脚本：**
- `scripts/analysis/validate_bus_baseKV_direct.m` - MATLAB验证脚本

---

## 相关文档

- 2016FD_bus_baseKV_Diagnosis_Report.md - bus.baseKV诊断报告
- 2016FD_Ratio_Semantic_Investigation_Final_Report.md - ratio语义调查最终报告
- 2016FD_Plan_B_Semantic_Correction_Analysis.md - Plan B语义修正分析

---

## Git提交记录

```bash
commit 9e04b59: docs: add bus.baseKV diagnosis report
```