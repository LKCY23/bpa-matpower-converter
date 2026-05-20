# 2016FD 异常baseKV精确来源调查报告

## 调查完成时间
2026-04-17（精确追踪）

## 关键发现：BPA格式解析纠正

### 之前的错误理解

**错误的调查报告（2016FD_Abnormal_BaseKV_Source_Deep_Investigation.md）声称：**
- BPA节点卡位置14-18包含"6.30G"、"6.3 T"等（数值+分区代码字母）
- 这些字母导致解析失败，应该返回default=110.0
- 但实际MATPOWER case中baseKV是异常值，"机制不明"

### 正确的BPA格式理解

**实际BPA节点卡格式：**
```
Position 1-2:   卡类型代码（"BQ", "BS", "BD", "BM"等）
Position 3-5:   空格（3个）
Position 6-13:  节点名（8字符，右填充空格）
Position 14-18: baseKV数值字段（5字符，纯数值，无字母）✓
Position 19-20: 分区代码（如"G", "GX", " T", "TR"等）✓
Position 21+:   其他参数
```

**验证示例：**

**节点 LALANG1：**
```
BQ    LALANG1 6.30GX                  19.119.  12.  0.    1.0
```
- Position 14-18: " 6.30" (空格 + "6.30") ✓ **纯数值**
- Position 19-20: "GX" (分区代码) ✓
- 解析：strip() → "6.30" → float() → 6.30 ✓ **正确解析**

**节点 4SNg1：**
```
BQ    4SNg1   6.3 TR                  4.  4.   2.        1000
```
- Position 14-18: " 6.3 " (空格 + "6.3" + 空格) ✓ **纯数值**
- Position 19-20: " T" + "R" (分区代码) ✓
- 解析：strip() → "6.3" → float() → 6.3 ✓ **正确解析**

**结论：位置14-18字段是纯数值，解析逻辑正确！**

---

## 精确统计对比

### BPA原始数据统计

**BPA节点卡总数：** 11,639

**异常baseKV节点统计（位置14-18）：**

| baseKV | BPA节点数 | 示例节点名 |
|--------|----------|-----------|
| **6.3kV** | **124** | LALANG1, LOUDOG, YEMAOG, 4PX61, 4LONGL1 |
| **1.0kV** | **24** | 4XZYz1 等（中文节点名） |
| **0.7kV** | **0** | **不存在** ✓ |
| **0.1kV** | **0** | **不存在** ✓ |
| **0.2kV** | **0** | **不存在** ✓ |
| **总计** | **148** | |

**验证命令：**
```bash
awk '{
    if ($0 ~ /^B/) {
        kv_field = substr($0, 14, 5)
        gsub(/ /, "", kv_field)
        if (kv_field == "6.3" || kv_field == "6.30") {
            count_6_3++
        } else if (kv_field == "1.0" || kv_field == "1.00") {
            count_1_0++
        } else if (kv_field == "0.7" || kv_field == "0.70") {
            count_0_7++
        }
    }
}
END {
    print "6.3kV:", count_6_3
    print "1.0kV:", count_1_0
    print "0.7kV:", count_0_7
    print "Total:", count_6_3 + count_1_0 + count_0_7
}' data/2016fd.dat
```

**结果：**
```
6.3kV: 124
1.0kV: 24
0.7kV: 0
Total: 148
```

---

### MATPOWER case统计

**MATPOWER母线总数：** 11,639 ✓ **与BPA一致**

**异常baseKV母线统计：**

| baseKV | MATPOWER母线数 | BPA节点数 | **差异** |
|--------|---------------|----------|---------|
| **6.3kV** | **601** | **124** | **+477** ✗ |
| **1.0kV** | **171** | **24** | **+147** ✗ |
| **0.7kV** | **80** | **0** | **+80** ✗ |
| **0.1kV** | **1** | **0** | **+1** ✗ |
| **0.2kV** | **4** | **0** | **+4** ✗ |
| **总计** | **857** | **148** | **+709** ✗ |

