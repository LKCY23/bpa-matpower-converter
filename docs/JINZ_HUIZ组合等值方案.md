# JINZ/HUIZ 组合等值方案

更新时间：2026-04-07

## 目的

针对 `JINZ/HUIZ` 这一组换流站，制定一个同时处理：

- 换流变压器固定 tap
- 站内交流联络结构

的组合等值方案。

这份方案用于后续实验实现与回归，不等于已经验证通过。

## 为什么要做“组合方案”

之前的实验已经分别证明：

1. `JINZ/HUIZ` 换流变压器 tap 是真实 gap  
   只改这组 tap，数值行为会显著变化。

2. 站内联络结构也是真实 gap  
   把 `HLZ -> 500kV 接口点` 这类过硬联络做结构简化后，数值行为也会明显变化。

因此：

- 只改 tap 不够
- 只改结构也不够

对 `JINZ/HUIZ` 来说，应该把这两层放在同一个站内等值里一起处理。

## 站组范围

本方案只覆盖以下节点及其局部连接：

- `BJZ500`
- `JINZ-HLZ`
- `HUIZ-HLZ`
- `DCHZ=`
- `JINZ-POS`
- `JINZ-NEG`
- `HUIZ-POS`
- `HUIZ-NEG`

## 当前结构

当前 `.dat` 中，这组的核心设备关系是：

- `JINZ-HLZ -> BJZ500`
  - 两条近零阻抗联络线
- `HUIZ-HLZ -> DCHZ=`
  - 一台近零阻抗联络变
- `JINZ-HLZ -> JINZ-POS/NEG`
  - 两台换流变压器
- `HUIZ-HLZ -> HUIZ-POS/NEG`
  - 两台换流变压器
- `JINZ-POS/NEG <-> HUIZ-POS/NEG`
  - 两条 `dcline` 对应的直流通道

## 当前已知差异

### 1. 换流变压器 tap 差异很大

根据 `output/converter_transformer_review_2016fd.txt`：

- `JINZ-HLZ -> JINZ-POS/NEG`
  - 当前 `ratio = 0`
  - `pfo` 反推实际变比约 `1.125`
- `HUIZ-HLZ -> HUIZ-POS/NEG`
  - 当前 `ratio = 0`
  - `pfo` 反推实际变比约 `1.118`

### 2. 站内交流母线和接口点之间连接过硬

当前主问题支路：

- `JINZ-HLZ -> BJZ500`
  - `x = 0.0001`
- `HUIZ-HLZ -> DCHZ=`
  - `x = 0.0001`
  - `ratio ≈ 0.95238`

这类结构在 MATPOWER 里非常容易导致站内网络过硬、数值条件差。

### 3. `JINZ/HUIZ` 这组没有 `L+`

这意味着：

- 它的主要问题不是线路端补偿缺失
- 而更像换流变 + 站内联络结构本身

## 组合等值目标

对 `JINZ/HUIZ` 这组，在 MATPOWER 中希望实现：

1. 把换流变压器设成更接近 BPA 工况的固定 ratio
2. 把 `HLZ -> 外部 500kV 接口点` 的过硬联络结构做适度简化
3. 保持 `.dat` 作为唯一正式输入
4. `.pfo` 只用于验证，不允许反写 case

## 组合等值内容

### A. 换流变压器固定 tap

作用对象：

- `JINZ-HLZ -> JINZ-POS`
- `JINZ-HLZ -> JINZ-NEG`
- `HUIZ-HLZ -> HUIZ-POS`
- `HUIZ-HLZ -> HUIZ-NEG`

原则：

- 用 `R` 卡的 `min_tap_kv / max_tap_kv` 选取固定 tap
- 不做自动调压控制
- 仅作为 MATPOWER 下的工程近似

当前实验方向：

- `JINZ/HUIZ` 落在 tap 范围高位，约 `0.75 ~ 1.00` 曾被试过
- 下一步应只保留“结构 + tap”组合实验，不再单独盲试更多 tap 挡位

### B. 站内联络结构简化

