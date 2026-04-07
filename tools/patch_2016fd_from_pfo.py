from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import numpy as np
from pypower.ppoption import ppoption
from pypower.runpf import runpf

import sys


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from bpa2matpower import savecase  # noqa: E402
from bpa2matpower.models.mpc import Generator, MATPOWERCase  # noqa: E402
from bpa2matpower.parser.cards import CardParser  # noqa: E402
from bpa2matpower.parser.reader import BPAReader  # noqa: E402
from bpa2matpower.validator.connectivity import check_connectivity  # noqa: E402


DATA_DIR = ROOT / "data"
OUTPUT_DIR = ROOT / "output" / "pfo_patch_trial_2016fd"
DAT_PATH = DATA_DIR / "2016fd.dat"
PFO_PATH = DATA_DIR / "2016FD.pfo"


@dataclass
class DcRecord:
    bus_name: str
    bus_kv: float
    zone: str
    side: str
    loss_mw: float
    loss_mvar: float
    angle_deg: float
    power_mw: float
    dc_kv: float
    current_a: float
    other_bus_name: str
    other_bus_kv: float
    other_zone: str
    line_power_mw: float
    line_loss_mw: float


def build_case_without_ld(dat_path: Path) -> MATPOWERCase:
    reader = BPAReader(str(dat_path))
    lines = reader.read()
    parser = CardParser(reader.base_mva)
    mpc = parser.parse_all([line for line in lines if not line.startswith("LD")])
    mpc.case_name = "2016fd_no_ld_copy"
    return mpc


def parse_pfo_dc_records(pfo_path: Path) -> list[DcRecord]:
    records: list[DcRecord] = []
    for line in pfo_path.read_text(encoding="gb2312", errors="replace").splitlines():
        if not line.startswith("   D-2"):
            continue
        tokens = line.split()
        if len(tokens) < 17:
            continue
        records.append(
            DcRecord(
                bus_name=tokens[1],
                bus_kv=float(tokens[2]),
                zone=tokens[3],
                side=tokens[4],
                loss_mw=float(tokens[5]),
                loss_mvar=float(tokens[6]),
                angle_deg=float(tokens[7]),
                power_mw=float(tokens[8].replace("*", "")),
                dc_kv=float(tokens[9].replace("*", "")),
                current_a=float(tokens[10]),
                other_bus_name=tokens[11],
                other_bus_kv=float(tokens[12]),
                other_zone=tokens[13],
                line_power_mw=float(tokens[14]),
                line_loss_mw=float(tokens[15]),
            )
        )
    return records


def patch_case_with_pfo_dc(base_case: MATPOWERCase, records: Iterable[DcRecord]) -> MATPOWERCase:
    bus_map = {(bus.name, round(bus.baseKV, 1)): bus for bus in base_case.buses}

    for record in records:
        bus = bus_map.get((record.bus_name, round(record.bus_kv, 1)))
        if bus is None:
            continue

        # BPA PFO sign convention in this table matches the current BPA result
        # accounting better when positive values are treated as injections and
        # negative values as withdrawals.
        if record.power_mw >= 0:
            base_case.generators.append(
                Generator(
                    bus=bus.bus_i,
                    Pg=record.power_mw,
                    Qg=0.0,
                    Qmax=9999.0,
                    Qmin=-9999.0,
                    Vg=max(bus.Vm, 1.0),
                    mBase=base_case.baseMVA,
                    status=1,
                    Pmax=max(record.power_mw, 1.0),
                    Pmin=0.0,
                )
            )
        else:
            bus.Pd += -record.power_mw

        # Converter reactive consumption is modeled as local reactive demand.
        bus.Qd += record.loss_mvar

    base_case.case_name = "2016fd_pfo_dc_copy"
    return base_case


def summarize_case(case: MATPOWERCase) -> dict[str, float | int]:
    connectivity = check_connectivity(
        [bus.bus_i for bus in case.buses],
        [(branch.fbus, branch.tbus) for branch in case.branches],
    )
    return {
        "bus_count": len(case.buses),
        "gen_count": len(case.generators),
        "branch_count": len(case.branches),
        "total_load_mw": round(sum(bus.Pd for bus in case.buses), 3),
        "total_load_mvar": round(sum(bus.Qd for bus in case.buses), 3),
        "total_gen_mw": round(sum(gen.Pg for gen in case.generators), 3),
        "net_gen_minus_load_mw": round(
            sum(gen.Pg for gen in case.generators) - sum(bus.Pd for bus in case.buses), 3
        ),
        "num_islands": connectivity.num_islands,
        "isolated_count": len(connectivity.isolated_buses),
    }