**验证命令：**
```bash
awk '/mpc.bus = \[/,/];/' output/case2016fd_matpower_mvp.m | awk '
NF>=10 && !/^mpc/ && !/^%/ && !/\[/ && !/\]/ {
    base_kv = $10
    if (base_kv < 10) {
        kv_key = base_kv
        count[kv_key]++
        total++
    }
}
END {
    print "MATPOWER abnormal baseKV distribution:"
    for (kv in count) {
        printf "%s kV: %d buses\n", kv, count[kv]
    }
    print "Total:", total
}'
```

**结果：**
```
1.0 kV: 171 buses
0.7 kV: 80 buses
6.3 kV: 601 buses
0.1 kV: 1 buses
0.2 kV: 4 buses
Total: 857
```

---

## 关键矛盾

### 矛盾1：母线总数匹配，但异常母线数不匹配

**事实：**
- BPA节点卡总数：11,639
- MATPOWER母线总数：11,639 ✓ **完全一致**
- BPA异常节点：148
- MATPOWER异常母线：857 ✗ **差异：709**

**推论：**
- 转换器没有创建额外的母线
- 但某些母线的baseKV值被错误设置或传播

---

### 矛盾2：0.7kV母线完全不存在于BPA

**事实：**
- BPA数据：0个节点baseKV=0.7kV
- MATPOWER case：80个母线baseKV=0.7kV
- 差异：80个神秘母线

**推论：**
- 这些母线的baseKV必然来自转换器的某种机制
- 不是原始解析，而是传播或修改

---

### 矛盾3：6.3kV和1.0kV数量差异巨大

**事实：**
- 6.3kV：BPA 124个 → MATPOWER 601个（+477）
- 1.0kV：BPA 24个 → MATPOWER 171个（+147）

**推论：**
- 异常baseKV在转换过程中传播或扩散
- 某些机制导致正常母线被误标记为异常baseKV

---

## 已验证的排除项

### 排除项1：A卡（添加节点）

**检查：**
```bash
awk '/^A[^a-z]/ && /B/' data/2016fd.dat
```

**结果：**
- 5个A卡，添加节点：YANTAG1 (15.7kV), 4WJDLg2 (15.8kV), KM21G (20kV), TSQBG1 (18kV), BJZ500 (525kV)
- **所有A卡节点baseKV正常** ✓

**结论：A卡不是异常来源**

---

### 排除项2：M卡（修改节点）

**检查：**
```bash
awk '/^M[^a-z]/ && /B/' data/2016fd.dat | wc -l
```

**结果：**
- 0个M卡修改节点

**结论：M卡不存在，不是异常来源**

---

### 排除项3：LD卡（直流线路）

**检查：**
```bash
awk '/^LD/ {
    f_kv = substr($0, 14, 5)
    t_kv = substr($0, 27, 5)
    gsub(/ /, "", f_kv)
    gsub(/ /, "", t_kv)
    if (f_kv < 10 || t_kv < 10) {
        print "LD card abnormal KV:", f_kv, t_kv
        count++
    }
}
END {print "Total:", count}' data/2016fd.dat
```

**结果：**
- 0个LD卡包含异常KV值

**结论：LD卡不是异常来源**

---

### 排除项4：BD卡（直流节点）

**检查：**
```bash
awk '/^BD/ {
    kv_field = substr($0, 14, 5)
    gsub(/ /, "", kv_field)
    if (kv_field < 10) {
        print "BD card:", substr($0, 6, 8), "baseKV:", kv_field
        count++
    }
}
END {print "Total:", count}' data/2016fd.dat
```

**结果：**
- 0个BD卡包含异常baseKV

**结论：BD卡不是异常来源**

---

### 排除项5：baseKV修改代码

**检查：**
```bash
grep -n "baseKV.*=" src/bpa2matpower/parser/cards.py
grep -n "baseKV.*=" src/bpa2matpower/feasibility.py
```

**结果：**

