# BPA潮流算例转MATPOWER Case格式转换器 - 完整设计思路

## 一、数据格式分析汇总

### 1. BPA数据格式分析

#### 1.1 文件结构
```
(POWERFLOW,CASEID=案例名,PROJECT=项目名)    ← 头部标识
/P_INPUT_LIST,ZONES=ALL\                     ← 控制命令
/MVA_BASE=100\                               ← 基准容量
/NETWORK_DATA\                               ← 网络数据起始标记
...............节点数据.....................
BS/BQ/B  节点名  电压等级  负荷/发电机参数
...............线路数据.....................
L  节点名1  电压1  节点名2  电压2  阻抗参数
..............变压器数据.....................
T  节点名1  电压1  节点名2  电压2  变比参数
/SOLUTION\                                   ← 结束标记
(END)
```

#### 1.2 核心卡片格式定义（基于BPASWCard.csv和ieee30.dat）

**B卡 - 节点卡（固定宽度字段格式）**

| 列位置 | 字段 | 格式 | 说明 | MATPOWER对应 |
|--------|------|------|------|-------------|
| 1-2 | 卡片类型 | A2 | `BS`=平衡节点, `BQ`=PV节点, `B`=PQ节点 | bus.type |
| 7-14 | 节点名称 | A8 | 如`BUS1` | bus_name |
| 15-18 | 电压等级 | F4.0 | 如`132.`表示132kV | bus.baseKV |
| 21-25 | 有功负荷 | F5.0 | MW | bus.Pd |
| 26-30 | 无功负荷 | F5.0 | Mvar | bus.Qd |
| 31-34 | 对地电导 | F4.0 | MW(额定电压下) | bus.Gs |
| 35-38 | 对地电纳 | F4.0 | Mvar(负值为感性) | bus.Bs |
| 39-42 | 最大有功 | F4.0 | MW(PV节点) | gen.Pmax |
| 43-47 | 有功出力 | F5.0 | MW | gen.Pg |
| 48-52 | 最大无功 | F5.0 | Mvar | gen.Qmax |
| 53-57 | 最小无功 | F5.0 | Mvar | gen.Qmin |
| 58-61 | 电压值 | F4.3 | p.u. | bus.Vm |
| 62-65 | 相角/最小电压 | F4.1 | 度或p.u. | bus.Va/Vmin |

**节点类型映射：**

| BPA类型 | 含义 | MATPOWER bus.type |
|---------|------|-------------------|
| `BS` | 平衡节点 | 3 |
| `BQ`, `BE`, `BG`, `BK`, `BL` | PV节点(发电机) | 2 |
| `B`, `BT`, `BV`, `BC`, `BF`, `BJ` | PQ节点(负荷) | 1 |
| `BD`, `BM` | 直流节点 | 1 (特殊处理) |

**L卡 - 线路卡**

| 列位置 | 字段 | 格式 | 说明 | MATPOWER对应 |
|--------|------|------|------|-------------|
| 1 | 卡片类型 | A1 | `L` | - |
| 7-14 | 节点名1 | A8 | 送端 | branch.fbus |
| 15-18 | 电压1 | F4.0 | kV | - |
| 20-27 | 节点名2 | A8 | 受端 | branch.tbus |
| 28-31 | 电压2 | F4.0 | kV | - |
| 32 | 支路标识 | A1 | 并行线路编号 | - |
| 39-44 | 电阻R | F6.5 | p.u. | branch.r |
| 45-50 | 电抗X | F6.5 | p.u. | branch.x |
| 57-62 | 电纳B | F6.5 | p.u.(B/2) | branch.b |

**T卡 - 变压器卡**

| 列位置 | 字段 | 格式 | 说明 | MATPOWER对应 |
|--------|------|------|------|-------------|
| 1 | 卡片类型 | A1 | `T` | - |
| 7-14 | 节点名1 | A8 | 一次侧 | branch.fbus |
| 15-18 | 电压1 | F4.0 | kV | - |
| 20-27 | 节点名2 | A8 | 二次侧 | branch.tbus |
| 28-31 | 电压2 | F4.0 | kV | - |
| 39-44 | 电阻R | F6.5 | p.u. | branch.r |
| 45-50 | 电抗X | F6.5 | p.u. | branch.x |
| 57-62 | 电纳B | F6.5 | p.u. | branch.b |
| 63-67 | 分接头1 | F5.2 | kV | 计算变比 |
| 68-72 | 分接头2 | F5.2 | kV | 计算变比 |

**变比计算：** `ratio = (V1_tap / V1_base) / (V2_tap / V2_base)`

**+A卡 - 增加卡（追加负荷/发电）**

