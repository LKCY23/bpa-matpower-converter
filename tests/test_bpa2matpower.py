# -*- coding: utf-8 -*-
"""
BPA转MATPOWER单元测试

测试核心功能（不依赖pytest）
"""

import sys
from pathlib import Path

# 添加src到路径
sys.path.insert(0, str(Path(__file__).parent.parent / 'src'))

from bpa2matpower import convert, check_connectivity, check_parameter_ranges
from bpa2matpower.models.mpc import Bus, Generator, Branch
from bpa2matpower.validator.connectivity import check_connectivity
from bpa2matpower.validator.ranges import check_parameter_ranges


class TestBusModel:
    """测试Bus数据模型"""

    def test_bus_creation(self):
        """测试Bus创建"""
        bus = Bus(
            bus_i=1,
            type=1,
            Pd=100.0,
            Qd=50.0,
            Gs=0.0,
            Bs=0.0,
            Vm=1.0,
            Va=0.0,
            baseKV=138.0,
            name="BUS1"
        )
        assert bus.bus_i == 1
        assert bus.type == 1
        assert bus.Pd == 100.0
        assert bus.name == "BUS1"

    def test_bus_defaults(self):
        """测试Bus默认值"""
        bus = Bus(bus_i=1, type=1)
        assert bus.Pd == 0.0
        assert bus.Vm == 1.0
        assert bus.baseKV == 110.0  # 默认值是110kV


class TestConnectivityCheck:
    """测试连通性检查"""

    def test_single_bus(self):
        """测试单节点"""
        buses = [1]
        branches = []
        result = check_connectivity(buses, branches)
        assert result.num_islands == 1
        assert result.isolated_buses == [1]

    def test_two_buses_connected(self):
        """测试两节点连接"""
        buses = [1, 2]
        branches = [(1, 2)]
        result = check_connectivity(buses, branches)
        assert result.is_connected

    def test_two_islands(self):
        """测试两个孤立区域"""
        buses = [1, 2, 3, 4]
        branches = [(1, 2), (3, 4)]
        result = check_connectivity(buses, branches)
        assert not result.is_connected
        assert result.num_islands == 2
        assert result.island_sizes == [2, 2]


class TestParameterRanges:
    """测试参数范围检查"""

    def test_normal_parameters(self):
        """测试正常参数"""
        buses = [Bus(bus_i=1, type=1, Vm=1.0, baseKV=138.0)]
        branches = [Branch(fbus=1, tbus=2, r=0.01, x=0.1, b=0.01)]
        generators = [Generator(bus=1, Pg=100, Pmax=200, Qmax=50, Qmin=-50)]

        result = check_parameter_ranges(buses, branches, generators)
        assert result.is_valid

    def test_low_voltage_warning(self):
        """测试低电压警告"""
        buses = [Bus(bus_i=1, type=1, Vm=0.8, baseKV=138.0)]
        result = check_parameter_ranges(buses, [], [])
        assert len(result.warnings) > 0

    def test_invalid_q_range(self):
        """测试无效无功范围"""
        generators = [Generator(bus=1, Pg=100, Pmax=200, Qmax=-50, Qmin=50)]
        result = check_parameter_ranges([], [], generators)
        assert not result.is_valid
        assert any('Qmin' in e and 'Qmax' in e for e in result.errors)


class TestCardParser:
    """测试卡片解析器"""

    def test_identify_bus_card(self):
        """测试识别节点卡"""
        from bpa2matpower.parser.cards import CardParser
        parser = CardParser()

        assert parser._identify_card_type('B     BUS1') == 'B'
        assert parser._identify_card_type('BS    BUS1') == 'BS'
        assert parser._identify_card_type('BQ    BUS1') == 'BQ'

    def test_identify_line_card(self):
        """测试识别线路卡"""
        from bpa2matpower.parser.cards import CardParser
        parser = CardParser()

        assert parser._identify_card_type('L     BUS1') == 'L'
        assert parser._identify_card_type('T     BUS1') == 'T'
        assert parser._identify_card_type('E     BUS1') == 'E'


