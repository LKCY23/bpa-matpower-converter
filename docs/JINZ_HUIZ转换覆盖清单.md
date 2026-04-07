# JINZ/HUIZ 转换覆盖清单

更新时间：2026-04-07

## 目标

这份文档只回答一个问题：

**`JINZ/HUIZ` 这一组在 BPA 原始数据里的内容，当前哪些已经真正进了 MATPOWER case，哪些还只是元数据，哪些还没保留；对于没进 case 的部分，是否应该转换进去、怎么转、不能转的原因是什么。**

当前原则：

- `.dat` 是唯一正式输入
- `.pfo` 只用于对比、诊断和判断差异
- 不允许把 `.pfo` 已解状态直接回填 case

## `JINZ/HUIZ` 在 BPA 原始数据里的元素

对应原始片段：
- [2016fd.dat](/G:/Large-scale%20Grid%20Power%20Flow%20Calculation%20Example%20Project/data/2016fd.dat)

关键卡片如下：

```text
BS    BJZ500  525.SX                  31003000.          1.05
L     JINZ-HLZ525. BJZ500  525.1     2      .00010
L     JINZ-HLZ525. BJZ500  525.2     2      .00010
B     JINZ-HLZ525.SX              720
B     HUIZ-HLZ525.SX              860
BD    JINZ-POS217.SX    2 200.   5. 140. 100.3000.JINZ-HLZ 525
BD    HUIZ-POS217.SX    2 200.   5. 140. 100.3000.HUIZ-HLZ 525
T     JINZ-HLZ525. JINZ-POS217.  1800       .00833            525.0217.
T     HUIZ-HLZ525. HUIZ-POS217.  1800       .00833            525.0217.
R     JINZ-HLZ525.1JINZ-POS217.  JINZ-POS217.6100047500
R     HUIZ-HLZ525.1HUIZ-POS217.  HUIZ-POS217.6037549875
LD    JINZ-POS217.2HUIZ-POS217.  300010.               I900.  500. 15. 17.1067
BD    JINZ-NEG217.SX    2 200.   5. 140. 100.3000.JINZ-HLZ 525
BD    HUIZ-NEG217.SX    2 200.   5. 140. 100.3000.HUIZ-HLZ 525
T     JINZ-HLZ525. JINZ-NEG217.  1800       .00833            525.0217.
T     HUIZ-HLZ525. HUIZ-NEG217.  1800       .00833            525.0217.
R     JINZ-HLZ525.1JINZ-NEG217.  JINZ-NEG217.6100047500
R     HUIZ-HLZ525.1HUIZ-NEG217.  HUIZ-NEG217.6037549875
LD    JINZ-NEG217.2HUIZ-NEG217.  300010.               I900.  500. 15. 17.1067
B     DCHZ=   500.N2                                     1.
T     HUIZ-HLZ525.2DCHZ=   500.             0.0001            500. 500.
L     DCHZ=   500. BOLUO=  500.1 5000 .00002.00043      .02041
L     DCHZ=   500. BOLUO=  500.2 5000 .00002.00043      .02041
```

## 逐项覆盖判断

### 1. `BS BJZ500`

**BPA 含义**
- 500kV 接口母线
- 平衡/发电母线

**当前状态**
- 已进入 MATPOWER 有效模型
- 作为 `bus + gen/slack`

**是否需要继续补**
- 不需要，主体已进入

**备注**
- 如果后面折并 `JINZ-HLZ -> BJZ500`，就是把站内接口结构往这个节点收

### 2. `B JINZ-HLZ`, `B HUIZ-HLZ`

**BPA 含义**
- 换流站交流母线
- 自带滤波/并联无功

**当前状态**
- 已进入 MATPOWER 有效模型
- `bus`
- `Bs` 已写入
  - `JINZ-HLZ.Bs = 720`
  - `HUIZ-HLZ.Bs = 860`

**是否需要继续补**
- 需要补的是“与周边设备的组合关系”，不是 `B` 卡本身

**结论**
- 已转换

### 3. `L JINZ-HLZ -> BJZ500`

**BPA 含义**
- 站内/站边 500kV 接口联络
- 两条极小电抗联络线

**当前状态**
- 已进入 MATPOWER 有效模型
- 作为两条 `branch`

**问题**
- 当前是按普通 AC branch 处理
- 在 MATPOWER 里它会导致站内结构过硬

**是否应该继续转换进去**
- 已经进去了，但“表达方式需要改”

**合理近似**
- 不建议删除信息
- 更合理的是：
  - 作为“站内接口结构”处理
  - 在 MATPOWER-ready 实验中可折并到 `BJZ500`

**结论**
- 已转换，但当前表达过于原始，应做站内结构等值

### 4. `BD JINZ/HUIZ POS/NEG`