| 列位置 | 字段 | 格式 | 说明 |
|--------|------|------|------|
| 1-2 | 卡片类型 | A2 | `+A` |
| 7-14 | 节点名 | A8 | 目标节点 |
| 21-25 | 增加有功负荷 | F5.0 | MW |
| 26-30 | 增加无功负荷 | F5.0 | Mvar |
| 43-47 | 增加有功出力 | F5.0 | MW |

**P卡 - 修改卡（比例调整）**

| 列位置 | 字段 | 格式 | 说明 |
|--------|------|------|------|
| 1-2 | 卡片类型 | A2 | `PA`=全局, `PZ`=分区 |
| 10-14 | 负荷P比例 | F5.0 | 如1.1表示增加10% |
| 16-20 | 负荷Q比例 | F5.0 | |
| 22-26 | 发电P比例 | F5.0 | |
| 28-32 | 发电Q比例 | F5.0 | |

---

### 2. MATPOWER Case格式分析

```matlab
mpc.version = '2';
mpc.baseMVA = 100;        % 基准容量

% bus矩阵 (13列)
% bus_i type Pd Qd Gs Bs area Vm Va baseKV zone Vmax Vmin
mpc.bus = [...];

% gen矩阵 (21列)
% bus Pg Qg Qmax Qmin Vg mBase status Pmax Pmin ...
mpc.gen = [...];

% branch矩阵 (13列)
% fbus tbus r x b rateA rateB rateC ratio angle status angmin angmax
mpc.branch = [...];

% 发电成本 (可选)
mpc.gencost = [...];

% 节点名 (可选)
mpc.bus_name = {...};
```

---

### 3. 格式映射对照表

| 数据项 | BPA格式 | MATPOWER格式 | 转换说明 |
|--------|---------|--------------|----------|
| 节点标识 | 节点名+电压等级 | 整数编号 | 建立"名称+电压"→编号映射 |
| 节点类型 | 卡片类型(BS/BQ/B) | bus.type(3/2/1) | 直接映射 |
| 基准容量 | /MVA_BASE | baseMVA | 直接读取，默认100 |
| 有功负荷 | B卡21-25列 | bus.Pd | 累加+A卡 |
| 无功负荷 | B卡26-30列 | bus.Qd | 累加+A卡 |
| 电压等级 | B卡15-18列 | bus.baseKV | 直接映射 |
| 电压幅值 | B卡58-61列 | bus.Vm | 注意p.u.格式 |
| 电压相角 | B卡62-65列(BS) | bus.Va | 仅平衡节点有效 |
| 发电出力 | B卡43-47列 | gen.Pg | 累加+A卡 |
| 无功限值 | B卡48-52/53-57列 | gen.Qmax/Qmin | |
| 线路电阻 | L卡39-44列 | branch.r | 注意格式F6.5 |
| 线路电抗 | L卡45-50列 | branch.x | |
| 线路电纳 | L卡57-62列 | branch.b | BPA存B/2，需×2 |
| 变压器变比 | T卡63-72列 | branch.ratio | 计算得出 |

---

## 二、参考实现分析

### 2.1 MATLAB版本 (bpa2mpc.m)

**来源：** `C:\Users\admin\Downloads\83240-main\83240-main\bpa2mpc_extracted\bpa2mpc\`

**优点：**
1. 完整的BPA解析流程
2. 处理了中文节点名的编码问题
3. 支持P卡比例修改
4. 处理了直流节点(BD/BM)
5. 支持线路开断标识

**不足：**
1. 代码注释为乱码（GBK编码问题）
2. 未处理某些特殊卡片
3. MATLAB依赖性

**关键处理逻辑：**
```matlab
% 中文节点名长度处理（BPA中1个中文字符占2个字节）
numChn = length(temp) - 8;  % 计算中文字符数
thisline = [thisline(1:14-numChn), blanks(numChn), thisline(15-numChn:end)];

% 电纳值处理（BPA存B/2，MATPOWER存B）
branchMatrix(branchIndex, 5) = str2double(thisline(57 : 62)) * 2;

% 电压值格式判断
if V1pu > 10  % 超过10说明不是p.u.格式
    V1pu = V1pu / 100;
