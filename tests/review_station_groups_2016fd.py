from __future__ import annotations

from collections import defaultdict
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from bpa2matpower import (  # noqa: E402
    apply_line_plus_shunt_heuristic,
    build_matpower_ready_case,
    convert,
)


FOCUS_GROUPS = {
    "JINZ_HUIZ": {
        "BJZ500",
        "JINZ-HLZ",
        "HUIZ-HLZ",
        "DCHZ=",
        "JINZ-POS",
        "JINZ-NEG",
        "HUIZ-POS",
        "HUIZ-NEG",
    },
    "YN01_GD01": {
        "YN01-HLZ",
        "GD01-HLZ",
        "DCSUID=",
        "YN01-POS",
        "YN01-NEG",
        "GD01-POS",
        "GD01-NEG",
    },
}


BUS_HEADER_RE = re.compile(
    r"^(?P<name>\S+)\s+(?P<kv>\d+\.\d)\s+.*?(?P<vpu>\d+\.\d{3})电压pu\s+(?P<card>\S+)\s*$"
)


def parse_pfo_bus_blocks(path: Path) -> dict[tuple[str, float], list[str]]:
    lines = path.read_text(encoding="gb2312", errors="replace").splitlines()
    blocks: dict[tuple[str, float], list[str]] = {}
    i = 0
    while i < len(lines):
        line = lines[i].rstrip()
        m = BUS_HEADER_RE.match(line.strip())
        if not m:
            i += 1
            continue
        name = m.group("name")
        kv = round(float(m.group("kv")), 1)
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
        blocks[(name, kv)] = block
    return blocks


def parse_pfo_bus_vpu(path: Path) -> dict[tuple[str, float], tuple[float, str]]:
    lines = path.read_text(encoding="gb2312", errors="replace").splitlines()
    out: dict[tuple[str, float], tuple[float, str]] = {}
    for line in lines:
        m = BUS_HEADER_RE.match(line.strip())
        if not m:
            continue
        key = (m.group("name"), round(float(m.group("kv")), 1))
        out[key] = (float(m.group("vpu")), m.group("card"))
    return out


def format_bus_line(bus, pfo_vpu_map: dict[tuple[str, float], tuple[float, str]]) -> str:
    pfo = pfo_vpu_map.get((bus.name, round(bus.baseKV, 1)))
    if pfo is None:
        return (
            f"{bus.bus_i:5d} {bus.name:10s} {bus.baseKV:6.1f}kV type={bus.type} "
            f"Vm_ready={bus.Vm:.4f} Vm_pfo=n/a Bs={bus.Bs:.1f} Pd={bus.Pd:.1f} Qd={bus.Qd:.1f}"
        )
    pfo_vpu, pfo_card = pfo
    return (
        f"{bus.bus_i:5d} {bus.name:10s} {bus.baseKV:6.1f}kV type={bus.type} "
        f"Vm_ready={bus.Vm:.4f} Vm_pfo={pfo_vpu:.4f} dVm={bus.Vm - pfo_vpu:+.4f} "
        f"card={pfo_card} Bs={bus.Bs:.1f} Pd={bus.Pd:.1f} Qd={bus.Qd:.1f}"
    )


