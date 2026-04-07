from __future__ import annotations

from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from bpa2matpower import collect_converter_transformers, build_matpower_ready_case, convert  # noqa: E402


BUS_HEADER_RE = re.compile(
    r"^(?P<name>\S+)\s+(?P<kv>\d+\.\d)\s+.*?(?P<vpu>\d+\.\d{3})电压pu\s+(?P<card>\S+)\s*$"
)
PAIR_RE = re.compile(r"(?P<low>\d+\.\d+)/(?P<high>\d+\.\d+)")


def parse_pfo_blocks(path: Path) -> dict[tuple[str, float], list[str]]:
    lines = path.read_text(encoding="gb2312", errors="replace").splitlines()
    blocks: dict[tuple[str, float], list[str]] = {}
    i = 0
    while i < len(lines):
        line = lines[i].rstrip()
        m = BUS_HEADER_RE.match(line.strip())
        if not m:
            i += 1
            continue
        key = (m.group("name"), round(float(m.group("kv")), 1))
        block = [line]
        i += 1
        while i < len(lines):
            nxt = lines[i].rstrip()
            if not nxt.strip():
                break
            if BUS_HEADER_RE.match(nxt.strip()):
                break
            if nxt.startswith("       ") or nxt.startswith("     ") or nxt.startswith("                                      "):
                block.append(nxt)
                i += 1
                continue
            break
        blocks[key] = block
    return blocks


def find_commutating_kv(block: list[str], hlz_name: str) -> float | None:
    for line in block:
        if hlz_name not in line:
            continue
        m = PAIR_RE.search(line)
        if not m:
            continue
        try:
            return float(m.group("high"))
        except ValueError:
            continue
    return None


def main() -> None:
    base = convert(str(ROOT / "data" / "2016fd.dat"), validate=False)
    ready = build_matpower_ready_case(base, add_line_plus_shunts=True)
    pfo_blocks = parse_pfo_blocks(ROOT / "data" / "2016FD.pfo")
    records = collect_converter_transformers(base)

    out = ROOT / "output" / "converter_transformer_review_2016fd.txt"
    out.parent.mkdir(parents=True, exist_ok=True)

    with out.open("w", encoding="utf-8") as f:
        f.write("2016FD Converter Transformer Review\n")
        f.write("=================================\n\n")
        f.write("This report compares parsed T+R card information against BPA pfo local transformer indications.\n")
        f.write("It does not modify the case.\n\n")

        rows = []
        for rec in records:
            bd = rec.dc_bus_card
            br = rec.branch
            rc = rec.r_card
            block = pfo_blocks.get((bd.bus_name, round(bd.bus_kv, 1)))
            pfo_comm_kv = find_commutating_kv(block or [], bd.associated_bus_name)
            ratio_from_pfo = None
            if pfo_comm_kv is not None and bd.associated_bus_kv > 0:
                ratio_from_pfo = pfo_comm_kv / bd.associated_bus_kv
            rows.append((bd, br, rc, pfo_comm_kv, ratio_from_pfo))

        rows.sort(key=lambda item: (item[0].associated_bus_name, item[0].bus_name))

        f.write("Columns\n")
        f.write("-------\n")
        f.write("- current_ratio: current MATPOWER branch ratio (0 means nominal tap in MATPOWER)\n")
        f.write("- pfo_comm_kv: commutating-side kV inferred from BPA pfo bus block line like 217.0/590.8\n")
        f.write("- inferred_ratio: pfo_comm_kv / HLZ base kV\n")
        f.write("- large_gap: inferred_ratio differs from nominal (1.0) by more than 2%\n\n")

        for bd, br, rc, pfo_comm_kv, ratio_from_pfo in rows:
            branch_ratio = br.ratio if br is not None else None
            large_gap = ratio_from_pfo is not None and abs(ratio_from_pfo - 1.0) > 0.02
            f.write(
                f"{bd.associated_bus_name:10s} {bd.associated_bus_kv:6.1f} -> "
                f"{bd.bus_name:10s} {bd.bus_kv:6.1f} | "
                f"current_ratio={branch_ratio if branch_ratio is not None else 'missing'} | "
                f"max_tap={rc.max_tap_kv if rc else 'n/a'} min_tap={rc.min_tap_kv if rc else 'n/a'} "
                f"num_taps={rc.num_taps if rc else 'n/a'} | "
                f"pfo_comm_kv={pfo_comm_kv if pfo_comm_kv is not None else 'n/a'} | "
                f"inferred_ratio={ratio_from_pfo if ratio_from_pfo is not None else 'n/a'} | "
                f"large_gap={large_gap}\n"
            )

        f.write("\nPriority Signals\n")
        f.write("----------------\n")
        for bd, br, rc, pfo_comm_kv, ratio_from_pfo in rows:
            if ratio_from_pfo is None:
                continue
            if abs(ratio_from_pfo - 1.0) <= 0.02:
                continue
            current_ratio = br.ratio if br is not None else None
            f.write(
                f"- {bd.associated_bus_name} -> {bd.bus_name}: inferred_ratio={ratio_from_pfo:.4f}, "
                f"current_ratio={f'{current_ratio:.4f}' if current_ratio is not None else 'missing'}\n"
            )

    print(f"wrote {out}")


if __name__ == "__main__":
    main()