end
```

---

## 三、转换器设计方案

### 3.1 架构设计

```
┌─────────────────────────────────────────────────────────┐
│                    BPA → MATPOWER 转换器                 │
├─────────────────────────────────────────────────────────┤
│  输入层          │  解析层           │  输出层           │
│  ────────        │  ────────         │  ────────         │
│  .dat文件        │  BPA Parser       │  caseXXX.m       │
│  (GBK编码)       │  - 卡片识别       │  (MATLAB格式)    │
│                  │  - 字段提取       │                   │
│                  │  - 数据类型转换   │                   │
│                  │                   │                   │
│                  │  数据验证层       │                   │
│                  │  - 格式检查       │                   │
│                  │  - 数值范围校验   │                   │
│                  │  - 连通性检查     │                   │
└─────────────────────────────────────────────────────────┘
```

### 3.2 Python实现结构

```
bpa2matpower/
├── __init__.py
├── parser/
│   ├── __init__.py
│   ├── bpa_parser.py      # BPA文件解析器
│   ├── card_handlers.py   # 各类卡片处理器
│   └── encoding.py        # 编码处理(GBK/中文)
├── models/
│   ├── __init__.py
│   ├── bus.py             # 节点数据模型
│   ├── gen.py             # 发电机数据模型
│   ├── branch.py          # 支路数据模型
│   └── mpc.py             # MATPOWER Case结构
├── converter/
│   ├── __init__.py
│   ├── mapper.py          # BPA→MATPOWER映射
│   └── validator.py       # 数据校验
├── exporter/
│   ├── __init__.py
│   └── matpower_writer.py # MATPOWER文件输出
└── cli.py                 # 命令行接口
```

### 3.3 核心解析流程

```python
def parse_bpa_file(filepath: str) -> dict:
    """BPA文件解析主流程"""

    # 1. 读取文件，处理编码
    with open(filepath, 'r', encoding='gbk') as f:
        lines = f.readlines()

    # 2. 预处理：删除注释行，处理中文节点名
    lines = preprocess_lines(lines)

    # 3. 解析各类卡片
    mpc = {
        'version': '2',
        'baseMVA': 100.0,
        'bus': [],
        'gen': [],
        'branch': [],
        'bus_name': []
    }

    bus_map = {}  # 节点名+电压 → 编号

    for line in lines:
        card_type = identify_card_type(line)

        if card_type in ('BS', 'BQ', 'B', 'BD', 'BM'):
            parse_bus_card(line, mpc, bus_map)
        elif card_type == 'L':
            parse_line_card(line, mpc, bus_map)
        elif card_type == 'T':
            parse_transformer_card(line, mpc, bus_map)
        elif card_type == '+A':
            parse_add_card(line, mpc, bus_map)
        elif card_type == 'P':
            parse_modify_card(line, mpc, bus_map)

    # 4. 后处理：P卡修改应用、孤岛检查
    apply_modifications(mpc)
    check_connectivity(mpc)

    return mpc
```

### 3.4 字段解析示例

```python
def parse_bus_card(line: str, mpc: dict, bus_map: dict):
    """解析节点卡片"""
    card_type = line[0:2].strip()
    bus_name = line[6:14].strip()      # 节点名
    base_kv = float(line[14:18])        # 电压等级

    # 建立节点标识
    bus_id = f"{bus_name}_{base_kv}"
    bus_num = len(mpc['bus']) + 1
    bus_map[bus_id] = bus_num

    # 节点类型
    type_map = {
        'BS': 3,  # 平衡节点
        'BQ': 2, 'BE': 2, 'BG': 2,  # PV节点
        'B': 1, 'BT': 1, 'BV': 1,   # PQ节点
    }
    bus_type = type_map.get(card_type, 1)

    # 负荷数据
    pd = safe_float(line[20:25], 0.0)   # 有功负荷
    qd = safe_float(line[25:30], 0.0)   # 无功负荷
    gs = safe_float(line[30:34], 0.0)   # 对地电导
    bs = safe_float(line[34:38], 0.0)   # 对地电纳

    # 电压数据
    vm = safe_float(line[57:61], 1.0)   # 电压幅值
    if vm > 10: vm = vm / 1000          # 格式转换

    va = 0.0
    if card_type == 'BS':
        va = safe_float(line[61:65], 0.0)  # 相角

    # 发电机数据(PV和平衡节点)
    if bus_type in (2, 3):
        gen = {
            'bus': bus_num,
            'pg': safe_float(line[42:47], 0.0),
            'qg': 0.0,
            'qmax': safe_float(line[47:52], 9999.0),
            'qmin': safe_float(line[52:57], -9999.0),
            'vg': vm,
            'mBase': mpc['baseMVA'],
            'status': 1,
            'pmax': safe_float(line[38:42], 9999.0),
            'pmin': 0.0,
        }
        mpc['gen'].append(gen)

    mpc['bus'].append({
        'bus_i': bus_num,
        'type': bus_type,
        'Pd': pd, 'Qd': qd,
        'Gs': gs, 'Bs': bs,
        'area': 1, 'Vm': vm, 'Va': va,
        'baseKV': base_kv,
        'zone': 1, 'Vmax': 1.1, 'Vmin': 0.9
    })
    mpc['bus_name'].append(bus_name)