def main() -> None:
    base = convert(str(ROOT / "data" / "2016fd.dat"), validate=False)
    ready = build_matpower_ready_case(base, add_line_plus_shunts=True)
    ready_without_lplus = build_matpower_ready_case(base, add_line_plus_shunts=False)
    pfo_blocks = parse_pfo_bus_blocks(ROOT / "data" / "2016FD.pfo")
    pfo_vpu_map = parse_pfo_bus_vpu(ROOT / "data" / "2016FD.pfo")

    bus_by_id = {b.bus_i: b for b in ready.buses}
    bus_without_lplus_by_name = {b.name: b for b in ready_without_lplus.buses}
    adjacency: dict[str, set[str]] = defaultdict(set)
    pair_to_branches: dict[tuple[str, str], list[tuple[int, object]]] = defaultdict(list)

    for idx, br in enumerate(ready.branches):
        fn = bus_by_id[br.fbus].name
        tn = bus_by_id[br.tbus].name
        adjacency[fn].add(tn)
        adjacency[tn].add(fn)
        pair_to_branches[tuple(sorted((fn, tn)))].append((idx, br))

    out = ROOT / "output" / "station_group_review_2016fd.txt"
    out.parent.mkdir(parents=True, exist_ok=True)

    with out.open("w", encoding="utf-8") as f:
        f.write("2016FD Converter Station Group Review\n")
        f.write("====================================\n\n")
        f.write("This is a local structural review only. It does not modify conversion logic.\n\n")

        f.write("Global Findings\n")
        f.write("---------------\n")
        f.write("- Minimal MATPOWER repro already showed: two AC islands linked by dcline can solve only with multi-ref, not forced single-ref.\n")
        f.write("- Current ready case keeps dcline terminal P/Q/V close to BPA pfo; remaining risk is local AC station modeling around HLZ/link buses.\n")
        f.write("- This review uses the L+ enabled MATPOWER-ready case as the main baseline.\n")
        f.write("- A no-L+ control is still compared locally to quantify how much Bs is coming from L+ cards.\n\n")

        for label, focus in FOCUS_GROUPS.items():
            one_hop = set(focus)
            for name in list(focus):
                one_hop.update(adjacency.get(name, set()))

            f.write(f"{label}\n")
            f.write(f"{'-' * len(label)}\n")
            f.write("Focus buses:\n")
            for bus in ready.buses:
                if bus.name in focus:
                    f.write(f"  {format_bus_line(bus, pfo_vpu_map)}\n")

            f.write("\nOne-hop buses:\n")
            for name in sorted(one_hop):
                bus = next((b for b in ready.buses if b.name == name), None)
                if bus is not None:
                    f.write(f"  {format_bus_line(bus, pfo_vpu_map)}\n")

            f.write("\nReady branches inside one-hop subgraph:\n")
            for pair in sorted(pair_to_branches):
                if pair[0] not in one_hop or pair[1] not in one_hop:
                    continue
                for idx, br in pair_to_branches[pair]:
                    fn = bus_by_id[br.fbus].name
                    tn = bus_by_id[br.tbus].name
                    f.write(
                        f"  #{idx:5d} {br.branch_type} {br.name} {fn} -> {tn} "
                        f"r={br.r:.6f} x={br.x:.6f} b={br.b:.6f} ratio={br.ratio:.6f}\n"
                    )

            f.write("\nReady dclines touching focus:\n")
            for idx, dc in enumerate(ready.dclines):
                fn = bus_by_id[dc.fbus].name
                tn = bus_by_id[dc.tbus].name
                if fn in focus or tn in focus:
                    f.write(
                        f"  #{idx:2d} {dc.name} {fn} -> {tn} "
                        f"PF={dc.Pf:.3f} PT={dc.Pt:.3f} QF={dc.Qf:.3f} QT={dc.Qt:.3f} "
                        f"VF={dc.Vf:.4f} VT={dc.Vt:.4f}\n"
                    )

            local_line_plus = []
            for idx, lp in enumerate(getattr(ready, "line_plus_cards", [])):
                if lp.from_name in one_hop or lp.to_name in one_hop:
                    local_line_plus.append((idx, lp))

            f.write("\nL+ metadata in one-hop subgraph:\n")
            if not local_line_plus:
                f.write("  none\n")
            else:
                for idx, lp in local_line_plus:
                    f.write(
                        f"  #{idx:3d} {lp.from_name} {lp.from_kv:.1f} -> {lp.to_name} {lp.to_kv:.1f} "
                        f"cct={lp.circuit or '-'} from_mvar={lp.from_mvar:.1f} to_mvar={lp.to_mvar:.1f}\n"
                    )

            f.write("\nBs contribution from L+ relative to no-L+ control:\n")
            changed = False
            for name in sorted(one_hop):
                bus = next((b for b in ready.buses if b.name == name), None)
                if bus is None:
                    continue
                unpatched = bus_without_lplus_by_name.get(name)
                if unpatched is None:
                    continue
                delta = bus.Bs - unpatched.Bs
                if abs(delta) < 1e-9:
                    continue
                changed = True
                pfo = pfo_vpu_map.get((bus.name, round(bus.baseKV, 1)))
                pfo_tag = f" Vm_pfo={pfo[0]:.4f}" if pfo else ""
                f.write(
                    f"  {name:10s} Bs_before={unpatched.Bs:.1f} Bs_after={bus.Bs:.1f} "
                    f"delta={delta:+.1f}{pfo_tag}\n"
                )
            if not changed:
                f.write("  none\n")

            f.write("\nR card metadata touching focus:\n")
            r_found = False
            for idx, rc in enumerate(getattr(ready, "r_cards", [])):
                if rc.from_name in focus or rc.to_name in focus or rc.aux_name in focus:
                    r_found = True
                    f.write(
                        f"  #{idx:3d} {rc.from_name} {rc.from_kv:.1f} -> {rc.to_name} {rc.to_kv:.1f} "
                        f"aux={rc.aux_name} {rc.aux_kv:.1f} cct={rc.circuit or '-'} "
                        f"max_tap={rc.max_tap_kv:.2f} min_tap={rc.min_tap_kv:.2f} num_taps={rc.num_taps}\n"
                    )
            if not r_found:
                f.write("  none\n")

            f.write("\nBD/BM metadata touching focus:\n")
            bd_found = False
            for idx, bd in enumerate(getattr(ready, "dc_bus_cards", [])):
                if bd.bus_name in focus or bd.associated_bus_name in focus:
                    bd_found = True
                    f.write(
                        f"  #{idx:3d} {bd.bus_name} {bd.bus_kv:.1f} zone={bd.zone} "
                        f"assoc={bd.associated_bus_name} {bd.associated_bus_kv:.1f} values={bd.values}\n"
                    )
            if not bd_found:
                f.write("  none\n")

            f.write("\nPFO local bus blocks:\n")
            for name in sorted(one_hop):
                bus = next((b for b in ready.buses if b.name == name), None)
                if bus is None:
                    continue
                block = pfo_blocks.get((name, round(bus.baseKV, 1)))
                if block is None:
                    continue
                f.write(f"  [{name} {bus.baseKV:.1f}]\n")
                for line in block:
                    f.write(f"    {line}\n")

            f.write("\nDerived notes:\n")
            if label == "YN01_GD01":
                f.write("  - Ready case keeps three near-zero YN01-HLZ <-> CXHLZ50 links. PFO also shows one aggregate plus circuit 1 and 2 entries, so this is not automatically a duplicate-parse bug.\n")
                f.write("  - One-hop neighborhood contains four L+ cards on XIAOW50/JAQ50 <-> CXHLZ50, and they now contribute about -708 MVar to CXHLZ50 relative to the no-L+ control.\n")
                f.write("  - Initial Vm on GD01-HLZ and DCSUID= are far below PFO solved values (~1.01 and ~1.06 pu respectively).\n")
            if label == "JINZ_HUIZ":
                f.write("  - This group has no one-hop L+ metadata, so its remaining gap is less likely to be from missing L+ shunts.\n")
                f.write("  - Initial Vm on JINZ-HLZ, HUIZ-HLZ and DCHZ= are below PFO solved values (1.05, 1.016, 1.067 pu).\n")
                f.write("  - AC side is split into BJZ500-side and DCHZ=-side, coupled only through the DC poles, which matches BPA semantics and should remain multi-ref in MATPOWER.\n")
            f.write("\n\n")

    print(f"wrote {out}")


if __name__ == "__main__":
    main()
