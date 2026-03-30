# -*- coding: utf-8 -*-
"""
连通性检查模块

检查电网拓扑连通性
"""

from typing import List, Set, Tuple
from dataclasses import dataclass


@dataclass
class ConnectivityResult:
    """连通性检查结果"""
    is_connected: bool
    num_islands: int
    island_sizes: List[int]
    isolated_buses: List[int]
    warnings: List[str]


def check_connectivity(buses: List[int], branches: List[Tuple[int, int]]) -> ConnectivityResult:
    """检查电网连通性

    使用深度优先搜索(DFS)检测连通分量。

    Args:
        buses: 节点编号列表
        branches: 支路列表，每个元素为(fbus, tbus)

    Returns:
        ConnectivityResult对象
    """
    if not buses:
        return ConnectivityResult(
            is_connected=False,
            num_islands=0,
            island_sizes=[],
            isolated_buses=[],
            warnings=["节点列表为空"]
        )

    # 构建邻接表
    adjacency: dict[int, Set[int]] = {bus: set() for bus in buses}
    for fbus, tbus in branches:
        if fbus in adjacency and tbus in adjacency:
            adjacency[fbus].add(tbus)
            adjacency[tbus].add(fbus)

    # DFS找连通分量
    visited: Set[int] = set()
    islands: List[Set[int]] = []

    for start_bus in buses:
        if start_bus in visited:
            continue

        # 新的连通分量
        island = set()
        stack = [start_bus]

        while stack:
            bus = stack.pop()
            if bus in visited:
                continue
            visited.add(bus)
            island.add(bus)

            for neighbor in adjacency.get(bus, []):
                if neighbor not in visited:
                    stack.append(neighbor)

        islands.append(island)

    # 分析结果
    num_islands = len(islands)
    is_connected = num_islands == 1
    island_sizes = sorted([len(island) for island in islands], reverse=True)

    # 找孤立节点（度为0的节点）
    isolated_buses = [bus for bus in buses if len(adjacency.get(bus, [])) == 0]

    # 生成警告
    warnings = []
    if not is_connected:
        warnings.append(f"电网存在{num_islands}个孤立区域")
        if len(island_sizes) > 1:
            warnings.append(f"最大区域{island_sizes[0]}节点，最小区域{island_sizes[-1]}节点")
    if isolated_buses:
        warnings.append(f"存在{len(isolated_buses)}个无连接节点")

    return ConnectivityResult(
        is_connected=is_connected,
        num_islands=num_islands,
        island_sizes=island_sizes,
        isolated_buses=isolated_buses,
        warnings=warnings
    )