# -*- coding: utf-8 -*-
"""
Heuristic AC equivalent for BPA DC metadata.

This module does not change the default conversion behavior. It provides
an explicit opt-in approximation that converts parsed LD metadata into
active/reactive injections on the associated DC buses.
"""

from __future__ import annotations

from copy import deepcopy
import math

from .models.mpc import DCLine, MATPOWERCase
from .converter_transformer import (
    apply_converter_transformer_tap_positions,
    fold_station_link_buses,
)


FAMILY_Q_FACTORS = {
    "TSQ": (317.3 / 900.0, 322.3 / 828.2),
    "ANSH": (503.9 / 1500.0, 550.6 / 1410.0),
    "XR": (544.6 / 1500.0, 533.9 / 1390.7),
    "JINZ": (313.2 / 932.4, 326.2 / 900.0),
    "YN01": (892.0 / 2500.0, 937.4 / 2390.9),
    "YN02": (892.0 / 2500.0, 937.4 / 2390.9),
    "XLD1": (562.1 / 1600.0, 582.8 / 1501.0),
    "XLD2": (562.1 / 1600.0, 582.8 / 1501.0),
}

FAMILY_V_TARGETS = {
    "TSQ": (0.9406, 0.9224),
    "ANSH": (0.9280, 0.9390),
    "XR": (0.9400, 0.9230),
    "JINZ": (0.9000, 0.8730),
    "YN01": (0.9250, 0.9220),
    "YN02": (0.9250, 0.9220),
    "XLD1": (0.9350, 0.9410),
    "XLD2": (0.9350, 0.9410),
}


def _dc_family(name: str) -> str:
    if name.endswith("-POS") or name.endswith("-NEG"):
        return name[:-4]
    return name


def apply_dc_ac_heuristic(
    case: MATPOWERCase,
    rectifier_q_factor: float = 0.35,
    inverter_q_factor: float = 0.39,
) -> MATPOWERCase:
    """
    Build a copy of the case with a simple AC-side equivalent for parsed DC lines.

    The heuristic uses:
    - LD control power when available (`Rxxxx` / `Ixxxx`)
    - line resistance and dc voltage to estimate MW losses
    - fixed Q/P ratios for rectifier and inverter sides

    This is intentionally an approximation and should be treated as an
    experimental helper, not as an exact PSD-BPA equivalent.
    """
    patched = deepcopy(case)
    dc_lines = list(getattr(case, "dc_lines", []))
    if not dc_lines:
        return patched

    bus_map = {(bus.name, round(bus.baseKV, 1)): bus for bus in patched.buses}

    for dc in dc_lines:
        from_bus = bus_map.get((dc.from_name, round(dc.from_kv, 1)))
        to_bus = bus_map.get((dc.to_name, round(dc.to_kv, 1)))
        if from_bus is None or to_bus is None:
            continue

        control_power = dc.control_power_mw if dc.control_power_mw > 0 else dc.scheduled_power_mw
        if control_power <= 0:
            continue

        current_a = 0.0
        if dc.dc_voltage_kv > 0:
            current_a = control_power * 1000.0 / dc.dc_voltage_kv
        loss_mw = (current_a ** 2) * dc.line_resistance_ohm / 1_000_000.0

        if dc.control_mode == "I":
            inverter_power = control_power
            rectifier_power = control_power + loss_mw
        else:
            rectifier_power = control_power
            inverter_power = max(control_power - loss_mw, 0.0)

        from_bus.Pd -= rectifier_power
        from_bus.Qd += rectifier_q_factor * rectifier_power

        to_bus.Pd += inverter_power
        to_bus.Qd += inverter_q_factor * inverter_power

    patched.case_name = f"{patched.case_name}_dc_heuristic" if patched.case_name else "dc_heuristic"
    return patched


