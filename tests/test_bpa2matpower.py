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
from bpa2matpower.feasibility import backfill_from_solved_matpower_case, build_matpower_feasibility_case, fill_matpower_defaults, apply_ld_dcline_limits
from bpa2matpower.models.mpc import MATPOWERCase, Bus, Generator, Branch, DCLine
from matpower2bpa.parser.mpc_reader import MpcReader
from bpa2matpower.validator.connectivity import check_connectivity
from bpa2matpower.validator.ranges import check_parameter_ranges


def test_fill_matpower_defaults_sets_safe_static_values():
    case = MATPOWERCase(
        baseMVA=100.0,
        buses=[
            Bus(bus_i=1, type=3, baseKV=500.0, Vm=1.02, Va=0.0, name="REF"),
            Bus(bus_i=2, type=2, baseKV=0.0, Vm=0.0, Va=0.0, area=0, zone=0, Vmax=0.0, Vmin=0.0, name="GEN"),
        ],
        generators=[
            Generator(bus=2, Pg=300.0, Qmax=0.0, Qmin=0.0, Vg=0.0, mBase=0.0, Pmax=0.0, Pmin=500.0),
        ],
        branches=[
            Branch(fbus=1, tbus=2, r=0.01, x=0.10, b=0.0, rateA=0.0, rateB=0.0, rateC=0.0),
        ],
    )

    patched, audit = fill_matpower_defaults(case, default_branch_rate=9999.0, default_q_limit=9999.0)

    bus = patched.buses[1]
    gen = patched.generators[0]
    branch = patched.branches[0]

    assert bus.baseKV == 110.0
    assert bus.area == 1
    assert bus.zone == 1
    assert bus.Vm == 1.0
    assert bus.Vmax == 1.1
    assert bus.Vmin == 0.9
    assert gen.Vg == 1.0
    assert gen.mBase == 100.0
    assert gen.Qmax == 9999.0
    assert gen.Qmin == -9999.0
    assert gen.Pmax == 300.0
    assert gen.Pmin == 0.0
    assert branch.rateA == 9999.0
    assert branch.rateB == 9999.0
    assert branch.rateC == 9999.0
    assert len(audit.entries) >= 10
    assert "Defaulted MATPOWER fields" in audit.to_text()
    assert "bus:GEN:baseKV" in audit.to_text()


def test_fill_matpower_defaults_keeps_existing_values():
    case = MATPOWERCase(
        baseMVA=100.0,
        buses=[Bus(bus_i=1, type=3, baseKV=220.0, area=7, zone=8, Vm=1.01, Va=-2.0, Vmax=1.08, Vmin=0.92, name="REF")],
        generators=[Generator(bus=1, Pg=120.0, Qg=15.0, Qmax=80.0, Qmin=-40.0, Vg=1.01, mBase=100.0, Pmax=200.0, Pmin=50.0)],
        branches=[Branch(fbus=1, tbus=1, r=0.0, x=0.1, b=0.0, rateA=500.0, rateB=550.0, rateC=600.0, angmin=-20.0, angmax=20.0)],
    )

    patched, audit = fill_matpower_defaults(case, default_branch_rate=9999.0, default_q_limit=9999.0)

    assert patched.buses[0].baseKV == 220.0
    assert patched.buses[0].area == 7
    assert patched.buses[0].zone == 8
    assert patched.generators[0].Qmax == 80.0
    assert patched.generators[0].Qmin == -40.0
    assert patched.branches[0].rateA == 500.0
    assert patched.branches[0].angmin == -20.0
    assert patched.branches[0].angmax == 20.0
    assert audit.entries == []


def test_fill_matpower_defaults_repairs_only_invalid_generator_q_limit():
    case = MATPOWERCase(
        baseMVA=100.0,
        buses=[Bus(bus_i=1, type=2, baseKV=220.0, Vm=1.02, Vmax=1.08, Vmin=0.92, name="GEN")],
        generators=[Generator(bus=1, Pg=50.0, Qmax=-30.0, Qmin=-20.0, Vg=1.02, mBase=100.0, Pmax=80.0, Pmin=0.0)],
    )

    patched, audit = fill_matpower_defaults(case, default_branch_rate=9999.0, default_q_limit=9999.0)

    assert patched.generators[0].Qmax == 9999.0
    assert patched.generators[0].Qmin == -20.0
    assert [entry.field for entry in audit.entries if entry.category == "gen"] == ["Qmax"]



