# -*- coding: utf-8 -*-
"""
Helpers for identifying BPA converter-transformer groups.

These helpers do not change conversion results. They only collect the
relationship between:

- BD/BM converter bus cards
- T branches between commutating bus and converter bus
- R cards that describe LTC tap limits for the same pair
"""

from __future__ import annotations

from dataclasses import dataclass
from copy import deepcopy
from typing import Optional

from .models.mpc import Branch, MATPOWERCase


@dataclass
class ConverterTransformerRecord:
    hlz_name: str
    hlz_kv: float
    converter_name: str
    converter_kv: float
    zone: str
    branch: Optional[Branch]
    branch_index: Optional[int]
    r_card: object | None
    dc_bus_card: object

    @property
    def current_ratio(self) -> float | None:
        if self.branch is None:
            return None
        return self.branch.ratio

    @property
    def reactance_pu(self) -> float | None:
        if self.branch is None:
            return None
        return self.branch.x


def converter_family(name: str) -> str:
    if name.endswith("-POS") or name.endswith("-NEG"):
        return name[:-4]
    return name


def collect_converter_transformers(case: MATPOWERCase) -> list[ConverterTransformerRecord]:
    bus_by_id = {b.bus_i: b for b in case.buses}
    branch_map: dict[tuple[str, float, str, float], tuple[int, Branch]] = {}
    for idx, br in enumerate(case.branches):
        f = bus_by_id[br.fbus]
        t = bus_by_id[br.tbus]
        key = (f.name, round(f.baseKV, 1), t.name, round(t.baseKV, 1))
        branch_map[key] = (idx, br)
        branch_map[(t.name, round(t.baseKV, 1), f.name, round(f.baseKV, 1))] = (idx, br)

    r_map = {
        (r.from_name, round(r.from_kv, 1), r.to_name, round(r.to_kv, 1)): r
        for r in getattr(case, "r_cards", [])
    }

    records: list[ConverterTransformerRecord] = []
    for bd in getattr(case, "dc_bus_cards", []):
        key = (
            bd.associated_bus_name,
            round(bd.associated_bus_kv, 1),
            bd.bus_name,
            round(bd.bus_kv, 1),
        )
        branch_info = branch_map.get(key)
        branch_index = branch_info[0] if branch_info is not None else None
        branch = branch_info[1] if branch_info is not None else None
        r_card = r_map.get(key)
        records.append(
            ConverterTransformerRecord(
                hlz_name=bd.associated_bus_name,
                hlz_kv=bd.associated_bus_kv,
                converter_name=bd.bus_name,
                converter_kv=bd.bus_kv,
                zone=bd.zone,
                branch=branch,
                branch_index=branch_index,
                r_card=r_card,
                dc_bus_card=bd,
            )
        )

    records.sort(key=lambda r: (r.hlz_name, r.converter_name))
    return records


def apply_converter_transformer_tap_positions(
    case: MATPOWERCase,
    family_tap_positions: dict[str, float],
) -> MATPOWERCase:
    """
    Apply fixed converter-transformer tap positions by family.

    `family_tap_positions` maps a converter family (for example `JINZ`) to a
    normalized tap position in [0, 1], where:

    - 0.0 => minimum tap
    - 1.0 => maximum tap

    The selected tap is converted to a fixed MATPOWER branch ratio using:

        ratio = selected_tap_kv / hlz_kv

    This is an opt-in experiment helper for MATPOWER-ready cases only.
    """
    patched = deepcopy(case)
    records = collect_converter_transformers(patched)
    for rec in records:
        if rec.branch is None or rec.r_card is None:
            continue
        fam = converter_family(rec.converter_name)
        pos = family_tap_positions.get(fam)
        if pos is None:
            continue
        pos = max(0.0, min(1.0, float(pos)))
        max_tap = rec.r_card.max_tap_kv
        min_tap = rec.r_card.min_tap_kv
        if max_tap <= 0 or min_tap <= 0 or max_tap <= min_tap or rec.hlz_kv <= 0:
            continue
        selected_tap = min_tap + pos * (max_tap - min_tap)
        rec.branch.ratio = selected_tap / rec.hlz_kv

    patched.case_name = f"{patched.case_name}_tapexp" if patched.case_name else "tapexp"
    return patched