def apply_matpower_dcline_heuristic(
    case: MATPOWERCase,
    rectifier_q_factor: float = 0.35,
    inverter_q_factor: float = 0.39,
    rectifier_angle_offset_deg: float = 4.3,
    inverter_angle_offset_deg: float = 3.3,
    use_hlz_terminals: bool = False,
) -> MATPOWERCase:
    """
    Build a copy with MATPOWER dcline records from parsed BPA DC metadata.

    This helper does not alter the AC branch topology. It attaches a `dclines`
    list and approximates terminal reactive injections via the dcline QF/QT
    fields only.
    """
    patched = deepcopy(case)
    patched.dclines = []

    bus_map = {(bus.name, round(bus.baseKV, 1)): bus for bus in patched.buses}
    dc_bus_map = {(card.bus_name, round(card.bus_kv, 1)): card for card in getattr(case, "dc_bus_cards", [])}
    dc_lines = list(getattr(case, "dc_lines", []))
    if not dc_lines:
        return patched

    for dc in dc_lines:
        from_bus = bus_map.get((dc.from_name, round(dc.from_kv, 1)))
        to_bus = bus_map.get((dc.to_name, round(dc.to_kv, 1)))
        if from_bus is None or to_bus is None:
            continue

        from_dc_card = dc_bus_map.get((dc.from_name, round(dc.from_kv, 1)))
        to_dc_card = dc_bus_map.get((dc.to_name, round(dc.to_kv, 1)))
        from_hlz = None
        to_hlz = None
        if from_dc_card is not None:
            from_hlz = bus_map.get((from_dc_card.associated_bus_name, round(from_dc_card.associated_bus_kv, 1)))
        if to_dc_card is not None:
            to_hlz = bus_map.get((to_dc_card.associated_bus_name, round(to_dc_card.associated_bus_kv, 1)))
        port_from_bus = from_hlz if use_hlz_terminals and from_hlz is not None else from_bus
        port_to_bus = to_hlz if use_hlz_terminals and to_hlz is not None else to_bus

        control_power = dc.control_power_mw if dc.control_power_mw > 0 else dc.scheduled_power_mw
        if control_power <= 0:
            continue

        current_a = 0.0
        if dc.dc_voltage_kv > 0:
            current_a = control_power * 1000.0 / dc.dc_voltage_kv
        loss0 = (current_a ** 2) * dc.line_resistance_ohm / 1_000_000.0
        if dc.control_mode == "I":
            pt = control_power
            pf = pt + loss0
        else:
            pf = control_power
            pt = max(pf - loss0, 0.0)
        family = _dc_family(dc.from_name)
        if family in FAMILY_Q_FACTORS:
            qf = pf * FAMILY_Q_FACTORS[family][0]
            qt = pt * FAMILY_Q_FACTORS[family][1]
        else:
            if dc.rectifier_angle_deg > 0:
                qf = pf * math.tan(math.radians(dc.rectifier_angle_deg + rectifier_angle_offset_deg))
            else:
                qf = rectifier_q_factor * pf
            if dc.inverter_angle_deg > 0:
                qt = pt * math.tan(math.radians(dc.inverter_angle_deg + inverter_angle_offset_deg))
            else:
                qt = inverter_q_factor * pt
        qcap_f = abs(from_hlz.Bs) if from_hlz is not None and from_hlz.Bs != 0 else max(qf, 1.0)
        qcap_t = abs(to_hlz.Bs) if to_hlz is not None and to_hlz.Bs != 0 else max(qt, 1.0)
        if from_hlz is not None and from_hlz.Bs > 0:
            qf = min(qf, abs(from_hlz.Bs))
        if to_hlz is not None and to_hlz.Bs > 0:
            qt = min(qt, abs(to_hlz.Bs))
        vf = 0.94
        vt = 0.93
        if family in FAMILY_V_TARGETS:
            vf, vt = FAMILY_V_TARGETS[family]

        patched.dclines.append(
            DCLine(
                fbus=port_from_bus.bus_i,
                tbus=port_to_bus.bus_i,
                br_status=1,
                Pf=pf,
                Pt=pt,
                Qf=-qf,
                Qt=-qt,
                Vf=vf,
                Vt=vt,
                Pmin=min(pt, pf),
                Pmax=max(pf, pt),
                QminF=-qcap_f,
                QmaxF=qcap_f,
                QminT=-qcap_t,
                QmaxT=qcap_t,
                Loss0=max(loss0, 0.0),
                Loss1=0.0,
                name=f"{port_from_bus.name}-{port_to_bus.name}-{dc.circuit}",
            )
        )

        # Use the estimated converter-side voltage as a better NR initial guess
        # on PQ DC buses in the MATPOWER-ready copy.
        if port_from_bus.type == 1 and vf > 0:
            port_from_bus.Vm = vf
        if port_to_bus.type == 1 and vt > 0:
            port_to_bus.Vm = vt

    patched.case_name = f"{patched.case_name}_dcline" if patched.case_name else "dcline"
    return patched


