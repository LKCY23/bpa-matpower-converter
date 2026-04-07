# 2016FD BPA 与 MATPOWER 差异清单

更新时间：2026-04-06

## 目的

记录 `2016fd.dat -> MATPOWER` 当前转换结果与 BPA 原始工况之间，已经确认或高度怀疑的差异，便于后续继续排查和回归。

这份清单只针对 `2016FD` 这个大案例，不等于通用 BPA 转换器已经完全定型。

## 当前基线

- 解析层的大错误已经修过一轮：
  - 中文 `GBK` 固定列位解析
  - `B` 卡字段错位
  - `PZ` 生效
  - tap 量纲修复
  - `L+` 不再误当普通 `L`
  - `LD` 固定列位解析
  - `BD/BM`、`R`、`L+` 元数据保留
- `ready_bd_port` 的 `dcline` 端口 `P/Q/V` 已经和 BPA `pfo` 很接近。
- 最小复现实验已经证明：在 MATPOWER 里，两个 AC 分量如果只靠 `dcline` 相连，应该保留 `multi-ref`，不能强行改成 `single-ref`。

## 当前实验版本

- `ready_bd_port`
  - 文件：`output/case2016fd_matpower_ready.m`
  - 当前主实验版本
  - 已包含 `L+` 端部补偿
- `ready_bd_port_nolplus`
  - 文件：`output/case2016fd_matpower_ready_nolplus.m`
  - 作为对照，保留不含 `L+` 的旧 ready 版本
- `ready_hlz_port`
  - 文件：`output/case2016fd_matpower_ready_hlz.m`
  - 仅作对照，不是当前主线
- `*_single_ref`
  - 仅作诊断，不是最终方向

## 已确认对齐的部分

### 1. 直流端口 `P/Q/V` 基本对齐 BPA

证据：`output/dcline_vs_pfo_2016fd.csv`

当前 `ready_bd_port` 中，以下工程的 `dcline` 端口值已经基本和 BPA `pfo` 对齐：

- `YN01 / GD01`
- `YN02 / GD02`
- `XR / BA`
- `ANSH / ZQ`
- `JINZ / HUIZ`
- `XLD / GDX`

这意味着：

- 剩余主问题已经不是“直流端口有功无功数值方向大错”
- 更可能是换流站周边 AC 站内网络模型还没有完整落地

### 2. `multi-ref + dcline` 语义在 MATPOWER 里是成立的

证据：`output/min_repro_dcline_islands.txt`

最小复现结果说明：

- `two_islands_multi_ref`：可解
- `two_islands_single_ref`：不可解
- `ac_connected_single_ref`：可解

结论：

- 当前 full case 不应该强行改成 `single-ref`
- 对 `2016FD` 来说，`multi-ref` 是正确方向

## 当前仍存在的差异

### 1. `L+` 端部补偿尚未并入主 ready 路径

状态：**已证实的真实 gap**

当前 `build_matpower_ready_case()` 默认没有开启 `add_line_plus_shunts`。

证据：

- `output/matpower_ready_case_comparison.txt`
- `output/matpower_ready_lplus_quick.txt`

实验结果：

- `ready_bd_port`：
  - `vm_max = 21443.080636`
  - `loss_mw = 967.804941`
- `ready_bd_port`：
  - `vm_max = 211.534155`
  - `loss_mw = 267.360764`

结论：

- `L+` 不是小修小补，而是显著影响收敛性的真实差异
- 当前主 ready case 仍然缺少这层补偿

### 2. `R` 卡还没有完整翻译成换流站 AC 侧模型

状态：**已确认存在，但尚未完成**

根据本地 `PSDEdit - 副本/psap32/BIN/Pfcard.def`，`R` 卡的正式定义是：

- `Maximum Tap`
- `Minimum Tap`
- `Number of LTC Tap`

也就是说，`R` 不是直流专用控制卡，而是**带负荷调压变压器卡**。

当前 `R` 已能正确解析为：

- `max_tap_kv`
- `min_tap_kv`
- `num_taps`

但还没有完整落实到 MATPOWER-ready 模型中：

- 当前转换结果没有真正使用这些 tap 限值去设置换流变压器的运行 tap
- MATPOWER `runpf` 本身又没有自动 transformer tap updating
- 因此 BPA 中通过 `R` 卡实现的换流变压器调压行为，目前在 MATPOWER 中仍是缺失的

