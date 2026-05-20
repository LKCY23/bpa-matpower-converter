# ACTIVSg70k → BPA 转换任务记录

## 任务背景

将MATPOWER格式的ACTIVSg70k算例转换为BPA (PSD-BPA) 格式，并与之前2016FD转换中踩过的坑进行对比。

## ACTIVSg70k 算例概览

| 属性 | 数值 | 备注 |
|------|------|------|
| 节点数 | 70,000 | 大规模算例 |
| 支路数 | 88,207 | |
| 发电机 | 10,390 | |
| 变压器 | 16,844 | r<0 识别 |
| 线路 | 71,363 | |
| baseMVA | **100** | 与MATPOWER一致，无需缩放 |
| 总负荷 | 594,659 MW | |
| 总发电 | 612,959 MW | |
| 分区 | 52个areas | 需要转换为2字符zone |
| 电压等级 | 1kV~765kV | 多种电压等级 |

## 转换过程中发现的问题

### 问题1: 节点名称与电压等级混淆

**现象**: 节点名 "AUBURN 1" + 电压 "230." 输出为 "AUBURN 1230."，BPA解析器无法区分名称和电压。

**原因**:
- BPA格式：节点名(列6-13, 8字符) + 电压等级(列14-17, 4字符) 无缝拼接
- 当节点名末尾是数字时（如"AUBURN 1"），与电压数字直接相连无法区分

**解决方案**: 修改 `convert.py` 中的 `_generate_bus_name` 函数，始终使用BUS编号格式：
```python
def _generate_bus_name(bus_i: int, bus_names: list = None) -> str:
    # 始终使用BUS编号格式避免名称末尾数字与电压等级混淆
    if bus_i <= 9999:
        return f'BUS{bus_i:04d}'
    elif bus_i <= 99999:
        return f'BUS{bus_i:05d}'[:8]
    else:
        return f'B{bus_i:06d}'[:8]
```

### 问题2: 缺少SOLUTION控制块

**现象**: 之前2016FD转换中BPA只读取数据不执行潮流计算

**解决方案**: 在 `bpa_writer.py` 文件末尾添加:
```python
f.write('\n/ SOLUTION\\\n')
f.write('>AI_CONTROL=CON<\n')
f.write('>LTC=ON<\n')
f.write('>SOL_ITER,DECOUPLED=30,CURRENT=30,NEWTON=25,OPTIM=0<\n')
f.write('\n(END)\n')
```

### 问题3: BQ/BS卡格式（与2016FD相同的坑）

**原始BPA格式**:
- 列0-5: 卡类型 (如 "BQ    ")
- 列6-13: 节点名 (8字符)
- 列14-17: 电压等级 (4字符)
- 列18-19: 分区 (2字符)
- 列20-37: 18个空格分隔
- 列38+: 数据字段

**数据字段格式** (紧凑小数点分隔):
- BS: `PMAX.PG. VSET` 如 `31003000. 1.05`
- BQ: `PL.QL GL BL VSET` 如 `300.300. 100. -80. 1.00`
- B: `PL` (仅负荷)

## 关键修复代码

### 1. bpa_writer.py - 节点名格式化
```python
# 节点名必须是8字符（BPA列6-13），与电压等级之间无缝拼接
# 关键：节点名末尾不能有数字否则与电压等级混淆
name = f"{name_only[:8]:<8s}"
```

### 2. bpa_writer.py - BQ/BS卡数据格式化
```python
# 18空格分隔，数据从列38开始
data_spacer = " " * 18

# BS: PMAX.PG. VSET 紧凑格式
pmax = int(bus.pmax) if bus.pmax else 0
pg = int(bus.pg) if bus.pg else 0
pmax_pg = f"{pmax}.{pg}."
vset_str = fmt_val_compact(bus.vset, 2)

# BQ: PL.QL GL BL VSET 紧凑格式
pl = int(bus.pd) if bus.pd else 0
ql = int(bus.qd) if bus.qd else 0
pl_ql = f"{pl}.{ql}."
gl_str = fmt_val_compact(bus.gs)
bl_str = fmt_val_compact(bus.bs)
vset_str = fmt_val_compact(bus.vset, 2)
```

### 3. bpa_writer.py - B卡数据格式化
```python
# B卡14空格分隔，数据从列34开始
b_spacer = " " * 14
pd_str = fmt_val_compact(bus.pd)
return (f'B     {name}{kv_field}{zone_str}{b_spacer}{pd_str}')
```

## 输出文件

- 文件: `output/case_ACTIVSg70k_for_bpa_v2.dat`
- 格式: ✓ BQ/BS卡18空格分隔 ✓ B卡14空格分隔 ✓ SOLUTION块 ✓ 紧凑小数点数据格式

## 测试验证

生成的文件可以用BPA (PSD-PF) 进行潮流计算测试。对比求解器性能。

## 经验总结

1. **节点命名**: BPA格式节点名末尾不能是数字，会与电压混淆
2. **MVA_BASE**: 使用MATPOWER的实际值(100)，无需缩放
3. **数据格式**: 紧凑小数点分隔是2016FD和ACTIVSg70k共用的格式
4. **SOLUTION块**: 必须添加否则BPA只读取不计算