def apply_bd_converter_losses(case: MATPOWERCase) -> MATPOWERCase:
    """
    Add converter valve active losses derived from BD metadata to converter buses.

    The loss model is intentionally simple:

        P_loss = bridge_count * valve_drop_volts * I_dc / 1e6  [MW]

    where `I_dc` is estimated from the active power setpoint and DC voltage of
    the corresponding LD record.
    """
    patched = deepcopy(case)
    dc_bus_cards = {
        (card.bus_name, round(card.bus_kv, 1)): card
        for card in getattr(case, "dc_bus_cards", [])
    }
    if not dc_bus_cards:
        return patched

    buses = {(bus.name, round(bus.baseKV, 1)): bus for bus in patched.buses}
    dc_lines = list(getattr(case, "dc_lines", []))
    for dc in dc_lines:
        control_power = dc.control_power_mw if dc.control_power_mw > 0 else dc.scheduled_power_mw
        if control_power <= 0 or dc.dc_voltage_kv <= 0:
            continue
        current_a = control_power * 1000.0 / dc.dc_voltage_kv
        for key in [
            (dc.from_name, round(dc.from_kv, 1)),
            (dc.to_name, round(dc.to_kv, 1)),
        ]:
            card = dc_bus_cards.get(key)
            bus = buses.get(key)
            if card is None or bus is None:
                continue
            if card.bridge_count <= 0 or card.valve_drop_volts <= 0:
                continue
            loss_mw = card.bridge_count * card.valve_drop_volts * current_a / 1_000_000.0
            bus.Pd += loss_mw

    patched.case_name = f"{patched.case_name}_bdloss" if patched.case_name else "bdloss"
    return patched


def apply_bd_dcline_limits(case: MATPOWERCase) -> MATPOWERCase:
    """
    Tighten dcline P limits using BD bridge current rating when available.

    For each dcline terminal, estimate the maximum transferable MW from:

        Pmax ≈ I_rating * Vdc / 1000

    using the minimum available converter-side current rating from the two
    associated BD cards.
    """
    patched = deepcopy(case)
    dc_bus_cards = {
        (card.bus_name, round(card.bus_kv, 1)): card
        for card in getattr(case, "dc_bus_cards", [])
    }
    if not getattr(patched, "dclines", None):
        return patched

    for dc in patched.dclines:
        # Recover converter names from the dcline label "FROM-TO-cct".
        name_bits = dc.name.split("-")
        if len(name_bits) < 3:
            continue
        # Names themselves contain dashes, so recover from actual bus ids.
        from_bus = next((b for b in patched.buses if b.bus_i == dc.fbus), None)
        to_bus = next((b for b in patched.buses if b.bus_i == dc.tbus), None)
        if from_bus is None or to_bus is None:
            continue
        from_card = dc_bus_cards.get((from_bus.name, round(from_bus.baseKV, 1)))
        to_card = dc_bus_cards.get((to_bus.name, round(to_bus.baseKV, 1)))
        ratings = [
            card.bridge_current_rating_amps
            for card in (from_card, to_card)
            if card is not None and card.bridge_current_rating_amps > 0
        ]
        if not ratings:
            continue
        dc_voltages = []
        for card, bus in ((from_card, from_bus), (to_card, to_bus)):
            if card is not None:
                dc_voltages.append(bus.baseKV)
        if not dc_voltages:
            continue
        pmax_mw = min(ratings) * min(dc_voltages) / 1000.0
        if pmax_mw <= 0:
            continue
        dc.Pmax = min(dc.Pmax, pmax_mw) if dc.Pmax > 0 else pmax_mw
        dc.Pmin = -dc.Pmax if dc.Pmin < 0 else min(dc.Pmin, dc.Pmax)

    patched.case_name = f"{patched.case_name}_bdlim" if patched.case_name else "bdlim"
    return patched