影响：

- 当前换流变压器大多仍按 nominal ratio 处理
- BPA 中由 LTC 调出来的实际变比没有被反映进来

### 3. 换流站周边 AC 站内结构还没有完成 MATPOWER 语义下的等值

状态：**当前主矛盾之一**

重点站组：

- `JINZ / HUIZ / BJZ500 / DCHZ=`
- `YN01 / GD01 / DCSUID= / CXHLZ50`

证据：`output/station_group_review_2016fd.txt`

当前情况：

- 大量近零阻抗站内联络仍按普通 `branch` 保留
- `500/500` 联络变仍按普通变压器处理
- 站内节点尚未做明确的等值/折并策略

这会导致：

- 交流站内子网非常“硬”
- MATPOWER 牛顿法对初值和无功分布极其敏感

### 4. 关键交流站内母线的初始电压仍和 BPA 相差明显

状态：**高度怀疑的稳定性风险**

证据：`output/station_group_review_2016fd.txt`

典型差异：

- `JINZ-HLZ`：`Vm_ready=1.0000`，`Vm_pfo=1.0500`
- `HUIZ-HLZ`：`1.0000` vs `1.0160`
- `DCHZ=`：`1.0000` vs `1.0670`
- `GD01-HLZ`：`1.0000` vs `1.0100`
- `DCSUID=`：`1.0100` vs `1.0600`
- `SHUIXIA=`：`1.0000` vs `1.0590`

说明：

- 当前只把直流端口 BD 母线初值贴近了 `pfo`
- 关键 AC 站内母线初值仍偏离较大
- 这很可能会恶化 Newton 迭代稳定性

补充：

- 不允许再用 `pfo` 的已解电压直接回填 case
- `pfo` 只能作为差异诊断依据

### 5. `YN01 / GD01` 一组附近缺少的 `L+` 可以直接映射到 BPA 的并联无功

状态：**已证实**

证据：`output/station_group_review_2016fd.txt`

局部现象：

- `CXHLZ50` 附近存在 4 条 `L+`
  - `XIAOW50 <-> CXHLZ50` 两条
  - `JAQ50 <-> CXHLZ50` 两条
- 若应用当前 `L+` heuristic，`CXHLZ50` 的 `Bs` 会从 `0` 变到 `-708 MVar`
- BPA `pfo` 中 `CXHLZ50` 的并联无功约为 `-713.4 MVar`

结论：

- 至少在 `YN01 / GD01` 这组上，当前 `L+ -> bus.Bs` 的方向和量级是合理的

### 6. `JINZ / HUIZ` 一组没有 `L+`，因此剩余问题更像站内交流模型本身

状态：**已确认**

证据：`output/station_group_review_2016fd.txt`

该组一跳邻域内：

- 没有 `L+` 元数据
- 但依然存在明显的电压初值差异和近零阻抗站内联络

结论：

- 这组问题不能靠补 `L+` 解决
- 剩余差异更像 `R` / 联络变 / 站内 AC 节点建模不完整

### 7. `ready_hlz_port` 方向目前明显差于 `ready_bd_port`

状态：**已确认**

证据：`output/matpower_ready_case_comparison.txt`

在 `pf_enforce_q_lims = 0` 下：

- `ready_bd_port` 最好
- `ready_bd_port_nolplus` 次之
- `ready_hlz_port` 更差

结论：

- 当前不应把 `HLZ terminal` 版本作为主线推进

### 8. `single-ref` 不是最终方向

状态：**已确认**

证据：

- `output/min_repro_dcline_islands.txt`
- `output/matpower_ready_case_comparison.txt`

现象：

- `ready_bd_port_single_ref` 和 `ready_hlz_port_single_ref` 都比 `multi-ref` 更差

结论：

- `single-ref` 只保留为诊断实验
- full case 目标仍应保持 `multi-ref`

### 9. `pf.enforce_q_lims = 1` 与当前 full case 的 `multi-ref` 不兼容

状态：**MATPOWER 求解限制，不是转换器 bug**

证据：`output/matpower_ready_case_comparison.txt`

报错：

- `MATPOWER cannot enforce Q limits for slack buses in systems with multiple slacks.`

说明：

- 这不是 BPA 模型错
- 而是当前 MATPOWER `runpf` 的求解配置限制

