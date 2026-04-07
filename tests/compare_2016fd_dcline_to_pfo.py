from pathlib import Path
import csv
import sys

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from bpa2matpower import build_matpower_ready_case, convert  # noqa: E402


def parse_pfo_rows(path: Path) -> list[dict]:
    rows = []
    lines = path.read_text(encoding="gb2312", errors="replace").splitlines()
    vpu_map = {}

    for line in lines:
        if "电压pu BD" in line and "功率" in line and "电流" in line:
            t = line.split()
            try:
                name = t[0]
                kv = float(t[1])
                vpu = float(t[-2].replace("电压pu", ""))
                vpu_map[(name, round(kv, 1))] = vpu
            except Exception:
                pass

    for line in lines:
        if not line.startswith("   D-2"):
            continue
        t = line.split()
        if len(t) < 17:
            continue
        rows.append(
            {
                "name": t[1],
                "kv": float(t[2]),
                "side": t[4],
                "q_mvar": float(t[6]),
                "p_mw": float(t[8].replace("*", "")),
                "v_pu": vpu_map.get((t[1], round(float(t[2]), 1)), ""),
                "other_name": t[11],
                "other_kv": float(t[12]),
            }
        )
    return rows


def compare_case(case_name: str, use_hlz_terminals: bool) -> list[list]:
    base = convert(str(ROOT / "data" / "2016fd.dat"), validate=False)
    ready = build_matpower_ready_case(base, dcline_use_hlz_terminals=use_hlz_terminals)
    pfo_rows = parse_pfo_rows(ROOT / "data" / "2016FD.pfo")
    id_by_name = {(b.name, round(b.baseKV, 1)): b.bus_i for b in ready.buses}
    rows = []

    for row in pfo_rows:
        bus_id = id_by_name.get((row["name"], round(row["kv"], 1)))
        if bus_id is None:
            continue
        dc_match = None
        side = ""
        for dc in ready.dclines:
            if dc.fbus == bus_id:
                dc_match = dc
                side = "from"
                break
            if dc.tbus == bus_id:
                dc_match = dc
                side = "to"
                break
        if dc_match is None:
            continue

        ready_p = dc_match.Pf if side == "from" else (-dc_match.Pt if row["p_mw"] < 0 else dc_match.Pt)
        ready_q = -dc_match.Qf if side == "from" else -dc_match.Qt
        ready_v = dc_match.Vf if side == "from" else dc_match.Vt
        rows.append(
            [
                case_name,
                row["name"],
                row["kv"],
                row["side"],
                row["p_mw"],
                row["q_mvar"],
                row["v_pu"],
                ready_p,
                ready_q,
                ready_v,
                dc_match.name,
            ]
        )
    return rows


def main() -> None:
    out = ROOT / "output" / "dcline_vs_pfo_2016fd.csv"
    rows = []
    rows.extend(compare_case("ready_bd_port", use_hlz_terminals=False))
    rows.extend(compare_case("ready_hlz_port", use_hlz_terminals=True))

    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "case_name",
                "bus_name",
                "bus_kv",
                "side",
                "pfo_p_mw",
                "pfo_q_mvar",
                "pfo_v_pu",
                "ready_p_mw",
                "ready_q_mvar",
                "ready_v_pu",
                "ready_dcline_name",
            ]
        )
        writer.writerows(rows)

    print(f"wrote {out}")


if __name__ == "__main__":
    main()