def run_pypower_trial(case: MATPOWERCase) -> tuple[bool, str]:
    ppc = {
        "version": "2",
        "baseMVA": float(case.baseMVA),
        "bus": case.get_bus_matrix().astype(float),
        "gen": case.get_gen_matrix().astype(float),
        "branch": case.get_branch_matrix().astype(float),
    }

    zero_rx = (np.abs(ppc["branch"][:, 2]) < 1e-12) & (np.abs(ppc["branch"][:, 3]) < 1e-12)
    ppc["branch"][zero_rx, 3] = 1e-4

    ppopt = ppoption(VERBOSE=0, OUT_ALL=0, PF_ALG=1, PF_MAX_IT=20)
    _, success = runpf(ppc, ppopt)
    return bool(success), f"zero_rx_regularized={int(zero_rx.sum())}"


def write_dc_csv(records: Iterable[DcRecord], path: Path) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "bus_name",
                "bus_kv",
                "zone",
                "side",
                "loss_mw",
                "loss_mvar",
                "angle_deg",
                "power_mw",
                "dc_kv",
                "current_a",
                "other_bus_name",
                "other_bus_kv",
                "other_zone",
                "line_power_mw",
                "line_loss_mw",
            ]
        )
        for record in records:
            writer.writerow(
                [
                    record.bus_name,
                    record.bus_kv,
                    record.zone,
                    record.side,
                    record.loss_mw,
                    record.loss_mvar,
                    record.angle_deg,
                    record.power_mw,
                    record.dc_kv,
                    record.current_a,
                    record.other_bus_name,
                    record.other_bus_kv,
                    record.other_zone,
                    record.line_power_mw,
                    record.line_loss_mw,
                ]
            )


def write_summary(
    path: Path,
    dc_records: list[DcRecord],
    no_ld_summary: dict[str, float | int],
    patched_summary: dict[str, float | int],
    pypower_success: bool,
    pypower_note: str,
) -> None:
    positive_power = sum(max(record.power_mw, 0.0) for record in dc_records)
    negative_power = sum(-min(record.power_mw, 0.0) for record in dc_records)
    reactive_total = sum(record.loss_mvar for record in dc_records)

    lines = [
        "2016FD PFO patch trial",
        "",
        f"dat: {DAT_PATH}",
        f"pfo: {PFO_PATH}",
        "",
        f"dc_record_count: {len(dc_records)}",
        f"dc_positive_power_mw: {positive_power:.3f}",
        f"dc_negative_power_mw: {negative_power:.3f}",
        f"dc_converter_q_mvar: {reactive_total:.3f}",
        "",
        "[no_ld_copy]",
    ]
    lines.extend(f"{k}: {v}" for k, v in no_ld_summary.items())
    lines.extend(
        [
            "",
            "[pfo_dc_copy]",
        ]
    )
    lines.extend(f"{k}: {v}" for k, v in patched_summary.items())
    lines.extend(
        [
            "",
            "[pypower_trial]",
            f"success: {int(pypower_success)}",
            f"note: {pypower_note}",
            "",
            "Notes:",
            "- This is an isolated copy trial and does not overwrite the normal conversion result.",
            "- Base copy is created from 2016fd.dat with LD rows removed.",
            "- PFO D-2 table is then applied as converter-side actual P/Q on that copy.",
        ]
    )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    no_ld_case = build_case_without_ld(DAT_PATH)
    no_ld_summary = summarize_case(no_ld_case)

    dc_records = parse_pfo_dc_records(PFO_PATH)
    patched_case = patch_case_with_pfo_dc(build_case_without_ld(DAT_PATH), dc_records)
    patched_summary = summarize_case(patched_case)

    savecase(no_ld_case, str(OUTPUT_DIR / "case2016fd_no_ld_copy.m"))
    savecase(patched_case, str(OUTPUT_DIR / "case2016fd_pfo_dc_copy.m"))
    write_dc_csv(dc_records, OUTPUT_DIR / "dc_records_from_pfo.csv")

    pypower_success, pypower_note = run_pypower_trial(patched_case)
    write_summary(
        OUTPUT_DIR / "summary.txt",
        dc_records,
        no_ld_summary,
        patched_summary,
        pypower_success,
        pypower_note,
    )

    print(f"Wrote copy trial outputs to: {OUTPUT_DIR}")
    print(f"PYPOWER success: {int(pypower_success)} ({pypower_note})")


if __name__ == "__main__":
    main()