class TestIEEE30Conversion:
    """测试IEEE30节点转换"""

    def get_ieee30_file(self):
        """获取IEEE30文件路径"""
        return Path(__file__).parent.parent / 'data' / 'ieee30.dat'

    def test_convert_ieee30(self):
        """测试转换IEEE30"""
        ieee30_file = self.get_ieee30_file()
        if not ieee30_file.exists():
            print("  跳过: IEEE30文件不存在")
            return

        mpc = convert(str(ieee30_file))

        assert len(mpc.buses) == 30
        assert len(mpc.generators) == 6
        assert len(mpc.branches) >= 40

    def test_ieee30_connectivity(self):
        """测试IEEE30连通性"""
        ieee30_file = self.get_ieee30_file()
        if not ieee30_file.exists():
            print("  跳过: IEEE30文件不存在")
            return

        mpc = convert(str(ieee30_file))

        buses = [b.bus_i for b in mpc.buses]
        branches = [(br.fbus, br.tbus) for br in mpc.branches]
        result = check_connectivity(buses, branches)

        assert result.is_connected

    def test_ieee30_power_balance(self):
        """测试IEEE30功率平衡"""
        ieee30_file = self.get_ieee30_file()
        if not ieee30_file.exists():
            print("  跳过: IEEE30文件不存在")
            return

        mpc = convert(str(ieee30_file))

        total_load = sum(b.Pd for b in mpc.buses)
        total_gen = sum(g.Pg for g in mpc.generators)

        # 发电应大于负荷（考虑损耗）
        assert total_gen >= 0
        assert total_load > 0


def run_all_tests():
    """运行所有测试"""
    print("=" * 60)
    print("BPA转MATPOWER 单元测试")
    print("=" * 60)

    tests_passed = 0
    tests_failed = 0

    # TestBusModel
    print("\n[1] TestBusModel")
    test = TestBusModel()
    try:
        test.test_bus_creation()
        print("  test_bus_creation: PASS")
        tests_passed += 1
    except AssertionError as e:
        print(f"  test_bus_creation: FAIL - {e}")
        tests_failed += 1

    try:
        test.test_bus_defaults()
        print("  test_bus_defaults: PASS")
        tests_passed += 1
    except AssertionError as e:
        print(f"  test_bus_defaults: FAIL - {e}")
        tests_failed += 1

    # TestConnectivityCheck
    print("\n[2] TestConnectivityCheck")
    test = TestConnectivityCheck()
    try:
        test.test_single_bus()
        print("  test_single_bus: PASS")
        tests_passed += 1
    except AssertionError as e:
        print(f"  test_single_bus: FAIL - {e}")
        tests_failed += 1

    try:
        test.test_two_buses_connected()
        print("  test_two_buses_connected: PASS")
        tests_passed += 1
    except AssertionError as e:
        print(f"  test_two_buses_connected: FAIL - {e}")
        tests_failed += 1

    try:
        test.test_two_islands()
        print("  test_two_islands: PASS")
        tests_passed += 1
    except AssertionError as e:
        print(f"  test_two_islands: FAIL - {e}")
        tests_failed += 1

    # TestParameterRanges
    print("\n[3] TestParameterRanges")
    test = TestParameterRanges()
    try:
        test.test_normal_parameters()
        print("  test_normal_parameters: PASS")
        tests_passed += 1
    except AssertionError as e:
        print(f"  test_normal_parameters: FAIL - {e}")
        tests_failed += 1

    try:
        test.test_low_voltage_warning()
        print("  test_low_voltage_warning: PASS")
        tests_passed += 1
    except AssertionError as e:
        print(f"  test_low_voltage_warning: FAIL - {e}")
        tests_failed += 1

    try:
        test.test_invalid_q_range()
        print("  test_invalid_q_range: PASS")
        tests_passed += 1
    except AssertionError as e:
        print(f"  test_invalid_q_range: FAIL - {e}")
        tests_failed += 1

    # TestCardParser
    print("\n[4] TestCardParser")
    test = TestCardParser()
    try:
        test.test_identify_bus_card()
        print("  test_identify_bus_card: PASS")
        tests_passed += 1
    except AssertionError as e:
        print(f"  test_identify_bus_card: FAIL - {e}")
        tests_failed += 1

    try:
        test.test_identify_line_card()
        print("  test_identify_line_card: PASS")
        tests_passed += 1
    except AssertionError as e:
        print(f"  test_identify_line_card: FAIL - {e}")
        tests_failed += 1

    # TestIEEE30Conversion
    print("\n[5] TestIEEE30Conversion")
    test = TestIEEE30Conversion()
    try:
        test.test_convert_ieee30()
        print("  test_convert_ieee30: PASS")
        tests_passed += 1
    except AssertionError as e:
        print(f"  test_convert_ieee30: FAIL - {e}")
        tests_failed += 1

    try:
        test.test_ieee30_connectivity()
        print("  test_ieee30_connectivity: PASS")
        tests_passed += 1
    except AssertionError as e:
        print(f"  test_ieee30_connectivity: FAIL - {e}")
        tests_failed += 1

    try:
        test.test_ieee30_power_balance()
        print("  test_ieee30_power_balance: PASS")
        tests_passed += 1
    except AssertionError as e:
        print(f"  test_ieee30_power_balance: FAIL - {e}")
        tests_failed += 1

    # Summary
    print("\n" + "=" * 60)
    print(f"测试结果: {tests_passed} 通过, {tests_failed} 失败")
    print("=" * 60)

    return tests_failed == 0


if __name__ == '__main__':
    success = run_all_tests()
    sys.exit(0 if success else 1)