### 10. 支路数量和 BPA 摘要仍不完全一致

状态：**仍存在语义差异**

当前 `ready` case：

- `branch_count = 14110`

而之前从 BPA 结果读取到的摘要是：

- `13240` branches

这不一定全部是 bug，但说明：

- MATPOWER `branch` 与 BPA 设备语义还没有完全一一对应
- 一部分站内设备/联络/重复表项仍在 MATPOWER 中以不同方式展开

### 11. 换流变压器 tap 比例本身已被证明与 BPA 存在显著差异

状态：**已证实**

证据：`output/converter_transformer_review_2016fd.txt`

这个专项报告把每个 `BD` 对应的：

- `T` 变压器
- `R` 卡 tap 范围
- `pfo` 中反映出来的实际 commutating-side kV

放到了一起。

主要结论：

- `JINZ-HLZ -> JINZ-POS/NEG`
  - 当前 `current_ratio = 0.0`
  - 但 `pfo` 推出来的 `inferred_ratio ≈ 1.1253`
- `HUIZ-HLZ -> HUIZ-POS/NEG`
  - 当前 `current_ratio = 0.0`
  - 但 `pfo` 推出来的 `inferred_ratio ≈ 1.1183`
- `ANSH/XR/BA/GNG` 这几组也存在 2% 左右的 tap 偏差
- `YN01/GD01/YN02/GD02` 这几组则基本接近 nominal

这说明：

- 剩余问题并不是所有换流工程都一样
- `JINZ/HUIZ` 的换流变压器 tap 差异是当前特别突出的 gap

补充证据：`output/converter_tap_position_review_2016fd.txt`

这个报告把每组换流变在 `R` 卡允许范围内的实际落点做了归一化：

- 大多数工程落在 tap 范围的下三分之一，约 `0.25 ~ 0.32`
- `BA` 约 `0.36`
- `XLD` 约 `0.44`
- `TSQ/GNG` 更低，约 `0.18 ~ 0.27`
- `JINZ/HUIZ` 明显是高位，约 `0.84 ~ 0.86`

当前结论：

- **不存在一个统一的全工程固定 tap 规则**
- 如果继续坚持 MATPOWER 近似，tap 规则至少需要分工程族

## 当前结论

到目前为止，可以比较明确地说：

1. 当前主问题已经不是直流端口 `P/Q/V` 数值本身。
2. 已经被证实的最大 gap 是：`L+` 没进入主 ready case。
3. 补上 `L+` 后，结果明显改善，但仍不收敛，说明还存在至少一层更深的站内 AC 模型差异。
4. 下一阶段主线应该基于当前含 `L+` 的 `ready_bd_port` 继续推进，`ready_bd_port_nolplus` 只保留为对照。

## 优先级排序

下面的排序同时考虑了：

- 对当前不收敛的解释力
- 证据强弱
- 是否可以在不污染模型边界的前提下继续推进

### P0：必须优先解决

#### P0-1. 将 `L+` 正式纳入 MATPOWER-ready 主路径

优先级理由：

- 这是当前唯一已经被实验直接证实、且改善幅度很大的 gap
- 它完全来自 `.dat`，不依赖 `pfo` 回填

当前证据：

- `ready_bd_port_lplus` 明显优于 `ready_bd_port`
- `YN01 / GD01` 站组附近，`CXHLZ50` 的 `L+` 合计几乎直接对应 BPA `pfo` 的并联无功

把握：

- **高**

#### P0-2. 完成换流站周边 AC 站内模型，而不是只保留 dcline 端口

优先级理由：

- 当前 `dcline` 端口值已经基本对上 BPA
- 因此剩余不收敛更可能来自换流站周边交流结构缺项

重点站组：

- `JINZ / HUIZ / BJZ500 / DCHZ=`
- `YN01 / GD01 / DCSUID= / CXHLZ50`

当前证据：

- 这些站组在 `station_group_review_2016fd.txt` 里都表现出：
  - 近零阻抗联络很多
  - 站内联络变很多
  - 关键交流母线 `Vm` 和 BPA 相差明显
  - `L+`、`R`、滤波/无功设备尚未完整落地

把握：

- **高**

### P1：大概率必须解决，但还需要继续细化实现方式

