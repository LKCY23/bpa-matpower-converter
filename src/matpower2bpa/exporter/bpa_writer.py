"""
BPA format file writer.

Generates BPA (PSD-BPA) format data files from BpaCase objects.
"""

from typing import Optional
import os

from ..models.bpa_case import BpaCase, BpaBus, BpaBranch


class BpaWriter:
    """BPA格式文件生成器

    将BpaCase对象写入BPA格式的.dat文件
    """

    def __init__(self, encoding: str = 'utf-8'):
        self.encoding = encoding

    def write(self, case: BpaCase, filepath: str):
        os.makedirs(os.path.dirname(filepath) if os.path.dirname(filepath) else '.', exist_ok=True)

        with open(filepath, 'w', encoding=self.encoding, newline='') as f:
            self._write_header(f, case)

            f.write('.节点数据\n')
            for bus in case.buses:
                f.write(self._format_bus_card(bus))
                f.write('\n')

            f.write('\n')

            f.write('.支路数据\n')
            # BPA requires branches sorted by (from_bus, to_bus) for contiguity
            sorted_branches = sorted(case.branches, key=lambda b: (b.from_bus, b.to_bus))
            circuit = {}
            seen = set()
            for branch in sorted_branches:
                # Dedup: skip identical branches (same buses + same r/x/b)
                dedup_key = (branch.from_bus, branch.to_bus, round(branch.r, 5),
                             round(branch.x, 5), round(branch.b, 5))
                if dedup_key in seen:
                    continue
                seen.add(dedup_key)

                key = tuple(sorted((branch.from_bus, branch.to_bus)))
                ckt = circuit.get(key, 0)
                circuit[key] = ckt + 1
                if branch.is_transformer:
                    f.write(self._format_transformer_card(branch, str(ckt) if ckt < 10 else chr(ord('A') + ckt - 10)))
                else:
                    f.write(self._format_line_card(branch, str(ckt) if ckt < 10 else chr(ord('A') + ckt - 10)))
                f.write('\n')

            f.write('\n/SOLUTION\\\n')
            f.write('>LIMITS,DEL_ANG=999,DEL_VOLT=999<\n')
            f.write('>SOL_ITER,DECOUPLED=2,CURRENT=100,NEWTON=0<\n')
            f.write('>AI_CONTROL=CON<\n')
            f.write('>LTC=ON<\n')
            f.write('(END)\n')

    def _write_header(self, f, case: BpaCase):
        """PSD-BPA 6.006 header format."""
        f.write(f'(POWERFLOW,CASEID={case.case_id},PROJECT={case.project})\n')
        f.write(f'/MVA_BASE={case.base_mva:.1f}\\\n')
        f.write(f'/NEW_BASE,FILE={case.case_id}.BSE\\\n')
        f.write(f'/PF_MAP,FILE={case.case_id}.MAP\\\n')
        f.write('/RPT_SORT=ZONE\\\n')
        f.write('/P_OUTPUT_LIST,FULL\\\n')
        f.write('/P_ANALYSIS_RPT,LEVEL=4,FULL\\\n')
        f.write('/LINE_LOSS\\\n')
        f.write('/TRANSFORMER_LOSS\\\n')
        f.write('/OVERLOAD_RPT,TX=50.0,LINE=50.0\\\n')
        f.write('\n')

    def _format_bus_card(self, bus: BpaBus) -> str:
        """PSD-BPA 6.006 节点卡 - 手册4.3.1标准80列固定格式

        Col 1:   'B'
        Col 2:   子型: ' '=PQ, 'Q'=PV(Q限), 'S'=Vθ(Slack), 'L'=BL(改进牛顿临时Vθ)
        Col 3:   修改码(留空)
        Col 4-6: 所有者(留空)
        Col 7-14:  节点名 A8 左对齐
        Col 15-18: 基准电压 F4.0
        Col 19-20: 分区 A2
        Col 21-25: Pd F5.0 MW
        Col 26-30: Qd F5.0 MVAr
        Col 31-34: Gs F4.0 MW
        Col 35-38: Bs F4.0 MVAr
        Col 39-42: Pmax F4.0 MW (仅BQ/BS, ≤9999)
        Col 43-47: Pgen F5.0 MW (仅BQ/BS, ≤99999)
        Col 48-52: Qmax F5.0 MVAr (仅BQ/BS)
        Col 53-57: Qmin F5.0 MVAr (仅BQ/BS; B卡必填0)
        Col 58-61: Vset/Vmax F4.3 pu (BS/BQ=Vset, B=Vmax)
        Col 62-65: Vmin/Angle F4.3/F4.1 (BS=相角°, B/BQ=Vmin)
        Col 66-80: 留空
        """
        import re

        # --- 节点头: name(7-14) + kV(15-18) + zone(19-20), 紧密拼接 ---
        original_name = bus.name.strip() if bus.name else ""
        name_only = original_name
        extracted_kv = None
        kv_match = re.search(r'\s+(\d{2,4})\s*$', original_name)
        if kv_match:
            name_only = original_name[:kv_match.start()].strip()
            try:
                extracted_kv = int(kv_match.group(1))
            except ValueError:
                pass

        name = f"{name_only[:8]:<8s}"  # A8, 左对齐, 不足8字符右侧空格补

        kv_val = extracted_kv if extracted_kv is not None else (
            bus.base_kv if hasattr(bus, 'base_kv') else bus.baseKV)
        rounded_1dp = round(kv_val * 10) / 10
        int_kv = int(round(rounded_1dp))
        if abs(rounded_1dp - int_kv) < 0.05:
            kv_str = f"{int_kv}."
        else:
            kv_str = f"{rounded_1dp:.1f}"
        kv_str = kv_str.rjust(4)[:4]  # F4.0, 右对齐

        raw_zone = f"{bus.zone}"
        zone_str = "XX" if (raw_zone and (raw_zone[0].isdigit() or raw_zone[-1].isdigit())) else raw_zone[:2]
        zone_str = f"{zone_str:<2s}"[:2]

        header = f"{name}{kv_str}{zone_str}"  # col 7-20

        # --- 子型 (col 2) ---
        if bus.bus_type == 'BS':
            subtype = 'S'
        elif bus.bus_type == 'BQ':
            subtype = 'Q'
        elif bus.bus_type == 'BL':
            subtype = 'L'
        else:
            subtype = ' '

        # --- 辅助格式化函数 ---
        def f50(val, w=5):
            """F5.0: 右对齐, 无小数点, 四舍五入, 最大99999"""
            v = max(0, min(int(round(val)), 10**w - 1))
            s = str(v)
            return s.rjust(w)

        def f40(val):
            """F4.0: 右对齐, 无小数点, 四舍五入, 最大9999"""
            v = max(0, min(int(round(val)), 9999))
            return str(v).rjust(4)

        def f43(val):
            """F4.3: 4字符, 隐式小数点, 右对齐. 例: 1.009→1009, 0.950→0950"""
            v = max(0.0, min(float(val), 9.999))
            n = int(round(v * 1000))
            return str(n).rjust(4)[:4]

        def f41_angle(val):
            """F4.1: 4字符, 隐式小数点, 右对齐. 用于BS相角. 例: 0.0→   0, -5.0→ -50"""
            n = int(round(float(val) * 10))
            return str(n).rjust(4)[:4]

        # --- 公共值 ---
        pd = bus.pd if bus.pd else 0
        qd = bus.qd if bus.qd else 0
        gs = bus.gs if bus.gs else 0
        bs = bus.bs if bus.bs else 0

        if bus.bus_type == 'B':
            # --- B 卡 (PQ) ---
            data = (f"{f50(pd)}{f50(qd)}"         # col 21-30
                    f"{f40(gs)}{f40(bs)}"          # col 31-38
                    f"{' ' * 14}"                  # col 39-52: 无发电机数据
                    f"{'    0'}"                   # col 53-57: Qmin=0 (B卡必须填0)
                    f"{f43(1.05)}"                 # col 58-61: Vmax
                    f"{f43(0.95)}"                 # col 62-65: Vmin
                    f"{' ' * 15}")                 # col 66-80

        elif bus.bus_type == 'BS':
            # --- BS 卡 (Vθ 平衡节点) ---
            pmax = min(round(bus.pmax) if bus.pmax else 0, 9999)
            pg   = max(0, min(round(bus.pg) if bus.pg else 0, 99999))
            qmax = max(0, min(round(bus.qmax) if bus.qmax else 9999, 99999))
            qmin = max(-9999, min(round(bus.qmin) if bus.qmin else -9999, 99999))
            # 允许负Qmin
            qmin_str = str(int(qmin)).rjust(5)
            vset = float(bus.vset) if bus.vset else 1.0
            data = (f"{' ' * 18}"                  # col 21-38: 无负荷
                    f"{f40(pmax)}{f50(pg)}"        # col 39-47
                    f"{f50(qmax)}{qmin_str}"       # col 48-57
                    f"{f43(vset)}"                 # col 58-61: Vset
                    f"{f41_angle(0.0)}"             # col 62-65: 相角=0°
                    f"{' ' * 15}")                 # col 66-80

        else:  # BQ or BL
            # --- BQ 卡 (PV, Q限制) / BL 卡 (改进牛顿临时Vθ→BQ) ---
            pmax = min(round(bus.pmax) if bus.pmax else 0, 9999)
            pg   = max(0, min(round(bus.pg) if bus.pg else 0, 99999))
            qmax = max(0, min(round(bus.qmax) if bus.qmax else 9999, 99999))
            qmin = max(-9999, min(round(bus.qmin) if bus.qmin else -9999, 99999))
            qmin_str = str(int(qmin)).rjust(5)
            vset = float(bus.vset) if bus.vset else 1.0
            data = (f"{f50(pd)}{f50(qd)}"          # col 21-30
                    f"{f40(gs)}{f40(bs)}"          # col 31-38
                    f"{f40(pmax)}{f50(pg)}"        # col 39-47
                    f"{f50(qmax)}{qmin_str}"       # col 48-57
                    f"{f43(vset)}"                 # col 58-61: Vset
                    f"{f43(0.95)}"                 # col 62-65: Vmin
                    f"{' ' * 15}")                 # col 66-80

        # col1='B', col2=subtype, col3-6=空白
        return f"B{subtype}    {header}{data}"

    def _format_line_card(self, branch: BpaBranch, ckt: str = "0") -> str:
        """PSD-BPA 6.006 L卡 - 手册4.4.1标准80列格式

        Col 1: 'L', Col 2: ' ', Col 3: 修改码(空), Col 4-6: 所有者(空)
        Col 7-14:  name1 A8, Col 15-18: kV1 F4.0
        Col 19:    测点标记(空=程序判断)
        Col 20-27: name2 A8, Col 28-31: kV2 F4.0
        Col 32:    回路号 A1
        Col 33:    空, Col 34-37: 额定电流 F4.0(空), Col 38: 并联数 I1(空)
        Col 39-44: R F6.5, Col 45-50: X F6.5
        Col 51-56: G/2 F6.5, Col 57-62: B/2 F6.5
        Col 63-80: 长度/说明/日期(空)
        """
        import re

        b_half = branch.b / 2.0

        from_kv_val = branch.from_kv if hasattr(branch, 'from_kv') else branch.from_kv
        to_kv_val = branch.to_kv if hasattr(branch, 'to_kv') else branch.to_kv

        def extract_name_and_kv(name, default_kv):
            name = name.strip() if name else ""
            kv_match = re.search(r'\s+(\d{1,4})\s*$', name)
            if kv_match:
                name_only = name[:kv_match.start()].strip()
                kv = float(kv_match.group(1))
                return name_only, kv
            return name, float(default_kv)

        from_name, from_kv = extract_name_and_kv(branch.from_bus, from_kv_val)
        to_name, to_kv = extract_name_and_kv(branch.to_bus, to_kv_val)

        from_bus = f"{from_name:<8s}"[:8]
        to_bus = f"{to_name:<8s}"[:8]

        def fmt_kv(kv: float) -> str:
            kv_rounded = round(kv * 10) / 10
            int_kv = int(kv_rounded)
            if abs(kv_rounded - int_kv) < 0.05:
                return f"{int_kv}.".rjust(4)[:4]
            else:
                return f"{kv_rounded:.1f}".rjust(4)[:4]

        from_kv_str = fmt_kv(from_kv_val)
        to_kv_str = fmt_kv(to_kv_val)

        def fmt_f65(value: float) -> str:
            """F6.5: 6字符, 显式小数点. 负值取绝对值(BPA不支持负号)."""
            v = abs(value)
            s = f"{v:.5f}"
            if len(s) > 6 and s.startswith("0."):
                s = s[1:]
            if len(s) > 6:
                s = f"{v:.4f}"
                if s.startswith("0."):
                    s = s[1:]
            if len(s) > 6:
                s = f"{v:.3f}"
                if s.startswith("0."):
                    s = s[1:]
            return s.rjust(6)

        r_str = fmt_f65(branch.r)
        x_str = fmt_f65(branch.x)
        b_str = fmt_f65(b_half)
        g_fill = " " * 6   # G/2(51-56), next: B/2(57-62)

        # col 1-6: 'L     '
        # col 7-18: name1 + kV1
        # col 19: 测点标记(空)
        # col 20-31: name2 + kV2
        # col 32: 回路号
        # col 33-38: 额定/并联(空)
        # col 39-62: R, X, G/2, B/2
        return (f'L     {from_bus}{from_kv_str} '
                f'{to_bus}{to_kv_str}{ckt}'
                f'      {r_str}{x_str}{g_fill}{b_str}')

    def _format_transformer_card(self, branch: BpaBranch, ckt: str = "0") -> str:
        """PSD-BPA 6.006 T卡 - 手册4.4.6标准80列格式

        Col 1: 'T', Col 2: 子型(空=变压器,P=移相器), Col 3: 修改码(空), Col 4-6: 所有者(空)
        Col 7-14:  name1 A8, Col 15-18: kV1 F4.0
        Col 19:    测点标记(空)
        Col 20-27: name2 A8, Col 28-31: kV2 F4.0
        Col 32:    回路号 A1
        Col 33:    空, Col 34-37: 额定容量 F4.0(空), Col 38: 并联台数 I1(空)
        Col 39-44: R F6.5, Col 45-50: X F6.5
        Col 51-56: G F6.5, Col 57-62: B F6.5
        Col 63-67: Tap1 F5.2 kV, Col 68-72: Tap2 F5.2 kV
        Col 73-80: 空/日期
        """
        import re

        from_kv_val = branch.from_kv if hasattr(branch, 'from_kv') else branch.from_kv
        to_kv_val = branch.to_kv if hasattr(branch, 'to_kv') else branch.to_kv

        def extract_name_and_kv(name, default_kv):
            name = name.strip() if name else ""
            kv_match = re.search(r'\s+(\d{1,4})\s*$', name)
            if kv_match:
                name_only = name[:kv_match.start()].strip()
                kv = float(kv_match.group(1))
                return name_only, kv
            return name, float(default_kv)

        from_name, from_kv = extract_name_and_kv(branch.from_bus, from_kv_val)
        to_name, to_kv = extract_name_and_kv(branch.to_bus, to_kv_val)

        from_bus = f"{from_name:<8s}"[:8]
        to_bus = f"{to_name:<8s}"[:8]

        def fmt_kv(kv: float) -> str:
            kv_rounded = round(kv * 10) / 10
            int_kv = int(kv_rounded)
            if abs(kv_rounded - int_kv) < 0.05:
                return f"{int_kv}.".rjust(4)[:4]
            else:
                return f"{kv_rounded:.1f}".rjust(4)[:4]

        from_kv_str = fmt_kv(from_kv_val)
        to_kv_str = fmt_kv(to_kv_val)

        def fmt_f65(value: float) -> str:
            """F6.5: 6字符, 显式小数点. 负值取绝对值."""
            v = abs(value)
            s = f"{v:.5f}"
            if len(s) > 6 and s.startswith("0."):
                s = s[1:]
            if len(s) > 6:
                s = f"{v:.4f}"
                if s.startswith("0."):
                    s = s[1:]
            if len(s) > 6:
                s = f"{v:.3f}"
                if s.startswith("0."):
                    s = s[1:]
            return s.rjust(6)

        def fmt_f52(value: float) -> str:
            """F5.2: 5字符, 显式小数点. 用于分接头kV值."""
            s = f"{value:.1f}"
            if len(s) > 5:
                s = f"{int(round(value))}."
            return s.rjust(5)

        r_str = fmt_f65(branch.r)
        x_str = fmt_f65(branch.x)
        gb_str = " " * 12  # G(51-56), B(57-62) blank
        # T卡分接头: Tap1 = tap_ratio * kV1, Tap2 = kV2 (假设tap在1侧)
        tap_ratio = branch.tap if hasattr(branch, 'tap') and branch.tap else 1.0
        tap1 = fmt_f52(tap_ratio * from_kv_val)
        tap2 = fmt_f52(to_kv_val)

        return (f'T     {from_bus}{from_kv_str} '
                f'{to_bus}{to_kv_str}{ckt}'
                f'      {r_str}{x_str}{gb_str}{tap1}{tap2}')


def write_bpa(case: BpaCase, filepath: str, encoding: str = 'utf-8'):
    writer = BpaWriter(encoding=encoding)
    writer.write(case, filepath)
