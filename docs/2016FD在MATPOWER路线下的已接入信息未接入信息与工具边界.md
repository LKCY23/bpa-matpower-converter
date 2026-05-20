# 2016FD 在 MATPOWER 路线下的已接入信息、未接入信息与工具边界

## 1. 目的

这份文档回答一个比“下一步改哪个参数”更基础的问题：

> 2016FD 这个 BPA 算例，在坚持 MATPOWER 静态路线时，哪些信息已经有效进入模型，哪些还没有，哪些 gap 仍然可能通过工程近似处理，哪些已经接近 MATPOWER 的表达边界。

当前判断标准仍然明确：

- 第一优先级：`runpf()` / `runopf()` 是否 success
- 第二优先级：数值行为是否更稳定
- **不再**以“最大限度保留 BPA 原始站内语义”作为首要目标

---

## 2. 当前主基线是什么

经过多轮实验后，当前最稳的基线仍然是：

- 已完成换流站孤岛折叠
- 已保留 `dcline`
- 已保留 `HLZ` 的固定 `Bs`
- 未进行激进站内折并或多族模板化重构

该基线的典型表现为：

- `success = 0`
- `iterations = 260`
- `Vm_min = 0.9`
- `Vm_max = 1.05`

这个结果虽然还没有收敛成功，但它比大多数激进改动都更稳定，说明我们当前已处在一个“稳定但未可行”的局部最优附近。

---

## 3. 已经真正进入 MATPOWER 有效模型的内容

## 3.1 AC 主网层

以下内容已经比较完整地进入 MATPOWER 有效模型：

- 普通 AC `bus`
- 普通 AC `line`
- 普通固定参数 `transformer`
- 普通 `generator`
- 普通负荷 `Pd/Qd`
- 固定并联无功 `Bs`

这部分本身不是当前最主要的问题来源。

---

## 3.2 DC / 换流站层中已进入有效模型的内容

根据当前代码和 `output/case2016fd_matpower_mvp_dc_metadata_summary.txt`，以下 DC 相关信息已进入 MATPOWER 的有效模型：

### `LD`
- `scheduled_power_mw` / `control_power_mw`
  - 以启发式方式进入 `dcline.Pf/Pt`
- `line_resistance_ohm`
  - 进入 `dcline.Loss0`
- `current_rating_amps`
  - 已接入 `dcline` P 限值启发式

### `BD`
- `bridge_count`
- `valve_drop_volts`
  - 已进入 converter loss 启发式（可选路径）
- `bridge_current_rating_amps`
  - 已进入 `dcline` P 限值启发式（可选路径）

### 站内静态等值
- `HLZ` 等交流母线 -> `bus`
- `HLZ -> POS/NEG` -> `branch`
- `LD` -> `dcline`
- `B/L+` -> `Bs`

### 孤岛处理
- `BJZ500 / JINZ-*` 这类 disconnected converter island
  - 已能折叠到主网锚点
  - 已进入有效模型路径

---

## 4. 已被保留、但还没有真正进入 PF/OPF 有效模型的内容

根据当前实现，这些字段虽然已经被解析或可保留，但尚未对 MATPOWER 静态模型产生直接作用：

### `LD`
- `line_inductance_mh`
- `line_capacitance_uf`
- `miles`

### `BD`
- `smoothing_reactor_mh`
- `rectifier_oper_min_deg`
- `inverter_oper_stop_deg`
- 其它更接近控制/换流物理细节的字段

这些量更多体现：

- 直流线路更细的物理属性
- 换流器控制或工作区间
- 更完整的 AC/DC 联合模型信息

而不是 MATPOWER 普通 `runpf()` / `runopf()` 原生擅长处理的静态网络量。

---

## 5. 我们已经系统试过、并基本证伪的方向

到当前为止，以下方向都已经被实验过，而且没有突破当前主基线，很多还更差：

## 5.1 结构层
- 单独修改 `dcline` 端点
- 把换流站某一组粗暴黑盒化
- 折单个低压负荷点
- 折整条低压站内链
- 大规模多族模板化重构
- `JINZ/HUIZ` 的多种直接重构版本

## 5.2 参数层
- 统一裁剪 HLZ 的 `Bs`
- 修改 `dcline Qf/Qt`
- 把 `dcline` 做成 reactive-neutral
- 局部 tiny-x 变压器松弛
- 某些换流站 link 软化

## 5.3 约束/求解层
- 放宽电压上下限
- 放宽 generator `Q` 约束
- 放宽 `dcline` 的 `Q` capability
- 简化 `gencost`

## 5.4 DC 功率字段解释层
- 全部采用 `scheduled_power_mw`
- 混合采用 `R -> scheduled`, `I -> control`

这些实验共同表明：

> 当前问题已经不是“漏调了一个参数”或“漏放宽了一个边界”。

---

## 6. 当前最重要的新认识

## 6.1 不是总有功不平衡

当前 case 的总量上：

- `PG` 总量并不小于 `PD`
- 主问题不是“发电不够”

真正的问题是：

- 局部中转节点/站内接口点承受了非常大的 `P/Q mismatch`
- 这些失配更多落在换流站接口层、区域 500/230kV 枢纽层、以及站内链条的交界处

也就是说：

> 当前更像是“局部静态等值不自洽”，而不是“全局功率账不平”。

## 6.2 不是 dcline 的 Q 注入算重了

实验表明：

- `Qf/Qt` 清零、减半、翻倍
- 对当前最稳基线几乎没有改变

这说明：

