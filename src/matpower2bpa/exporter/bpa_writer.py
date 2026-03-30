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
        """初始化

        Args:
            encoding: 输出文件编码，默认utf-8
        """
        self.encoding = encoding

    def write(self, case: BpaCase, filepath: str):
        """写入BPA格式文件

        Args:
            case: BPA算例对象
            filepath: 输出文件路径
        """
        # 确保目录存在
        os.makedirs(os.path.dirname(filepath) if os.path.dirname(filepath) else '.', exist_ok=True)

        with open(filepath, 'w', encoding=self.encoding, newline='') as f:
            # 写入文件头
            self._write_header(f, case)

            # 写入节点数据
            f.write('.节点数据\n')
            for bus in case.buses:
                f.write(self._format_bus_card(bus))
                f.write('\n')

            f.write('\n')

            # 写入支路数据
            f.write('.支路数据\n')
            for branch in case.branches:
                if branch.is_transformer:
                    f.write(self._format_transformer_card(branch))
                else:
                    f.write(self._format_line_card(branch))
                f.write('\n')

            # 写入文件尾
            f.write('\n(END)\n')

    def _write_header(self, f, case: BpaCase):
        """写入文件头"""
        f.write(f'(POWERFLOW,CASEID={case.case_id},PROJECT={case.project})\n')
        f.write(f'/MVA_BASE={case.base_mva}\\\n')
        f.write('/RPT_SORT=ZONE\\\n')
        f.write(f'/NEW_BASE,FILE={case.case_id}.BSE\\\n')
        f.write('\n')

    def _format_bus_card(self, bus: BpaBus) -> str:
        """格式化节点卡

        BPA节点卡格式（严格固定位置）：
        索引 0-5:   卡类型+空格（如 "BQ    "）
        索引 6-13:  节点名（8字符）
        索引 14-17: 电压等级+小数点（右对齐4字符，如"  6."或" 66."或"132."）
        索引 18-19: 分区（2字符）
        索引 20+:   有功负荷Pd（紧跟分区，无空格）

        原始BPA示例：
        BS    BUS1    132.01                  300.     150. -40. 1.05
        BQ    BUS2    132.0121.7 12.7         60. 40.  50.  -40. 1045
        B     BUS3    132.012.4  1.2

        关键点：
        - 电压等级字段（索引14-17）占4字符，包含小数点
        - 分区字段（索引18-19）占2字符
        - Pd从索引20开始，与分区无分隔
        """
        import re

        # 处理节点名
        original_name = bus.name.strip() if bus.name else ""

        # 检查节点名是否已包含电压等级（如"多伦变 115"或"BUS1 132"）
        # 关键：只有当数字前有空格分隔时，才认为是电压等级
        # 例如："多伦变 115" -> name="多伦变", kv=115
        # 而 "BJZ500" -> name="BJZ500", 不提取电压
        name_only = original_name
        extracted_kv = None

        # 匹配节点名末尾的数字，前面必须有空格分隔
        kv_match = re.search(r'\s+(\d{2,4})\s*$', original_name)
        if kv_match:
            name_only = original_name[:kv_match.start()].strip()
            try:
                extracted_kv = int(kv_match.group(1))
            except ValueError:
                pass

        # 节点名必须是8字符
        name = f"{name_only:<8s}"[:8]

        # 使用提取的电压等级或原始值
        # 处理电压等级：保留小数部分（如38.5kV）
        kv_val = extracted_kv if extracted_kv is not None else (bus.base_kv if hasattr(bus, 'base_kv') else bus.baseKV)

        # 判断是否需要保留小数（电压不是整数的情况，如38.5kV）
        if kv_val != int(kv_val):
            # 保留1位小数，格式如"38.5"或" 6.6"
            kv_field = f"{kv_val:5.1f}"[-4:]  # 取最后4字符，如"38.5"或" 6.6"
        else:
            # 整数电压，格式如"  6."或" 66."或"132."
            kv_int_val = int(kv_val)
            kv_field = f"{kv_int_val:>3d}."  # 如"  6.", " 66.", "132."

        # 分区（索引18-19，2字符）
        zone_str = f"{bus.zone}"

        # 格式化Pd/Qd，紧凑格式
        def format_load_compact(val):
            """紧凑格式：无前导空格，正数直接写，负数带负号"""
            if val == 0:
                return ""
            elif val < 0:
                return f"{val:.1f}"
            else:
                return f"{val:.1f}"

        pd_str = format_load_compact(bus.pd)
        qd_str = format_load_compact(bus.qd)

        if bus.bus_type == 'BS':
            # 平衡节点卡 - 需要发电机参数
            pg_str = format_load_compact(bus.pg) if bus.pg != 0 else ""
            pmax_str = format_load_compact(bus.pmax) if bus.pmax != 9999 else ""
            qmax_str = format_load_compact(bus.qmax) if bus.qmax != 9999 else ""
            qmin_str = format_load_compact(bus.qmin) if bus.qmin != -9999 else ""
            # BS卡格式：节点标识 + 分区 + 空格 + 负荷 + 发电机参数 + 电压设定
            return (f'BS    {name}{kv_field}{zone_str} {pd_str} {qd_str}                  '
                    f'{pmax_str} {pg_str}  {qmax_str} {qmin_str} {bus.vset:5.2f}  ')

        elif bus.bus_type == 'BQ':
            # PV节点卡 - 需要发电机参数
            pg_str = format_load_compact(bus.pg) if bus.pg != 0 else ""
            pmax_str = format_load_compact(bus.pmax) if bus.pmax != 9999 else ""
            qmax_str = format_load_compact(bus.qmax) if bus.qmax != 9999 else ""
            qmin_str = format_load_compact(bus.qmin) if bus.qmin != -9999 else ""
            # BQ卡格式：节点标识 + 分区 + 空格 + 负荷 + 发电机参数
            return (f'BQ    {name}{kv_field}{zone_str} {pd_str} {qd_str}          '
                    f'{pmax_str} {pg_str}  {qmax_str} {qmin_str} {bus.vset:5.2f}    ')

        else:
            # PQ节点卡 (B卡) - 只有负荷
            # 格式：节点标识 + 分区 + 空格 + 负荷
            return (f'B     {name}{kv_field}{zone_str} {pd_str} {qd_str}                              ')

    def _format_line_card(self, branch: BpaBranch) -> str:
        """格式化线路卡 (L卡)

        BPA L卡格式（紧凑格式，无R/X标记）：
        L <送端节点名> <送端电压> <受端节点名> <受端电压> <回路号> <R> <X> <B>

        原始BPA示例：
        L     BUS1    132. BUS2    132.1     2.0384 .115        .0132
        L     BUS1    132. BUS2    132.2     2.0384 .115        .0132
        """
        import re

        # BPA存储B/2，MATPOWER存储全线B
        b_half = branch.b / 2.0

        # 获取电压等级（兼容不同属性名）
        from_kv_val = branch.from_kv if hasattr(branch, 'from_kv') else branch.from_kv
        to_kv_val = branch.to_kv if hasattr(branch, 'to_kv') else branch.to_kv

        # 处理节点名（可能包含电压等级）
        def extract_name_and_kv(name, default_kv):
            """从节点名中提取名称和电压等级"""
            name = name.strip() if name else ""
            kv_match = re.search(r'\s+(\d{1,4})\s*$', name)
            if kv_match:
                name_only = name[:kv_match.start()].strip()
                kv = int(kv_match.group(1))
                return name_only, kv
            return name, int(default_kv)

        from_name, from_kv = extract_name_and_kv(branch.from_bus, from_kv_val)
        to_name, to_kv = extract_name_and_kv(branch.to_bus, to_kv_val)

        # 节点名必须是8字符
        from_bus = f"{from_name:<8s}"[:8]
        to_bus = f"{to_name:<8s}"[:8]

        # 电压格式化为整数加点
        from_kv_str = f"{from_kv}."
        to_kv_str = f"{to_kv}."

        # R和X格式：BPA用较紧凑的格式，如" .0384"或"2.0384"
        # B值存储B/2
        return f'L     {from_bus}{from_kv_str:<4s} {to_bus}{to_kv_str:<4s}0    {branch.r:8.4f}{branch.x:8.4f}        {b_half:8.4f}'

    def _format_transformer_card(self, branch: BpaBranch) -> str:
        """格式化变压器卡 (T卡)

        BPA T卡格式与L卡类似，但有额外的变比信息
        """
        import re

        # 获取电压等级（兼容不同属性名）
        from_kv_val = branch.from_kv if hasattr(branch, 'from_kv') else branch.from_kv
        to_kv_val = branch.to_kv if hasattr(branch, 'to_kv') else branch.to_kv

        # 处理节点名（可能包含电压等级）
        def extract_name_and_kv(name, default_kv):
            """从节点名中提取名称和电压等级"""
            name = name.strip() if name else ""
            kv_match = re.search(r'\s+(\d{1,4})\s*$', name)
            if kv_match:
                name_only = name[:kv_match.start()].strip()
                kv = int(kv_match.group(1))
                return name_only, kv
            return name, int(default_kv)

        from_name, from_kv = extract_name_and_kv(branch.from_bus, from_kv_val)
        to_name, to_kv = extract_name_and_kv(branch.to_bus, to_kv_val)

        # 节点名必须是8字符
        from_bus = f"{from_name:<8s}"[:8]
        to_bus = f"{to_name:<8s}"[:8]

        from_kv_str = f"{from_kv}."
        to_kv_str = f"{to_kv}."

        return f'T     {from_bus}{from_kv_str:<4s} {to_bus}{to_kv_str:<4s}0    {branch.r:8.4f}{branch.x:8.4f}        {from_kv:5.0f}. {to_kv:5.0f}.'


def write_bpa(case: BpaCase, filepath: str, encoding: str = 'utf-8'):
    """写入BPA格式文件的便捷函数

    Args:
        case: BPA算例对象
        filepath: 输出文件路径
        encoding: 文件编码
    """
    writer = BpaWriter(encoding=encoding)
    writer.write(case, filepath)