# -*- coding: utf-8 -*-
"""
BPA卡片解析器

解析BPA各类卡片并转换为MATPOWER数据结构

BPA格式说明:
- 格式是半固定宽度，但字段可以省略（留空）
- 需要检查字段是否为空白再解析
"""

import re
from typing import Dict, List, Optional, Tuple, Any
from dataclasses import dataclass

from ..models.mpc import Bus, Generator, Branch, MATPOWERCase


class CardParser:
    """BPA卡片解析器"""

    # 节点类型映射
    BUS_TYPE_MAP = {
        'BS': 3,  # 平衡节点
        'BQ': 2, 'BE': 2, 'BG': 2, 'BK': 2, 'BL': 2,  # PV节点
        'B': 1, 'BT': 1, 'BV': 1, 'BC': 1, 'BF': 1, 'BJ': 1,  # PQ节点
        'BD': 1, 'BM': 1,  # 直流节点（作为PQ处理）
    }

    def __init__(self, base_mva: float = 100.0):
        """初始化解析器"""
        self.base_mva = base_mva
        self.bus_map: Dict[str, int] = {}
        self.buses: List[Bus] = []
        self.generators: List[Generator] = []
        self.branches: List[Branch] = []
        self.bus_names: List[str] = []

        # P卡修改系数
        self.pl_factor = 1.0
        self.ql_factor = 1.0
        self.pg_factor = 1.0
        self.qg_factor = 1.0

    def parse_all(self, lines: List[str]) -> MATPOWERCase:
        """解析所有行

        Args:
            lines: BPA文件行列表（每行应有足够长度以解析固定位置字段）

        Returns:
            MATPOWERCase对象
        """
        # 预处理：确保每行有足够长度（BPA格式需要至少80字符）
        MIN_LINE_LEN = 80
        processed_lines = []
        for line in lines:
            # 去掉换行符但保留行内空格
            line = line.rstrip('\n\r')
            # 如果行太短，右填充空格
            if len(line) < MIN_LINE_LEN:
                line = line.ljust(MIN_LINE_LEN)
            processed_lines.append(line)

        # 第一遍：解析节点卡
        for line in processed_lines:
            card_type = self._identify_card_type(line)
            if card_type.startswith('B'):
                self._parse_bus_card(line)

        # 第二遍：解析支路卡
        for line in processed_lines:
            card_type = self._identify_card_type(line)
            if card_type == 'L':
                self._parse_line_card(line)
            elif card_type == 'T':
                self._parse_transformer_card(line)
            elif card_type == 'E':
                self._parse_shunt_card(line)
            elif card_type == 'LD':
                self._parse_dc_line_card(line)

        # 第三遍：解析+卡（追加卡：+A, +I, +Z等）
        for line in processed_lines:
            card_type = self._identify_card_type(line)
            if card_type.startswith('+'):
                self._parse_add_card(line)

        # 第四遍：解析P卡
        for line in processed_lines:
            card_type = self._identify_card_type(line)
            if card_type.startswith('P'):
                self._parse_modify_card(line)
                self._apply_modifications()

        return MATPOWERCase(
            baseMVA=self.base_mva,
            buses=self.buses,
            generators=self.generators,
            branches=self.branches,
            bus_names=self.bus_names,
        )

    def _extract_bus_number(self, bus_name: str) -> Optional[int]:
        """从节点名提取原始节点编号

        支持格式:
        - BUS0001, BUS1234, BUS9533 -> 提取数字部分
        - BUS1, BUS30 -> 提取数字部分
        - 其他格式返回 None，使用顺序编号

        Args:
            bus_name: 节点名

        Returns:
            节点编号，如果无法提取则返回 None
        """
        import re
        # 匹配 BUS 后跟数字的模式
        match = re.match(r'BUS(\d+)$', bus_name.strip(), re.IGNORECASE)
        if match:
            return int(match.group(1))
        return None

    def _identify_card_type(self, line: str) -> str:
        """识别卡片类型

        支持的卡片类型：
        - B系列：B, BS, BQ, BE, BG, BK, BL, BT, BV, BC, BF, BJ, BD, BM
        - L：线路卡
        - T：变压器卡
        - E：并联元件卡
        - +系列：+A, +I, +Z, +等追加卡
        - P系列：PA, PZ等比例修改卡
        """
        if not line or len(line) < 2:
            return ""
        first, second = line[0], line[1] if len(line) > 1 else ' '

        if first == 'B':
            # B系列节点卡
            if second in 'SDQMTEVCFJ':
                return 'B' + second
            return 'B'
        if first == 'L':
            # L是线路卡，LD是直流线路卡
            if second == 'D':
                return 'LD'
            return 'L'
        if first == 'T':
            return 'T'
        if first == 'E':
            return 'E'
        if first == '+':
            # +系列追加卡：+A, +I, +Z, +等
            # 返回完整的卡类型如 '+A', '+I', '+Z'，或 '+' 表示通用追加
            if second in 'AIZ':
                return '+' + second
            return '+'  # 其他+卡按通用追加处理
        if first == 'P':
            return 'P' + second if second in 'AZ' else 'P'
        return first

    # ==================== 节点卡解析 ====================

    def _parse_bus_card(self, line: str) -> Optional[Bus]:
        """
        解析节点卡（B卡）

        BPA节点卡格式（参考bpa2mpc.m）:
        位置 7-18:  节点标识符（名称+电压等级，共12字符）
        位置 15-18: 电压等级 (kV)
        位置 21-25: 有功负荷 PL (MW)
        位置 26-30: 无功负荷 QL (MVAr)
        位置 31-34: 对地电导 GL (MW)
        位置 35-38: 对地电纳 BL (MVAr)
        位置 39-42: 最大有功 PMAX (MW, PV节点)
        位置 43-47: 有功出力 PG (MW)
        位置 48-52: 最大无功 QMAX (MVAr)
        位置 53-57: 最小无功 QMIN (MVAr)
        位置 58-61: 电压值 VM (p.u.)
        位置 62-65: 相角/最小电压
        """
        if len(line) < 20:
            return None

        try:
            card_type = self._identify_card_type(line)
            bus_type = self.BUS_TYPE_MAP.get(card_type, 1)

            # 节点标识符（7-18，共12字符，包含名称和电压等级）
            bus_id_full = line[6:18] if len(line) >= 18 else line[6:]
            bus_id_full = bus_id_full.strip()

            # 节点名称（前8字符）
            bus_name = line[6:14].strip() if len(line) >= 14 else line[6:].strip()

            # 电压等级 (15-18)
            base_kv = self._safe_float(line, 14, 18, 110.0)

            # 尝试从节点名提取原始节点编号
            bus_num = self._extract_bus_number(bus_name)
            if bus_num is None:
                bus_num = len(self.buses) + 1

            # 建立节点映射
            bus_id = f"{bus_name}_{base_kv}"
            self.bus_map[bus_id] = bus_num

            # 负荷数据（根据卡片类型区分处理）
            pd = 0.0
            qd = 0.0

            # BD/BM卡是直流节点卡，负荷区域是直流参数，不解析为负荷
            is_dc_bus = (card_type in ('BD', 'BM'))

            # BQ/BS卡：负荷部分较短，后面有发电机参数
            # B卡：负荷部分较长，后面无其他数据
            if is_dc_bus:
                # 直流节点不解析负荷
                load_section = ""
            elif bus_type in (2, 3):  # PV或平衡节点
                # 负荷部分只取索引20-30（约10字符）
                load_section = line[20:30] if len(line) >= 30 else line[20:]
            else:  # PQ节点
                # 负荷部分可取索引20-40（约20字符）
                load_section = line[20:40] if len(line) >= 40 else line[20:]

            # 按空格分割，提取Pd和Qd（最多取2个值）
            load_tokens = []
            current = ""
            for ch in load_section:
                if ch == ' ':
                    if current:
                        load_tokens.append(current)
                        current = ""
                elif ch == '-' and not current:
                    current = "-"
                else:
                    current += ch

            if current:
                load_tokens.append(current)

            # 只取前两个token作为Pd和Qd
            try:
                if len(load_tokens) >= 1:
                    pd = float(load_tokens[0])
                if len(load_tokens) >= 2:
                    qd = float(load_tokens[1])
            except ValueError:
                pass

            gs = self._safe_float(line, 30, 34, 0.0)
            bs = self._safe_float(line, 34, 38, 0.0)

            # 电压值 (58-61)，需要检查是否为空
            vm = 1.0
            vm_str = line[57:61].strip() if len(line) >= 61 else ""
            if vm_str:
                try:
                    vm = float(vm_str)
                    # 如果 > 10，需要除以 1000（可能是千分比格式）
                    if vm > 10:
                        vm = vm / 1000
                except ValueError:
                    vm = 1.0

            # 相角（仅平衡节点）
            va = 0.0
            if bus_type == 3 and len(line) >= 65:
                va = self._safe_float(line, 61, 65, 0.0)

            # 创建节点
            bus = Bus(
                bus_i=bus_num,
                type=bus_type,
                Pd=pd,
                Qd=qd,
                Gs=gs,
                Bs=bs,
                Vm=vm,
                Va=va,
                baseKV=base_kv,
                name=bus_name,
            )

            self.buses.append(bus)
            self.bus_names.append(bus_name)

            # PV节点和平衡节点创建发电机
            if bus_type in (2, 3):
                self._create_generator(line, bus_num, vm, card_type)

            return bus

        except Exception as e:
            print(f"解析节点卡错误: {e}\n行: {line[:50]}")
            return None

    def _create_generator(self, line: str, bus_num: int, vm: float, card_type: str) -> None:
        """创建发电机记录"""
        # 发电机参数
        pmax = self._safe_float(line, 38, 42, 9999.0)
        pg = self._safe_float(line, 42, 47, 0.0)
        qmax = self._safe_float(line, 47, 52, 9999.0)
        qmin = self._safe_float(line, 52, 57, -9999.0)

        # 只有当有发电机数据时才创建记录
        # 参考实现检查: QMAX, PMAX, 或 QMIN 非空
        has_gen_data = (
            line[47:52].strip() or  # QMAX
            line[38:42].strip() or  # PMAX
            line[52:57].strip()     # QMIN
        )

        if has_gen_data:
            gen = Generator(
                bus=bus_num,
                Pg=pg,
                Qg=0.0,
                Qmax=qmax,
                Qmin=qmin,
                Vg=vm,
                mBase=self.base_mva,
                status=1,
                Pmax=pmax,
                Pmin=0.0,
            )
            self.generators.append(gen)

    # ==================== 线路卡解析 ====================

    def _parse_line_card(self, line: str) -> Optional[Branch]:
        """
        解析线路卡（L卡）
        """
        if len(line) < 35:
            return None

        try:
            # 节点1标识符 (7-18)
            bus1_id = line[6:18].strip()
            bus1_name = line[6:14].strip()
            base1 = self._safe_float(line, 14, 18, 110.0)
            bus1_key = f"{bus1_name}_{base1}"

            # 节点2标识符 (20-31)
            bus2_id = line[19:31].strip()
            bus2_name = line[19:27].strip()
            base2 = self._safe_float(line, 27, 31, 110.0)
            bus2_key = f"{bus2_name}_{base2}"

            # 获取节点编号
            fbus = self.bus_map.get(bus1_key)
            tbus = self.bus_map.get(bus2_key)

            if fbus is None:
                # 尝试用完整ID查找
                fbus = self._find_bus_by_id(bus1_id)
            if tbus is None:
                tbus = self._find_bus_by_id(bus2_id)

            if fbus is None or tbus is None:
                return None

            # 阻抗参数
            r = self._safe_float(line, 38, 44, 0.0)
            x = self._safe_float(line, 44, 50, 0.0)
            b = self._safe_float(line, 56, 62, 0.0)

            # 处理大数值
            r = self._handle_impedance(r)
            x = self._handle_impedance(x)
            b = self._handle_susceptance(b)

            # BPA存储B/2，需乘2
            b = b * 2

            # 支路标识
            circuit_id = line[31:32].strip() if len(line) > 31 else ""

            branch = Branch(
                fbus=fbus,
                tbus=tbus,
                r=r,
                x=x,
                b=b,
                status=1,
                name=f"{bus1_name}-{bus2_name}-{circuit_id}",
                branch_type="L",
            )
            self.branches.append(branch)
            return branch

        except Exception as e:
            print(f"解析线路卡错误: {e}")
            return None

    # ==================== 变压器卡解析 ====================

    def _parse_transformer_card(self, line: str) -> Optional[Branch]:
        """
        解析变压器卡（T卡）
        """
        if len(line) < 35:
            return None

        try:
            # 节点1
            bus1_name = line[6:14].strip()
            base1 = self._safe_float(line, 14, 18, 110.0)
            bus1_key = f"{bus1_name}_{base1}"

            # 节点2
            bus2_name = line[19:27].strip()
            base2 = self._safe_float(line, 27, 31, 110.0)
            bus2_key = f"{bus2_name}_{base2}"

            fbus = self.bus_map.get(bus1_key)
            tbus = self.bus_map.get(bus2_key)

            if fbus is None or tbus is None:
                return None

            # 阻抗参数
            r = self._safe_float(line, 38, 44, 0.0)
            x = self._safe_float(line, 44, 50, 0.0)
            b = self._safe_float(line, 56, 62, 0.0)

            r = self._handle_impedance(r)
            x = self._handle_impedance(x)

            # 额定容量
            rate_a = self._safe_float(line, 33, 37, 0.0)

            # 变比计算
            ratio = 0.0
            if len(line) >= 72:
                tap1 = self._safe_float(line, 62, 67, base1)
                tap2 = self._safe_float(line, 67, 72, base2)

                # BPA格式：tap字段存储的是实际电压值(kV)
                # 如果tap值为空，使用base电压作为默认值
                # 如果tap值在0-2范围内，可能是标幺值，需要乘以base电压
                if 0 < tap1 < 2 and base1 > 10:
                    tap1 = tap1 * base1  # 标幺值转kV
                if 0 < tap2 < 2 and base2 > 10:
                    tap2 = tap2 * base2  # 标幺值转kV

                if base1 > 0 and base2 > 0:
                    ratio = (tap1 / base1) / (tap2 / base2)
                    if abs(ratio - 1.0) < 0.001:
                        ratio = 0.0

            branch = Branch(
                fbus=fbus,
                tbus=tbus,
                r=r,
                x=x,
                b=b,
                rateA=rate_a,
                ratio=ratio,
                status=1,
                name=f"{bus1_name}-{bus2_name}",
                branch_type="T",
            )
            self.branches.append(branch)
            return branch

        except Exception as e:
            print(f"解析变压器卡错误: {e}")
            return None

    # ==================== 并联元件卡解析 ====================

    def _parse_shunt_card(self, line: str) -> Optional[Branch]:
        """
        解析对地支路卡（E卡）

        E卡表示并联元件（电抗器、电容器等），连接节点与地。

        BPA E卡格式：
        E <节点名> <电压等级> <回路号> <R> <X>
        或
        E <节点名> <电压等级> <节点名2> <电压等级2> <回路号> <R> <X>

        在MATPOWER中，并联元件可以：
        1. 作为对地支路（branch的一端为0）
        2. 转换为节点的Gs/Bs（并联电导/电纳）

        这里采用方案2，将E卡值累加到节点的Gs/Bs上。
        """
        if len(line) < 35:
            return None

        try:
            # 节点标识符
            bus1_name = line[6:14].strip()
            base1 = self._safe_float(line, 14, 18, 110.0)
            bus1_key = f"{bus1_name}_{base1}"

            fbus = self.bus_map.get(bus1_key)
            if fbus is None:
                fbus = self._find_bus_by_id(bus1_name)

            if fbus is None:
                return None

            # 阻抗参数
            r = self._safe_float(line, 33, 40, 0.0)
            x = self._safe_float(line, 40, 47, 0.0)

            r = self._handle_impedance(r)
            x = self._handle_impedance(x)

            # 转换为导纳（并联元件）
            # Y = 1/Z = G + jB
            if r != 0 or x != 0:
                z_sq = r * r + x * x
                if z_sq > 0:
                    gs = r / z_sq  # G = R / (R^2 + X^2)
                    bs = -x / z_sq  # B = -X / (R^2 + X^2)

                    # 累加到节点
                    for bus in self.buses:
                        if bus.bus_i == fbus:
                            bus.Gs += gs
                            bus.Bs += bs
                            break

            return None  # E卡不创建branch记录

        except Exception as e:
            print(f"解析并联卡错误: {e}")
            return None

    # ==================== 直流线路卡解析 ====================

    def _parse_dc_line_card(self, line: str) -> None:
        """解析直流线路卡（LD卡）

        BPA LD卡格式：
        LD <分区> <送端节点> <送端KV>.<回路> <受端节点> <受端KV>. <功率> <参数>...

        在交流潮流中，直流线路处理为：
        - 送端节点：注入功率（发电），功率为正值
        - 受端节点：吸收功率（负荷），功率为正值

        示例：
        LD NF TSQ_POS 209.1GNG_POS 198.  1800 22.16  R900.  500. 15. 18. 960
        表示：TSQ_POS -> GNG_POS，输送功率1800MW
        """
        if len(line) < 40:
            return

        try:
            # 送端节点名 (位置6-14)
            f_name = line[6:14].strip()
            # 送端电压 (位置14-18)
            f_kv = self._safe_float(line, 14, 18, 110.0)
            # 回路号 (位置18)
            circuit = line[18] if len(line) > 18 else '0'

            # 受端节点名 (位置19-27)
            t_name = line[19:27].strip()
            # 受端电压 (位置27-31)
            t_kv = self._safe_float(line, 27, 31, 110.0)

            # 查找节点
            f_key = f"{f_name}_{f_kv}"
            t_key = f"{t_name}_{t_kv}"

            fbus = self.bus_map.get(f_key)
            if fbus is None:
                fbus = self._find_bus_by_id(f_name)
            tbus = self.bus_map.get(t_key)
            if tbus is None:
                tbus = self._find_bus_by_id(t_name)

            if fbus is None or tbus is None:
                return

            # 提取功率值 (位置31+)
            # 格式通常是：功率 其他参数
            # 注意：BPA格式中数值可能粘连，如 "300012.15" 表示 3000MW 和 12.15
            # 功率值通常是3-5位整数
            import re
            params = line[31:]

            # 尝试匹配功率值
            # 首先尝试匹配有空格分隔的数值
            match = re.match(r'\s*(\d{3,5})\.?\s', params)
            if match:
                power_mw = float(match.group(1))
            else:
                # 尝试匹配粘连格式（如 "300012.15" 表示 3000 MW）
                match = re.match(r'\s*(\d{4})\d*', params)
                if match:
                    power_mw = float(match.group(1))
                else:
                    # 最后尝试提取第一个数值
                    numbers = re.findall(r'\d+\.?\d*', params)
                    if numbers:
                        # 取前4位作为功率
                        first_num = numbers[0]
                        if len(first_num) > 4:
                            power_mw = float(first_num[:4])
                        else:
                            power_mw = float(first_num)
                    else:
                        return

            # 直流线路功率平衡处理
            # 送端：注入功率到电网（增加发电出力）
            # 受端：从电网吸收功率（增加负荷）

            loss_factor = 0.97  # 直流线路效率约97%
            power_received = power_mw * loss_factor

            # 送端处理：增加发电出力
            # 检查送端是否有发电机
            sender_gen = None
            for gen in self.generators:
                if gen.bus == fbus:
                    sender_gen = gen
                    break

            if sender_gen:
                # 送端有发电机，增加出力
                sender_gen.Pg += power_mw
                sender_gen.Pmax = max(sender_gen.Pmax, sender_gen.Pg)
            else:
                # 送端没有发电机
                for bus in self.buses:
                    if bus.bus_i == fbus:
                        if bus.type == 2 or bus.type == 3:  # PV或Slack节点
                            # 创建发电机记录（如果不存在）
                            from ..models.mpc import Generator
                            eq_gen = Generator(
                                bus=fbus,
                                Pg=power_mw,
                                Qg=0.0,
                                Qmax=power_mw * 0.5,
                                Qmin=-power_mw * 0.5,
                                Vg=bus.Vm,
                                mBase=self.base_mva,
                                status=1,
                                Pmax=power_mw * 1.5,
                                Pmin=0.0,
                            )
                            self.generators.append(eq_gen)
                        elif bus.type == 1:  # PQ节点
                            # 减少负荷
                            if bus.Pd >= power_mw:
                                bus.Pd -= power_mw
                            else:
                                # 负荷不够减，创建等效发电机
                                remaining = power_mw - bus.Pd
                                bus.Pd = 0
                                from ..models.mpc import Generator
                                eq_gen = Generator(
                                    bus=fbus,
                                    Pg=remaining,
                                    Qg=0.0,
                                    Qmax=remaining * 0.5,
                                    Qmin=-remaining * 0.5,
                                    Vg=bus.Vm,
                                    mBase=self.base_mva,
                                    status=1,
                                    Pmax=remaining * 1.5,
                                    Pmin=0.0,
                                )
                                self.generators.append(eq_gen)
                        break

            # 受端处理：增加负荷
            for bus in self.buses:
                if bus.bus_i == tbus:
                    bus.Pd += power_received
                    break

        except Exception as e:
            print(f"解析直流线路卡错误: {e}")

    # ==================== 辅助方法 ====================

    def _find_bus_by_id(self, bus_id: str) -> Optional[int]:
        """通过完整ID或名称查找节点编号"""
        # 直接匹配
        if bus_id in self.bus_map:
            return self.bus_map[bus_id]

        # 尝试模糊匹配
        bus_id_clean = bus_id.strip()
        for key, num in self.bus_map.items():
            if key.startswith(bus_id_clean) or bus_id_clean in key:
                return num

        return None

    def _parse_add_card(self, line: str) -> None:
        """解析追加卡（+A, +I, +Z等）

        BPA追加卡格式：
        +A <节点名> <电压>. <Pd_add> <Qd_add> ... <Pg_add>
        +I <节点名> <电压>. <Pd_add> <Qd_add> ...

        注意：+I卡格式可能包含*I标记，如：
        +     BUS30   33. *I3.18 0.57 3.180.57
        表示追加负荷，数据可能重复写两遍
        """
        if len(line) < 25:
            return

        try:
            bus_name = line[6:14].strip()
            base_kv = self._safe_float(line, 14, 18, 110.0)
            bus_key = f"{bus_name}_{base_kv}"

            bus_num = self.bus_map.get(bus_key)
            if bus_num is None:
                return

            # 查找节点
            target_bus = None
            for bus in self.buses:
                if bus.bus_i == bus_num:
                    target_bus = bus
                    break

            if target_bus is None:
                return

            # 检查*I标记（位置18-19）
            if len(line) > 19 and line[18:20] == '*I':
                # +I卡格式：*I后是数据
                # 数据格式可能是 P1 Q1 P2 Q2（重复两遍）
                data = line[20:]
                nums = self._extract_numbers(data)

                # +I卡数据通常重复两遍：P Q P Q
                # 需要累加所有P和Q值
                if len(nums) >= 2:
                    add_pd = 0.0
                    add_qd = 0.0

                    # 按位置交替累加：偶数位置是P，奇数位置是Q
                    for i in range(0, len(nums), 2):
                        add_pd += nums[i]
                        if i + 1 < len(nums):
                            add_qd += nums[i + 1]

                    target_bus.Pd += add_pd
                    target_bus.Qd += add_qd
                return

            # 标准+A卡格式
            add_pd = self._safe_float(line, 20, 25, 0.0)
            add_qd = self._safe_float(line, 25, 30, 0.0)

            target_bus.Pd += add_pd
            target_bus.Qd += add_qd

            # 发电机追加
            add_pg = self._safe_float(line, 42, 47, 0.0)
            if add_pg != 0:
                for gen in self.generators:
                    if gen.bus == bus_num:
                        gen.Pg += add_pg
                        break

        except Exception:
            pass

    def _extract_numbers(self, s: str) -> List[float]:
        """从字符串中提取所有数值"""
        import re
        numbers = []
        for match in re.finditer(r'[-+]?\d*\.?\d+', s):
            try:
                numbers.append(float(match.group()))
            except ValueError:
                pass
        return numbers

    def _parse_modify_card(self, line: str) -> None:
        """解析P卡"""
        if len(line) < 15:
            return

        try:
            pl = self._safe_float(line, 9, 14, 1.0)
            ql = self._safe_float(line, 15, 20, pl)
            pg = self._safe_float(line, 21, 26, 1.0)
            qg = self._safe_float(line, 27, 32, pg)

            card_type = self._identify_card_type(line)
            if card_type == 'PA':
                self.pl_factor = pl
                self.ql_factor = ql
                self.pg_factor = pg
                self.qg_factor = qg
        except Exception:
            pass

    def _apply_modifications(self) -> None:
        """应用比例修改"""
        if self.pl_factor != 1.0:
            for bus in self.buses:
                bus.Pd *= self.pl_factor
                bus.Qd *= self.ql_factor
        if self.pg_factor != 1.0:
            for gen in self.generators:
                gen.Pg *= self.pg_factor

        self.pl_factor = self.ql_factor = self.pg_factor = self.qg_factor = 1.0

    @staticmethod
    def _safe_float(line: str, start: int, end: int, default: float = 0.0) -> float:
        """安全提取浮点数"""
        try:
            s = line[start:end].strip() if len(line) >= end else ""
            return float(s) if s else default
        except (ValueError, TypeError):
            return default

    @staticmethod
    def _handle_impedance(value: float) -> float:
        """处理阻抗值格式"""
        if abs(value) > 10:
            return value / 100000
        return value

    @staticmethod
    def _handle_susceptance(value: float) -> float:
        """处理电纳值格式"""
        if abs(value) > 20:
            return value / 100000
        return value