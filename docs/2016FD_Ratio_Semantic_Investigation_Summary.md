# 2016FD Ratio语义调查总结

## 调查日期
2026-04-16

## 调查目标
用户要求深入调查MATPOWER和BPA的ratio/tap语义，发现可能存在语义差异。

---

## 关键发现

### 1. MATPOWER和BPA的ratio语义完全一致

**MATPOWER手册定义（第27-28页）：**
- ratio (TAP) 是**抽头调整比**（tap ratio magnitude），不是电压比
- ratio应该接近1.0（±10%范围）
- TAP=0表示线路，不是变压器（等价于ratio=1的变压器）
- **电压等级转换由bus.baseKV处理**

**BPA格式规范（第88-95行，180-185行）：**
- T卡tap字段存储实际电压值
- ratio计算公式：`(tap1 / base1) / (tap2 / base2)`
- 当变压器抽头在额定位置：tap1=base1, tap2=base2 → ratio=1.0
- ratio是**抽头位置调整比**，不是电压比

**结论：两者的ratio语义完全一致！**

---

### 2. 转换器已经正确实现ratio处理

**转换器代码（cards.py第667-758行）：**
- 正确解析T卡tap字段（实际电压）
- 正确计算ratio：`(tap1/base1)/(tap2/base2)`
- **跨电压变压器强制ratio=0**（MATPOWER标准做法）
- MATPOWER用bus.baseKV差异处理电压转换

**当前case验证：**
- 所有跨电压分支ratio=0.0 ✓
- bus.baseKV值合理（525kV、210kV、230kV等） ✓

---

### 3. Plan B的"ratio修正"方向完全错误

**原Plan B错误假设：**
- ❌ "MATPOWER ratio应该等于电压比（525/210=2.5）"
- ❌ "跨电压分支ratio≈1.0是bug"
- ❌ "Plan B需要修正ratio计算"

**正确理解：**
- ✓ ratio≈1.0或ratio=0是正确的
- ✓ 转换器已经正确实现
- ✓ 不需要修正ratio

---

## Plan A失败的真正原因

**不是ratio问题，而是：**

1. **阻抗物理破坏**
   - 强制修改4,789条分支阻抗
   - 破坏功率流物理路径
   - 网络拓扑物理准确性丧失

2. **零阻抗分支分类错误**
   - 1,136条跨电压零阻抗分支
   - 需要分类处理，不是简单修改阻抗
   - 包括：站连接、变压器、虚拟节点、异常数据

3. **极端KV ratio分支处理不当**
   - 207条分支：115kV→1kV、0.7kV→230kV等
   - 需要诊断物理意义，不是数值问题

---

## 真正需要诊断的问题

### 紧急优先级

1. **验证bus.baseKV正确性**
   - 对比BPA原始数据中的节点电压等级
   - 如果baseKV错误，这才是根本问题

2. **分类零阻抗分支**
   - 站连接（同电压、x≈0）→ 应合并节点
   - 变压器（跨电压、x≈0）→ 需要合理阻抗
   - 虚拟节点连接 → 需要特殊处理
   - 异常数据 → 需要修正

3. **诊断极端KV ratio分支**
   - 207条分支详细分析
   - 判断物理意义
   - 修正或特殊处理

---

## 下一步行动

### 已完成

1. ✓ 阅读MATPOWER官方手册（第27-28页）
2. ✓ 阅读BPA格式规范文档
3. ✓ 确认ratio语义一致性
4. ✓ 检查转换器实现正确性
5. ✓ 撰写语义修正分析文档
6. ✓ 创建诊断脚本：
   - validate_bus_baseKV.m（验证baseKV正确性）
   - classify_zero_impedance_branches.m（分类零阻抗分支）

### 进行中

1. 运行诊断脚本（后台运行）
   - bus.baseKV验证
   - 零阻抗分支分类

### 待执行

1. 分析诊断结果
2. 确定修复策略
3. 重新设计Plan B（基于正确理解）
4. 实施修复
5. 测试收敛

---

## 文档产出

1. **2016FD_MATPOWER_BPA_Ratio_Semantic_Analysis.md**
   - MATPOWER和BPA ratio语义对比分析
   - 关键定义和示例解析

2. **2016FD_Plan_B_Semantic_Correction_Analysis.md**
   - Plan B语义误解纠正分析
   - 正确理解vs错误理解对比
   - 转换器实现验证
   - 新的Plan B方向建议

3. **诊断脚本（scripts/analysis/）**
   - validate_bus_baseKV.m
   - classify_zero_impedance_branches.m

---

## 关键结论

**ratio不是问题的根源，真正的问题是：**

1. bus.baseKV是否正确？
2. 零阻抗分支如何分类处理？
3. 极端KV ratio分支的物理意义？

**Plan B需要完全重新设计：**
- 保持ratio策略不变（ratio=0正确）
- 验证baseKV正确性（这是基础）
- 分类处理零阻抗分支（物理准确性）
- 诊断极端KV分支（数据质量）

---

## 参考文档

- MATPOWER手册（第27-28页）
- BPA格式规范（docs/BPA格式规范.md）
- 2016FD_MATPOWER_BPA_Ratio_Semantic_Analysis.md
- 2016FD_Plan_B_Semantic_Correction_Analysis.md