def fold_station_link_buses(
    case: MATPOWERCase,
    *,
    target_hlz_names: set[str] | None = None,
    x_threshold: float = 1e-4 + 1e-9,
    ratio_tolerance: float = 0.06,
) -> MATPOWERCase:
    """
    Fold converter-station HLZ buses into an adjacent station-link bus when:

    - every non-converter neighbor of the HLZ bus is the same target bus
    - those linking branches are near-zero impedance
    - the link ratio is close to 1.0 (or nominal, i.e. 0.0 in MATPOWER data)

    This is an opt-in structural simplification for MATPOWER-ready cases.
    It keeps bus numbering stable by isolating folded buses instead of deleting
    them from the case.
    """
    patched = deepcopy(case)
    bus_by_id = {b.bus_i: b for b in patched.buses}
    converter_bus_names = {bd.bus_name for bd in getattr(patched, "dc_bus_cards", [])}
    hlz_names = {bd.associated_bus_name for bd in getattr(patched, "dc_bus_cards", [])}

    incidents: dict[int, list[tuple[int, Branch, int]]] = {}
    for idx, br in enumerate(patched.branches):
        incidents.setdefault(br.fbus, []).append((idx, br, br.tbus))
        incidents.setdefault(br.tbus, []).append((idx, br, br.fbus))

    merges: dict[int, int] = {}
    drop_branch_indices: set[int] = set()

    for bus in patched.buses:
        if bus.name not in hlz_names:
            continue
        if target_hlz_names is not None and bus.name not in target_hlz_names:
            continue
        incident = incidents.get(bus.bus_i, [])
        converter_edges = []
        external_edges = []
        for idx, br, other_id in incident:
            other_bus = bus_by_id[other_id]
            if other_bus.name in converter_bus_names:
                converter_edges.append((idx, br, other_bus))
            else:
                external_edges.append((idx, br, other_bus))
        if not converter_edges or not external_edges:
            continue

        target_ids = {other.bus_i for _, _, other in external_edges}
        if len(target_ids) != 1:
            continue
        target_id = next(iter(target_ids))

        acceptable = True
        for idx, br, other in external_edges:
            ratio = br.ratio if br.ratio not in (None, 0.0) else 1.0
            if abs(br.x) > x_threshold:
                acceptable = False
                break
            if abs(br.r) > 1e-6 or abs(br.b) > 1e-6:
                acceptable = False
                break
            if abs(ratio - 1.0) > ratio_tolerance:
                acceptable = False
                break
        if not acceptable:
            continue

        merges[bus.bus_i] = target_id
        for idx, _, _ in external_edges:
            drop_branch_indices.add(idx)

    if not merges:
        return patched

    for br in patched.branches:
        if br.fbus in merges:
            br.fbus = merges[br.fbus]
        if br.tbus in merges:
            br.tbus = merges[br.tbus]

    patched.branches = [
        br for idx, br in enumerate(patched.branches)
        if idx not in drop_branch_indices and br.fbus != br.tbus
    ]

    for gen in patched.generators:
        if gen.bus in merges:
            gen.bus = merges[gen.bus]

    for dc in patched.dclines:
        if dc.fbus in merges:
            dc.fbus = merges[dc.fbus]
        if dc.tbus in merges:
            dc.tbus = merges[dc.tbus]

    for old_id, new_id in merges.items():
        old_bus = bus_by_id[old_id]
        new_bus = bus_by_id[new_id]
        new_bus.Pd += old_bus.Pd
        new_bus.Qd += old_bus.Qd
        new_bus.Gs += old_bus.Gs
        new_bus.Bs += old_bus.Bs
        old_bus.Pd = 0.0
        old_bus.Qd = 0.0
        old_bus.Gs = 0.0
        old_bus.Bs = 0.0
        old_bus.type = 4

    patched.case_name = f"{patched.case_name}_foldlinks" if patched.case_name else "foldlinks"
    return patched
