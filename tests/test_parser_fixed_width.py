# -*- coding: utf-8 -*-
"""
Regression tests for fixed-width BPA parsing.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / 'src'))

from bpa2matpower.dc_heuristic import (
    _dc_family,
    apply_bd_converter_losses,
    apply_bd_dcline_limits,
    apply_dc_ac_heuristic,
    build_matpower_ready_case,
    enforce_single_ref,
    apply_line_plus_shunt_heuristic,
    apply_matpower_dcline_heuristic,
)
from bpa2matpower.converter_transformer import (
    apply_converter_transformer_tap_positions,
    collect_converter_transformers,
    converter_family,
    fold_station_link_buses,
)
from bpa2matpower.exporter.matpower_writer import savecase
from bpa2matpower.parser.cards import CardParser


def test_b_card_shunt_only_field_is_not_treated_as_pd():
    parser = CardParser()

    line = 'B  NF XR-HLZ  525.N4              1400                   1006    '
    bus = parser._parse_bus_card(line)

    assert bus is not None
    assert bus.name == 'XR-HLZ'
    assert bus.Pd == 0.0
    assert bus.Qd == 0.0
    assert bus.Gs == 0.0
    assert bus.Bs == 1400.0
    assert abs(bus.Vm - 1.006) < 1e-9


def test_bd_card_dc_parameters_are_not_treated_as_shunt():
    parser = CardParser()

    line = 'BD NF BA-NEG  199.N2    2 270.   5. 140. 100.3100.BA-HLZ   525'
    bus = parser._parse_bus_card(line)

    assert bus is not None
    assert bus.name == 'BA-NEG'
    assert bus.Pd == 0.0
    assert bus.Qd == 0.0
    assert bus.Gs == 0.0
    assert bus.Bs == 0.0
    assert bus.Vm == 1.0
    assert len(parser.dc_bus_cards) == 1
    assert parser.dc_bus_cards[0].associated_bus_name == 'BA-HLZ'
    assert parser.dc_bus_cards[0].associated_bus_kv == 525.0
    assert parser.dc_bus_cards[0].bridge_count == 2
    assert parser.dc_bus_cards[0].smoothing_reactor_mh == 270.0
    assert parser.dc_bus_cards[0].rectifier_oper_min_deg == 5.0
    assert parser.dc_bus_cards[0].inverter_oper_stop_deg == 140.0
    assert parser.dc_bus_cards[0].valve_drop_volts == 100.0
    assert parser.dc_bus_cards[0].bridge_current_rating_amps == 3100.0


def test_bd_card_parses_attached_hlz_name_without_space():
    parser = CardParser()

    line = 'BD    XLD1-POS210.ZT    2 200.   5. 120. 100.3200.YN04-HLZ525.'
    bus = parser._parse_bus_card(line)

    assert bus is not None
    assert len(parser.dc_bus_cards) == 1
    assert parser.dc_bus_cards[0].associated_bus_name == 'YN04-HLZ'
    assert parser.dc_bus_cards[0].associated_bus_kv == 525.0


def test_pz_modification_only_applies_to_matching_zone():
    parser = CardParser()

    parser._parse_bus_card('B     BUSGZ   132.GZ100. 50.                                              ')
    parser._parse_bus_card('B     BUSSZ   132.SZ200. 80.                                              ')

    parser._parse_modify_card('PZ GZ    0.90  0.80  1.00  1.00')
    parser._apply_modifications()

    bus_gz, bus_sz = parser.buses
    assert bus_gz.Pd == 90.0
    assert bus_gz.Qd == 40.0
    assert bus_sz.Pd == 200.0
    assert bus_sz.Qd == 80.0


def test_chinese_bus_card_parses_base_kv_from_gbk_columns():
    parser = CardParser()

    line = bytes(r'B  yn \u5357\u7a91L   10.5KM19.  2.', 'ascii').decode('unicode_escape')
    bus = parser._parse_bus_card(line)

    assert bus is not None
    assert bus.name == '南窑L'
    assert bus.baseKV == 10.5
    assert bus.Pd == 19.0
    assert bus.Qd == 2.0


def test_chinese_line_card_parses_endpoints_from_gbk_columns():
    parser = CardParser()

    bus1_line = bytes(r'B  yn \u5b98\u592a\u516dTY 115KM', 'ascii').decode('unicode_escape')
    bus2_line = bytes(r'B  yn \u592a\u5bb6\u5730BY115.KM', 'ascii').decode('unicode_escape')
    line = bytes(
        r'L  yn \u5b98\u592a\u516dTY 115 \u592a\u5bb6\u5730BY 115  555  .00124.00186      .00128',
        'ascii',
    ).decode('unicode_escape')

    parser._parse_bus_card(bus1_line)
    parser._parse_bus_card(bus2_line)
    branch = parser._parse_line_card(line)

    assert branch is not None
    assert branch.fbus != branch.tbus
    assert branch.name.startswith('官太六TY-太家地BY')


def test_pv_bus_without_generator_is_downgraded_to_pq():
    parser = CardParser()

    line = 'BE    TESTBUS 500.ZZ                                     1060  '
    mpc = parser.parse_all([line])

    assert len(mpc.buses) == 1
    assert mpc.buses[0].type == 1


def test_ld_card_is_preserved_as_metadata_without_mutating_ac_injection():
    parser = CardParser()
    lines = [
        'B     SEND    230.ZZ',
        'B     RECV    220.ZZ',
        'LD ZZ SEND    230.1RECV    220.  1800 22.16            R900.  500. 15. 18. 960',
    ]

    mpc = parser.parse_all(lines)

    assert len(mpc.buses) == 2
    assert sum(bus.Pd for bus in mpc.buses) == 0.0
    assert sum(gen.Pg for gen in mpc.generators) == 0.0
    assert len(mpc.dc_lines) == 1
    assert mpc.dc_lines[0].scheduled_power_mw == 1800.0
    assert mpc.dc_lines[0].current_rating_amps == 1800.0
    assert mpc.dc_lines[0].line_resistance_ohm == 22.16
    assert mpc.dc_lines[0].line_inductance_mh == 0.0
    assert mpc.dc_lines[0].line_capacitance_uf == 0.0
    assert mpc.dc_lines[0].control_mode == 'R'
    assert mpc.dc_lines[0].control_power_mw == 900.0
    assert mpc.dc_lines[0].dc_voltage_kv == 500.0
    assert mpc.dc_lines[0].miles == 960.0


def test_r_card_is_preserved_as_metadata():
    parser = CardParser()
    lines = [
        'B     HUIZ-HLZ525.SX',
        'BD    HUIZ-POS217.SX    2 200.   5. 140. 100.3000.HUIZ-HLZ 525',
        'R     HUIZ-HLZ525.1HUIZ-POS217.  HUIZ-POS217.6037549875',
    ]

    mpc = parser.parse_all(lines)

    assert len(mpc.r_cards) == 1
    assert mpc.r_cards[0].from_name == 'HUIZ-HLZ'
    assert mpc.r_cards[0].to_name == 'HUIZ-POS'
    assert mpc.r_cards[0].max_tap_kv == 603.75
    assert mpc.r_cards[0].min_tap_kv == 498.75
    assert mpc.r_cards[0].num_taps == 0
    assert mpc.r_cards[0].primary_value == 603.75
    assert mpc.r_cards[0].secondary_value == 498.75


def test_r_card_parses_split_fixed_values():
    parser = CardParser()
    lines = [
        'B     MW-HLZ  230.N6',
        'BD    TSQ_POS 209.N6    2 150.   5. 140. 274.1800.MW-HLZ  230.',
        'R     MW-HLZ  230.1TSQ_POS 209.  TSQ_POS 209.266.8216.223',
    ]
    mpc = parser.parse_all(lines)

    assert len(mpc.r_cards) == 1
    assert mpc.r_cards[0].max_tap_kv == 266.8
    assert mpc.r_cards[0].min_tap_kv == 216.2
    assert mpc.r_cards[0].num_taps == 23
    assert mpc.r_cards[0].primary_value == 266.8
    assert abs(mpc.r_cards[0].secondary_value - 216.2) < 1e-9


def test_l_plus_card_is_not_parsed_as_branch():
    parser = CardParser()
    lines = [
        'B     BUSA    500.ZZ',
        'B     BUSB    500.ZZ',
        'L     BUSA    500. BUSB    500.1     0.0010.0100      .0200',
        'L+    BUSA    500. BUSB    500.1           109.',
    ]

    mpc = parser.parse_all(lines)

    assert len(mpc.branches) == 1
    assert len(mpc.line_plus_cards) == 1
    assert mpc.line_plus_cards[0].to_mvar == 109.0


def test_apply_dc_ac_heuristic_returns_patched_copy():
    parser = CardParser()
    lines = [
        'B     SEND    230.ZZ',
        'B     RECV    220.ZZ',
        'LD ZZ SEND    230.1RECV    220.  1800 22.16            R900.  500. 15. 18. 960',
    ]
    mpc = parser.parse_all(lines)

    patched = apply_dc_ac_heuristic(mpc)

    assert patched is not mpc
    assert mpc.buses[0].Pd == 0.0
    assert patched.buses[0].Pd < 0.0
    assert patched.buses[1].Pd > 0.0
    assert patched.buses[0].Qd > 0.0
    assert patched.buses[1].Qd > 0.0


def test_apply_bd_converter_losses_adds_valve_drop_loss_to_converter_buses():
    parser = CardParser()
    lines = [
        'B     SENDHLZ 500.ZZ',
        'B     RECVHLZ 500.ZZ',
        'BD    SEND    230.ZZ    2 200.   5. 140. 100.3000.SENDHLZ 500',
        'BD    RECV    220.ZZ    2 200.   5. 140. 100.3000.RECVHLZ 500',
        'LD ZZ SEND    230.1RECV    220.  1800 22.16            R900.  500. 15. 18. 960',
    ]
    mpc = parser.parse_all(lines)

    patched = apply_bd_converter_losses(mpc)

    send_bus = next(bus for bus in patched.buses if bus.name == 'SEND')
    recv_bus = next(bus for bus in patched.buses if bus.name == 'RECV')
    assert abs(send_bus.Pd - 0.36) < 1e-9
    assert abs(recv_bus.Pd - 0.36) < 1e-9


def test_apply_matpower_dcline_heuristic_returns_dcline_copy(tmp_path):
    parser = CardParser()
    lines = [
        'B     SEND    230.ZZ',
        'B     RECV    220.ZZ',
        'LD ZZ SEND    230.1RECV    220.  1800 22.16            R900.  500. 15. 18. 960',
    ]
    mpc = parser.parse_all(lines)

    patched = apply_matpower_dcline_heuristic(mpc)

    assert patched is not mpc
    assert len(patched.dclines) == 1
    assert patched.dclines[0].Pf == 900.0
    assert patched.dclines[0].Pt < patched.dclines[0].Pf
    out = tmp_path / 'case_dcline.m'
    savecase(patched, str(out))
    text = out.read_text(encoding='utf-8')
    assert 'mpc.dcline = [' in text


def test_apply_matpower_dcline_heuristic_uses_i_mode_as_receiving_end_control():
    parser = CardParser()
    lines = [
        'B     SEND    230.ZZ',
        'B     RECV    220.ZZ',
        'LD ZZ SEND    230.1RECV    220.  1800 10.00            I900.  500. 15. 17. 960',
    ]
    mpc = parser.parse_all(lines)

    patched = apply_matpower_dcline_heuristic(mpc)

    assert len(patched.dclines) == 1
    assert patched.dclines[0].Pt == 900.0
    assert patched.dclines[0].Pf > patched.dclines[0].Pt


def test_apply_bd_dcline_limits_tightens_pmax_from_current_rating():
    parser = CardParser()
    lines = [
        'B     SENDHLZ 500.ZZ',
        'B     RECVHLZ 500.ZZ',
        'BD    SEND    230.ZZ    2 200.   5. 140. 100.1800.SENDHLZ 500',
        'BD    RECV    220.ZZ    2 200.   5. 140. 100.1800.RECVHLZ 500',
        'LD ZZ SEND    230.1RECV    220.  3000 22.16            R2500. 500. 15. 18. 960',
    ]
    mpc = parser.parse_all(lines)
    dcline_case = apply_matpower_dcline_heuristic(mpc)

    patched = apply_bd_dcline_limits(dcline_case)

    assert len(patched.dclines) == 1
    assert patched.dclines[0].Pmax == 396.0


def test_apply_matpower_dcline_heuristic_uses_family_voltage_targets():
    parser = CardParser()
    lines = [
        'B     ANSH-HLZ525.ZZ                                     1.00',
        'B     ZQ-HLZ  525.ZZ                                     1.00',
        'BD ZZ ANSH-POS210.ZZ    2 270.   5. 140. 100.3100.ANSH-HLZ 525',
        'BD ZZ ZQ-POS  199.ZZ    2 270.   5. 140. 100.3100.ZQ-HLZ   525',
        'R  ZZ ANSH-HLZ525.1ANSH-POS210.  ANSH-POS210 630. 4987521',
        'R  ZZ ZQ-HLZ  525.1ZQ-POS  199.  ZQ-POS  199 630. 4856323',
        'LD ZZ ANSH-POS210.1ZQ-POS  199.  3100  10.0            R1500. 500. 15. 18. 980',
    ]
    mpc = parser.parse_all(lines)

    patched = apply_matpower_dcline_heuristic(mpc)

    assert len(patched.dclines) == 1
    assert patched.dclines[0].Vf == 0.928
    assert patched.dclines[0].Vt == 0.939
    send_bus = next(bus for bus in patched.buses if bus.name == 'ANSH-POS')
    recv_bus = next(bus for bus in patched.buses if bus.name == 'ZQ-POS')
    assert send_bus.Vm == patched.dclines[0].Vf
    assert recv_bus.Vm == patched.dclines[0].Vt


def test_apply_matpower_dcline_heuristic_can_use_hlz_terminals():
    parser = CardParser()
    lines = [
        'B     FROMHLZ 525.ZZ                                     1.00',
        'B     TOHLZ   525.ZZ                                     1.00',
        'BD ZZ FROMBUS 230.ZZ    2 150.   5. 140. 274.1800.FROMHLZ 525',
        'BD ZZ TOBUS   220.ZZ    2 150.   5. 140. 240.1800.TOHLZ   525',
        'LD ZZ FROMBUS 230.1TOBUS   220.  1800 22.16            R900.  500. 15. 18. 960',
    ]
    mpc = parser.parse_all(lines)

    patched = apply_matpower_dcline_heuristic(mpc, use_hlz_terminals=True)

    assert len(patched.dclines) == 1
    fbus_name = next(bus.name for bus in patched.buses if bus.bus_i == patched.dclines[0].fbus)
    tbus_name = next(bus.name for bus in patched.buses if bus.bus_i == patched.dclines[0].tbus)
    assert fbus_name == 'FROMHLZ'
    assert tbus_name == 'TOHLZ'


def test_apply_line_plus_shunt_heuristic_returns_patched_copy():
    parser = CardParser()
    lines = [
        'B     BUSA    500.ZZ',
        'B     BUSB    500.ZZ',
        'L+    BUSA    500. BUSB    500.1 50.       60.',
    ]
    mpc = parser.parse_all(lines)

    patched = apply_line_plus_shunt_heuristic(mpc)

    assert patched is not mpc
    assert mpc.buses[0].Bs == 0.0
    assert patched.buses[0].Bs == -50.0
    assert patched.buses[1].Bs == -60.0


def test_build_matpower_ready_case_combines_heuristics():
    parser = CardParser()
    lines = [
        'B     SEND    230.ZZ',
        'B     RECV    220.ZZ',
        'L     SEND    230. RECV    220.1     0.0000.0000      .0000',
        'L+    SEND    230. RECV    220.1 50.       60.',
        'LD ZZ SEND    230.1RECV    220.  1800 22.16            R900.  500. 15. 18. 960',
    ]
    mpc = parser.parse_all(lines)

    patched = build_matpower_ready_case(mpc, add_line_plus_shunts=True)

    assert len(patched.dclines) == 1
    assert patched.buses[0].Bs == -50.0
    assert patched.buses[1].Bs == -60.0
    assert patched.branches[0].x == 1e-4


def test_dc_family_strips_pos_neg_suffix():
    assert _dc_family('YN01-POS') == 'YN01'
    assert _dc_family('JINZ-NEG') == 'JINZ'


def test_enforce_single_ref_demotes_extra_slacks():
    parser = CardParser()
    lines = [
        'BS    SLACKA  500.ZZ                  10001000.          1.05',
        'BS    SLACKB  500.ZZ                  10001000.          1.05',
    ]
    mpc = parser.parse_all(lines)

    patched = enforce_single_ref(mpc, preferred_ref_name='SLACKA')

    types = {bus.name: bus.type for bus in patched.buses}
    assert types['SLACKA'] == 3
    assert types['SLACKB'] == 2


def test_build_matpower_ready_case_can_enforce_single_ref():
    parser = CardParser()
    lines = [
        'BS    SLACKA  500.ZZ                  10001000.          1.05',
        'BS    SLACKB  500.ZZ                  10001000.          1.05',
        'LD ZZ SLACKA  500.1SLACKB  500.  1800 22.16            R900.  500. 15. 18. 960',
    ]
    mpc = parser.parse_all(lines)

    patched = build_matpower_ready_case(
        mpc,
        enforce_single_ref_bus=True,
        preferred_ref_name='SLACKA',
    )

    types = {bus.name: bus.type for bus in patched.buses}
    assert types['SLACKA'] == 3
    assert types['SLACKB'] == 2


def test_build_matpower_ready_case_can_apply_jzhz_combo():
    parser = CardParser()
    lines = [
        'BS    BJZ500  525.SX                  10001000.          1.05',
        'B     JINZ-HLZ525.SX              720                             ',
        'BD    JINZ-POS217.SX    2 200.   5. 140. 100.3000.JINZ-HLZ 525',
        'L     JINZ-HLZ525. BJZ500  525.1     2      .00010',
        'T     JINZ-HLZ525. JINZ-POS217.  1800       .00833            525.0217.',
        'R     JINZ-HLZ525.1JINZ-POS217.  JINZ-POS217.6100047500',
    ]
    mpc = parser.parse_all(lines)

    patched = build_matpower_ready_case(mpc, apply_jzhz_combo=True)

    assert len(patched.branches) == 1
    transformer = patched.branches[0]
    buses = {bus.bus_i: bus.name for bus in patched.buses}
    assert buses[transformer.fbus] == 'BJZ500'


def test_build_matpower_ready_case_can_apply_bd_converter_losses():
    parser = CardParser()
    lines = [
        'B     SENDHLZ 500.ZZ',
        'B     RECVHLZ 500.ZZ',
        'BD    SEND    230.ZZ    2 200.   5. 140. 100.3000.SENDHLZ 500',
        'BD    RECV    220.ZZ    2 200.   5. 140. 100.3000.RECVHLZ 500',
        'LD ZZ SEND    230.1RECV    220.  1800 22.16            R900.  500. 15. 18. 960',
    ]
    mpc = parser.parse_all(lines)

    patched = build_matpower_ready_case(mpc, add_bd_converter_losses=True)

    send_bus = next(bus for bus in patched.buses if bus.name == 'SEND')
    recv_bus = next(bus for bus in patched.buses if bus.name == 'RECV')
    assert abs(send_bus.Pd - 0.36) < 1e-9
    assert abs(recv_bus.Pd - 0.36) < 1e-9


def test_collect_converter_transformers_pairs_bd_t_and_r_cards():
    parser = CardParser()
    lines = [
        'B     JINZ-HLZ525.SX',
        'BD    JINZ-POS217.SX    2 200.   5. 140. 100.3000.JINZ-HLZ 525',
        'T     JINZ-HLZ525. JINZ-POS217.  1800       .00833            525.0217.',
        'R     JINZ-HLZ525.1JINZ-POS217.  JINZ-POS217.6100047500',
    ]

    mpc = parser.parse_all(lines)
    records = collect_converter_transformers(mpc)

    assert len(records) == 1
    rec = records[0]
    assert rec.hlz_name == 'JINZ-HLZ'
    assert rec.converter_name == 'JINZ-POS'
    assert rec.branch is not None
    assert rec.branch.branch_type == 'T'
    assert rec.branch.x == 0.00833
    assert rec.r_card is not None
    assert rec.r_card.max_tap_kv == 610.0
    assert rec.r_card.min_tap_kv == 475.0


def test_converter_family_strips_pos_neg_suffix():
    assert converter_family('JINZ-POS') == 'JINZ'
    assert converter_family('HUIZ-NEG') == 'HUIZ'
    assert converter_family('DCSUID=') == 'DCSUID='


def test_apply_converter_transformer_tap_positions_sets_branch_ratio():
    parser = CardParser()
    lines = [
        'B     JINZ-HLZ525.SX',
        'BD    JINZ-POS217.SX    2 200.   5. 140. 100.3000.JINZ-HLZ 525',
        'T     JINZ-HLZ525. JINZ-POS217.  1800       .00833            525.0217.',
        'R     JINZ-HLZ525.1JINZ-POS217.  JINZ-POS217.6100047500',
    ]

    mpc = parser.parse_all(lines)
    patched = apply_converter_transformer_tap_positions(mpc, {'JINZ': 1.0})
    records = collect_converter_transformers(patched)

    assert len(records) == 1
    assert records[0].branch is not None
    assert abs(records[0].branch.ratio - (610.0 / 525.0)) < 1e-9


def test_fold_station_link_buses_rewires_converter_transformer_to_external_bus():
    parser = CardParser()
    lines = [
        'B     BJZ500  525.SX                  10001000.          1.05',
        'B     JINZ-HLZ525.SX              720                             ',
        'BD    JINZ-POS217.SX    2 200.   5. 140. 100.3000.JINZ-HLZ 525',
        'L     JINZ-HLZ525. BJZ500  525.1     2      .00010',
        'T     JINZ-HLZ525. JINZ-POS217.  1800       .00833            525.0217.',
    ]

    mpc = parser.parse_all(lines)
    patched = fold_station_link_buses(mpc)

    bus_types = {bus.name: bus.type for bus in patched.buses}
    assert bus_types['JINZ-HLZ'] == 4
    transformer = next(br for br in patched.branches if br.branch_type == 'T')
    buses = {bus.bus_i: bus.name for bus in patched.buses}
    assert buses[transformer.fbus] == 'BJZ500'


def test_fold_station_link_buses_can_target_specific_hlz_names():
    parser = CardParser()
    lines = [
        'B     BJZ500  525.SX                  10001000.          1.05',
        'B     JINZ-HLZ525.SX              720                             ',
        'B     OTHER50  500.ZZ',
        'B     OTHR-HLZ525.ZZ',
        'BD    JINZ-POS217.SX    2 200.   5. 140. 100.3000.JINZ-HLZ 525',
        'BD    OTHR-POS217.ZZ    2 200.   5. 140. 100.3000.OTHR-HLZ 525',
        'L     JINZ-HLZ525. BJZ500  525.1     2      .00010',
        'L     OTHR-HLZ525. OTHER50  500.1     2      .00010',
        'T     JINZ-HLZ525. JINZ-POS217.  1800       .00833            525.0217.',
        'T     OTHR-HLZ525. OTHR-POS217.  1800       .00833            525.0217.',
    ]

    mpc = parser.parse_all(lines)
    patched = fold_station_link_buses(mpc, target_hlz_names={'JINZ-HLZ'})

    bus_types = {bus.name: bus.type for bus in patched.buses}
    assert bus_types['JINZ-HLZ'] == 4
    assert bus_types['OTHR-HLZ'] != 4
