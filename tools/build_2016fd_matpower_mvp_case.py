from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from bpa2matpower import build_matpower_feasibility_case, convert, savecase, write_feasibility_audit  # noqa: E402


def main() -> None:
    source = ROOT / "data" / "2016fd.dat"
    out_case = ROOT / "output" / "case2016fd_matpower_mvp.m"
    out_audit = ROOT / "output" / "case2016fd_matpower_mvp_audit.txt"
    out_summary = ROOT / "output" / "case2016fd_matpower_mvp_summary.txt"

    base = convert(str(source), validate=False)
    case, audit = build_matpower_feasibility_case(
        base,
        add_line_plus_shunts=True,
        dcline_use_hlz_terminals=False,
        preferred_ref_name="YANTAG1",
    )

    out_case.parent.mkdir(parents=True, exist_ok=True)
    savecase(case, str(out_case))
    write_feasibility_audit(audit, out_audit)

    summary = case.summary()
    lines = [
        "2016FD MATPOWER MVP summary",
        "===========================",
        f"case_name: {summary['case_name']}",
        f"bus_count: {summary['bus_count']}",
        f"gen_count: {summary['gen_count']}",
        f"branch_count: {summary['branch_count']}",
        f"dcline_count: {summary['dcline_count']}",
        f"total_load_mw: {summary['total_load_MW']:.3f}",
        f"total_load_mvar: {summary['total_load_MVAr']:.3f}",
        f"total_generation_mw: {summary['total_generation_MW']:.3f}",
        f"slack_bus: {summary['slack_bus']}",
    ]
    out_summary.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {out_case}")
    print(f"wrote {out_audit}")
    print(f"wrote {out_summary}")


if __name__ == "__main__":
    main()