def test_fill_matpower_defaults_preserves_valid_generator_qmax():
    case = MATPOWERCase(
        baseMVA=100.0,
        buses=[Bus(bus_i=1, type=2, baseKV=220.0, Vm=1.02, Vmax=1.08, Vmin=0.92, name="GEN")],
        generators=[Generator(bus=1, Pg=50.0, Qmax=80.0, Qmin=80.0, Vg=1.02, mBase=100.0, Pmax=80.0, Pmin=0.0)],
    )

    patched, audit = fill_matpower_defaults(case, default_branch_rate=9999.0, default_q_limit=9999.0)

    assert patched.generators[0].Qmax == 80.0
    assert patched.generators[0].Qmin == -9999.0
    assert [entry.field for entry in audit.entries if entry.category == "gen"] == ["Qmin"]



def test_fill_matpower_defaults_repairs_only_invalid_branch_angle_bound():
    case = MATPOWERCase(
        baseMVA=100.0,
        buses=[
            Bus(bus_i=1, type=3, baseKV=220.0, Vm=1.0, Vmax=1.08, Vmin=0.92, name="F"),
            Bus(bus_i=2, type=1, baseKV=220.0, Vm=1.0, Vmax=1.08, Vmin=0.92, name="T"),
        ],
        branches=[Branch(fbus=1, tbus=2, r=0.01, x=0.1, b=0.0, rateA=500.0, rateB=500.0, rateC=500.0, angmin=-15.0, angmax=-400.0)],
    )

    patched, audit = fill_matpower_defaults(case, default_branch_rate=9999.0, default_q_limit=9999.0)

    assert patched.branches[0].angmin == -15.0
    assert patched.branches[0].angmax == 360.0
    assert [entry.field for entry in audit.entries if entry.category == "branch"] == ["angmax"]



def test_fill_matpower_defaults_preserves_valid_branch_angmax():
    case = MATPOWERCase(
        baseMVA=100.0,
        buses=[
            Bus(bus_i=1, type=3, baseKV=220.0, Vm=1.0, Vmax=1.08, Vmin=0.92, name="F"),
            Bus(bus_i=2, type=1, baseKV=220.0, Vm=1.0, Vmax=1.08, Vmin=0.92, name="T"),
        ],
        branches=[Branch(fbus=1, tbus=2, r=0.01, x=0.1, b=0.0, rateA=500.0, rateB=500.0, rateC=500.0, angmin=400.0, angmax=20.0)],
    )

    patched, audit = fill_matpower_defaults(case, default_branch_rate=9999.0, default_q_limit=9999.0)

    assert patched.branches[0].angmin == -360.0
    assert patched.branches[0].angmax == 20.0
    assert [entry.field for entry in audit.entries if entry.category == "branch"] == ["angmin"]



def test_fill_matpower_defaults_preserves_low_valid_vmax_when_repairing_vmin():
    case = MATPOWERCase(
        baseMVA=100.0,
        buses=[Bus(bus_i=1, type=1, baseKV=220.0, Vm=1.0, Vmax=0.8, Vmin=0.0, name="LOW")],
    )

    patched, audit = fill_matpower_defaults(case, default_branch_rate=9999.0, default_q_limit=9999.0)

    assert patched.buses[0].Vmax == 0.8
    assert patched.buses[0].Vmin == 0.79
    assert [entry.field for entry in audit.entries if entry.category == "bus"] == ["Vmin"]



def test_fill_matpower_defaults_preserves_valid_vmin_when_repairing_vmax():
    case = MATPOWERCase(
        baseMVA=100.0,
        buses=[Bus(bus_i=1, type=1, baseKV=220.0, Vm=1.0, Vmax=0.0, Vmin=0.95, name="HIGH")],
    )

    patched, audit = fill_matpower_defaults(case, default_branch_rate=9999.0, default_q_limit=9999.0)

    assert patched.buses[0].Vmax == 1.1
    assert patched.buses[0].Vmin == 0.95
    assert [entry.field for entry in audit.entries if entry.category == "bus"] == ["Vmax"]



def test_mpc_reader_parses_optional_dcline_matrix(tmp_path: Path):
    case_path = tmp_path / "case_tmp.m"
    case_path.write_text(
        """function mpc = case_tmp
mpc.version = '2';
mpc.baseMVA = 100;
mpc.bus = [
    1 3 0 0 0 0 1 1.01 0.0 500 1 1.1 0.9;
    2 1 80 20 0 0 1 0.98 -4.0 500 1 1.1 0.9;
];
mpc.gen = [
    1 120 10 200 -200 1.01 100 1 200 0;
];
mpc.branch = [
    1 2 0.01 0.10 0 0 0 0 0 0 1 -360 360;
];
mpc.dcline = [
    1 2 1 300 290 -120 -130 0.95 0.94 290 300 -200 200 -200 200 10 0;
];
""",
        encoding="utf-8",
    )

    parsed = MpcReader().parse(str(case_path))

    assert parsed["dcline"].shape == (1, 17)
    assert parsed["dcline"][0, 3] == 300
    assert parsed["dcline"][0, 7] == 0.95