根据本地 `Pfcard.def`：
- `BRDGS PEROK`
- `SMTHG REACTR(mh)`
- `RECT OPER MIN`
- `INVRTR OPER STOP`
- `VALVE DROP(VOLTS)`
- `BRDGE CRRNT RATING(AMPS)`
- `Commutating Bus Name`

**当前状态**
- 只有一部分进了 MATPOWER 有效模型：
  - `bus` 自身
  - 与哪个 `HLZ` 关联
- 其余参数只保留在 `dc_bus_cards.values`

**逐项判断**

#### 4.1 Converter Bus Name / Base / Zone
- 已转换
- 作为 `bus`

#### 4.2 Commutating Bus Name / Base
- 已转换为元数据
- 当前用于建立 `BD -> HLZ` 关联
- 这是必须保留的

#### 4.3 Bridge 数
- 当前仅保留元数据
- **可以近似进入**，但不应直接映射为 MATPOWER 原生字段
- 可作为：
  - 选择换流器等值参数的辅助量
  - 或控制损耗/无功近似系数
- 目前还没有必要单独生成设备

#### 4.4 Smoothing Reactor
- 当前仅保留元数据
- **理论上可以近似进入**
- 但 MATPOWER 普通 PF 没有“直流平波电抗器”这种原生对象
- 更合理的用途是：
  - 参与 `dcline` 损耗/控制近似
  - 或留给更完整 AC/DC 工具

#### 4.5 Rectifier / inverter operation limits
- 当前仅保留元数据
- **不建议硬塞进 MATPOWER 普通 case**
- 原因：
  - 这是换流器控制限制
  - MATPOWER `runpf` 没有对应控制机制

#### 4.6 Valve drop
- 当前仅保留元数据
- **可以作为损耗近似的一部分**
- 但不能直接变成 MATPOWER 原生元件

#### 4.7 Bridge current rating
- 当前仅保留元数据
- **可以作为约束/限值的辅助信息**
- 但普通 `runpf` 下没有直接承载位置

**结论**
- `BD` 不应逐字段强行变成 MATPOWER 设备
- 但其中大部分参数不该丢掉，应继续保留并作为：
  - `dcline` 近似
  - 换流器损耗/无功规则
  - 工程族分类
  的输入

### 5. `T JINZ/HUIZ-HLZ -> POS/NEG`

根据本地 `Pfcard.def`：
- `x`
- `rate`
- `tap1/tap2`

**当前状态**
- 已进入 MATPOWER 有效模型
- 作为普通变压器 `branch`

**问题**
- 当前几乎都还是 nominal ratio
- 没有真正体现 `R` 卡的调压范围

**是否应该继续转换进去**
- 已经转换
- 但必须进一步升级表达

**合理近似**
- 保留为 MATPOWER `branch`
- 用 `R` 卡给它设置固定 `ratio`

**结论**
- 已转换，但目前最关键的缺口就是“没有把 `R` 联动进去”

### 6. `R JINZ/HUIZ-HLZ -> POS/NEG`

根据本地 `Pfcard.def`：
- `Maximum Tap`
- `Minimum Tap`
- `Number of LTC Tap`

**当前状态**
- 已解析成元数据：
  - `max_tap_kv`
  - `min_tap_kv`
  - `num_taps`
- 但没有正式进入主 MATPOWER case

**是否可以转换进去**
- **可以，但只能近似转换**

**怎么转**
- 不生成独立元件
- 应映射到对应 `T` 变压器的固定 `branch.ratio`

**为什么只能近似**
- BPA 里这是自动调压控制
- MATPOWER 普通 `runpf()` 没有自动 LTC 控制

**不能怎么转**
- 不能继续把它当 `dcline` 电压目标
- 不能强行变成 generator 或 shunt

**结论**
- 这是 `JINZ/HUIZ` 当前最值得优先补进去的元数据

### 7. `LD JINZ-POS/NEG <-> HUIZ-POS/NEG`

根据本地 `Pfcard.def`：
- `I RAT AMPS`
- `R`
- `L`
- `C`
- `I or R`
- `DC Line Power`
- `Rect Voltage`
- `REC-Tifier`
- `IN-VER-TER`
- `Miles`

**当前状态**
- 已部分转换：
  - 作为 `dcline`
  - 用了：
    - `scheduled_power_mw`
    - `line_resistance_ohm`
    - `control_mode`
    - `control_power_mw`
    - `dc_voltage_kv`
    - `rectifier_angle_deg`
    - `inverter_angle_deg`
- 但以下内容当前**没有被保留下来**：
  - `I RAT AMPS`
  - `L`
  - `C`
  - `Miles`

**逐项判断**

#### 7.1 DC Line Power / control mode / voltage / angles
- 已部分转换
- 这是目前 `dcline` 的核心来源

#### 7.2 DC line R
- 已转换

#### 7.3 DC current rating
- 目前没保留
- **建议保留**
- 用途：
  - 后续可作为 `dcline` 限值或工程族特征

