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
    out_dc_meta = ROOT / "output" / "case2016fd_matpower_mvp_dc_metadata_summary.txt"

    base = convert(str(source), validate=False)
    case, audit = build_matpower_feasibility_case(
        base,
        add_line_plus_shunts=True,
        dcline_use_hlz_terminals=False,
        preferred_ref_name="BJZ500",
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

    dc_lines = list(getattr(base, 'dc_lines', []))
    dc_bus_cards = list(getattr(base, 'dc_bus_cards', []))
    dc_meta_lines = [
        "2016FD DC metadata summary",
        "========================",
        f"dc_line_count: {len(dc_lines)}",
        f"dc_bus_card_count: {len(dc_bus_cards)}",
        f"ld_current_rating_present: {sum(1 for dc in dc_lines if getattr(dc, 'current_rating_amps', 0.0) > 0)}",
        f"ld_line_resistance_present: {sum(1 for dc in dc_lines if getattr(dc, 'line_resistance_ohm', 0.0) > 0)}",
        f"ld_line_inductance_present: {sum(1 for dc in dc_lines if getattr(dc, 'line_inductance_mh', 0.0) > 0)}",
        f"ld_line_capacitance_present: {sum(1 for dc in dc_lines if getattr(dc, 'line_capacitance_uf', 0.0) > 0)}",
        f"ld_miles_present: {sum(1 for dc in dc_lines if getattr(dc, 'miles', 0.0) > 0)}",
        f"bd_bridge_count_present: {sum(1 for bd in dc_bus_cards if getattr(bd, 'bridge_count', 0) > 0)}",
        f"bd_smoothing_reactor_present: {sum(1 for bd in dc_bus_cards if getattr(bd, 'smoothing_reactor_mh', 0.0) > 0)}",
        f"bd_valve_drop_present: {sum(1 for bd in dc_bus_cards if getattr(bd, 'valve_drop_volts', 0.0) > 0)}",
        f"bd_bridge_current_rating_present: {sum(1 for bd in dc_bus_cards if getattr(bd, 'bridge_current_rating_amps', 0.0) > 0)}",
        "",
        "currently affecting effective MATPOWER model:",
        "- LD scheduled/control power -> dcline Pf/Pt heuristic",
        "- LD line_resistance_ohm -> dcline Loss0 heuristic",
        "- LD current_rating_amps -> dcline P limits heuristic",
        "- BD bridge_count + valve_drop_volts -> converter loss heuristic (optional path)",
        "- BD bridge_current_rating_amps -> dcline P limits heuristic (optional path)",
        "",
        "currently preserved but not directly used in PF/OPF effective model:",
        "- LD line_inductance_mh",
        "- LD line_capacitance_uf",
        "- LD miles",
        "- BD smoothing_reactor_mh",
        "- BD rectifier/inverter operation limits",
    ]
    out_dc_meta.write_text("\n".join(dc_meta_lines) + "\n", encoding="utf-8")

    print(f"wrote {out_case}")
    print(f"wrote {out_audit}")
    print(f"wrote {out_summary}")
    print(f"wrote {out_dc_meta}")


if __name__ == "__main__":
    main()