```

---

## 四、关键技术点

### 4.1 编码处理

```python
def preprocess_lines(lines: List[str]) -> List[str]:
    """处理中文节点名的对齐问题"""
    processed = []
    for line in lines:
        # 跳过注释和控制行
        if line.startswith('.') or line.startswith('/'):
            continue

        # 计算中文字符数（BPA中1个中文=2字节）
        bus_name_section = line[6:14]
        chinese_chars = count_chinese_chars(bus_name_section)

        # 调整列位置
        if chinese_chars > 0:
            line = adjust_columns_for_chinese(line, chinese_chars)

        processed.append(line)
    return processed
```

### 4.2 电纳值转换

```python
def convert_susceptance(b_value: float, card_type: str) -> float:
    """BPA电纳值转换

    BPA格式: 存储B/2值
    MATPOWER: 存储B值
    """
    if card_type == 'L':
        return b_value * 2  # 线路电纳需要乘2
    return b_value
```

### 4.3 变压器变比计算

```python
def calculate_tap_ratio(line: str) -> float:
    """计算变压器变比"""
    v1_base = float(line[14:18])      # 一次侧额定电压
    v2_base = float(line[27:31])      # 二次侧额定电压
    v1_tap = safe_float(line[62:67], v1_base)  # 一次侧分接头
    v2_tap = safe_float(line[67:72], v2_base)  # 二次侧分接头

    # 变比 = (V1_tap/V1_base) / (V2_tap/V2_base)
    ratio = (v1_tap / v1_base) / (v2_tap / v2_base)
    return ratio
```

### 4.4 数值格式处理

```python
def safe_float(s: str, default: float = 0.0) -> float:
    """安全解析BPA数值格式"""
    s = s.strip()
    if not s:
        return default

    try:
        val = float(s)

        # BPA中大于10的电压值需要除以1000（F4.3格式）
        # 电纳值大于20可能需要除以100000（F6.5格式）
        return val
    except ValueError:
        return default
```

---

## 五、实现步骤

### 第一阶段：基础解析（IEEE30验证）

1. **解析器框架搭建**
   - 文件读取（GBK编码）
   - 卡片类型识别
   - 基础字段提取

2. **核心卡片解析**
   - B/BS/BQ卡 → bus + gen
   - L卡 → branch
   - T卡 → branch (含变比)

3. **MATPOWER输出**
   - caseXXX.m文件生成
   - 格式验证

4. **测试验证**
   - ieee30.dat转换
   - 与参考case对比
   - runpf潮流验证

### 第二阶段：扩展功能

1. **附加卡片支持**
   - +A卡（追加数据）
   - P卡（比例修改）
   - E卡（对地支路）

2. **数据校验**
   - 节点连通性检查
   - 参数范围校验
   - 功率平衡检查

3. **大规模数据处理**
   - 内存优化
   - 并行解析
   - 进度显示

### 第三阶段：工程化

1. **命令行工具**
   ```bash
   bpa2mpc input.dat -o caseXXX.m --base-mva 100
   ```

2. **Python包发布**
   ```python
   from bpa2matpower import convert
   mpc = convert('ieee30.dat')
   ```

3. **文档和测试**
   - API文档
   - 单元测试
   - 示例数据

---

## 六、预期产出

1. **Python包** `bpa2matpower`
   - 完整的BPA解析器
   - MATPOWER格式输出
   - 命令行工具

2. **验证数据**
   - IEEE30节点转换结果
   - 潮流计算对比报告

3. **技术文档**
   - BPA格式规范文档
   - 转换器设计说明
   - API参考手册

---

## 七、参考资源

### 已发现的社区资源

1. **PSS/E RAW → MATPOWER 转换器**
   - [rwl/raw2mpc](https://github.com/rwl/raw2mpc) - Python工具，将PSS/E RAW格式转为MATPOWER case
   - 支持 RAW v29-v32 格式

2. **PSS/E RAW格式解析器**
   - [PowerFlowData.jl](https://github.com/nickrobinson251/PowerFlowData.jl) - Julia解析器

3. **参考实现**
   - `bpa2mpc.m` - 西安交通大学田世俊老师的MATLAB实现 (2017)

### 本地资源

- BPA卡片规范: `G:/大规模电网潮流算例项目/PSDEdit - 副本/PSDEdit/FDS/BPASWCard.csv`
- 潮流手册: `G:/大规模电网潮流算例项目/PSDEdit - 副本/PSDEdit/Help/潮流手册.pdf`
- 测试数据: `G:/大规模电网潮流算例项目/data/ieee30.dat`