**cards.py：**
- Line 319: `base_kv = self._safe_float(line, 14, 18, 110.0)` ✓ **唯一解析位置**
- Line 571, 655, 677, 785, 846, 1071, 1135: 其他卡类型解析（但都使用相同逻辑）

**feasibility.py：**
- Line 436: `bus.baseKV = 110.0` ✓ **唯一修改位置**
- 仅在 `bus.baseKV <= 0` 时修改

**结论：代码逻辑正确，无其他修改baseKV位置**

---

### 排除项6：额外母线创建

**检查：**
```bash
awk '/^B[^a-z]/ {count++} END {print count}' data/2016fd.dat
awk '/mpc.bus = \[/,/];/' output/case2016fd_matpower_mvp.m | \
awk 'NF>=10 && !/^mpc/ && !/^%/ && !/\[/ && !/\]/ {count++} END {print count}'
```

**结果：**
- BPA节点卡：11,639
- MATPOWER母线：11,639 ✓ **完全一致**

**结论：转换器没有创建额外母线**

---

## 未解之谜：异常baseKV传播机制

### 问题

**已知事实：**
1. ✓ BPA有148个异常节点（124个6.3kV + 24个1.0kV）
2. ✓ BPA解析逻辑正确（位置14-18是纯数值）
3. ✓ 转换器没有创建额外母线（总数11,639一致）
4. ✓ A卡、M卡、LD卡、BD卡都不是异常来源
5. ✓ 代码只有一处修改baseKV（feasibility.py line 436，仅当baseKV<=0）
6. ✗ MATPOWER case有857个异常母线（+709个神秘异常）

**核心问题：**
- 为什么6.3kV母线从124增加到601（+477）？
- 为什么1.0kV母线从24增加到171（+147）？
- 为什么出现80个0.7kV母线（BPA中不存在）？
- 为什么出现1个0.1kV和4个0.2kV母线（BPA中不存在）？

---

### 假设机制

#### 假设1：变压器卡（T卡）影响母线baseKV

**检查方向：**
- T卡可能引用节点，并传播异常baseKV
- 需要检查T卡格式和解析逻辑

**验证命令：**
```bash
# 检查T卡是否引用异常baseKV节点
awk '/^T/ {
    # 提取引用的节点名
    from_name = substr($0, 6, 8)
    to_name = substr($0, 21, 8)
    # 检查是否引用异常节点
    # ...（需要进一步验证）
}' data/2016fd.dat
```

---

#### 假设2：线路卡（L卡）影响母线baseKV

**检查方向：**
- L卡可能引用节点，并传播异常baseKV
- 需要检查L卡格式和解析逻辑

---

#### 假设3：直流线路折叠机制传播异常KV

**检查方向：**
- feasibility.py中的`fold_converter_islands_for_feasibility`函数
- 使用`_bus_by_name_kv`字典，按(name, baseKV)查找母线
- 如果查找失败，可能传播异常KV值

**关键代码（feasibility.py line 316-317）：**
```python
from_bus = patched_bus_by_name_kv.get((dc.from_name, round(dc.from_kv, 1)))
to_bus = patched_bus_by_name_kv.get((dc.to_name, round(dc.to_kv, 1)))
```

**问题：**
- 如果`dc.from_kv`或`dc.to_kv`是异常值（6.3, 1.0, 0.7）
- 查找键值会包含异常KV
- 可能导致错误匹配或传播

---

#### 假设4：母线名称重复或编号混乱

**检查方向：**
- 某些母线可能有相同名称但不同编号
- 编号机制可能导致异常baseKV传播

---

#### 假设5：分区代码（Position 19-20）误解析为baseKV

**检查方向：**
- 如果转换器在某处误读Position 19-20作为baseKV
- 分区代码如"G", "GX", "T", "TR"可能被误解析
- 但这不太可能产生数值6.3, 1.0, 0.7

---

## 下一步调查方向

### 紧急方向：创建详细日志追踪

**由于Python环境失败（exit code 49），无法运行带日志的转换器。**

**替代方案1：使用MATLAB追踪母线名称**