> dcline 的 reactive injection 不是当前最核心矛盾。

## 6.3 不是死孤岛母线的零对角 admittance 主导了失败

即使对死孤岛母线做数值正则化：

- 清零 `nearZeroDiag`
- 或固定 `Vm`

也没有让 PF/OPF 成功。

所以：

> 它们只是数值噪声源，不是当前根因。

## 6.4 `TSQ/GNG` 不是最敏感站组

对 `TSQ`、`TSQ+GNG` 做模板化后，PF 表现几乎与基线一致。

这说明：

> `TSQ/GNG` 不是当前最值得优先深挖的站组。

## 6.5 `JINZ/HUIZ` 是最敏感站组之一

对 `JINZ/HUIZ` 稍做模板化或重构，就会迅速破坏当前最稳基线。

这说明：

> `JINZ/HUIZ` 不是能简单套通用模板的族，而更像需要单独建模的特殊站组。

---

## 7. MATPOWER 路线当前最可能碰到的边界

如果把问题表述成一句话，目前最接近真实的描述是：

> 我们已经把 BPA 中最容易静态化的 DC/换流站信息尽量压进了 MATPOWER，剩下那些仍然缺失或失真的部分，越来越接近 MATPOWER 普通静态 PF/OPF 的表达边界。

这里的“边界”主要体现在：

## 7.1 BPA 里某些信息属于“控制/动态/换流器物理层”
例如：
- smoothing reactor
- rectifier/inverter operation limits
- 更细的 LD `L/C`
- 电流控制模式下功率与电压、电流之间的关系

这些内容并不是 MATPOWER 原生的普通 AC network object。

## 7.2 BPA 的站内结构常常不是普通 branch 语义
很多 `T` 卡和站内极硬连接，在 BPA 里可能只是工程化站内等值的一部分。

但 MATPOWER 只能把它们当：
- 一条普通 `branch`
- 一台固定 `ratio` transformer

这会天然丢失语义。

## 7.3 `dcline` 只是两端口近似，不是完整换流站模型
MATPOWER 的 `dcline` 很适合表达：
- 有功交换
- 一定的端口无功能力
- 端口电压目标

但它不适合表达：
- 完整换流站内部结构
- 站内控制顺序
- AC/DC 联合求解逻辑

因此，对于 2016FD 这种规模与复杂度的换流站网络，`dcline` 本身就是工程近似，不是完整替身。

---

## 8. 对“还能不能继续留在 MATPOWER 路线里”的判断

### 可以继续，但要接受它是一条“工程近似 + 搜索”的路线

也就是说，如果继续坚持 MATPOWER：

- 应接受主目标是找到一个**数值上成功的静态等值**
- 不再追求 BPA 站内语义保真
- 后续主要工作形态将是：
  - 分族模板化
  - 参数搜索
  - 选择最稳定的静态近似版本

### 但要承认：这条路已经不太可能靠“再补几个字段”获得本质突破

因为：
- 最容易静态落地的元数据已经基本接入
- 仍未解决的内容，越来越偏向 MATPOWER 不擅长的对象

---

## 9. 如果切换工具路线，最可能的候选

如果最终判断 MATPOWER 路线已接近边界，那么更合理的后续工具是：

### `MatACDC`
适合：
- MATLAB 环境
- 更完整 AC/DC 联合潮流语义

### `PowerModelsACDC`
适合：
- 更系统的 AC/DC 建模
- 更完整 converter station 表达
- 更适合正式研究级 AC/DC 模型

这两个工具比 MATPOWER 更自然地承接：
- 换流站内部结构
- AC/DC 联合物理约束
- 换流器相关限制量

---

## 10. 当前最务实的下一步建议

如果继续留在 MATPOWER 路线，下一步最有价值的不是再随机补字段，而是：

### A. 继续系统化搜索
围绕：
- 特定换流站族的模板参数
- 固定 tap 组合
- 哪些族需要专门建模
- 哪些族保持当前基线

### B. 明确哪些站组必须 special-case
当前最明确的至少包括：
- `JINZ/HUIZ`

### C. 保持元数据完整性
即使暂时不进入有效模型，也要让下列信息在模型层持续可用：
- `LD line_inductance_mh`
- `LD line_capacitance_uf`
- `LD miles`
- `BD smoothing_reactor_mh`
- operation limits

因为这些信息未来无论是做更高阶近似，还是切换到 AC/DC 专用工具，都还需要。

---

## 11. 当前阶段的最终判断

### 对 MATPOWER 路线的评价

- **还没有被完全证伪**
- 但已经进入“边际收益递减”的阶段
- 继续推进的方式，不应再是零散修补，而应是系统化静态等值与自动搜索

### 对工具边界的评价

- 目前已接入的字段足以说明：
  - 问题不再是简单的 parser 缺字段
  - 而是静态模型表达能力本身接近边界

### 对后续决策的建议

如果目标仍是：
- “尽量留在 MATPOWER 里做一个能跑的工程近似”

那就继续：
- 模板化 + 搜索

如果目标逐渐转成：
- “更真实表达 BPA 的 AC/DC 语义”

那就应尽早评估：
- `MatACDC`
- `PowerModelsACDC`

---

## 12. 一句话总结

> 当前 2016FD 在 MATPOWER 路线下，不再是“少补几个字段”的问题，而是已经进入“静态工程近似能走多远”的边界判断阶段。

后续要么继续做更系统的静态等值搜索，要么开始认真评估更合适的 AC/DC 专用工具。
