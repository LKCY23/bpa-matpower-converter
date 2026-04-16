# -*- coding: utf-8 -*-
"""Helpers for building a static MATPOWER feasibility case."""

from __future__ import annotations

import math
from collections import defaultdict, deque
from copy import deepcopy
from dataclasses import dataclass, field
from pathlib import Path

from matpower2bpa.parser.mpc_reader import MpcReader

from .dc_heuristic import build_matpower_ready_case
from .models.mpc import Branch, Generator, MATPOWERCase


CONVERTER_NAME_MARKERS = ("HLZ", "POS", "NEG")
NEAR_ZERO_BRANCH_X = 5e-4
NEAR_ZERO_BRANCH_R = 1e-6


@dataclass
class AuditEntry:
    category: str
    key: str
    field: str
    original: float | int | str
    applied: float | int | str
    reason: str


@dataclass
class FeasibilityAudit:
    entries: list[AuditEntry] = field(default_factory=list)

    def add(
        self,
        category: str,
        key: str,
        field: str,
        original: float | int | str,
        applied: float | int | str,
        reason: str,
    ) -> None:
        self.entries.append(AuditEntry(category, key, field, original, applied, reason))

    def extend(self, other: "FeasibilityAudit") -> None:
        self.entries.extend(other.entries)

    def to_text(self) -> str:
        if not self.entries:
            return "No defaulted MATPOWER fields."

        lines = ["Defaulted MATPOWER fields", "========================", ""]
        for entry in self.entries:
            lines.append(
                f"{entry.category}:{entry.key}:{entry.field} {entry.original!r} -> {entry.applied!r} ({entry.reason})"
            )
        return "\n".join(lines)


def _component_key(component: set[int], bus_by_id: dict[int, object]) -> str:
    names = [bus_by_id[bus_id].name or str(bus_id) for bus_id in sorted(component)]
    if len(names) <= 4:
        return "+".join(names)
    return "+".join(names[:4]) + f"+{len(names) - 4}more"


def _build_active_ac_adjacency(case: MATPOWERCase) -> dict[int, set[int]]:
    adjacency = {bus.bus_i: set() for bus in case.buses}
    for branch in case.branches:
        if getattr(branch, "status", 1) == 0:
            continue
        adjacency.setdefault(branch.fbus, set()).add(branch.tbus)
        adjacency.setdefault(branch.tbus, set()).add(branch.fbus)
    return adjacency


def find_ac_connected_components(case: MATPOWERCase) -> list[set[int]]:
    adjacency = _build_active_ac_adjacency(case)
    remaining = set(adjacency)
    components: list[set[int]] = []

    while remaining:
        start = remaining.pop()
        component = {start}
        queue = deque([start])
        while queue:
            current = queue.popleft()
            for neighbor in adjacency.get(current, set()):
                if neighbor in remaining:
                    remaining.remove(neighbor)
                    component.add(neighbor)
                    queue.append(neighbor)
        components.append(component)

    components.sort(key=lambda comp: (-len(comp), min(comp)))
    return components


def _dc_bus_card_maps(case: MATPOWERCase) -> tuple[dict[tuple[str, float], object], set[str], set[str]]:
    cards = list(getattr(case, "dc_bus_cards", []))
    keyed = {(card.bus_name, round(card.bus_kv, 1)): card for card in cards}
    converter_bus_names = {card.bus_name for card in cards}
    hlz_names = {card.associated_bus_name for card in cards}
    return keyed, converter_bus_names, hlz_names


