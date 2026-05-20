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


@dataclass
class DcLineCard:
    from_name: str
    from_kv: float
    to_name: str
    to_kv: float
    circuit: str
    scheduled_power_mw: float
    raw_line: str
    current_rating_amps: float = 0.0
    line_resistance_ohm: float = 0.0
    line_inductance_mh: float = 0.0
    line_capacitance_uf: float = 0.0
    control_mode: str = ""
    control_power_mw: float = 0.0
    dc_voltage_kv: float = 0.0
    rectifier_angle_deg: float = 0.0
    inverter_angle_deg: float = 0.0
    miles: float = 0.0


@dataclass
class RCard:
    from_name: str
    from_kv: float
    circuit: str
    to_name: str
    to_kv: float
    aux_name: str
    aux_kv: float
    values: List[float]
    raw_line: str
    max_tap_kv: float = 0.0
    min_tap_kv: float = 0.0
    num_taps: int = 0
    primary_value: float = 0.0
    secondary_value: float = 0.0


@dataclass
class LinePlusCard:
    from_name: str
    from_kv: float
    to_name: str
    to_kv: float
    circuit: str
    from_mvar: float = 0.0
    to_mvar: float = 0.0
    raw_line: str = ""


@dataclass
class DcBusCard:
    bus_name: str
    bus_kv: float
    zone: str
    values: List[float]
    associated_bus_name: str
    associated_bus_kv: float
    raw_line: str
    bridge_count: int = 0
    smoothing_reactor_mh: float = 0.0
    rectifier_oper_min_deg: float = 0.0
    inverter_oper_stop_deg: float = 0.0
    valve_drop_volts: float = 0.0
    bridge_current_rating_amps: float = 0.0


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
        self.bus_zone_codes: Dict[int, str] = {}
        self.dc_lines: List[DcLineCard] = []
        self.r_cards: List[RCard] = []
        self.line_plus_cards: List[LinePlusCard] = []
        self.dc_bus_cards: List[DcBusCard] = []

        # P卡修改系数
        self.pl_factor = 1.0
        self.ql_factor = 1.0
        self.pg_factor = 1.0
        self.qg_factor = 1.0
        self.modify_zone_code: Optional[str] = None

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
            elif card_type == 'L+':
                self._parse_line_plus_card(line)
            elif card_type == 'T':
                self._parse_transformer_card(line)
            elif card_type == 'E':
                self._parse_shunt_card(line)
            elif card_type == 'LD':
                self._parse_dc_line_card(line)
            elif card_type == 'R':
                self._parse_r_card(line)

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

        self._normalize_bus_types()

        mpc = MATPOWERCase(
            baseMVA=self.base_mva,
            buses=self.buses,
            generators=self.generators,
            branches=self.branches,
            bus_names=self.bus_names,
        )
        mpc.dc_lines = list(self.dc_lines)
        mpc.r_cards = list(self.r_cards)
        mpc.line_plus_cards = list(self.line_plus_cards)
        mpc.dc_bus_cards = list(self.dc_bus_cards)

        # 关键修复：只对真正接近零的阻抗设置最小值
        # T-card可能有合法的小阻抗(如0.00899)，不应被强制修改
        # 只有阻抗接近零(x<0.001)的分支才需要处理
        min_x = 0.001
        for br in mpc.branches:
            # 只对接近零的阻抗设置最小值
            if abs(br.x) < min_x:
                br.x = min_x
            # 如果阻抗为负且ratio>0，取绝对值
            if br.x < 0 and abs(br.ratio) > 0.001:
                br.x = abs(br.x)

            # 关键修复：MATPOWER ratio模型
            # MATPOWER的ratio是tap微调位置（接近1.0），不是电压比！
            # 电压等级转换由bus的baseKV差异自动处理
            # 错误示例：ratio=0.12导致电压爆炸到4206kV
            # 正确做法：跨电压变压器ratio=0，让baseKV处理电压等级
            if abs(br.ratio) > 0.001:
                # 找到两个bus的电压
                fbus = br.fbus
                tbus = br.tbus
                fbus_kv = None
                tbus_kv = None
                for bus in mpc.buses:
                    if bus.bus_i == fbus:
                        fbus_kv = bus.baseKV
                    if bus.bus_i == tbus:
                        tbus_kv = bus.baseKV

                if fbus_kv and tbus_kv and abs(fbus_kv - tbus_kv) > 1:
                    # 跨电压变压器 - ratio设为0，让MATPOWER用baseKV处理
                    br.ratio = 0.0

        return mpc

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
            if second == '+':
                return 'L+'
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
        if len(self._line_bytes(line)) < 20:
            return None

        try:
            card_type = self._identify_card_type(line)
            bus_type = self.BUS_TYPE_MAP.get(card_type, 1)

            # 节点标识符（7-18，共12字符，包含名称和电压等级）
            bus_id_full = self._slice_text(line, 6, 18)

            # 节点名称（前8字符）
            bus_name = self._slice_text(line, 6, 14)

            # 电压等级 (15-18)
            base_kv = self._safe_float(line, 14, 18, 110.0)

            # BPA编号前缀纠正：某些节点使用编号前缀格式（如"1230."表示"1号230kV节点")
            # 如果base_kv异常高压（>1000kV），检查并纠正编号前缀
            if base_kv > 1000.0:
                raw_kv_text = line[14:18] if len(line) >= 18 else ''
                raw_kv_text = raw_kv_text.strip()

                # 检查第一位是否为数字（编号前缀1-9）
                if raw_kv_text and raw_kv_text[0] in '123456789':
                    # 提取编号前缀
                    prefix = raw_kv_text[0]

                    # 剩余部分作为真实电压等级
                    real_kv_text = raw_kv_text[1:]

                    # 尝试解析剩余部分
                    if real_kv_text:
                        try:
                            # 处理小数点开头的情况（如".5" → 0.5）
                            if real_kv_text.startswith('.'):
                                real_kv_text = '0' + real_kv_text
                            real_kv = float(real_kv_text)

                            # 真实电压应在合理范围内（0-1000kV）
                            if 0 < real_kv <= 1000:
                                # 记录纠正
                                # print(f"警告：节点 {bus_name} 检测到编号前缀 '{prefix}'，baseKV从{base_kv}kV修正为{real_kv}kV")
                                base_kv = real_kv
                        except ValueError:
                            # 剩余部分无法解析，保持default 110.0
                            pass

            # 尝试从节点名提取原始节点编号
            bus_num = self._extract_bus_number(bus_name)
            if bus_num is None:
                bus_num = len(self.buses) + 1

            # 建立节点映射
            bus_id = f"{bus_name}_{base_kv}"
            self.bus_map[bus_id] = bus_num

            if card_type in ('BD', 'BM'):
                tail = line[20:]
                tokens = re.findall(r'[A-Za-z0-9_=\-]+|[-+]?\d*\.?\d+', tail)
                associated_bus_name = ""
                associated_bus_kv = 0.0
                values: List[float] = []
                for token in tokens:
                    numeric_token = token[1:] if token.startswith('.') and len(token) > 1 else token
                    try:
                        values.append(float(numeric_token))
                    except ValueError:
                        associated_bus_name = token
                if associated_bus_name and values:
                    associated_bus_kv = values[-1]
                    values = values[:-1]
                parsed_name, parsed_kv = self._parse_ascii_tail_bus(tail)
                if parsed_name:
                    associated_bus_name = parsed_name
                if parsed_kv:
                    associated_bus_kv = parsed_kv

                self.dc_bus_cards.append(
                    DcBusCard(
                        bus_name=bus_name,
                        bus_kv=base_kv,
                        zone=self._slice_text(line, 18, 20),
                        values=values,
                        associated_bus_name=associated_bus_name,
                        associated_bus_kv=associated_bus_kv,
                        raw_line=line,
                        bridge_count=int(self._safe_float(line, 23, 25, 0.0)),
                        smoothing_reactor_mh=self._safe_float(line, 25, 30, 0.0),
                        rectifier_oper_min_deg=self._safe_float(line, 30, 35, 0.0),
                        inverter_oper_stop_deg=self._safe_float(line, 35, 40, 0.0),
                        valve_drop_volts=self._safe_float(line, 40, 45, 0.0),
                        bridge_current_rating_amps=self._safe_float(line, 45, 50, 0.0),
                    )
                )
                bus = Bus(
                    bus_i=bus_num,
                    type=bus_type,
                    Pd=0.0,
                    Qd=0.0,
                    Gs=0.0,
                    Bs=0.0,
                    Vm=1.0,
                    Va=0.0,
                    baseKV=base_kv,
                    name=bus_name,
                )
                self.buses.append(bus)
                self.bus_names.append(bus_name)
                self.bus_zone_codes[bus_num] = self._slice_text(line, 18, 20)
                return bus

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
            vm_str = self._slice_text(line, 57, 61)
            if vm_str:
                try:
                    vm = float(vm_str)
                    # 如果 > 10，需要除以 1000（可能是千分比格式）
                    if vm > 10:
                        vm = vm / 1000
                except ValueError:
                    vm = 1.0
            if vm <= 0:
                vm = 1.0

            # 相角（仅平衡节点）
            va = 0.0
            if bus_type == 3 and len(line) >= 65:
                va = self._safe_float(line, 61, 65, 0.0)

            pd = self._safe_float(line, 20, 25, 0.0)
            qd = self._safe_float(line, 25, 30, 0.0)

            # BPA节点卡位置30-38不是Gs/Bs，而是area或其他字段
            # MATPOWER中Gs/Bs（电导/电纳）应该设为0（除非有明确的shunt数据）
            gs = 0.0
            bs = 0.0

            # area字段从位置34-38解析（整数）
            area = int(self._safe_float(line, 34, 38, 1.0))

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
            self.bus_zone_codes[bus_num] = self._slice_text(line, 18, 20)

            # PV节点和平衡节点创建发电机
            if bus_type in (2, 3):
                self._create_generator(line, bus_num, vm, card_type)

            return bus

        except Exception as e:
            print(f"解析节点卡错误: {e}\n行: {line[:50]}")
            return None

    def _normalize_bus_types(self) -> None:
        gen_buses = {gen.bus for gen in self.generators}
        for bus in self.buses:
            # 如果是PV但没有发电机，降级为PQ
            if bus.type == 2 and bus.bus_i not in gen_buses:
                bus.type = 1
            # 如果有发电机但不是PV/REF，升级为PV
            if bus.bus_i in gen_buses and bus.type == 1:
                bus.type = 2

    @staticmethod
    def _parse_ascii_tail_bus(fragment: str) -> tuple[str, float]:
        match = re.search(r'([A-Za-z0-9_=\-]+?)\s*(\d{3,4}\.?)\s*$', fragment)
        if not match:
            return "", 0.0
        name = match.group(1).strip()
        kv_str = match.group(2).strip().rstrip('.')
        try:
            kv = float(kv_str)
        except ValueError:
            kv = 0.0
        return name, kv

    @staticmethod
    def _parse_compact_fixed_value(text: str) -> float:
        text = text.strip()
        if not text:
            return 0.0
        if "." in text:
            try:
                return float(text)
            except ValueError:
                return 0.0
        digits = re.sub(r"[^0-9]", "", text)
        if not digits:
            return 0.0
        try:
            if len(digits) <= 5:
                return float(digits) / 100.0
            return float(digits) / 10000.0
        except ValueError:
            return 0.0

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
            self._slice_text(line, 47, 52) or  # QMAX
            self._slice_text(line, 38, 42) or  # PMAX
            self._slice_text(line, 52, 57)     # QMIN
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
        if len(self._line_bytes(line)) < 35:
            return None

        try:
            # 节点1标识符 (7-18)
            bus1_id = self._slice_text(line, 6, 18)
            bus1_name = self._slice_text(line, 6, 14)
            base1 = self._safe_float(line, 14, 18, 110.0)
            bus1_key = f"{bus1_name}_{base1}"

            # 节点2标识符 (20-31)
            bus2_id = self._slice_text(line, 19, 31)
            bus2_name = self._slice_text(line, 19, 27)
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
            circuit_id = self._slice_text(line, 31, 32)

            # 关键修复：MATPOWER ratio是tap微调，不是电压比
            # 跨电压等级由baseKV处理，ratio必须设为0
            ratio = 0.0
            if abs(base1 - base2) > 1.0:  # 不同电压等级
                # 跨电压线路 - ratio=0，让MATPOWER用baseKV处理
                if abs(x) < 0.1:
                    ratio = 0.0
                    if abs(x) < 0.001:
                        x = 0.001  # 最小阻抗防止雅可比奇异
                    branch_type = "T"
                else:
                    branch_type = "L"
            else:
                # 同电压等级：设置最小阻抗
                if abs(x) < 0.001:
                    x = 0.001
                branch_type = "L"

            branch = Branch(
                fbus=fbus,
                tbus=tbus,
                r=r,
                x=x,
                b=b,
                status=1,
                name=f"{bus1_name}-{bus2_name}-{circuit_id}",
                ratio=ratio,
                branch_type=branch_type,
            )
            self.branches.append(branch)
            return branch

        except Exception as e:
            print(f"解析线路卡错误: {e}")
            return None

    # ==================== 变压器卡解析 ====================

    def _parse_line_plus_card(self, line: str) -> None:
        if len(self._line_bytes(line)) < 35:
            return

        try:
            self.line_plus_cards.append(
                LinePlusCard(
                    from_name=self._slice_text(line, 6, 14),
                    from_kv=self._safe_float(line, 14, 18, 0.0),
                    to_name=self._slice_text(line, 19, 27),
                    to_kv=self._safe_float(line, 27, 31, 0.0),
                    circuit=self._slice_text(line, 31, 32),
                    from_mvar=self._safe_float(line, 33, 38, 0.0),
                    to_mvar=self._safe_float(line, 43, 48, 0.0),
                    raw_line=line,
                )
            )
        except Exception:
            pass

    def _parse_transformer_card(self, line: str) -> Optional[Branch]:
        """
        解析变压器卡（T卡）
        """
        if len(self._line_bytes(line)) < 35:
            return None

        try:
            # 节点1
            bus1_name = self._slice_text(line, 6, 14)
            base1 = self._safe_float(line, 14, 18, 110.0)
            bus1_key = f"{bus1_name}_{base1}"

            # 节点2
            bus2_name = self._slice_text(line, 19, 27)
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

            # 变比计算 - 修正逻辑
            ratio = 0.0

            # 首先尝试从tap字段读取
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

                if abs(tap1) >= 1000:
                    tap1 = tap1 / 100.0
                if abs(tap2) >= 1000:
                    tap2 = tap2 / 100.0

                if base1 > 0 and base2 > 0 and tap1 > 0 and tap2 > 0:
                    ratio = (tap1 / base1) / (tap2 / base2)

            # 关键修复：MATPOWER ratio是tap微调，不是电压比
            # 跨电压等级由baseKV处理，ratio必须设为0
            if abs(base1 - base2) > 1.0:  # 不同电压等级
                # 跨电压变压器 - ratio=0，让MATPOWER用baseKV处理
                # 这与IEEE300等标准案例的做法一致
                ratio = 0.0

                # 只对真正接近零的阻抗设置最小值
                if abs(x) < 0.001:
                    x = 0.001

            # 如果ratio接近1且电压相同，清除ratio
            if abs(base1 - base2) <= 1.0 and abs(ratio - 1.0) < 0.001:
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
        if len(self._line_bytes(line)) < 35:
            return None

        try:
            # 节点标识符
            bus1_name = self._slice_text(line, 6, 14)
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
        if len(self._line_bytes(line)) < 40:
            return

        try:
            # 送端节点名 (位置6-14)
            f_name = self._slice_text(line, 6, 14)
            # 送端电压 (位置14-18)
            f_kv = self._safe_float(line, 14, 18, 110.0)
            # 回路号 (位置18)
            circuit = self._slice_text(line, 18, 19) or '0'

            # 受端节点名 (位置19-27)
            t_name = self._slice_text(line, 19, 27)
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
            params = self._line_bytes(line, min_len=31)[31:].decode('gbk', errors='replace')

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

            current_rating_amps = 0.0
            line_resistance_ohm = 0.0
            line_inductance_mh = 0.0
            line_capacitance_uf = 0.0
            control_mode = ""
            control_power_mw = 0.0
            dc_voltage_kv = 0.0
            rectifier_angle_deg = 0.0
            inverter_angle_deg = 0.0
            miles = 0.0

            control_match = re.search(r'([RI])\s*([0-9]+\.?[0-9]*)', params)
            before_control = params[:control_match.start()] if control_match else params
            trailing_numbers = re.findall(r'[0-9]+\.?[0-9]*', before_control)
            if trailing_numbers:
                if len(trailing_numbers) >= 2:
                    line_resistance_ohm = float(trailing_numbers[1])
                else:
                    token = trailing_numbers[0]
                    if len(token) > 4:
                        line_resistance_ohm = float(token[4:])

            if control_match:
                control_mode = control_match.group(1)
                control_power_mw = float(control_match.group(2))
                after_control = params[control_match.end():]
                after_numbers = re.findall(r'[0-9]+\.?[0-9]*', after_control)
                if after_numbers:
                    dc_voltage_kv = float(after_numbers[0])
                if len(after_numbers) >= 2:
                    rectifier_angle_deg = float(after_numbers[1])
                if len(after_numbers) >= 3:
                    inverter_angle_deg = float(after_numbers[2])

            # 直流线路功率平衡处理
            # 送端：注入功率到电网（增加发电出力）
            # 受端：从电网吸收功率（增加负荷）

            raw = self._line_bytes(line, min_len=80)
            fixed_current_rating = self._safe_float(line, 33, 37, 0.0)
            if fixed_current_rating > 0:
                current_rating_amps = fixed_current_rating
            fixed_power = self._safe_float(line, 33, 37, 0.0)
            if fixed_power > 0:
                power_mw = fixed_power
            fixed_r = self._safe_float(line, 37, 43, 0.0)
            if fixed_r > 0:
                line_resistance_ohm = fixed_r
            fixed_l = self._safe_float(line, 43, 49, 0.0)
            if fixed_l > 0:
                line_inductance_mh = fixed_l
            fixed_c = self._safe_float(line, 49, 55, 0.0)
            if fixed_c > 0:
                line_capacitance_uf = fixed_c
            fixed_mode = raw[55:56].decode('gbk', errors='replace').strip()
            if fixed_mode in ('R', 'I'):
                control_mode = fixed_mode
            fixed_control_power = self._safe_float(line, 56, 61, 0.0)
            if fixed_control_power > 0:
                control_power_mw = fixed_control_power
            fixed_dc_voltage = self._safe_float(line, 61, 65, 0.0)
            if fixed_dc_voltage > 0:
                dc_voltage_kv = fixed_dc_voltage
            fixed_rectifier_angle = self._safe_float(line, 67, 70, 0.0)
            if fixed_rectifier_angle > 0:
                rectifier_angle_deg = fixed_rectifier_angle
            fixed_inverter_angle = self._safe_float(line, 71, 74, 0.0)
            if fixed_inverter_angle > 0:
                inverter_angle_deg = fixed_inverter_angle
            fixed_miles = self._safe_float(line, 74, 78, 0.0)
            if fixed_miles > 0:
                miles = fixed_miles

            loss_factor = 0.97  # 直流线路效率约97%
            self.dc_lines.append(
                DcLineCard(
                    from_name=f_name,
                    from_kv=f_kv,
                    to_name=t_name,
                    to_kv=t_kv,
                    circuit=circuit,
                    scheduled_power_mw=power_mw,
                    current_rating_amps=current_rating_amps,
                    line_resistance_ohm=line_resistance_ohm,
                    line_inductance_mh=line_inductance_mh,
                    line_capacitance_uf=line_capacitance_uf,
                    control_mode=control_mode,
                    control_power_mw=control_power_mw,
                    dc_voltage_kv=dc_voltage_kv,
                    rectifier_angle_deg=rectifier_angle_deg,
                    inverter_angle_deg=inverter_angle_deg,
                    miles=miles,
                    raw_line=line,
                )
            )
            return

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

    def _parse_r_card(self, line: str) -> None:
        if len(self._line_bytes(line)) < 20:
            return

        try:
            from_name = self._slice_text(line, 6, 14)
            from_kv = self._safe_float(line, 14, 18, 0.0)
            circuit = self._slice_text(line, 18, 19)
            to_name = self._slice_text(line, 19, 27)
            to_kv = self._safe_float(line, 27, 31, 0.0)
            aux_name = self._slice_text(line, 33, 41)
            aux_kv = self._safe_float(line, 41, 45, 0.0)
            raw = self._line_bytes(line, min_len=60)
            max_tap_kv = self._parse_compact_fixed_value(raw[45:50].decode('gbk', errors='replace'))
            min_tap_kv = self._parse_compact_fixed_value(raw[50:55].decode('gbk', errors='replace'))
            num_taps_text = raw[55:57].decode('gbk', errors='replace').strip()
            num_taps = int(num_taps_text) if num_taps_text.isdigit() else 0
            values = self._extract_numbers(self._slice_text(line, 45, None))

            self.r_cards.append(
                RCard(
                    from_name=from_name,
                    from_kv=from_kv,
                    circuit=circuit,
                    to_name=to_name,
                    to_kv=to_kv,
                    aux_name=aux_name,
                    aux_kv=aux_kv,
                    values=values,
                    raw_line=line,
                    max_tap_kv=max_tap_kv,
                    min_tap_kv=min_tap_kv,
                    num_taps=num_taps,
                    primary_value=max_tap_kv,
                    secondary_value=min_tap_kv,
                )
            )
        except Exception:
            pass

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
        if len(self._line_bytes(line)) < 25:
            return

        try:
            bus_name = self._slice_text(line, 6, 14)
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
            if self._slice_text(line, 18, 20) == '*I':
                # +I卡格式：*I后是数据
                # 数据格式可能是 P1 Q1 P2 Q2（重复两遍）
                data = self._line_bytes(line, min_len=20)[20:].decode('gbk', errors='replace')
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
        if len(self._line_bytes(line)) < 15:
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
                self.modify_zone_code = None
            elif card_type == 'PZ':
                self.pl_factor = pl
                self.ql_factor = ql
                self.pg_factor = pg
                self.qg_factor = qg
                self.modify_zone_code = self._slice_text(line, 3, 9)
        except Exception:
            pass

    def _apply_modifications(self) -> None:
        """应用比例修改"""
        zone_code = self.modify_zone_code
        if self.pl_factor != 1.0:
            for bus in self.buses:
                if zone_code and self.bus_zone_codes.get(bus.bus_i) != zone_code:
                    continue
                bus.Pd *= self.pl_factor
                bus.Qd *= self.ql_factor
        if self.pg_factor != 1.0:
            for gen in self.generators:
                if zone_code and self.bus_zone_codes.get(gen.bus) != zone_code:
                    continue
                gen.Pg *= self.pg_factor

        self.pl_factor = self.ql_factor = self.pg_factor = self.qg_factor = 1.0
        self.modify_zone_code = None

    @staticmethod
    def _line_bytes(line: str, min_len: int = 0) -> bytes:
        raw = line.rstrip('\n\r').encode('gbk', errors='replace')
        if min_len and len(raw) < min_len:
            raw = raw.ljust(min_len, b' ')
        return raw

    @classmethod
    def _slice_text(cls, line: str, start: int, end: Optional[int] = None) -> str:
        min_len = end if end is not None else 0
        raw = cls._line_bytes(line, min_len=min_len)
        chunk = raw[start:end] if end is not None else raw[start:]
        return chunk.decode('gbk', errors='replace').strip()

    @staticmethod
    def _safe_float(line: str, start: int, end: int, default: float = 0.0) -> float:
        """安全提取浮点数"""
        try:
            raw = CardParser._line_bytes(line, min_len=end)
            s = raw[start:end].decode('gbk', errors='replace').strip()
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
