# 2016FD 异常baseKV精确来源调查 - 最终结论

## 调查完成时间
2026-04-17（精确追踪完成）

## 核心发现：BPA格式纠正 + 完整统计

### BPA节点卡格式纠正（关键）

**之前的错误理解（已纠正）：**
- ❌ 错误报告声称：位置14-18包含"6.30G"、"6.3 T"等（数值+字母）
- ❌ 错误声称：_safe_float应该失败，返回default=110.0
- ❌ 错误声称："机制不明"

**正确的BPA格式：**
```
Position 1-2:   卡类型（"BQ", "BS", "B", "BD", "BM"）
Position 3-5:   空格（3个）
Position 6-13:  节点名（8字符）
Position 14-18: baseKV数值（5字符，纯数值）✓
Position 19-20: 分区代码（如"G", "GX", "T", "TR"）✓
Position 21+:   其他参数
```

**验证示例：**

**节点 LALANG1 (Bus 411)：**
```
BQ    LALANG1 6.30GX                  19.119.  12.  0.    1.0
```
- Position 14-18: " 6.30" ✓ **纯数值**
- Position 19-20: "GX" ✓ **分区代码**
- 解析：strip() → "6.30" → float() → 6.30 ✓ **正确**

**节点 4WJYG (Bus 4035)：**
```
B     4WJYG   .69 BJ                  297. 80.
```
- Position 14-18: " .69" ✓ **纯数值**
- Position 19-20: "BJ" ✓ **分区代码**
- 解析：strip() → ".69" → float() → 0.69 ≈ 0.7kV ✓ **正确**

---

## 精确统计对比（完整）

### BPA原始数据统计

**BPA节点卡总数：** 11,639

**异常baseKV节点完整统计（位置14-18）：**

| baseKV范围 | BPA节点数 | baseKV格式 | 示例节点 |
|-----------|----------|-----------|---------|
| **6.3kV** (6.0-6.5) | **124** | "6.3", "6.30" | LALANG1, LOUDOG, 4SNg1 |
| **1.0kV** (0.9-1.1) | **60** | "1.0", "1.00", "1." | 4XZYz1, XEH101, ZJ1 |
| **0.7kV** (<1.0) | **45** | ".69", ".70" | 4WJYG, 4GMG, BQ_W |
| **0.1kV** | **0** | - | **不存在** ✗ |
| **0.2kV** | **0** | - | **不存在** ✗ |
| **总计** | **229** | |

**验证命令：**
```bash
# 6.3kV (6.0-6.5)
awk '/^B[^a-z]/ {
    kv_field = substr($0, 14, 5)
    gsub(/ /, "", kv_field)
    if (kv_field ~ /^[0-9.]+$/) {
        kv_value = kv_field + 0
        if (kv_value >= 6.0 && kv_value <= 6.5) {count++}
    }
} END {print count}' data/2016fd.dat
# 结果：124

# 1.0kV (0.9-1.1)
awk '/^B[^a-z]/ {
    kv_field = substr($0, 14, 5)
    gsub(/ /, "", kv_field)
    if (kv_field ~ /^[0-9.]+$/) {
        kv_value = kv_field + 0
        if (kv_value >= 0.9 && kv_value <= 1.1) {count++}
    }
} END {print count}' data/2016fd.dat
# 结果：60

# 0.7kV (<1.0)
awk '/^B[^a-z]/ {
    kv_field = substr($0, 14, 5)
    gsub(/ /, "", kv_field)
    if (kv_field ~ /^[0-9.]+$/) {
        kv_value = kv_field + 0
        if (kv_value < 1.0 && kv_value > 0) {count++}
    }
} END {print count}' data/2016fd.dat
# 结果：45（全是.69kV）
```

---

### MATPOWER case统计

**MATPOWER母线总数：** 11,639 ✓ **与BPA完全一致**

**异常baseKV母线统计：**

