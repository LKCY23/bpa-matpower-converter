"""
MATPOWER case file reader.

Parses MATPOWER .m files and extracts bus, generator, and branch data.
"""

import re
from typing import Dict, List, Optional, Tuple
import numpy as np


class MpcReader:
    """MATPOWER case文件读取器

    解析MATPOWER格式的.m文件，提取bus、gen、branch等数据矩阵
    """

    def __init__(self):
        self.version = '2'
        self.base_mva = 100.0
        self.bus: np.ndarray = None
        self.gen: np.ndarray = None
        self.branch: np.ndarray = None
        self.dcline: np.ndarray = None
        self.bus_name: List[str] = []
        self.case_id: str = 'CASE'
        self.metadata: Dict = {}

    def parse(self, filepath: str) -> dict:
        """解析MATPOWER case文件

        Args:
            filepath: .m文件路径

        Returns:
            包含所有数据的字典
        """
        with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
            content = f.read()

        # 提取version
        version_match = re.search(r"mpc\.version\s*=\s*['\"](\w+)['\"]", content)
        if version_match:
            self.version = version_match.group(1)

        # 提取baseMVA
        base_mva_match = re.search(r'mpc\.baseMVA\s*=\s*([\d.]+)', content)
        if base_mva_match:
            self.base_mva = float(base_mva_match.group(1))

        # 提取case名称（从函数名或CASEID）
        func_match = re.search(r'function\s+mpc\s*=\s*(\w+)', content)
        if func_match:
            case_id = func_match.group(1).replace('case', '').upper()
            # Strip leading underscore from names like 'case_ACTIVSg70k'
            self.case_id = case_id.lstrip('_')

        # 提取矩阵数据
        self.bus = self._parse_matrix(content, 'bus')
        self.gen = self._parse_matrix(content, 'gen')
        self.branch = self._parse_matrix(content, 'branch')
        self.dcline = self._parse_matrix(content, 'dcline')

        # 提取节点名称（如果有）
        bus_name_match = re.search(r"mpc\.bus_name\s*=\s*\{([\s\S]*?)\};", content)
        if bus_name_match:
            self._parse_bus_names(bus_name_match.group(1))

        return {
            'version': self.version,
            'base_mva': self.base_mva,
            'case_id': self.case_id,
            'bus': self.bus,
            'gen': self.gen,
            'branch': self.branch,
            'dcline': self.dcline,
            'bus_name': self.bus_name,
        }

    def _parse_matrix(self, content: str, name: str) -> np.ndarray:
        """提取mpc.xxx矩阵

        Args:
            content: 文件内容
            name: 矩阵名称 (bus/gen/branch)

        Returns:
            numpy数组
        """
        # 匹配 mpc.name = [ ... ];
        pattern = rf'mpc\.{name}\s*=\s*\[([\s\S]*?)\];'
        match = re.search(pattern, content)

        if not match:
            return np.array([])

        matrix_str = match.group(1)

        # 解析矩阵数据
        rows = []
        for line in matrix_str.strip().split('\n'):
            line = line.strip()
            if not line or line.startswith('%'):
                continue

            # 移除行末注释
            if '%' in line:
                line = line.split('%')[0]

            # 移除行末分号
            line = line.replace(';', '').strip()

            if not line:
                continue

            # 解析数值
            try:
                values = [float(x) for x in line.split()]
                if values:
                    rows.append(values)
            except ValueError:
                continue

        if not rows:
            return np.array([])

        # 确定最大列数
        max_cols = max(len(row) for row in rows)

        # 填充缺失列
        for row in rows:
            while len(row) < max_cols:
                row.append(0.0)

        return np.array(rows)

    def _parse_bus_names(self, content: str):
        """解析节点名称列表"""
        self.bus_name = []
        for line in content.strip().split('\n'):
            line = line.strip()
            if not line or line.startswith('%'):
                continue

            # 提取引号内的名称
            matches = re.findall(r"'([^']*)'", line)
            if matches:
                self.bus_name.append(matches[0])

    def get_bus_data(self) -> Dict[int, dict]:
        """获取节点数据字典

        Returns:
            以节点编号为key的数据字典
        """
        if self.bus is None or len(self.bus) == 0:
            return {}

        result = {}
        for row in self.bus:
            bus_i = int(row[0])
            result[bus_i] = {
                'bus_i': bus_i,
                'type': int(row[1]),
                'pd': row[2],
                'qd': row[3],
                'gs': row[4],
                'bs': row[5],
                'area': int(row[6]) if len(row) > 6 else 1,
                'vm': row[7] if len(row) > 7 else 1.0,
                'va': row[8] if len(row) > 8 else 0.0,
                'base_kv': row[9] if len(row) > 9 else 138.0,
                'zone': int(row[10]) if len(row) > 10 else 1,
                'vmax': row[11] if len(row) > 11 else 1.1,
                'vmin': row[12] if len(row) > 12 else 0.9,
            }
        return result

    def get_gen_data(self) -> Dict[int, dict]:
        """获取发电机数据字典

        Returns:
            以节点编号为key的数据字典
        """
        if self.gen is None or len(self.gen) == 0:
            return {}

        result = {}
        for row in self.gen:
            bus_i = int(row[0])
            pg = row[1]
            qg = row[2]
            qmax = row[3] if len(row) > 3 else 9999.0
            qmin = row[4] if len(row) > 4 else -9999.0
            vg = row[5] if len(row) > 5 else 1.0
            mbase = row[6] if len(row) > 6 else 100.0
            status = int(row[7]) if len(row) > 7 else 1
            pmax = row[8] if len(row) > 8 else 999.0
            pmin = row[9] if len(row) > 9 else 0.0

            if status <= 0:
                continue

            if bus_i in result:
                prev = result[bus_i]
                result[bus_i] = {
                    'bus_i': bus_i,
                    'pg': prev['pg'] + pg,
                    'qg': prev['qg'] + qg,
                    'qmax': prev['qmax'] + qmax,
                    'qmin': prev['qmin'] + qmin,
                    'vg': prev['vg'] if prev['pmax'] >= pmax else vg,
                    'mbase': prev['mbase'],
                    'status': 1,
                    'pmax': prev['pmax'] + pmax,
                    'pmin': prev['pmin'] + pmin,
                }
            else:
                result[bus_i] = {
                    'bus_i': bus_i,
                    'pg': pg,
                    'qg': qg,
                    'qmax': qmax,
                    'qmin': qmin,
                    'vg': vg,
                    'mbase': mbase,
                    'status': 1,
                    'pmax': pmax,
                    'pmin': pmin,
                }
        return result

    def get_branch_data(self) -> List[dict]:
        """获取支路数据列表

        Returns:
            支路数据字典列表
        """
        if self.branch is None or len(self.branch) == 0:
            return []

        result = []
        for i, row in enumerate(self.branch):
            result.append({
                'fbus': int(row[0]),
                'tbus': int(row[1]),
                'r': row[2],
                'x': row[3],
                'b': row[4],
                'rate_a': row[5] if len(row) > 5 else 0.0,
                'rate_b': row[6] if len(row) > 6 else 0.0,
                'rate_c': row[7] if len(row) > 7 else 0.0,
                'tap': row[8] if len(row) > 8 else 1.0,
                'shift': row[9] if len(row) > 9 else 0.0,
                'status': int(row[10]) if len(row) > 10 else 1,
                'angmin': row[11] if len(row) > 11 else -360.0,
                'angmax': row[12] if len(row) > 12 else 360.0,
            })
        return result


def read_mpc(filepath: str) -> dict:
    """读取MATPOWER case文件的便捷函数

    Args:
        filepath: .m文件路径

    Returns:
        包含所有数据的字典
    """
    reader = MpcReader()
    return reader.parse(filepath)