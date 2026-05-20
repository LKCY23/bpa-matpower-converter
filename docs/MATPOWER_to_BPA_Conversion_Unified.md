# MATPOWER to BPA 转换 - 统一文档

## 概述

本文档记录MATPOWER格式算例转换为BPA (PSD-BPA) 格式的统一方法，适用于不同规模的MATPOWER算例。

## 支持的MATPOWER算例

| 算例 | 节点数 | baseMVA | 节点命名策略 |
|------|--------|---------|--------------|
| 2016FD | 8,465 | 100,000 | 原始名称（无数字结尾） |
| ACTIVSg70k | 70,000 | 100 | BUS编号格式 |
| IEEE30 | 30 | 100 | BUS编号格式 |

## BPA格式规范

### 列位置定义

| 列范围 | 字段 | 说明 |
|--------|------|------|
| 0-5 | 卡类型 | `BQ    `, `BS    `, `B     ` |
| 6-13 | 节点名 | **8字符**，关键：末尾不能是数字 |
| 14-17 | 电压等级 | 4字符，如 `230.` 或 `18. ` |
| 18-19 | 分区 | 2字符，如 `XX`, `SX` |
| 20-37 | 空格分隔 | **BQ/BS卡: 18空格**, **B卡: 14空格** |
| 38+ | 数据字段 | 紧凑小数点格式 |

### 数据字段格式

**BS卡 (平衡节点)**:
```
PMAX.PG. VSET
示例: 31003000. 1.05  →  PMAX=3100, PG=3000, VSET=1.05
```

**BQ卡 (PV节点)**:
```
PL.QL GL BL VSET
示例: 300.300. 100. -80. 1.00  →  PL=300, QL=300, GL=100, BL=-80, VSET=1.00
```

**B卡 (PQ节点)**:
```
PL
示例: 1000  →  Pd=1000 MW
```

## 代码修复

### 1. src/matpower2bpa/convert.py - 节点命名

```python
def _generate_bus_name(bus_i: int, bus_names: list = None) -> str:
    """
    生成BPA节点名
    关键规则：节点名末尾不能是数字，否则与电压等级混淆
    - 如果bus_names中的名称末尾没有数字，可直接使用
    - 否则使用BUS编号格式
    """
    # 策略：始终使用BUS编号格式，最安全
    if bus_i <= 9999:
        return f'BUS{bus_i:04d}'
    elif bus_i <= 99999:
        return f'BUS{bus_i:05d}'[:8]
    else:
        return f'B{bus_i:06d}'[:8]
```

### 2. src/matpower2bpa/exporter/bpa_writer.py - Header

```python
def _write_header(self, f, case: BpaCase):
    f.write(f'(POWERFLOW,CASEID={case.case_id},PROJECT={case.project})\n')
    f.write(f'/MVA_BASE={case.base_mva}\\\n')
    f.write('/RPT_SORT=ZONE\\\n')
    f.write('/P_OUTPUT_LIST,FULL\\\n')
    f.write('/P_ANALYSIS_RPT,LEVEL=4,FULL\\\n')
    f.write('/LINE_LOSS\\\n')
    f.write('/TRANSFORMER_LOSS\\\n')
    f.write('/OVERLOAD_RPT,TX=50.0,LINE=50.0\\\n')
    f.write(f'/NEW_BASE,FILE={case.case_id}.BSE\\\n')
    f.write(f'/PF_MAP,FILE={case.case_id}.MAP\\\n')
    f.write('\n')
```

### 3. src/matpower2bpa/exporter/bpa_writer.py - Bus卡格式化

```python
# BQ/BS卡：18空格分隔，数据从列38开始
data_spacer = " " * 18

# B卡：14空格分隔，数据从列34开始
b_spacer = " " * 14

# 数据字段 - 紧凑小数点格式
def fmt_val_compact(value: float, decimals: int = 1) -> str:
    if value == 0:
        return "0." + "0" * decimals if decimals > 0 else "0"
    return f"{value:.{decimals}f}"
```

### 4. src/matpower2bpa/exporter/bpa_writer.py - SOLUTION块

```python
def write(self, case: BpaCase, filepath: str):
    # ... 写入节点和支路数据 ...
    
    # 写入SOLUTION控制参数（关键！）
    f.write('\n/ SOLUTION\\\n')
    f.write('>AI_CONTROL=CON<\n')
    f.write('>LTC=ON<\n')
    f.write('>SOL_ITER,DECOUPLED=30,CURRENT=30,NEWTON=25,OPTIM=0<\n')
    f.write('\n(END)\n')
```

## 经验总结

1. **SOLUTION块必须添加** - 否则BPA只读取数据不执行潮流计算

2. **节点命名规则** - 末尾不能是数字，会与电压等级混淆
   - 原始BPA名称如"BJZ500"可以（末尾是字母）
   - "AUBURN 1"不行（末尾是数字）
   - 解决方案：始终使用BUS编号格式

3. **空格分隔规则**
   - BQ/BS卡：列20-37共18个空格
   - B卡：列20-33共14个空格

4. **数据格式** - 紧凑小数点分隔（数值+小数点）

5. **MVA_BASE** - 使用MATPOWER的实际值，无需缩放

---

*统一文档版本: 1.0*
*最后更新: 2026-04-30*