| baseKV | MATPOWER母线数 | BPA节点数 | **差异** |
|--------|---------------|----------|---------|
| **6.3kV** | **601** | **124** | **+477** ✗ |
| **1.0kV** | **171** | **60** | **+111** ✗ |
| **0.7kV** | **80** | **45** | **+35** ✗ |
| **0.1kV** | **1** | **0** | **+1** ✗ |
| **0.2kV** | **4** | **0** | **+4** ✗ |
| **总计** | **857** | **229** | **+628** ✗ |

---

## 核心矛盾重新审视

### 矛盾分析

**母线总数匹配，但异常母线数差异巨大：**
- BPA异常节点：229个（真实存在）
- MATPOWER异常母线：857个
- 神秘差异：628个母线

**神秘来源：**
1. ✗ **6.3kV：477个神秘母线**（BPA 124 → MATPOWER 601）
2. ✗ **1.0kV：111个神秘母线**（BPA 60 → MATPOWER 171）
3. ✗ **0.7kV：35个神秘母线**（BPA 45 → MATPOWER 80）
4. ✗ **0.1kV：1个神秘母线**（BPA 0 → MATPOWER 1）
5. ✗ **0.2kV：4个神秘母线**（BPA 0 → MATPOWER 4）

---

### 母线编号对应关系验证

**验证：MATPOWER bus_i编号是否对应BPA节点顺序**

**BPA前10个节点卡：**
```
1: MW-HLZ  (230kV)
2: GZ-HLZ  (220kV)
3: TSQ_POS (209kV)
...
```

**MATPOWER前10个母线：**
```
Bus 1: bus_i=1 baseKV=230.0kV ✓
Bus 2: bus_i=2 baseKV=220.0kV ✓
Bus 3: bus_i=3 baseKV=209.0kV ✓
...
```

**结论：MATPOWER bus_i编号顺序对应BPA节点卡顺序 ✓**

**追踪验证：**

**Bus 411：**
- MATPOWER: bus_i=411, baseKV=6.3kV
- BPA Node 411: LALANG1, baseKV=6.30kV
- **匹配 ✓ 正常异常**

**Bus 4035：**
- MATPOWER: bus_i=4035, baseKV=0.7kV
- BPA Node 4035: 4WJYG, baseKV=.69kV (≈0.7kV)
- **匹配 ✓ 正常异常**

---

## 已排除的假设来源

### 排除项汇总

1. ✓ **额外母线创建：不成立**
   - BPA节点：11,639
   - MATPOWER母线：11,639
   - 完全一致，无额外创建

2. ✓ **A卡（添加节点）：不成立**
   - 5个A卡，所有baseKV正常（15.7kV-525kV）
   - 无异常值

3. ✓ **M卡（修改节点）：不存在**
   - 0个M卡修改节点

4. ✓ **LD卡（直流线路）：不成立**
   - 0个LD卡包含异常KV值

5. ✓ **BD卡（直流节点）：不成立**
   - 0个BD卡包含异常baseKV

6. ✓ **_safe_float解析错误：不成立**
   - 位置14-18是纯数值（已验证）
   - 解析逻辑正确（已验证）

7. ✓ **代码修改baseKV：不成立**
   - 只有一处修改（feasibility.py line 436）
   - 仅在baseKV<=0时修改为110.0
   - 无法解释异常值增加

---

## 未解之谜：异常baseKV扩散机制

### 关键问题

**已知：**
- BPA有229个真实异常节点（124个6.3kV + 60个1.0kV + 45个0.7kV）
- 这些节点解析正确，MATPOWER baseKV与BPA一致
- 母线总数匹配（11,639），无额外创建

**未知：**
- 为什么MATPOWER有628个额外异常母线？
- 为什么6.3kV母线从124增加到601？
- 为什么1.0kV母线从60增加到171？
- 为什么0.7kV母线从45增加到80？
- 为什么出现5个0.1kV和0.2kV母线（BPA不存在）？

---

### 可能的机制假设

#### 假设1：变压器T卡传播异常baseKV

**机制推测：**
- T卡引用节点（from_name, to_name）
- 如果引用异常节点，可能传播baseKV
- 或通过某种查找机制，误将正常节点标记为异常baseKV