def apply_line_plus_shunt_heuristic(case: MATPOWERCase, inductive: bool = True) -> MATPOWERCase:
    """
    Build a copy with L+ metadata mapped to terminal shunt susceptance on buses.

    By default L+ values are treated as inductive compensation and therefore
    subtract from bus Bs. Set `inductive=False` to add them instead.
    """
    patched = deepcopy(case)
    line_plus_cards = list(getattr(case, "line_plus_cards", []))
    if not line_plus_cards:
        return patched

    sign = -1.0 if inductive else 1.0
    bus_map = {(bus.name, round(bus.baseKV, 1)): bus for bus in patched.buses}

    for lp in line_plus_cards:
        from_bus = bus_map.get((lp.from_name, round(lp.from_kv, 1)))
        to_bus = bus_map.get((lp.to_name, round(lp.to_kv, 1)))
        if from_bus is not None and lp.from_mvar != 0:
            from_bus.Bs += sign * abs(lp.from_mvar)
        if to_bus is not None and lp.to_mvar != 0:
            to_bus.Bs += sign * abs(lp.to_mvar)

    patched.case_name = f"{patched.case_name}_lplus" if patched.case_name else "lplus"
    return patched


def regularize_zero_impedance_branches(case: MATPOWERCase, x_pu: float = 0.01) -> MATPOWERCase:
    """
    Build a copy with low-impedance branches regularized for MATPOWER.

    对阻抗低于阈值的分支进行正则化处理，防止雅可比矩阵奇异。
    MATPOWER Newton solvers are sensitive to exact zero impedance.
    This helper regularizes branches with reactance below x_pu threshold.

    **Plan A parameter fix**: Heuristic numerical stability fix, not physically
    accurate transformer modeling. Impedance changes may affect power flow accuracy.

    Args:
        case: MATPOWER case to modify
        x_pu: Minimum reactance threshold (must be positive)

    Returns:
        Modified case with regularized branch impedances
    """
    if x_pu <= 0:
        raise ValueError("x_pu must be positive")

    patched = deepcopy(case)

    # Build bus lookup dictionary for KV ratio calculation
    bus_by_id = {bus.bus_i: bus for bus in patched.buses}

    for branch in patched.branches:
        # Stage 1: Threshold-based regularization
        # 对阻抗低于阈值的分支设置最小值，保留符号
        if abs(branch.x) < x_pu:
            branch.x = math.copysign(x_pu, branch.x)

        # Stage 2: Negative impedance handling
        # 对所有负阻抗分支（串联电容补偿），强制取绝对值
        # 将电容性改为电感性，防止雅可比矩阵数值不稳定
        # 这是heuristic fix，物理意义可能改变（电容->电感）
        if branch.x < 0:
            branch.x = abs(branch.x)
            # 对于极小负阻抗，设置最小阈值
            if branch.x < x_pu:
                branch.x = x_pu

        # Stage 3: Extreme KV ratio branch handling
        # For branches connecting buses with extreme voltage ratio (>50)
        # Apply higher impedance to prevent numerical instability
        # Example: 230kV/1kV (ratio=230) → x=2.3 pu
        # Note: This is a heuristic fix, values may exceed typical transformer impedances
        fbus = bus_by_id.get(branch.fbus)
        tbus = bus_by_id.get(branch.tbus)

        if fbus and tbus:
            fkv = fbus.baseKV
            tkv = tbus.baseKV

            if fkv > 0 and tkv > 0:
                kv_ratio = max(fkv, tkv) / min(fkv, tkv)

                # KV ratio > 50 corresponds to:
                # - 500kV/10kV (large transformer)
                # - 230kV/4.6kV or below (extreme voltage jump)
                # - 115kV/1kV (unusual low voltage connection)
                if kv_ratio > 50 and abs(branch.x) < 0.1:
                    # Set impedance proportional to KV ratio
                    # Applied after negative impedance fix, so branch.x is now positive
                    branch.x = max(0.1, kv_ratio / 100.0)

    patched.case_name = f"{patched.case_name}_reg" if patched.case_name else "reg"
    return patched