#### 7.4 DC line L / C
- 目前没保留
- **在 MATPOWER 普通 PF 里很难直接落地**
- 原因：
  - 这属于直流动态/控制特性的一部分
  - `dcline` 原生不承载这些参数
- 建议：
  - 至少保留为元数据
  - 先不硬塞进 case

#### 7.5 Miles
- 目前没保留
- **建议保留为元数据**
- 但没有必要直接进入 MATPOWER case

**结论**
- `LD` 的“功率端口层”已经部分进去
- 但还有一部分原始参数甚至还没保留，至少应补成元数据

### 8. `B DCHZ=`

**BPA 含义**
- 受端 500kV 接口母线

**当前状态**
- 已作为 `bus`

**结论**
- 已转换

### 9. `T HUIZ-HLZ -> DCHZ=`

**BPA 含义**
- 站内 500/500 联络变
- 近零阻抗接口结构

**当前状态**
- 已作为 `branch`

**问题**
- 当前按普通变压器保留
- 在 MATPOWER 里更像“站内接口结构”

**合理近似**
- 不建议删除
- 可以在 MATPOWER-ready 里折并/结构化简

**结论**
- 已转换，但需要站内结构等值

### 10. `L DCHZ= -> BOLUO=`

**BPA 含义**
- 外部 500kV 联络线

**当前状态**
- 已作为普通 AC line 转入

**结论**
- 已转换
- 不属于当前 metadata gap

## 汇总结论

### 已经真正进 MATPOWER 有效模型的

- `BJZ500`
- `JINZ-HLZ`
- `HUIZ-HLZ`
- `JINZ/HUIZ POS/NEG`
- `DCHZ=`
- `JINZ-HLZ -> BJZ500`
- `HUIZ-HLZ -> DCHZ=`
- `JINZ/HUIZ-HLZ -> POS/NEG` 的 `T`
- `DCHZ= -> BOLUO=`
- `JINZ-HLZ.Bs`
- `HUIZ-HLZ.Bs`
- `JINZ/HUIZ POS/NEG` 两条 `dcline`

### 只保留元数据、还没真正进入有效模型的

- `R` 卡全部核心内容
- `BD` 的：
  - bridge 数
  - smoothing reactor
  - rectifier/inverter operation limits
  - valve drop
  - bridge current rating
- `LD` 的：
  - current rating
  - L
  - C
  - miles

### 甚至还没保留完整的

以 `JINZ/HUIZ` 这组为例：

- `LD` 的 `I RAT AMPS`
- `LD` 的 `L`
- `LD` 的 `C`
- `LD` 的 `Miles`

这些目前应优先补成元数据，即使先不直接进入 MATPOWER case。

## 对“能不能转换进去”的最终判断

### 能直接转换进 MATPOWER 有效模型的

1. `R + T`
- 方式：固定 `branch.ratio`
- 理由：MATPOWER `branch` 原生支持固定 off-nominal tap

2. `B` / `L+`
- 方式：`bus.Bs`
- 理由：MATPOWER 原生支持母线并联无功

3. `LD` 的端口功率层
- 方式：`dcline`
- 理由：MATPOWER 原生支持 `dcline` 两端口近似

### 只能作为近似/辅助量间接转换的

1. `BD` 的 bridge 数、valve drop、current rating、smoothing reactor
- 方式：作为损耗/无功近似和工程族分类输入
- 理由：MATPOWER 没有对应原生设备

2. `LD` 的 current rating
- 方式：作为 `dcline` 约束或工程族特征

### 当前不建议硬转换进 MATPOWER case 的

1. `BD` / `LD` 中与换流器控制直接相关的限制量
- 理由：MATPOWER 普通 `runpf` 没有换流器控制闭环

2. `LD` 的 `L` / `C`
- 理由：更像直流动态/控制参数
- 在 `dcline` 中没有自然承载位置

## 推荐实现顺序

### 第一优先级

1. 把 `R` 真正联动到 `T`
2. 把 `LD` 当前未保留的 `I RAT AMPS / L / C / miles` 补成元数据字段

### 第二优先级

3. 再决定 `BD` 中哪些参数进入损耗/无功近似

### 第三优先级

4. 最后再考虑是否用 `BD/LD` 更多参数细化 `dcline`

## 当前最现实的近似方案

对 `JINZ/HUIZ`，我认为足够合理、也与 MATPOWER 语义兼容的近似方案是：

1. `R + T -> fixed-ratio converter transformer`
2. `B -> HLZ bus.Bs`
3. `LD -> dcline`
4. `HLZ -> BJZ500 / DCHZ=` 作为站内接口结构单独等值
5. `BD` 其它参数先保留为元数据，不强塞进 case

这不是 BPA 求解器等价物，但这是当前最合理、最可控的工程近似。 