**验证方向：**
- 检查T卡引用的节点名
- 检查是否有T卡引用异常节点
- 检查T卡解析是否会影响母线baseKV

---

#### 假设2：线路L卡传播异常baseKV

**机制推测：**
- L卡引用节点
- 可能通过引用关系传播baseKV

---

#### 假设3：直流线路折叠机制

**关键代码（feasibility.py line 165-167）：**
```python
def _bus_by_name_kv(case: MATPOWERCase) -> dict[tuple[str, float], object]:
    return {(bus.name, round(bus.baseKV, 1)): bus for bus in case.buses}
```

**查找机制（line 316-317）：**
```python
from_bus = patched_bus_by_name_kv.get((dc.from_name, round(dc.from_kv, 1)))
to_bus = patched_bus_by_name_kv.get((dc.to_name, round(dc.to_kv, 1)))
```

**潜在问题：**
- 如果多个母线有相同name但不同baseKV
- 查找键值(name, baseKV)可能误匹配
- 可能导致异常baseKV传播

---

#### 假设4：母线名称重复或编号冲突

**机制推测：**
- 某些母线可能有相同名称
- 编号或查找机制可能混淆
- 导致baseKV误标记

---

#### 假设5：阻抗极小分支处理

**之前发现：**
- 有大量阻抗极小分支（|r| < 0.01或|x| < 0.01）
- feasibility.py中有阻抗阈值处理
- 可能影响母线baseKV？

---

## 下一步紧急调查方向

### 方向1：深入检查变压器T卡

**步骤：**
```bash
# 提取所有T卡
awk '/^T/ {
    from_name = substr($0, 6, 8)
    to_name = substr($0, 21, 8)
    # 检查是否引用异常节点
    print from_name, to_name
}' data/2016fd.dat

# 检查是否有T卡引用LALANG1（异常节点）
grep "^T.*LALANG1" data/2016fd.dat
```

---

### 方向2：深入检查直流线路折叠机制

**步骤：**
- 检查是否有母线名称重复
- 检查_bus_by_name_kv查找是否有误匹配
- 检查dc.from_kv和dc.to_kv值

---

### 方向3：检查母线名称重复

**步骤：**
```bash
# 提取所有母线名称
awk '/^B[^a-z]/ {
    name = substr($0, 6, 8)
    names[name]++
} END {
    for (name in names) {
        if (names[name] > 1) {
            print "重复名称:", name, "出现", names[name], "次"
        }
    }
}' data/2016fd.dat
```

---

### 方向4：检查发电机卡、负荷卡等是否影响baseKV

**步骤：**
- 检查其他卡类型（X卡、L卡等）是否引用异常节点
- 检查是否有代码修改母线baseKV

---

## 总结

### 已确认的事实

1. ✓ **BPA格式纠正：位置14-18是纯数值，无字母**
2. ✓ **BPA异常节点完整统计：229个（124个6.3kV + 60个1.0kV + 45个0.7kV）**
3. ✓ **MATPOWER异常母线：857个**
4. ✓ **差异：628个神秘异常母线**
5. ✓ **母线编号对应关系：MATPOWER bus_i顺序对应BPA节点顺序**
6. ✓ **已验证的正常异常：Bus 411 (LALANG1, 6.3kV), Bus 4035 (4WJYG, 0.7kV)等**
7. ✓ **已排除：A卡、M卡、LD卡、BD卡、额外母线创建、解析错误**

### 核心未解问题

**628个神秘异常母线的传播机制是什么？**

---

## 建议

**立即行动：**

1. **检查母线名称重复**
2. **深入检查T卡引用关系**
3. **检查直流线路折叠机制的查找逻辑**
4. **检查是否有其他代码修改母线属性**

---

## 调查状态

**调查进展：**
- ✓ 已纠正BPA格式理解
- ✓ 已完整统计BPA异常节点（229个，不是148个）
- ✓ 已验证母线编号对应关系
- ✓ 已验证部分正常异常母线来源
- ✗ 尚未找到628个神秘异常的传播机制

**下一步：深入检查母线名称重复和卡片引用关系！**