def enforce_single_ref(
    case: MATPOWERCase,
    *,
    preferred_ref_name: str | None = None,
    preferred_ref_bus_i: int | None = None,
) -> MATPOWERCase:
    """
    Build a copy with a single REF bus for MATPOWER power flow.

    Additional REF buses are downgraded to PV if they have online generation,
    otherwise to PQ. This is intended as a MATPOWER solver compatibility
    helper for full AC/DC cases and does not change the default conversion.
    """
    patched = deepcopy(case)
    gen_buses = {gen.bus for gen in patched.generators if getattr(gen, "status", 1) > 0}
    ref_buses = [bus for bus in patched.buses if bus.type == 3]
    if not ref_buses:
        return patched

    keep_bus_i = None
    if preferred_ref_bus_i is not None:
        keep_bus_i = preferred_ref_bus_i
    elif preferred_ref_name is not None:
        for bus in ref_buses:
            if bus.name == preferred_ref_name:
                keep_bus_i = bus.bus_i
                break
    if keep_bus_i is None:
        keep_bus_i = ref_buses[0].bus_i

    for bus in patched.buses:
        if bus.type != 3 or bus.bus_i == keep_bus_i:
            continue
        bus.type = 2 if bus.bus_i in gen_buses else 1

    patched.case_name = f"{patched.case_name}_single_ref" if patched.case_name else "single_ref"
    return patched


def build_matpower_ready_case(
    case: MATPOWERCase,
    *,
    add_dcline: bool = True,
    add_bd_converter_losses: bool = False,
    add_bd_dcline_limits: bool = False,
    add_line_plus_shunts: bool = False,
    line_plus_inductive: bool = True,
    regularize_zero_branches: bool = True,
    zero_branch_x_pu: float = 0.01,
    dcline_use_hlz_terminals: bool = False,
    apply_jzhz_combo: bool = False,
    enforce_single_ref_bus: bool = False,
    preferred_ref_name: str | None = None,
    preferred_ref_bus_i: int | None = None,
) -> MATPOWERCase:
    """
    Build an opt-in MATPOWER-ready copy from the default conversion result.

    This keeps the default `convert()` output conservative, while offering a
    single entry point for the extra heuristics needed when exporting a case
    to MATPOWER for trial runs.
    """
    patched = deepcopy(case)
    if add_line_plus_shunts:
        patched = apply_line_plus_shunt_heuristic(patched, inductive=line_plus_inductive)
    if add_bd_converter_losses:
        patched = apply_bd_converter_losses(patched)
    if add_dcline:
        patched = apply_matpower_dcline_heuristic(patched, use_hlz_terminals=dcline_use_hlz_terminals)
    if add_bd_dcline_limits:
        patched = apply_bd_dcline_limits(patched)
    if regularize_zero_branches:
        patched = regularize_zero_impedance_branches(patched, x_pu=zero_branch_x_pu)
    if apply_jzhz_combo:
        patched = apply_converter_transformer_tap_positions(
            patched,
            {'JINZ': 0.75, 'HUIZ': 0.75},
        )
        patched = fold_station_link_buses(
            patched,
            target_hlz_names={'JINZ-HLZ', 'HUIZ-HLZ'},
        )
    if enforce_single_ref_bus:
        patched = enforce_single_ref(
            patched,
            preferred_ref_name=preferred_ref_name,
            preferred_ref_bus_i=preferred_ref_bus_i,
        )
    patched.case_name = f"{case.case_name}_ready" if case.case_name else "ready"
    return patched
