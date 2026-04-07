# -*- coding: utf-8 -*-
"""
MATPOWER格式文件输出器

将MATPOWERCase对象写入.m文件
"""

from pathlib import Path
from typing import Optional
from datetime import datetime

from ..models.mpc import MATPOWERCase


class MatpowerWriter:
    """MATPOWER格式文件写入器"""

    def __init__(self, case: MATPOWERCase):
        """
        初始化写入器

        Args:
            case: MATPOWERCase对象
        """
        self.case = case

    def write(self, filepath: str, include_bus_names: bool = True) -> None:
        """
        写入MATPOWER case文件

        Args:
            filepath: 输出文件路径
            include_bus_names: 是否包含节点名称
        """
        filepath = Path(filepath)

        with open(filepath, 'w', encoding='utf-8') as f:
            self._write_header(f)
            self._write_bus_data(f)
            self._write_gen_data(f)
            self._write_branch_data(f)
            self._write_dcline_data(f)

            if include_bus_names and self.case.bus_names:
                self._write_bus_names(f)

            self._write_gencost(f)
            self._write_footer(f)

    def _write_header(self, f) -> None:
        """写入文件头"""
        case_name = self.case.case_name or "converted"
        f.write(f"function mpc = case{case_name}\n")
        f.write(f"%CASE{case_name}    Converted from BPA format\n")
        f.write(f"%   Converted on {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"%   Bus count: {self.case.bus_count}, Gen count: {self.case.gen_count}, Branch count: {self.case.branch_count}\n")
        f.write("\n")
        f.write("%% MATPOWER Case Format : Version 2\n")
        f.write("mpc.version = '2';\n\n")
        f.write("%%-----  Power Flow Data  -----%%\n")
        f.write("%% system MVA base\n")
        f.write(f"mpc.baseMVA = {self.case.baseMVA:.1f};\n\n")

    def _write_bus_data(self, f) -> None:
        """写入节点数据"""
        f.write("%% bus data\n")
        f.write("%\tbus_i\ttype\tPd\tQd\tGs\tBs\tarea\tVm\tVa\tbaseKV\tzone\tVmax\tVmin\n")
        f.write("mpc.bus = [\n")

        for bus in self.case.buses:
            line = (
                f"\t{bus.bus_i}\t{bus.type}\t"
                f"{self._format_power(bus.Pd)}\t{self._format_power(bus.Qd)}\t"
                f"{self._format_power(bus.Gs)}\t{self._format_power(bus.Bs)}\t"
                f"{bus.area}\t"
                f"{bus.Vm:.4f}\t{bus.Va:.4f}\t"
                f"{bus.baseKV:.1f}\t{bus.zone}\t"
                f"{bus.Vmax:.4f}\t{bus.Vmin:.4f};\n"
            )
            f.write(line)

        f.write("];\n\n")

    def _write_dcline_data(self, f) -> None:
        """Write MATPOWER dcline data when available."""
        if not getattr(self.case, 'dclines', None):
            return

        f.write("%% dc line data\n")
        f.write("% Requires MATPOWER toggle_dcline(mpc, 'on') in MATLAB/Octave\n")
        f.write("%\tfbus\ttbus\tstatus\tPf\tPt\tQf\tQt\tVf\tVt\tPmin\tPmax\tQminF\tQmaxF\tQminT\tQmaxT\tLoss0\tLoss1\n")
        f.write("mpc.dcline = [\n")

        for dcline in self.case.dclines:
            line = (
                f"\t{dcline.fbus}\t{dcline.tbus}\t{dcline.br_status}\t"
                f"{self._format_power(dcline.Pf)}\t{self._format_power(dcline.Pt)}\t"
                f"{self._format_power(dcline.Qf)}\t{self._format_power(dcline.Qt)}\t"
                f"{dcline.Vf:.4f}\t{dcline.Vt:.4f}\t"
                f"{self._format_power(dcline.Pmin)}\t{self._format_power(dcline.Pmax)}\t"
                f"{self._format_power(dcline.QminF)}\t{self._format_power(dcline.QmaxF)}\t"
                f"{self._format_power(dcline.QminT)}\t{self._format_power(dcline.QmaxT)}\t"
                f"{self._format_power(dcline.Loss0)}\t{dcline.Loss1:.6f};\n"
            )
            f.write(line)

        f.write("];\n\n")

    def _write_gen_data(self, f) -> None:
        """写入发电机数据"""
        f.write("%% generator data\n")
        f.write("%\tbus\tPg\tQg\tQmax\tQmin\tVg\tmBase\tstatus\tPmax\tPmin\t")
        f.write("Pc1\tPc2\tQc1min\tQc1max\tQc2min\tQc2max\tramp_agc\tramp_10\tramp_30\tramp_q\tapf\n")
        f.write("mpc.gen = [\n")

        for gen in self.case.generators:
            line = (
                f"\t{gen.bus}\t"
                f"{self._format_power(gen.Pg)}\t{self._format_power(gen.Qg)}\t"
                f"{self._format_power(gen.Qmax)}\t{self._format_power(gen.Qmin)}\t"
                f"{gen.Vg:.4f}\t{gen.mBase:.1f}\t{gen.status}\t"
                f"{self._format_power(gen.Pmax)}\t{self._format_power(gen.Pmin)}\t"
                f"{gen.Pc1}\t{gen.Pc2}\t"
                f"{gen.Qc1min}\t{gen.Qc1max}\t{gen.Qc2min}\t{gen.Qc2max}\t"
                f"{gen.ramp_agc}\t{gen.ramp_10}\t{gen.ramp_30}\t{gen.ramp_q}\t{gen.apf};\n"
            )
            f.write(line)

        f.write("];\n\n")

    def _write_branch_data(self, f) -> None:
        """写入支路数据"""
        f.write("%% branch data\n")
        f.write("%\tfbus\ttbus\tr\tx\tb\trateA\trateB\trateC\tratio\tangle\tstatus\tangmin\tangmax\n")
        f.write("mpc.branch = [\n")

        for branch in self.case.branches:
            line = (
                f"\t{branch.fbus}\t{branch.tbus}\t"
                f"{branch.r:.6f}\t{branch.x:.6f}\t{branch.b:.6f}\t"
                f"{branch.rateA:.1f}\t{branch.rateB:.1f}\t{branch.rateC:.1f}\t"
                f"{branch.ratio:.4f}\t{branch.angle:.2f}\t{branch.status}\t"
                f"{branch.angmin:.1f}\t{branch.angmax:.1f};\n"
            )
            f.write(line)

        f.write("];\n\n")

    def _write_bus_names(self, f) -> None:
        """写入节点名称"""
        f.write("%% bus names\n")
        f.write("mpc.bus_name = {\n")

        for name in self.case.bus_names:
            # 转义单引号
            safe_name = name.replace("'", "''")
            f.write(f"\t'{safe_name}';\n")

        f.write("};\n\n")

    def _write_gencost(self, f) -> None:
        """写入发电成本数据（默认值）"""
        if not self.case.generators:
            return

        f.write("%%-----  OPF Data  -----%%\n")
        f.write("%% generator cost data\n")
        f.write("%\t1\tstartup\tshutdown\tn\tx1\ty1\t...\txn\tyn\n")
        f.write("%\t2\tstartup\tshutdown\tn\tc(n-1)\t...\tc0\n")
        f.write("mpc.gencost = [\n")

        # 为每台发电机生成默认成本（二次函数）
        for _ in self.case.generators:
            f.write("\t2\t0\t0\t3\t0.01\t20\t0;\n")

        f.write("];\n\n")

    def _write_footer(self, f) -> None:
        """写入文件尾"""
        # 添加摘要注释
        summary = self.case.summary()
        f.write("%% Conversion Summary:\n")
        f.write(f"%   Total buses: {summary['bus_count']}\n")
        f.write(f"%   Total generators: {summary['gen_count']}\n")
        f.write(f"%   Total branches: {summary['branch_count']}\n")
        if 'dcline_count' in summary:
            f.write(f"%   Total dclines: {summary['dcline_count']}\n")
        f.write(f"%   Total load: {summary['total_load_MW']:.2f} MW, {summary['total_load_MVAr']:.2f} MVAr\n")
        f.write(f"%   Total generation: {summary['total_generation_MW']:.2f} MW\n")

    @staticmethod
    def _format_power(value: float) -> str:
        """格式化功率值"""
        if value == 0:
            return "0"
        elif abs(value) >= 1000:
            return f"{value:.1f}"
        elif abs(value) >= 100:
            return f"{value:.2f}"
        elif abs(value) >= 10:
            return f"{value:.3f}"
        else:
            return f"{value:.4f}"


def savecase(case: MATPOWERCase, filepath: str, include_bus_names: bool = True) -> None:
    """
    将MATPOWERCase保存为.m文件

    Args:
        case: MATPOWERCase对象
        filepath: 输出文件路径
        include_bus_names: 是否包含节点名称
    """
    writer = MatpowerWriter(case)
    writer.write(filepath, include_bus_names)