**方案：**
1. 修改MATPOWER case生成器，添加`mpc.bus_names`字段
2. 使用MATLAB提取异常母线的名称
3. 在BPA数据中查找对应节点卡
4. 检查原始baseKV值

**障碍：**
- 当前MATPOWER case没有`bus_names`字段
- 需要修改`write_matpower_case_file`函数

---

**替代方案2：使用节点编号顺序推测**

**方案：**
1. BPA节点卡按顺序编号（1-11,639）
2. MATPOWER母线编号可能按相同顺序
3. 找到MATPOWER异常母线的编号
4. 推测对应的BPA节点位置
5. 检查原始节点卡

**验证：**
```bash
# 提取MATPOWER bus编号411的baseKV
awk '/mpc.bus = \[/,/];/' output/case2016fd_matpower_mvp.m | \
awk 'NR==412 {print "Bus 411:", $10}'  # +1 for header

# 提取BPA第411个节点卡的baseKV
awk '/^B[^a-z]/ {count++; if (count==411) print $0}' data/2016fd.dat | \
awk '{print substr($0, 14, 5)}'
```

---

**替代方案3：深入检查T卡和L卡**

**方案：**
1. 提取所有T卡（变压器）和L卡（线路）
2. 检查是否引用异常baseKV节点
3. 检查解析逻辑是否会传播baseKV

---

### 紧急方向：检查母线编号对应关系

**验证母线编号是否与BPA节点顺序对应：**

**步骤1：提取BPA前10个节点卡**
```bash
awk '/^B[^a-z]/ {count++; if (count<=10) print count, substr($0, 6, 8), substr($0, 14, 5)}' data/2016fd.dat
```

**步骤2：提取MATPOWER前10个母线**
```bash
awk '/mpc.bus = \[/,/];/' output/case2016fd_matpower_mvp.m | \
awk 'NF>=10 && !/^mpc/ && !/^%/ && !/\[/ && !/\]/ {count++; if (count<=10) print $1, $10}'
```

**步骤3：对比编号和baseKV**

---

## 总结

### 已确认的事实

1. ✓ **BPA格式理解纠正：位置14-18是纯数值，无字母**
2. ✓ **BPA异常节点数：148个（124个6.3kV + 24个1.0kV）**
3. ✓ **MATPOWER异常母线数：857个（601个6.3kV + 171个1.0kV + 80个0.7kV + 5个其他）**
4. ✓ **母线总数匹配：11,639（无额外母线创建）**
5. ✓ **A卡、M卡、LD卡、BD卡都不是异常来源**
6. ✓ **代码解析逻辑正确，只有一处修改baseKV**

### 未解的核心矛盾

**709个神秘异常母线从何而来？**

- 6.3kV：+477个
- 1.0kV：+147个
- 0.7kV：+80个（BPA中完全不存在）
- 0.1kV, 0.2kV：+5个（BPA中完全不存在）

### 必须找到的机制

**异常baseKV传播或扩散的精确代码位置！**

---

## 建议

**立即行动：**

1. **创建MATPOWER case with bus_names**
   - 修改`write_matpower_case_file`
   - 添加`mpc.bus_names`字段
   - 重新生成case

2. **使用MATLAB追踪异常母线名称**
   - 提取异常母线的名称
   - 在BPA数据中查找对应节点
   - 确定原始baseKV值

3. **深入检查T卡和L卡**
   - 提取所有T卡和L卡
   - 检查引用关系
   - 验证是否有baseKV传播

4. **检查母线编号对应关系**
   - 验证MATPOWER bus_i编号机制
   - 推测对应BPA节点位置

---

## 调查状态

**调查进展：**
- ✓ 已纠正BPA格式理解错误
- ✓ 已精确统计BPA和MATPOWER异常数量
- ✓ 已排除多个假设来源
- ✗ 尚未找到异常传播机制
- ✗ Python环境失败，无法运行带日志转换器

**下一步：使用MATLAB或shell脚本深入追踪！**