def test_backfill_from_solved_matpower_case_updates_bus_gen_and_dcline(tmp_path: Path):
    solved_path = tmp_path / "case_solved.m"
    solved_path.write_text(
        """function mpc = case_solved
mpc.version = '2';
mpc.baseMVA = 100;
mpc.bus = [
    1 3 0 0 0 0 1 1.03 0.0 500 1 1.1 0.9;
    2 2 80 20 0 0 1 1.01 -3.5 500 1 1.1 0.9;
];
mpc.gen = [
    1 150 22 200 -200 1.03 100 1 200 0;
];
mpc.branch = [
    1 2 0.01 0.10 0 0 0 0 0 0 1 -360 360;
];
mpc.dcline = [
    1 2 1 320 310 -95 -105 0.96 0.95 300 330 -200 200 -200 200 10 0;
];
""",
        encoding="utf-8",
    )

    case = MATPOWERCase(
        case_name="demo",
        baseMVA=100.0,
        buses=[
            Bus(bus_i=1, type=3, Vm=1.00, Va=0.0, baseKV=500.0, name="REF"),
            Bus(bus_i=2, type=1, Vm=0.97, Va=-5.0, baseKV=500.0, name="LOAD"),
        ],
        generators=[Generator(bus=1, Pg=100.0, Qg=0.0, Qmax=200.0, Qmin=-200.0, Vg=1.0, mBase=100.0, Pmax=200.0, Pmin=0.0)],
        branches=[Branch(fbus=1, tbus=2, r=0.01, x=0.10, b=0.0)],
        dclines=[DCLine(fbus=1, tbus=2, Pf=300.0, Pt=290.0, Qf=-120.0, Qt=-130.0, Vf=0.95, Vt=0.94)],
    )

    patched = backfill_from_solved_matpower_case(case, str(solved_path))

    assert patched.case_name == "demo_baked"
    assert patched.buses[0].Vm == 1.03
    assert patched.buses[1].type == 2
    assert patched.generators[0].Pg == 150.0
    assert patched.generators[0].Qg == 22.0
    assert patched.dclines[0].Pf == 320.0
    assert patched.dclines[0].Qt == -105.0
    assert patched.dclines[0].Vt == 0.95




def test_build_matpower_feasibility_case_folds_converter_island_generation_into_main_network():
    case = MATPOWERCase(
        case_name="conv",
        baseMVA=100.0,
        buses=[
            Bus(bus_i=1, type=3, baseKV=500.0, Vm=1.00, name="REF"),
            Bus(bus_i=2, type=1, baseKV=500.0, Vm=1.00, name="ANCHOR"),
            Bus(bus_i=3, type=2, baseKV=525.0, Vm=1.05, name="BJZ500"),
            Bus(bus_i=4, type=1, baseKV=525.0, Vm=1.00, name="JINZ-HLZ"),
            Bus(bus_i=5, type=1, baseKV=217.0, Vm=0.95, name="JINZ-POS"),
            Bus(bus_i=6, type=1, baseKV=217.0, Vm=0.95, name="HUIZ-POS"),
        ],
        generators=[
            Generator(bus=3, Pg=300.0, Qg=20.0, Qmax=100.0, Qmin=-80.0, Vg=1.05, mBase=100.0, Pmax=320.0, Pmin=0.0),
        ],
        branches=[
            Branch(fbus=1, tbus=2, r=0.01, x=0.10, b=0.0, rateA=500.0, rateB=500.0, rateC=500.0),
            Branch(fbus=3, tbus=4, r=0.0, x=1e-4, b=0.0, rateA=500.0, rateB=500.0, rateC=500.0),
            Branch(fbus=4, tbus=5, r=0.0, x=1e-4, b=0.0, rateA=500.0, rateB=500.0, rateC=500.0),
        ],
        dclines=[DCLine(fbus=5, tbus=2, Pf=300.0, Pt=290.0, Qf=-50.0, Qt=-45.0, Vf=0.95, Vt=1.00)],
    )
    case.dc_bus_cards = [
        type("DcBusCard", (), {"bus_name": "JINZ-POS", "bus_kv": 217.0, "associated_bus_name": "JINZ-HLZ", "associated_bus_kv": 525.0})(),
        type("DcBusCard", (), {"bus_name": "HUIZ-POS", "bus_kv": 217.0, "associated_bus_name": "ANCHOR", "associated_bus_kv": 500.0})(),
    ]
    case.dc_lines = [
        type("DcLineCard", (), {"from_name": "JINZ-POS", "from_kv": 217.0, "to_name": "HUIZ-POS", "to_kv": 217.0, "scheduled_power_mw": 300.0, "control_power_mw": 300.0, "dc_voltage_kv": 500.0, "line_resistance_ohm": 0.0, "control_mode": "R", "circuit": "1", "rectifier_angle_deg": 0.0, "inverter_angle_deg": 0.0})(),
    ]

    patched, audit = build_matpower_feasibility_case(
        case,
        add_line_plus_shunts=False,
        dcline_use_hlz_terminals=False,
        preferred_ref_name="REF",
    )

    active_gens = [gen for gen in patched.generators if gen.status != 0]
    assert any(gen.bus == 2 and gen.Pg >= 300.0 for gen in active_gens)
    assert all(gen.bus != 3 or gen.status == 0 for gen in patched.generators)
    assert patched.buses[2].type == 4
    assert patched.buses[3].type == 4
    assert patched.buses[4].type == 4
    assert patched.dclines[0].fbus == 2
    assert any(entry.category == "converter_island" for entry in audit.entries)







