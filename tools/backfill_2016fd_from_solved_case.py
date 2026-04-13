"""Backfill solved MATPOWER operating-point values into a static baked case.

This tool loads the MVP case from source, finds the solved PF or OPF case,
backfills the solved bus/gen/dcline operating-point values, and emits a
baked static case for final runpf validation.
"""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from bpa2matpower import (
    backfill_from_solved_matpower_case,
    build_matpower_feasibility_case,
    convert,
    savecase,
)


def main() -> None:
    solved_candidates = [
        ROOT / "output" / "case2016fd_matpower_mvp_pf_solved.m",
        ROOT / "output" / "case2016fd_matpower_mvp_opf_solved.m",
    ]
    solved_path = next((path for path in solved_candidates if path.exists()), None)
    if solved_path is None:
        raise FileNotFoundError(
            "No solved MATPOWER case found. Expected case2016fd_matpower_mvp_pf_solved.m "
            "or case2016fd_matpower_mvp_opf_solved.m in output/."
        )

    base = convert(str(ROOT / "data" / "2016fd.dat"), validate=False)
    mvp_case, _ = build_matpower_feasibility_case(
        base,
        add_line_plus_shunts=True,
        dcline_use_hlz_terminals=False,
        preferred_ref_name="YANTAG1",
    )
    baked = backfill_from_solved_matpower_case(mvp_case, str(solved_path))

    out_case = ROOT / "output" / "case2016fd_matpower_mvp_baked.m"
    out_summary = ROOT / "output" / "case2016fd_matpower_mvp_baked_summary.txt"
    savecase(baked, str(out_case))

    summary = baked.summary()
    lines = [
        "2016FD MATPOWER baked case summary",
        "=================================",
        f"source_solution: {solved_path.name}",
        f"case_name: {summary['case_name']}",
        f"bus_count: {summary['bus_count']}",
        f"gen_count: {summary['gen_count']}",
        f"branch_count: {summary['branch_count']}",
        f"dcline_count: {summary['dcline_count']}",
        f"slack_bus: {summary['slack_bus']}",
        f"total_load_mw: {summary['total_load_MW']:.3f}",
        f"total_generation_mw: {summary['total_generation_MW']:.3f}",
    ]
    out_summary.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {out_case}")
    print(f"wrote {out_summary}")


if __name__ == "__main__":
    main()