# BPA 直流到 MATPOWER 等值映射方案

更新时间：2026-04-06

## 目的

这份文档回答两个问题：

1. 为什么不应该继续把 BPA 的直流/换流站卡片逐条硬搬进 MATPOWER。
2. 如果继续以 MATPOWER 为目标，应该把 BPA 的直流部分压缩成什么等值模型。

当前原则：

- `.dat` 是正式输入
- `.pfo` 只用于对比、诊断和找差异
- 不允许把 `.pfo` 的已解电压/功率/无功直接写回 case

## 外部资料结论

### 1. MATPOWER 的 `dcline` 是两端口近似，不是完整 AC/DC 换流站模型

MATPOWER 官方 `toggle_dcline` 文档明确说明：

- `dcline` 通过一对 linked generators 实现
- 可用于 simple power flow 和 OPF

参考：

- https://matpower.org/documentation/ref-manual/legacy/functions/toggle_dcline.html

这说明：

- `dcline` 适合表达“两个 AC 端口之间的有功传输 + 一定的端口无功/电压约束”
- 但它不是 BPA 那种 AC/DC 联合控制模型

### 2. MATPOWER 的变压器 tap 本质上是固定 ratio

MATPOWER case format 中，`branch` 第 9 列是：

- transformer off nominal turns ratio

官方文档说明：

- `ratio = 0` 表示普通线路
- 非零表示变压器固定变比

参考：

- https://matpower.org/docs/ref/matpower6.0/caseformat.html

这意味着：

- MATPOWER 普通 `runpf()` 里没有 BPA 那种自动调压变压器控制
- 如果要在 MATPOWER 中保留换流变压器，就必须把它处理成一个固定 ratio 的 branch

### 3. 更完整的 AC/DC 工具会显式拆出 converter station

PowerModelsACDC README 明确说明：

- AC/DC converter station 由 transformer、filter、phase reactor、LCC/VSC converter 组成
- matpower-style `dcline` 会在内部转成 two converters + a dcline
- 这种转换对 linearized "dc-style" 模型是 exact 的，但对 AC 模型不是 exact 的

参考：

- https://github.com/Electa-Git/PowerModelsACDC.jl

MatACDC 则是专门做顺序 AC/DC 潮流的 MATLAB 工具：

- https://www.esat.kuleuven.be/electa/teaching/matacdc

结论：

- 如果目标是“在 MATPOWER 语义下尽量接近 BPA”，就应该做等值
- 如果目标是“尽量复现 BPA 的 AC/DC 联合控制”，那更成熟的参考路线其实是 MatACDC / PowerModelsACDC

## 当前项目的推荐边界

### 不推荐的方向

- 逐卡把 BPA 所有直流/控制卡片原封不动映射进 MATPOWER
- 直接用 `.pfo` 的已解状态回填 case
- 强行把 full case 改成单一 REF

### 推荐的方向

在 MATPOWER 中，只保留它真正能稳定表达的几类对象：

- AC bus
- AC branch / transformer
- generator
- shunt (`Gs/Bs`)
- `dcline`

也就是：

**把 BPA 的换流站/直流系统，收缩成一个 MATPOWER 能接受的工程近似模型。**

## 建议的 BPA -> MATPOWER 映射

### 1. `LD` 两端直流线路卡

**BPA 含义**

- 直流线路参数
- 控制模式（`I` / `R`）
- 功率、电压、角度、线路参数

**MATPOWER 等值**

- `mpc.dcline`

建议保留：

- `Pf`
- `Pt`
- `Loss0`
- `Qf`
- `Qt`
- `Vf`
- `Vt`

说明：

- `LD` 不应直接改写 `Pg/Pd`
- 应作为 DC 通道两端口模型处理

### 2. `BD/BM` 直流节点卡

**BPA 含义**

- 换流器直流侧端点
- 指向关联换流站交流母线（commutating bus / HLZ）

**MATPOWER 等值**

- 不直接生成新设备
- 作为 `dcline` 与 AC 侧换流站之间的映射元数据

用途：

- 决定 `dcline` 端点落在哪些交流母线/端口母线
- 决定哪台换流变压器对应哪一端

### 3. `T` 换流变压器卡

**BPA 含义**

- 换流站交流母线 `HLZ`
- 到直流端口母线 `POS/NEG`
- 给出变压器本体电抗、额定容量等

**MATPOWER 等值**

- 普通 `branch` 变压器

建议保留：

- `x`
- `rateA`
- `ratio`

注意：

- 当前最大差异之一，就是这些换流变压器多数还处在 nominal tap

### 4. `R` 带负荷调压变压器卡

**BPA 含义**

根据本地 `Pfcard.def`：

- `Maximum Tap`
- `Minimum Tap`
- `Number of LTC Tap`

**MATPOWER 等值**

- 不单独生成一个元件
- 作为对应 `T` 变压器的 tap 控制元数据

推荐处理方式：

- 在 MATPOWER 中，把它压缩成该变压器的固定 `ratio`
- 不再把它当作 `dcline` 电压目标或直流控制参数

这就是“固定 tap 近似”的来源：

