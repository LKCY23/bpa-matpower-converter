# 当前会话完整记录：MATPOWER to BPA 转换

## 时间线

### 第一阶段：2016FD V10版本分析

**目标**: 分析CASE2016FD_FOR_BPA_V10(2)的结果

**发现**:
- PFO文件显示 1个FATAL错误，但找不到具体FATAL内容
- 只有3001条WARNING关于"变压器电压相角偏移"
- **关键发现**: PFO文件只有3011行，没有潮流迭代过程
- BPA在处理SOLUTION卡片后直接终止，没有执行潮流计算

**根因**: 缺少SOLUTION控制块

---

### 第二阶段：修复方案

#### 修复1: 添加SOLUTION控制块

**文件**: `src/matpower2bpa/exporter/bpa_writer.py`

```python
# 写入文件尾 - 添加SOLUTION控制参数
f.write('\n/ SOLUTION\\\n')
f.write('>AI_CONTROL=CON<\n')
f.write('>LTC=ON<\n')
f.write('>SOL_ITER,DECOUPLED=30,CURRENT=30,NEWTON=25,OPTIM=0<\n')
f.write('\n(END)\n')
```

#### 修复2: 补全header控制参数

添加了原始BPA文件中的控制参数:
- /P_OUTPUT_LIST,FULL
- /P_ANALYSIS_RPT,LEVEL=4,FULL
- /LINE_LOSS
- /TRANSFORMER_LOSS
- /OVERLOAD_RPT
- /PF_MAP

---

### 第三阶段：深入分析BPA格式

**对比原始文件**:
- 原始2016FD: `BS    BJZ500  525.SX                  31003000.          1.05`
- 原始IEEE30: `BS    BUS1    132.01                  300.     150. -40. 1.05`

**发现两种格式**:
1. **紧凑小数点格式** (2016FD): `31003000.` = PMAX.PG. (小数点分隔)
2. **空格分隔格式** (IEEE30): `300. 150.` = 独立字段

**BPA卡片列位置**:
- 列0-5: 卡类型 (如 "BQ    ")
- 列6-13: 节点名 (8字符)
- 列14-17: 电压等级 (4字符)
- 列18-19: 分区 (2字符)
- 列20-37: **18个空格** (BQ/BS) 或 **14个空格** (B)
- 列38+: 数据字段

---

### 第四阶段：代码修复

#### 修复bus卡格式化

**文件**: `src/matpower2bpa/exporter/bpa_writer.py`

**关键修改1**: BQ/BS卡18空格分隔
```python
data_spacer = " " * 18
```

**关键修改2**: B卡14空格分隔
```python
b_spacer = " " * 14
```

**关键修改3**: 数据字段紧凑小数点格式
```python
# BS: PMAX.PG. VSET
pmax_pg = f"{pmax}.{pg}."
vset_str = fmt_val_compact(bus.vset, 2)

# BQ: PL.QL GL BL VSET
pl_ql = f"{pl}.{ql}."
gl_str = fmt_val_compact(bus.gs)
bl_str = fmt_val_compact(bus.bs)
vset_str = fmt_val_compact(bus.vset, 2)
```

---

### 第五阶段：ACTIVSg70k转换

#### 5.1 分析ACTIVSg70k算例

| 属性 | 数值 |
|------|------|
| 节点数 | 70,000 |
| 支路数 | 88,207 |
| 发电机 | 10,390 |
| baseMVA | 100 |
| 总负荷 | 594,659 MW |
| 分区 | 52个areas |

#### 5.2 发现新问题：节点名称混淆

**问题**: 节点名 "AUBURN 1" + 电压 "230." = "AUBURN 1230."

**原因**: BPA格式节点名(8字符)紧跟电压(4字符)，当名称末尾是数字时无法区分

**解决方案**: 修改 `convert.py` 中的 `_generate_bus_name`

```python
def _generate_bus_name(bus_i: int, bus_names: list = None) -> str:
    """生成BPA节点名 - 始终使用BUS编号格式避免混淆"""
    if bus_i <= 9999:
        return f'BUS{bus_i:04d}'
    elif bus_i <= 99999:
        return f'BUS{bus_i:05d}'[:8]
    else:
        return f'B{bus_i:06d}'[:8]
```

#### 5.3 生成的BPA文件

- 文件: `output/case_ACTIVSg70k_for_bpa_v2.dat`
- 统计:
  - BQ (PV): 7,080
  - BS (slack): 1
  - B (PQ): 62,919
  - 变压器 (T): 16,844
  - 线路 (L): 71,363

---

## 代码修改汇总

### 文件1: src/matpower2bpa/exporter/bpa_writer.py

1. **添加SOLUTION控制块** (write方法)
2. **补全header** (_write_header方法)
3. **添加18/14空格分隔** (_format_bus_card方法)
4. **紧凑小数点数据格式** (_format_bus_card方法)

### 文件2: src/matpower2bpa/convert.py

1. **_generate_bus_name函数** - 始终使用BUS编号格式

---

## 输出文件列表

| 版本 | 文件 | 说明 |
|------|------|------|
| V17 | case2016fd_for_bpa_v17.dat | 2016FD紧凑格式 |
| V1 | case_ACTIVSg70k_for_bpa_v1.dat | ACTIVSg70k初始版 |
| V2 | case_ACTIVSg70k_for_bpa_v2.dat | ACTIVSg70k修复版 |

---

## 经验总结

1. **SOLUTION块必须添加** - 否则BPA只读取数据不计算
2. **节点名末尾不能是数字** - 会与电压等级混淆
3. **18空格分隔BQ/BS，14空格分隔B** - 固定列位要求
4. **紧凑小数点格式** - 数值+小数点分隔是2016FD实际使用的格式
5. **MVA_BASE保持一致** - ACTIVSg70k用100，与MATPOWER相同

---

*生成时间: 2026-04-30*
*任务: MATPOWER to BPA 格式转换*