def is_converter_internal_island(component: set[int], case: MATPOWERCase) -> bool:
    if not component or len(component) > 20:
        return False

    bus_by_id = {bus.bus_i: bus for bus in case.buses}
    dc_bus_cards, converter_bus_names, hlz_names = _dc_bus_card_maps(case)

    buses = [bus_by_id[bus_id] for bus_id in component if bus_id in bus_by_id]
    if not buses:
        return False

    marker_count = 0
    for bus in buses:
        name = (bus.name or "").upper()
        if any(marker in name for marker in CONVERTER_NAME_MARKERS):
            marker_count += 1
            continue
        if bus.name in converter_bus_names or bus.name in hlz_names:
            marker_count += 1

    internal_branches = [
        branch
        for branch in case.branches
        if getattr(branch, "status", 1) != 0 and branch.fbus in component and branch.tbus in component
    ]
    near_zero_internal = sum(
        1
        for branch in internal_branches
        if abs(branch.r) <= NEAR_ZERO_BRANCH_R and abs(branch.x) <= NEAR_ZERO_BRANCH_X
    )

    dcline_endpoint_count = sum(
        1
        for dcline in getattr(case, "dclines", [])
        if dcline.fbus in component or dcline.tbus in component
    )

    active_generation = sum(
        gen.Pg
        for gen in case.generators
        if gen.bus in component and getattr(gen, "status", 1) != 0 and abs(gen.Pg) > 1e-6
    )
    voltage_control = any(bus.type in (2, 3) for bus in buses)

    if marker_count < 2:
        return False
    if dcline_endpoint_count < 1:
        return False
    if internal_branches and near_zero_internal < max(1, len(internal_branches) // 2):
        return False
    if active_generation <= 0.0 and not voltage_control:
        return False
    return True


def _bus_by_name_kv(case: MATPOWERCase) -> dict[tuple[str, float], object]:
    return {(bus.name, round(bus.baseKV, 1)): bus for bus in case.buses}


def choose_converter_island_anchor(component: set[int], case: MATPOWERCase, main_component: set[int]) -> int | None:
    bus_by_id = {bus.bus_i: bus for bus in case.buses}
    bus_by_name_kv = _bus_by_name_kv(case)
    dc_bus_cards, _, _ = _dc_bus_card_maps(case)
    scores: dict[int, float] = defaultdict(float)

    for bus_id in component:
        bus = bus_by_id[bus_id]
        dc_card = dc_bus_cards.get((bus.name, round(bus.baseKV, 1)))
        if dc_card is None:
            continue
        associated = bus_by_name_kv.get((dc_card.associated_bus_name, round(dc_card.associated_bus_kv, 1)))
        if associated is not None and associated.bus_i in main_component:
            scores[associated.bus_i] += 10_000.0

    for dc in getattr(case, "dc_lines", []):
        from_bus = bus_by_name_kv.get((dc.from_name, round(dc.from_kv, 1)))
        to_bus = bus_by_name_kv.get((dc.to_name, round(dc.to_kv, 1)))
        weight = abs(dc.control_power_mw) if abs(dc.control_power_mw) > 0 else abs(dc.scheduled_power_mw)
        if from_bus is not None and from_bus.bus_i in component and to_bus is not None:
            to_card = dc_bus_cards.get((to_bus.name, round(to_bus.baseKV, 1)))
            if to_card is not None:
                associated = bus_by_name_kv.get((to_card.associated_bus_name, round(to_card.associated_bus_kv, 1)))
                if associated is not None and associated.bus_i in main_component:
                    scores[associated.bus_i] += max(weight, 1.0)
            elif to_bus.bus_i in main_component:
                scores[to_bus.bus_i] += max(weight, 1.0)
        elif to_bus is not None and to_bus.bus_i in component and from_bus is not None:
            from_card = dc_bus_cards.get((from_bus.name, round(from_bus.baseKV, 1)))
            if from_card is not None:
                associated = bus_by_name_kv.get((from_card.associated_bus_name, round(from_card.associated_bus_kv, 1)))
                if associated is not None and associated.bus_i in main_component:
                    scores[associated.bus_i] += max(weight, 1.0)
            elif from_bus.bus_i in main_component:
                scores[from_bus.bus_i] += max(weight, 1.0)

    for dcline in getattr(case, "dclines", []):
        if dcline.fbus in component and dcline.tbus in main_component:
            candidate_bus = bus_by_id[dcline.tbus]
            weight = abs(dcline.Pt) if abs(dcline.Pt) > 0 else abs(dcline.Pf)
        elif dcline.tbus in component and dcline.fbus in main_component:
            candidate_bus = bus_by_id[dcline.fbus]
            weight = abs(dcline.Pf) if abs(dcline.Pf) > 0 else abs(dcline.Pt)
        else:
            continue

        anchor_bus = candidate_bus
        dc_card = dc_bus_cards.get((candidate_bus.name, round(candidate_bus.baseKV, 1)))
        if dc_card is not None:
            associated = bus_by_name_kv.get((dc_card.associated_bus_name, round(dc_card.associated_bus_kv, 1)))
            if associated is not None and associated.bus_i in main_component:
                anchor_bus = associated

        scores[anchor_bus.bus_i] += max(weight, 1.0)

    if not scores:
        return None

    return sorted(scores.items(), key=lambda item: (-item[1], item[0]))[0][0]


def fold_converter_islands_for_feasibility(case: MATPOWERCase) -> tuple[MATPOWERCase, FeasibilityAudit]:
    patched = deepcopy(case)
    audit = FeasibilityAudit()
    components = find_ac_connected_components(patched)
    if not components:
        return patched, audit

    slack = patched.get_slack_bus()
    if slack is not None:
        main_component = next((component for component in components if slack.bus_i in component), components[0])
    else:
        main_component = components[0]

    bus_by_id = {bus.bus_i: bus for bus in patched.buses}

    for component in components:
        if component == main_component:
            continue

        component_key = _component_key(component, bus_by_id)
        if not is_converter_internal_island(component, patched):
            continue

        anchor_id = choose_converter_island_anchor(component, patched, main_component)
        if anchor_id is None:
            audit.add(
                "converter_island",
                component_key,
                "anchor",
                "unresolved",
                "unchanged",
                "converter-style island found but no deterministic main-network anchor was available",
            )
            continue

        anchor_bus = bus_by_id[anchor_id]
        island_buses = [bus_by_id[bus_id] for bus_id in sorted(component)]
        island_gens = [gen for gen in patched.generators if gen.bus in component and getattr(gen, "status", 1) != 0]

        moved_pd = sum(bus.Pd for bus in island_buses)
        moved_qd = sum(bus.Qd for bus in island_buses)
        moved_gs = sum(bus.Gs for bus in island_buses)
        moved_bs = sum(bus.Bs for bus in island_buses)
        moved_pg = sum(gen.Pg for gen in island_gens)
        moved_qg = sum(gen.Qg for gen in island_gens)
        moved_pmax = sum(gen.Pmax for gen in island_gens)
        moved_pmin = sum(gen.Pmin for gen in island_gens)
        moved_qmax = sum(gen.Qmax for gen in island_gens)
        moved_qmin = sum(gen.Qmin for gen in island_gens)

        anchor_bus.Pd += moved_pd
        anchor_bus.Qd += moved_qd
        anchor_bus.Gs += moved_gs
        anchor_bus.Bs += moved_bs

        anchor_gens = [gen for gen in patched.generators if gen.bus == anchor_id and getattr(gen, "status", 1) != 0]
        if island_gens:
            if anchor_gens:
                target_gen = anchor_gens[0]
                target_gen.Pg += moved_pg
                target_gen.Qg += moved_qg
                target_gen.Pmax += moved_pmax
                target_gen.Pmin += moved_pmin
                target_gen.Qmax += moved_qmax
                target_gen.Qmin += moved_qmin
            else:
                patched.generators.append(
                    Generator(
                        bus=anchor_id,
                        Pg=moved_pg,
                        Qg=moved_qg,
                        Qmax=moved_qmax if moved_qmax != 0 else 9999.0,
                        Qmin=moved_qmin if moved_qmin != 0 else -9999.0,
                        Vg=anchor_bus.Vm if anchor_bus.Vm > 0 else 1.0,
                        mBase=patched.baseMVA,
                        status=1,
                        Pmax=max(moved_pmax, moved_pg, 1.0),
                        Pmin=moved_pmin,
                    )
                )
                if anchor_bus.type == 1:
                    anchor_bus.type = 2

        patched_bus_by_name_kv = _bus_by_name_kv(patched)
        dcline_name_pairs = []
        for dc in getattr(patched, "dc_lines", []):
            from_bus = patched_bus_by_name_kv.get((dc.from_name, round(dc.from_kv, 1)))
            to_bus = patched_bus_by_name_kv.get((dc.to_name, round(dc.to_kv, 1)))
            dcline_name_pairs.append((dc, from_bus.bus_i if from_bus is not None else None, to_bus.bus_i if to_bus is not None else None))

        for dcline in getattr(patched, "dclines", []):
            matched_dc = next(
                (
                    dc for dc, from_id, to_id in dcline_name_pairs
                    if from_id == dcline.fbus and to_id == dcline.tbus
                ),
                None,
            )
            if matched_dc is not None:
                from_bus = patched_bus_by_name_kv.get((matched_dc.from_name, round(matched_dc.from_kv, 1)))
                to_bus = patched_bus_by_name_kv.get((matched_dc.to_name, round(matched_dc.to_kv, 1)))
                if from_bus is not None and from_bus.bus_i in component:
                    dcline.fbus = anchor_id
                    dcline.Vf = anchor_bus.Vm if anchor_bus.Vm > 0 else dcline.Vf
                if to_bus is not None and to_bus.bus_i in component:
                    dcline.tbus = anchor_id
                    dcline.Vt = anchor_bus.Vm if anchor_bus.Vm > 0 else dcline.Vt

        for dcline in getattr(patched, "dclines", []):
            if dcline.fbus in component and dcline.tbus in main_component:
                dcline.fbus = anchor_id
                dcline.Vf = anchor_bus.Vm if anchor_bus.Vm > 0 else dcline.Vf
            elif dcline.tbus in component and dcline.fbus in main_component:
                dcline.tbus = anchor_id
                dcline.Vt = anchor_bus.Vm if anchor_bus.Vm > 0 else dcline.Vt

        for gen in island_gens:
            gen.status = 0
            gen.Pg = 0.0
            gen.Qg = 0.0

        for branch in patched.branches:
            if branch.fbus in component or branch.tbus in component:
                branch.status = 0

        for bus in island_buses:
            bus.type = 4
            bus.Pd = 0.0
            bus.Qd = 0.0
            bus.Gs = 0.0
            bus.Bs = 0.0

        audit.add(
            "converter_island",
            component_key,
            "anchor",
            component_key,
            anchor_bus.name or str(anchor_id),
            "folded disconnected converter-station island into main-network anchor",
        )
        if moved_pg != 0.0:
            audit.add(
                "converter_island",
                component_key,
                "Pg",
                round(moved_pg, 6),
                anchor_bus.name or str(anchor_id),
                "migrated active generation from disconnected converter island",
            )
        if moved_bs != 0.0:
            audit.add(
                "converter_island",
                component_key,
                "Bs",
                round(moved_bs, 6),
                anchor_bus.name or str(anchor_id),
                "migrated shunt susceptance from disconnected converter island",
            )

    return patched, audit


def apply_ld_dcline_limits(case: MATPOWERCase) -> MATPOWERCase:
    """
    Tighten dcline P limits using LD current-rating metadata when available.

    For an LD card, estimate a static transferable MW ceiling from:

        P_limit ≈ I_rating * Vdc / 1000

    This is an engineering approximation for feasibility experiments only.
    """
    patched = deepcopy(case)
    if not getattr(patched, "dclines", None) or not getattr(case, "dc_lines", None):
        return patched

    bus_by_id = {bus.bus_i: bus for bus in patched.buses}
    bus_by_name_kv = {(bus.name, round(bus.baseKV, 1)): bus for bus in patched.buses}

    for dcline, raw_dc in zip(patched.dclines, getattr(case, "dc_lines", [])):
        if getattr(raw_dc, "current_rating_amps", 0.0) <= 0 or getattr(raw_dc, "dc_voltage_kv", 0.0) <= 0:
            continue
        limit_mw = raw_dc.current_rating_amps * raw_dc.dc_voltage_kv / 1000.0
        if limit_mw <= 0:
            continue
        dcline.Pmax = min(dcline.Pmax, limit_mw) if dcline.Pmax > 0 else limit_mw
        dcline.Pmin = min(dcline.Pmin, dcline.Pmax) if dcline.Pmin > 0 else -dcline.Pmax

    return patched


def fill_matpower_defaults(
    case: MATPOWERCase,
    *,
    default_branch_rate: float = 9999.0,
    default_q_limit: float = 9999.0,
) -> tuple[MATPOWERCase, FeasibilityAudit]:
    patched = deepcopy(case)
    audit = FeasibilityAudit()
    bus_by_id = {bus.bus_i: bus for bus in patched.buses}

    for bus in patched.buses:
        key = bus.name or str(bus.bus_i)

        if bus.baseKV <= 0:
            audit.add("bus", key, "baseKV", bus.baseKV, 110.0, "missing BPA baseKV")
            bus.baseKV = 110.0
        if bus.area <= 0:
            audit.add("bus", key, "area", bus.area, 1, "MATPOWER area must be positive")
            bus.area = 1
        if bus.zone <= 0:
            audit.add("bus", key, "zone", bus.zone, 1, "MATPOWER zone must be positive")
            bus.zone = 1
        if bus.type != 4 and bus.Vm <= 0:
            audit.add("bus", key, "Vm", bus.Vm, 1.0, "non-positive voltage guess")
            bus.Vm = 1.0
        if bus.Vmax <= 0:
            new_vmax = 1.1 if bus.Vmin <= 0 else max(1.1, round(bus.Vmin + 0.01, 6))
            audit.add("bus", key, "Vmax", bus.Vmax, new_vmax, "invalid upper voltage limit")
            bus.Vmax = new_vmax
        if bus.Vmin <= 0 or bus.Vmin >= bus.Vmax:
            if bus.Vmax > 0.01:
                new_vmin = min(0.9, round(bus.Vmax - 0.01, 6))
            else:
                new_vmin = round(bus.Vmax / 2, 6)
            audit.add("bus", key, "Vmin", bus.Vmin, new_vmin, "invalid lower voltage limit")
            bus.Vmin = new_vmin

    for index, gen in enumerate(patched.generators, start=1):
        key = f"gen{index}@bus{gen.bus}"
        ref_bus = bus_by_id.get(gen.bus)

        if gen.mBase <= 0:
            audit.add("gen", key, "mBase", gen.mBase, patched.baseMVA, "missing generator base")
            gen.mBase = patched.baseMVA
        if gen.status != 0 and gen.Vg <= 0:
            new_vg = ref_bus.Vm if ref_bus is not None and ref_bus.Vm > 0 else 1.0
            audit.add("gen", key, "Vg", gen.Vg, new_vg, "missing generator voltage target")
            gen.Vg = new_vg

        # Fix Qmax/Qmin ordering: ensure Qmax >= Qmin
        if gen.Qmax < gen.Qmin:
            # Swap Qmax and Qmin if they are in wrong order
            audit.add("gen", key, "Qmax_Qmin_swap", f"{gen.Qmax}/{gen.Qmin}", f"{gen.Qmin}/{gen.Qmax}", "Qmax < Qmin, swapped")
            old_qmax = gen.Qmax
            gen.Qmax = gen.Qmin
            gen.Qmin = old_qmax

        if gen.Qmax <= gen.Qmin or gen.Qmax <= 0 or gen.Qmin >= 0:
            qmax_valid = gen.Qmax > 0
            qmin_valid = gen.Qmin < 0

            if qmax_valid and not qmin_valid:
                audit.add("gen", key, "Qmin", gen.Qmin, -default_q_limit, "invalid Q range")
                gen.Qmin = -default_q_limit
            elif qmin_valid and not qmax_valid:
                audit.add("gen", key, "Qmax", gen.Qmax, default_q_limit, "invalid Q range")
                gen.Qmax = default_q_limit
            else:
                audit.add("gen", key, "Qmax", gen.Qmax, default_q_limit, "invalid Q range")
                audit.add("gen", key, "Qmin", gen.Qmin, -default_q_limit, "invalid Q range")
                gen.Qmax = default_q_limit
                gen.Qmin = -default_q_limit
        if gen.Pmax < gen.Pg:
            new_pmax = max(gen.Pg, 1.0)
            audit.add("gen", key, "Pmax", gen.Pmax, new_pmax, "Pmax below dispatched Pg")
            gen.Pmax = new_pmax
        if gen.Pmin > gen.Pg:
            new_pmin = min(0.0, gen.Pg)
            audit.add("gen", key, "Pmin", gen.Pmin, new_pmin, "Pmin above dispatched Pg")
            gen.Pmin = new_pmin

    min_x_pu = 0.01  # Match threshold with dc_heuristic.py
    min_r_pu = 1e-5

    for index, branch in enumerate(patched.branches, start=1):
        key = f"br{index}:{branch.fbus}->{branch.tbus}"

        if branch.r < 0:
            audit.add("branch", key, "r", branch.r, min_r_pu, "negative resistance not supported by MATPOWER")
            branch.r = min_r_pu
        # Fix sign preservation for negative reactance
        if branch.x < 0:
            audit.add("branch", key, "x", branch.x, abs(branch.x), "negative reactance - preserving sign")
            branch.x = -min_x_pu  # Preserve capacitive sign
        # Regularize zero-impedance branches with minimum threshold
        if branch.status != 0 and branch.r < min_r_pu and abs(branch.x) < min_x_pu:
            audit.add("branch", key, "x", branch.x, min_x_pu, "zero-impedance branch regularized")
            branch.x = math.copysign(min_x_pu, branch.x)  # Preserve sign

        if branch.rateA <= 0:
            audit.add("branch", key, "rateA", branch.rateA, default_branch_rate, "missing branch thermal limit")
            branch.rateA = default_branch_rate
        if branch.rateB <= 0:
            audit.add("branch", key, "rateB", branch.rateB, default_branch_rate, "missing branch thermal limit")
            branch.rateB = default_branch_rate
        if branch.rateC <= 0:
            audit.add("branch", key, "rateC", branch.rateC, default_branch_rate, "missing branch thermal limit")
            branch.rateC = default_branch_rate
        if branch.angmin >= branch.angmax:
            repaired = False

            if -360.0 <= branch.angmin < 360.0:
                audit.add("branch", key, "angmax", branch.angmax, 360.0, "invalid angle bounds")
                branch.angmax = 360.0
                repaired = branch.angmin < branch.angmax
            elif -360.0 < branch.angmax <= 360.0:
                audit.add("branch", key, "angmin", branch.angmin, -360.0, "invalid angle bounds")
                branch.angmin = -360.0
                repaired = branch.angmin < branch.angmax

            if not repaired:
                audit.add("branch", key, "angmin", branch.angmin, -360.0, "invalid angle bounds")
                audit.add("branch", key, "angmax", branch.angmax, 360.0, "invalid angle bounds")
                branch.angmin = -360.0
                branch.angmax = 360.0

    return patched, audit


def reconstruct_converter_family_template(
    case: MATPOWERCase,
    *,
    family: str,
    ac_anchor_name: str,
    interface_name: str | None = None,
) -> tuple[MATPOWERCase, FeasibilityAudit]:
    """
    Experimental helper: compress one converter family into a simpler
    MATPOWER-friendly static template.

    Template:
    - one AC anchor bus kept in the main grid
    - one interface bus kept as the sole converter AC port
    - internal HLZ/POS/NEG buses disabled
    - dclines remapped to the interface bus
    - HLZ shunts and converter-side generation migrated to the interface bus
    - one fixed interface branch from AC anchor to interface bus
    """
    patched = deepcopy(case)
    audit = FeasibilityAudit()
    bus_by_name = {bus.name: bus for bus in patched.buses}
    if ac_anchor_name not in bus_by_name:
        audit.add("converter_template", family, "anchor", ac_anchor_name, "missing", "requested AC anchor bus not found")
        return patched, audit

    family_prefix = family.upper()
    family_buses = [
        bus for bus in patched.buses
        if (bus.name or "").upper() == family_prefix + "-HLZ"
        or (bus.name or "").upper().startswith(family_prefix + "-")
    ]
    if not family_buses:
        audit.add("converter_template", family, "family", family, "missing", "no buses found for converter family")
        return patched, audit

    hlz_bus = next((bus for bus in family_buses if (bus.name or "").upper() == family_prefix + "-HLZ"), None)
    if interface_name is not None and interface_name in bus_by_name:
        interface_bus = bus_by_name[interface_name]
    elif hlz_bus is not None:
        interface_bus = hlz_bus
    else:
        interface_bus = family_buses[0]

    anchor_bus = bus_by_name[ac_anchor_name]
    remove_ids = {bus.bus_i for bus in family_buses if bus.bus_i != interface_bus.bus_i}
    hlz_ids = {bus.bus_i for bus in family_buses if (bus.name or "").upper().endswith("-HLZ")}

    moved_pg = 0.0
    moved_qg = 0.0
    moved_pmax = 0.0
    moved_pmin = 0.0
    moved_qmax = 0.0
    moved_qmin = 0.0
    moved_bs = 0.0
    moved_pd = 0.0
    moved_qd = 0.0

    for bus in family_buses:
        if bus.bus_i == interface_bus.bus_i:
            continue
        moved_bs += bus.Bs
        moved_pd += bus.Pd
        moved_qd += bus.Qd

    interface_bus.Bs += moved_bs
    interface_bus.Pd += moved_pd
    interface_bus.Qd += moved_qd

    family_gens = [gen for gen in patched.generators if gen.bus in remove_ids and getattr(gen, "status", 1) != 0]
    for gen in family_gens:
        moved_pg += gen.Pg
        moved_qg += gen.Qg
        moved_pmax += gen.Pmax
        moved_pmin += gen.Pmin
        moved_qmax += gen.Qmax
        moved_qmin += gen.Qmin
        gen.status = 0
        gen.Pg = 0.0
        gen.Qg = 0.0

    active_interface_gens = [gen for gen in patched.generators if gen.bus == interface_bus.bus_i and getattr(gen, "status", 1) != 0]
    if moved_pg or moved_qg or moved_pmax or moved_qmax or moved_qmin:
        if active_interface_gens:
            target_gen = active_interface_gens[0]
            target_gen.Pg += moved_pg
            target_gen.Qg += moved_qg
            target_gen.Pmax += moved_pmax
            target_gen.Pmin += moved_pmin
            target_gen.Qmax += moved_qmax
            target_gen.Qmin += moved_qmin
        else:
            patched.generators.append(
                Generator(
                    bus=interface_bus.bus_i,
                    Pg=moved_pg,
                    Qg=moved_qg,
                    Qmax=moved_qmax if moved_qmax != 0 else 9999.0,
                    Qmin=moved_qmin if moved_qmin != 0 else -9999.0,
                    Vg=interface_bus.Vm if interface_bus.Vm > 0 else 1.0,
                    mBase=patched.baseMVA,
                    status=1,
                    Pmax=max(moved_pmax, moved_pg, 1.0),
                    Pmin=moved_pmin,
                )
            )
            if interface_bus.type == 1:
                interface_bus.type = 2

    bus_by_id = {bus.bus_i: bus for bus in patched.buses}

    for dc in patched.dclines:
        if dc.fbus in remove_ids:
            dc.fbus = interface_bus.bus_i
            dc.Vf = interface_bus.Vm if interface_bus.Vm > 0 else dc.Vf
        if dc.tbus in remove_ids:
            dc.tbus = interface_bus.bus_i
            dc.Vt = interface_bus.Vm if interface_bus.Vm > 0 else dc.Vt

    seen_anchor_link = False
    for br in patched.branches:
        if br.fbus in remove_ids or br.tbus in remove_ids:
            br.status = 0
        if {br.fbus, br.tbus} == {anchor_bus.bus_i, interface_bus.bus_i} and getattr(br, "status", 1) != 0:
            seen_anchor_link = True

    if not seen_anchor_link and anchor_bus.bus_i != interface_bus.bus_i:
        patched.branches.append(
            Branch(
                fbus=anchor_bus.bus_i,
                tbus=interface_bus.bus_i,
                r=0.0,
                x=0.01,
                b=0.0,
                rateA=9999.0,
                rateB=9999.0,
                rateC=9999.0,
                status=1,
                name=f"{anchor_bus.name}-{interface_bus.name}-tmpl",
                branch_type="T",
            )
        )

    for bus in patched.buses:
        if bus.bus_i in remove_ids:
            bus.type = 4
            bus.Pd = 0.0
            bus.Qd = 0.0
            bus.Gs = 0.0
            bus.Bs = 0.0
            bus.Vm = 1.0
            bus.Va = 0.0

    audit.add(
        "converter_template",
        family,
        "interface",
        ",".join(sorted(bus.name for bus in family_buses)),
        interface_bus.name,
        "collapsed converter family buses to a single MATPOWER interface bus",
    )
    audit.add(
        "converter_template",
        family,
        "anchor",
        family,
        anchor_bus.name,
        "selected AC anchor bus for converter family template",
    )
    if moved_pg:
        audit.add(
            "converter_template",
            family,
            "Pg",
            round(moved_pg, 6),
            interface_bus.name,
            "migrated converter-family generation to interface bus",
        )
    if moved_bs:
        audit.add(
            "converter_template",
            family,
            "Bs",
            round(moved_bs, 6),
            interface_bus.name,
            "migrated converter-family shunt support to interface bus",
        )

    return patched, audit


def resolve_near_zero_pv_pairs(
    case: MATPOWERCase,
    *,
    near_zero_x_threshold: float = 0.001,
    near_zero_r_threshold: float = 1e-5,
) -> tuple[MATPOWERCase, FeasibilityAudit]:
    """
    Resolve voltage-control conflicts from near-zero impedance between PV buses.

    When two PV buses are connected via near-zero impedance branches, MATPOWER
    cannot properly handle the dual voltage control. This function converts
    the secondary PV bus (with smaller generation) to PQ bus.
    """
    patched = deepcopy(case)
    audit = FeasibilityAudit()

    # Find near-zero impedance branches
    near_zero_branches = [
        br for br in patched.branches
        if getattr(br, "status", 1) != 0
        and br.x <= near_zero_x_threshold
        and br.r < near_zero_r_threshold
    ]

    bus_by_id = {b.bus_i: b for b in patched.buses}

    # Build adjacency map
    adjacency = {}
    for br in near_zero_branches:
        adjacency.setdefault(br.fbus, set()).add(br.tbus)
        adjacency.setdefault(br.tbus, set()).add(br.fbus)

    # Find PV pairs directly connected via near-zero impedance
    pv_pairs = []
    for br in near_zero_branches:
        fbus = bus_by_id.get(br.fbus)
        tbus = bus_by_id.get(br.tbus)
        if fbus and tbus and fbus.type == 2 and tbus.type == 2:
            f_gens = [g for g in patched.generators if g.bus == fbus.bus_i and getattr(g, "status", 1) != 0]
            t_gens = [g for g in patched.generators if g.bus == tbus.bus_i and getattr(g, "status", 1) != 0]
            f_pg = sum(g.Pg for g in f_gens)
            t_pg = sum(g.Pg for g in t_gens)

            if f_pg >= t_pg:
                pv_pairs.append((tbus.bus_i, fbus.bus_i))
            else:
                pv_pairs.append((fbus.bus_i, tbus.bus_i))

    # Find junction buses with multiple PV neighbors via near-zero impedance
    for junction_id in bus_by_id.keys():
        neighbors = adjacency.get(junction_id, set())
        pv_neighbors = [n for n in neighbors if bus_by_id.get(n) and bus_by_id[n].type == 2]
        if len(pv_neighbors) >= 2:
            pv_pgs = []
            for pv_id in pv_neighbors:
                gens = [g for g in patched.generators if g.bus == pv_id and getattr(g, "status", 1) != 0]
                pg_sum = sum(g.Pg for g in gens)
                pv_pgs.append((pv_id, pg_sum))
            pv_pgs.sort(key=lambda x: -x[1])
            for i in range(1, len(pv_pgs)):
                pv_pairs.append((pv_pgs[i][0], pv_pgs[0][0]))

    # Convert secondary PV buses to PQ
    converted_set = set()
    for secondary, primary in pv_pairs:
        if secondary in converted_set:
            continue
        bus = bus_by_id.get(secondary)
        if bus and bus.type == 2:
            audit.add(
                "near_zero_pv_pair",
                f"bus{secondary}",
                "type",
                2,
                1,
                f"PV bus connected to bus{primary} via near-zero impedance, converted to PQ",
            )
            bus.type = 1
            converted_set.add(secondary)

    # Handle PV buses with tight Q limits that may cause NaN during Q enforcement
    # If a PV bus has Qmax < 2 * Pg or Qmin > -0.5 * Pg, expand Q limits
    tight_q_pv_buses = [
        bus for bus in patched.buses
        if bus.type == 2 and bus.bus_i not in converted_set
    ]
    for bus in tight_q_pv_buses:
        gens = [g for g in patched.generators if g.bus == bus.bus_i and getattr(g, "status", 1) != 0]
        for gen in gens:
            pg = gen.Pg
            if pg > 0:
                # Ensure reasonable Q capability
                min_qmax = max(2.0 * pg, gen.Qmax) if gen.Qmax > 0 else 2.0 * pg
                min_qmin = min(-0.5 * pg, gen.Qmin) if gen.Qmin < 0 else -0.5 * pg
                if gen.Qmax < min_qmax or gen.Qmin > min_qmin:
                    old_qmax = gen.Qmax
                    old_qmin = gen.Qmin
                    gen.Qmax = min_qmax
                    gen.Qmin = min_qmin
                    audit.add(
                        "tight_q_limit",
                        f"gen@bus{bus.bus_i}",
                        "Qmax",
                        old_qmax,
                        gen.Qmax,
                        f"expanded Qmax for PV bus with Pg={pg:.2f}",
                    )
                    audit.add(
                        "tight_q_limit",
                        f"gen@bus{bus.bus_i}",
                        "Qmin",
                        old_qmin,
                        gen.Qmin,
                        f"expanded Qmin for PV bus with Pg={pg:.2f}",
                    )

    return patched, audit

    return patched, audit


def build_matpower_feasibility_case(
    case: MATPOWERCase,
    *,
    add_line_plus_shunts: bool = True,
    dcline_use_hlz_terminals: bool = False,
    preferred_ref_name: str | None = "YANTAG1",
    default_branch_rate: float = 9999.0,
    default_q_limit: float = 9999.0,
    converter_family_templates: list[dict[str, str | None]] | None = None,
) -> tuple[MATPOWERCase, FeasibilityAudit]:
    patched = build_matpower_ready_case(
        case,
        add_dcline=True,
        add_bd_converter_losses=False,
        add_bd_dcline_limits=False,
        add_line_plus_shunts=add_line_plus_shunts,
        regularize_zero_branches=True,
        dcline_use_hlz_terminals=dcline_use_hlz_terminals,
        apply_jzhz_combo=False,
        enforce_single_ref_bus=True,
        preferred_ref_name=preferred_ref_name,
    )
    template_audit = FeasibilityAudit()
    for spec in converter_family_templates or []:
        patched, one_template_audit = reconstruct_converter_family_template(
            patched,
            family=str(spec["family"]),
            ac_anchor_name=str(spec["ac_anchor_name"]),
            interface_name=None if spec.get("interface_name") is None else str(spec["interface_name"]),
        )
        template_audit.extend(one_template_audit)
    patched = apply_ld_dcline_limits(patched)
    patched, island_audit = fold_converter_islands_for_feasibility(patched)
    patched, defaults_audit = fill_matpower_defaults(
        patched,
        default_branch_rate=default_branch_rate,
        default_q_limit=default_q_limit,
    )
    patched, near_zero_audit = resolve_near_zero_pv_pairs(patched)
    template_audit.extend(island_audit)
    template_audit.extend(defaults_audit)
    template_audit.extend(near_zero_audit)
    patched.case_name = f"{case.case_name}_mvp" if case.case_name else "mvp"
    return patched, template_audit



def write_feasibility_audit(audit: FeasibilityAudit, path: str | Path) -> None:
    path = Path(path)
    path.write_text(audit.to_text() + "\n", encoding="utf-8")



def backfill_from_solved_matpower_case(case: MATPOWERCase, solved_case_path: str) -> MATPOWERCase:
    parsed = MpcReader().parse(solved_case_path)
    patched = deepcopy(case)
    bus_by_id = {bus.bus_i: bus for bus in patched.buses}

    for row in parsed.get("bus", []):
        bus = bus_by_id.get(int(row[0]))
        if bus is None:
            continue
        bus.type = int(row[1])
        bus.Vm = float(row[7])
        bus.Va = float(row[8])

    for gen, row in zip(patched.generators, parsed.get("gen", [])):
        gen.Pg = float(row[1])
        gen.Qg = float(row[2])
        gen.Vg = float(row[5])

    dcline_rows = parsed.get("dcline")
    if patched.dclines and dcline_rows is not None and len(dcline_rows) > 0:
        for dcline, row in zip(patched.dclines, dcline_rows):
            dcline.Pf = float(row[3])
            dcline.Pt = float(row[4])
            dcline.Qf = float(row[5])
            dcline.Qt = float(row[6])
            dcline.Vf = float(row[7])
            dcline.Vt = float(row[8])
            dcline.Pmin = float(row[9])
            dcline.Pmax = float(row[10])
            dcline.QminF = float(row[11])
            dcline.QmaxF = float(row[12])
            dcline.QminT = float(row[13])
            dcline.QmaxT = float(row[14])
            dcline.Loss0 = float(row[15])
            dcline.Loss1 = float(row[16])

    patched.case_name = f"{patched.case_name}_baked" if patched.case_name else "baked"
    return patched