- BPA 里它是自动调压控制
- MATPOWER 里它只能先压成固定比值

### 5. `B` 卡中的 `HLZ` 并联无功

**BPA 含义**

- 换流站滤波器/并联补偿无功

**MATPOWER 等值**

- `bus.Bs`

说明：

- 这层是必须保留的
- 当前已有大量证据表明它对收敛性影响很大

### 6. `L+` 线路追加卡

**BPA 含义**

- 线路两端附加补偿信息
- 在换流站邻域常直接对应滤波/固定电容/电抗补偿

**MATPOWER 等值**

- 优先落到相关母线 `Bs`

说明：

- `YN01 / GD01` 一组已经证实这层不能丢
- 因此 `L+` 应纳入主 ready 路径

### 7. `HLZ` 交流换流站母线

**BPA 含义**

- 换流站交流侧母线
- 汇聚滤波器、换流变压器、联络变

**MATPOWER 等值**

- 正常 AC bus

但要注意：

- 它不能只作为“命名母线”存在
- 它必须承载 shunt、换流变、联络变等局部站内网络

### 8. `DCSUID=` / `DCHZ=` / `BJZ500` / `CXHLZ50` 等站内联络节点

**BPA 含义**

- 换流站周边交流侧站内节点、联络节点、开关场/联络变

**MATPOWER 等值**

- 正常 AC bus + branch
- 但需要专门审查：
  - 哪些支路应保留
  - 哪些应折并
  - 哪些只是“非常硬”的站内连接

## 现阶段推荐的工程近似模型

如果继续坚持 MATPOWER，这个项目最合理的目标模型是：

### 换流站 = 4 层结构

1. **AC 站内母线层**
   - `HLZ`
   - `DCSUID=`
   - `DCHZ=`
   - `BJZ500`
   - `CXHLZ50`

2. **换流变压器层**
   - `T` 生成的变压器 branch
   - `R` 决定其固定 `ratio`

3. **滤波/补偿层**
   - `B` 卡并联无功 -> `Bs`
   - `L+` -> `Bs`

4. **直流通道层**
   - `LD` -> `dcline`

### 这个模型明确不包含

- 自动换流变 tap 控制
- 完整换流器控制方程
- 完整 AC/DC 联合迭代

因此它是：

- **工程近似**
- 不是 BPA 求解器等价物

## 换流变压器在 MATPOWER 里应如何处理

### 最现实的做法

对 `HLZ -> POS/NEG` 这类 `T + R` 配对设备：

- 保留 `T` 为 transformer branch
- 用 `R` 生成一个固定 `ratio`
- 暂时不追求自动调节

### 为什么是固定 ratio

因为 MATPOWER 普通 `runpf()` 不会自动做 LTC 更新。

所以：

- BPA：动态 tap 控制
- MATPOWER：固定 tap 近似

### 固定 tap 规则应该来自哪里

应该优先来自：

- `T` 卡本体参数
- `R` 卡的 `max_tap_kv / min_tap_kv / num_taps`
- 站组类型

不应该来自：

- `.pfo` 已解电压直接回填

`.pfo` 只能用于：

- 看当前固定 tap 是否偏离 BPA 太远
- 帮助判断哪几组站需要优先修

### 当前对固定 tap 规则的最新认识

基于 `output/converter_tap_position_review_2016fd.txt`：

- 大多数换流工程的实际 tap 落点在允许范围的下三分之一
- 但 `JINZ/HUIZ` 明显落在上沿
- `XLD`、`BA`、`TSQ/GNG` 又各自形成不同簇

因此：

- 当前**不支持**“一个统一固定 tap 规则适用于所有工程”
- 如果继续走 MATPOWER 近似，这条规则至少要做到“按工程族分类”

## 当前实现建议

### 当前主基线

- `case2016fd_matpower_ready.m`
  - 已包含 `L+`

### 下一步推荐实现顺序

1. 保持 `L+` 在主 ready 路径中
2. 为 `T + R` 配对的换流变压器建立固定 tap 规则
3. 优先在 `JINZ/HUIZ` 站组试验
4. 再处理 `ANSH/XR/BA/GNG`
5. 最后处理站内近零阻抗联络的等值/折并策略

## 当前不建议做的事

- 再继续调 `dcline` 端口 `P/Q/V`
- 继续尝试 `single-ref`
- 再用 `.pfo` 值直接灌回 case
- 把 `R` 当作直流电压控制卡继续使用

## 总结

对这个项目，最务实的成熟路线不是：

- “把 BPA 的每一张卡都原样搬进 MATPOWER”

而是：

- “把 BPA 的换流站压缩成 MATPOWER 能表达的 AC 等值 + `dcline` 两端口模型”

这条路线的核心映射是：

- `LD -> dcline`
- `T + R -> fixed-ratio transformer branch`
- `B + L+ -> bus.Bs`
- `HLZ/联络节点 -> AC bus + 站内 branch`

如果这条工程近似最终仍然不能满足目标精度，那么下一步更成熟的工具路线应转向：

- MatACDC
- PowerModelsACDC
