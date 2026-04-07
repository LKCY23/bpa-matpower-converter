from __future__ import annotations

from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from bpa2matpower import collect_converter_transformers, convert  # noqa: E402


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


def family(name: str) -> str:
    if name.endswith("-POS") or name.endswith("-NEG"):
        return name[:-4]
    return name


def main() -> None:
    base = convert(str(ROOT / "data" / "2016fd.dat"), validate=False)
    records = collect_converter_transformers(base)
    pfo_blocks = parse_pfo_blocks(ROOT / "data" / "2016FD.pfo")

    out = ROOT / "output" / "converter_tap_position_review_2016fd.txt"
    out.parent.mkdir(parents=True, exist_ok=True)

    with out.open("w", encoding="utf-8") as f:
        f.write("2016FD Converter Tap Position Review\n")
        f.write("===================================\n\n")
        f.write("This report uses pfo only for diagnostic comparison.\n\n")
        f.write("Columns\n")
        f.write("-------\n")
        f.write("- tap_pos = (pfo_comm_kv - min_tap) / (max_tap - min_tap)\n")
        f.write("- tap_pos near 0 means near minimum tap, near 1 means near maximum tap\n\n")

        rows = []
        for rec in records:
            rc = rec.r_card
            if rc is None or rc.max_tap_kv <= rc.min_tap_kv:
                continue
            block = pfo_blocks.get((rec.converter_name, round(rec.converter_kv, 1)))
            pfo_comm_kv = find_commutating_kv(block or [], rec.hlz_name)
            if pfo_comm_kv is None:
                continue
            tap_pos = (pfo_comm_kv - rc.min_tap_kv) / (rc.max_tap_kv - rc.min_tap_kv)
            rows.append((family(rec.converter_name), rec, pfo_comm_kv, tap_pos))

        rows.sort(key=lambda item: (item[0], item[1].converter_name))

        current_family = None
        family_vals: list[float] = []
        for fam, rec, pfo_comm_kv, tap_pos in rows:
            if fam != current_family:
                if current_family is not None and family_vals:
                    avg = sum(family_vals) / len(family_vals)
                    f.write(f"  family_avg_tap_pos={avg:.3f}\n\n")
                current_family = fam
                family_vals = []
                f.write(f"[{fam}]\n")
            family_vals.append(tap_pos)
            f.write(
                f"  {rec.hlz_name:10s} -> {rec.converter_name:10s} "
                f"max={rec.r_card.max_tap_kv:.2f} min={rec.r_card.min_tap_kv:.2f} "
                f"pfo_comm_kv={pfo_comm_kv:.2f} tap_pos={tap_pos:.3f} num_taps={rec.r_card.num_taps}\n"
            )
        if current_family is not None and family_vals:
            avg = sum(family_vals) / len(family_vals)
            f.write(f"  family_avg_tap_pos={avg:.3f}\n\n")

        f.write("Observed Clusters\n")
        f.write("-----------------\n")
        f.write("- Most projects cluster around lower-third of tap range (~0.25 to ~0.32).\n")
        f.write("- JINZ/HUIZ are a clear outlier near the top of the available range (~0.84 to ~0.86).\n")
        f.write("- This suggests a single universal fixed-tap rule is unlikely to fit all projects.\n")

    print(f"wrote {out}")


if __name__ == "__main__":
    main()