作用对象：

- `JINZ-HLZ -> BJZ500`
- `HUIZ-HLZ -> DCHZ=`

目标：

- 不把这类站内极硬联络继续当作普通远距离输电支路处理
- 适度向“站内接口点折并/等值”方向靠

当前实验能力：

- 已有 `fold_station_link_buses()` helper
- 但当前版本过于激进，折并后会影响后续换流变识别顺序

因此后续需要：

- 更严格限定仅对 `JINZ/HUIZ` 这组生效
- 并且保证 tap 设置和结构简化的顺序正确

## 推荐实验顺序

### 阶段 1

只针对 `JINZ/HUIZ`：

- 做结构简化
- 再做换流变固定 tap

并保持其它工程族不变。

### 阶段 2

如果 `JINZ/HUIZ` 组合方案有效，再推广到：

- `ANSH/XR/ZQ/BA`

### 阶段 3

最后才考虑：

- `TSQ/GNG`
- `XLD/GDX`
- `YN01/GD01/YN02/GD02`

其中：

- `YN01/GD01/YN02/GD02` 当前接近 nominal，不应优先改

## 验证方式

验证顺序必须固定：

1. Python 侧回归通过
2. 重新生成 MATPOWER-ready case
3. MATLAB 只跑精简对比脚本
4. 只看非收敛情况下的“发散程度指标”，不把其当物理结果

重点观察：

- `success`
- `iterations`
- `vm_max`
- `vm_min`
- 是否出现 NaN

注意：

- 在 `success = 0` 时，`total_gen_mw / loss_mw / Qg` 只能做粗量级参考，不能当物理结果解释

## 当前结论

`JINZ/HUIZ` 是当前最值得先做完整组合等值的站组，因为：

1. tap gap 最大
2. 站内联络结构也明确有问题
3. 没有 `L+` 干扰
4. 已经证明单独改 tap 和单独改结构都会明显影响数值行为

因此，后续实现不应再把：

- `tap`
- `站内联络结构`

拆成两个完全独立方向，而应作为同一个站组方案推进。

## 2026-04-07 主 ready 状态更新

从这一天开始：

- 主 `MATPOWER-ready` 输出  
  - `output/case2016fd_matpower_ready.m`
  已正式并入 `JINZ/HUIZ` 组合方案

- 对照版本  
  - `output/case2016fd_matpower_ready_pre_jzhz.m`
  保留为“只含 L+、但未应用 JINZ/HUIZ 组合方案”的对照

也就是说，后续比较主 `ready` 时，默认已经是在：

- `L+`
- `JINZ/HUIZ tap`
- `JINZ/HUIZ 站内结构`

这三层都已纳入后的版本上进行。

## 2026-04-07 组合实验结果

结果文件：

- `output/matpower_foldlinks_quick.txt`

对比了四个版本：

1. `ready_bd_port`
2. `ready_foldlinks`
3. `ready_jzhz_tap75`
4. `ready_jzhz_combo75`

在都未收敛的前提下，粗略数值稳定性表现如下：

- `ready_bd_port`
  - `vm_max = 1533.86`
  - `loss_mw = -114153.67`
- `ready_foldlinks`
  - `vm_max = 652.38`
  - `loss_mw = -38459.43`
- `ready_jzhz_tap75`
  - `vm_max = 212.81`
  - `loss_mw = 11750.48`
- `ready_jzhz_combo75`
  - `vm_max = 210.38`
  - `loss_mw = 1997.43`

当前解释：

- 组合方案明显优于：
  - 原始基线
  - 仅做联络结构折并
  - 仅做 `JINZ/HUIZ` tap75
- 虽然仍未收敛，但说明：
  - `JINZ/HUIZ` 这一组里，**tap + 站内联络结构需要一起处理**
  - 组合方案方向是成立的

注意：

- 由于 `success = 0`，这里的 `loss_mw / total_gen` 只能看量级，不可当作物理真值
- 但 `vm_max` 和整体发散量级已经足够说明组合方案比单独方案更稳定
