# -*- coding: utf-8 -*-
"""Helpers for building a static MATPOWER feasibility case."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from pathlib import Path

from matpower2bpa.parser.mpc_reader import MpcReader

from .dc_heuristic import build_matpower_ready_case
from .models.mpc import MATPOWERCase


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

    def to_text(self) -> str:
        if not self.entries:
            return "No defaulted MATPOWER fields."

        lines = ["Defaulted MATPOWER fields", "========================", ""]
        for entry in self.entries:
            lines.append(
                f"{entry.category}:{entry.key}:{entry.field} {entry.original!r} -> {entry.applied!r} ({entry.reason})"
            )
        return "\n".join(lines)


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
        if bus.Vm <= 0:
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
        if gen.Vg <= 0:
            new_vg = ref_bus.Vm if ref_bus is not None and ref_bus.Vm > 0 else 1.0
            audit.add("gen", key, "Vg", gen.Vg, new_vg, "missing generator voltage target")
            gen.Vg = new_vg
        if gen.Qmax <= gen.Qmin:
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

    for index, branch in enumerate(patched.branches, start=1):
        key = f"br{index}:{branch.fbus}->{branch.tbus}"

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


def build_matpower_feasibility_case(
    case: MATPOWERCase,
    *,
    add_line_plus_shunts: bool = True,
    dcline_use_hlz_terminals: bool = False,
    preferred_ref_name: str | None = "YANTAG1",
    default_branch_rate: float = 9999.0,
    default_q_limit: float = 9999.0,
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
    patched, audit = fill_matpower_defaults(
        patched,
        default_branch_rate=default_branch_rate,
        default_q_limit=default_q_limit,
    )
    patched.case_name = f"{case.case_name}_mvp" if case.case_name else "mvp"
    return patched, audit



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