#### P1-1. 把 `R` 卡从“端口电压 heuristic”升级为交流侧换流站等值的一部分

优先级理由：

- `R` 当前只部分参与 `Vf/Vt`
- 但它与 `HLZ <-> BD` 配对非常稳定，明显承载了换流器 AC 侧信息

当前证据：

- `R` 已能稳定解析 `max_tap_kv / min_tap_kv / num_taps`
- `converter_transformer_review_2016fd.txt` 已经证明，部分站组的实际换流变比明显偏离 nominal

把握：

- **中高**

补充判断：

- 这已经不是“字段含义不明确”的问题了
- 真正难点变成：MATPOWER `runpf` 没有自动 OLTC 控制，必须决定如何近似 BPA 的 `R` 卡行为

#### P1-2. 明确站内近零阻抗联络的语义：保留、折并还是等值

优先级理由：

- 这类支路在当前 case 里大量存在
- 它们极易导致 Jacobian 条件差、数值发散

当前证据：

- `JINZ-HLZ <-> BJZ500`
- `HUIZ-HLZ <-> DCHZ=`
- `DCSUID= <-> GD01-HLZ`
- `YN01-HLZ <-> CXHLZ50`

这些都属于站内强联络，不一定适合一直按普通 branch 保留。

把握：

- **中**

说明：

- 这是高风险改动，不能盲改
- 必须结合局部 `pfo` 块逐组验证

### P2：重要，但不是当前第一阻塞点

#### P2-1. 重新审视 branch 展开语义与 BPA 摘要数量差异

优先级理由：

- 当前 `branch_count` 仍和 BPA 摘要不完全一致
- 但现阶段更像症状而不是首要根因

把握：

- **中**

#### P2-2. MATPOWER `runpf` 的多 REF + Q 限值限制

优先级理由：

- 这确实是一个工具限制
- 但即使关闭 `pf.enforce_q_lims`，当前 case 也仍未收敛

结论：

- 它需要被记住
- 但不是当前主阻塞点

把握：

- **高**

### P3：战略风险，不一定能靠当前 MATPOWER `dcline` 完全解决

#### P3-1. MATPOWER `dcline` 不是完整 AC/DC 换流站模型

优先级理由：

- 即使当前站内模型继续修正，MATPOWER `dcline` 仍只是“一对 linked generators”的表达
- 对 BPA 这种 AC/DC 联合控制问题，它可能永远只能近似

外部资料支持：

- MATPOWER `toggle_dcline` 文档明确说明它把 DC line 作为扩展实现，用于简单 PF/OPF
- PowerModelsACDC README 明确指出：MATPOWER 风格 `dcline` 转换成两端 converter + dcline 的方式，对线性化 “dc-style” 模型是精确的，但对 AC 模型不是精确的
- MatACDC 明确采用顺序 AC/DC 潮流，而不是单纯 `dcline = linked generators`

结论：

- 这不是当前第一步就要放弃 MATPOWER
- 但它是必须持续记住的上界：即便把当前 gap 都修完，也未必能 100% 复现 BPA

把握：

- **中高**

## 后续建议主线

建议按这个顺序继续：

1. 以当前含 `L+` 的 `ready_bd_port` 为新的实验基线
2. 保持 `L+` 在主 ready 路径中
3. 基于 `JINZ/HUIZ` 与 `YN01/GD01` 两组，继续做站内 AC 结构等值
4. 把 `R` 卡进一步映射到换流站 AC 侧模型
5. 最后再回头审查 branch 展开语义和更广泛的工程族一致性

## 相关证据文件

- `output/dcline_vs_pfo_2016fd.csv`
- `output/min_repro_dcline_islands.txt`
- `output/station_group_review_2016fd.txt`
- `output/converter_transformer_review_2016fd.txt`
- `output/matpower_ready_case_comparison.txt`
- `output/matpower_ready_lplus_quick.txt`

## 外部资料参考

- MATPOWER `toggle_dcline` 文档  
  https://matpower.org/doc/ref-manual/legacy/functions/toggle_dcline.html
- MATPOWER `runpf` 文档  
  https://matpower.org/docs/ref/matpower7.0/lib/runpf.html
- MatACDC 说明  
  https://www.esat.kuleuven.be/electa/teaching/matacdc
- PowerModelsACDC README  
  https://github.com/Electa-Git/PowerModelsACDC.jl
