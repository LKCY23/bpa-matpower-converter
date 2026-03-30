# BPA ↔ MATPOWER 双向转换器

将中国PSD-BPA格式的潮流算例与MATPOWER case格式进行双向转换。

## 功能特性

- **双向转换**：支持 BPA → MATPOWER 和 MATPOWER → BPA
- **完整卡片支持**：B/BS/BQ/BD/BM/L/T/E/+A/P卡
- **数据校验**：连通性检查、参数范围验证
- **转换报告**：详细的转换统计和警告信息
- **批量处理**：支持多文件批量转换
- **大文件支持**：流式解析，支持大规模电网数据

## 安装

```bash
cd G:\大规模电网潮流算例项目
pip install -e .
```

## 快速开始

### 命令行工具

```bash
# BPA → MATPOWER
bpa2mpc input.dat -o case.m              # 基本转换
bpa2mpc input.dat -o case.m --report     # 生成报告
bpa2mpc *.dat -o output/                 # 批量转换
bpa2mpc input.dat --progress             # 显示进度

# MATPOWER → BPA
mpc2bpa case30.m -o ieee30.dat           # 转换为BPA格式
mpc2bpa case118.m -o ieee118.dat -v      # 显示详细信息
```

### Python API

```python
# BPA → MATPOWER
from bpa2matpower import convert, savecase, convert_with_report

# 基本转换
mpc = convert('ieee30.dat')
savecase(mpc, 'case30.m')

# 带报告的转换
result = convert_with_report('ieee30.dat', 'case30.m')
print(result.report.to_string())

# 数据校验
from bpa2matpower import check_connectivity, check_parameter_ranges
buses = [b.bus_i for b in mpc.buses]
branches = [(br.fbus, br.tbus) for br in mpc.branches]
conn = check_connectivity(buses, branches)
print(f"连通性: {'通过' if conn.is_connected else '失败'}")

# 批量转换
from bpa2matpower import batch_convert, find_bpa_files
files = find_bpa_files('data/')
summary = batch_convert(files, 'output/')
summary.print_summary()

# MATPOWER → BPA
from matpower2bpa import convert_file, savebpa
case = convert_file('case30.m')
savebpa(case, 'ieee30_from_mpc.dat')
```

## 支持的卡片类型

### BPA → MATPOWER

| 卡片类型 | 说明 | 状态 |
|---------|------|------|
| B/BS/BQ | 节点卡 | ✅ 支持 |
| BD/BM | 直流节点（映射为PQ） | ✅ 支持 |
| L | 线路卡 | ✅ 支持 |
| T | 变压器卡 | ✅ 支持 |
| E | 并联元件卡 | ✅ 支持 |
| +A | 追加卡 | ✅ 支持 |
| PA/PZ | 比例修改卡 | ✅ 支持 |

### MATPOWER → BPA

| 数据类型 | 说明 | 状态 |
|---------|------|------|
| bus | 节点数据 → B/BS/BQ卡 | ✅ 支持 |
| gen | 发电机数据 | ✅ 支持 |
| branch | 支路数据 → L/T卡 | ✅ 支持 |

## 项目结构

```
src/
├── bpa2matpower/           # BPA → MATPOWER
│   ├── parser/
│   │   ├── reader.py       # BPA文件读取器
│   │   ├── cards.py        # 卡片解析器
│   │   └── streaming.py    # 流式解析器
│   ├── models/
│   │   └── mpc.py          # MATPOWER数据模型
│   ├── exporter/
│   │   └── matpower_writer.py
│   ├── validator/
│   │   ├── connectivity.py # 连通性检查
│   │   └── ranges.py       # 参数范围检查
│   ├── batch.py            # 批量转换
│   ├── report.py           # 转换报告
│   ├── cli.py              # 命令行接口
│   └── convert.py          # 主转换函数
│
└── matpower2bpa/           # MATPOWER → BPA
    ├── parser/
    │   └── mpc_reader.py   # MATPOWER解析器
    ├── models/
    │   └── bpa_case.py     # BPA数据模型
    ├── exporter/
    │   └── bpa_writer.py   # BPA格式生成器
    └── convert.py          # 主转换函数
```

## 验证测试

### IEEE标准测试用例

| 测试用例 | 节点数 | 发电机数 | 支路数 | 状态 |
|---------|--------|---------|--------|------|
| IEEE30 | 30 | 6 | 41 | ✅ 通过 |
| IEEE118 | 118 | 54 | 186 | ✅ 通过 |
| IEEE300 | 300 | 69 | 411 | ✅ 通过 |

### 大规模测试

| 测试用例 | 节点数 | 支路数 | 解析时间 |
|---------|--------|--------|----------|
| 2016fd.dat | 11,639 | 9,531 | 1.46秒 |

## 性能指标

- IEEE30节点: <0.01秒
- 500节点系统: <1秒
- 5000节点系统: <5秒
- 处理速度: ~33,000行/秒

## 开发状态

- [x] 阶段一：基础解析器（IEEE30验证）
- [x] 阶段二：扩展卡片与数据校验
- [x] 阶段三：大规模数据处理
- [x] 阶段四：工程化与文档
- [x] MATPOWER → BPA 反向转换

## 文档

- [项目实施计划](docs/项目实施计划.md)
- [BPA格式规范](docs/BPA格式规范.md)
- [设计思路](docs/BPA转MATPOWER转换器设计思路.md)

## 许可证

MIT License