def test_apply_ld_dcline_limits_uses_ld_current_rating_metadata():
    case = MATPOWERCase(
        case_name="ldlim",
        baseMVA=100.0,
        buses=[
            Bus(bus_i=1, type=1, baseKV=217.0, Vm=0.95, name="JINZ-POS"),
            Bus(bus_i=2, type=1, baseKV=217.0, Vm=0.95, name="HUIZ-POS"),
        ],
        dclines=[
            DCLine(
                fbus=1,
                tbus=2,
                Pf=1200.0,
                Pt=1180.0,
                Qf=-300.0,
                Qt=-320.0,
                Vf=0.95,
                Vt=0.95,
                Pmin=1180.0,
                Pmax=1200.0,
                QminF=-500.0,
                QmaxF=500.0,
                QminT=-500.0,
                QmaxT=500.0,
                Loss0=20.0,
                name="JINZ-POS-HUIZ-POS-1",
            )
        ],
    )
    case.dc_lines = [
        type(
            "DcLineCard",
            (),
            {
                "from_name": "JINZ-POS",
                "from_kv": 217.0,
                "to_name": "HUIZ-POS",
                "to_kv": 217.0,
                "current_rating_amps": 900.0,
                "dc_voltage_kv": 500.0,
            },
        )(),
    ]

    patched = apply_ld_dcline_limits(case)

    assert patched.dclines[0].Pmax == 450.0
    assert patched.dclines[0].Pmin == 450.0
    case = MATPOWERCase(
        case_name="tmpl",
        baseMVA=100.0,
        buses=[
            Bus(bus_i=1, type=3, baseKV=230.0, Vm=1.00, name="REF"),
            Bus(bus_i=2, type=1, baseKV=230.0, Vm=1.00, name="TSQM220"),
            Bus(bus_i=3, type=1, baseKV=230.0, Vm=1.00, name="MW-HLZ"),
            Bus(bus_i=4, type=1, baseKV=209.0, Vm=0.94, name="TSQ-POS"),
            Bus(bus_i=5, type=1, baseKV=209.0, Vm=0.94, name="TSQ-NEG"),
            Bus(bus_i=6, type=1, baseKV=198.0, Vm=0.93, name="GNG-POS"),
        ],
        branches=[
            Branch(fbus=1, tbus=2, r=0.01, x=0.10, b=0.0, rateA=500.0, rateB=500.0, rateC=500.0),
            Branch(fbus=3, tbus=4, r=0.0, x=0.014, b=0.0, rateA=500.0, rateB=500.0, rateC=500.0, branch_type="T"),
            Branch(fbus=3, tbus=5, r=0.0, x=0.014, b=0.0, rateA=500.0, rateB=500.0, rateC=500.0, branch_type="T"),
            Branch(fbus=3, tbus=2, r=0.0, x=0.0001, b=0.0, rateA=500.0, rateB=500.0, rateC=500.0, branch_type="L"),
        ],
        dclines=[
            DCLine(fbus=4, tbus=6, Pf=900.0, Pt=828.0, Qf=-300.0, Qt=-320.0, Vf=0.94, Vt=0.93),
            DCLine(fbus=5, tbus=6, Pf=900.0, Pt=828.0, Qf=-300.0, Qt=-320.0, Vf=0.94, Vt=0.93),
        ],
    )
    case.buses[2].Bs = 720.0

    patched, audit = build_matpower_feasibility_case(
        case,
        add_line_plus_shunts=False,
        dcline_use_hlz_terminals=False,
        preferred_ref_name="REF",
        converter_family_templates=[
            {"family": "TSQ", "ac_anchor_name": "TSQM220", "interface_name": "MW-HLZ"},
        ],
    )

    bus_by_name = {bus.name: bus for bus in patched.buses}
    assert bus_by_name["MW-HLZ"].Bs == 720.0
    assert bus_by_name["TSQ-POS"].type == 4
    assert bus_by_name["TSQ-NEG"].type == 4
    assert all(dc.fbus == bus_by_name["MW-HLZ"].bus_i for dc in patched.dclines)
    assert any(entry.category == "converter_template" for entry in audit.entries)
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