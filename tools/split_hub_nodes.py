"""
split_hub_nodes.py

Split hub nodes in MATPOWER case that exceed BPA's 50-branch-per-node limit.
Input:  output/case2016fd_clean_renum.m
Output: output/case2016fd_clean_split.m
"""

import re
import copy
from pathlib import Path
from collections import defaultdict

PROJECT_ROOT = Path(__file__).parent.parent
INPUT_FILE = PROJECT_ROOT / "output" / "case2016fd_clean_renum.m"
OUTPUT_FILE = PROJECT_ROOT / "output" / "case2016fd_clean_split.m"

LINK_R = 0.0
LINK_X = 0.0001
LINK_B = 0.0

SPLIT_PLAN = {
    20: 4,     # BUS0020 22kV, 174T, gen
    948: 4,    # BUS0948 525kV, 171T
    946: 3,    # BUS0946 525kV, 117T
    954: 2,    # BUS0954 525kV, 68T
    22: 2,     # BUS0022 22kV, 52T, gen
    1117: 2,   # BUS1117 230kV, 58T
    83: 2,     # BUS0083 20kV, 58T, gen
    1744: 2,   # BUS1744 230kV, 72T
}


def parse_section(content, keyword):
    m = re.search(rf'{keyword}\s*=\s*\[(.*?)\];', content, re.DOTALL)
    if not m:
        return []
    result = []
    for line in m.group(1).strip().split('\n'):
        s = line.strip().rstrip(';')
        if not s or s.startswith('%'):
            continue
        parts = s.split()
        if parts:
            result.append(parts)
    return result


def build_bus_map(buses):
    m = {}
    for i, parts in enumerate(buses):
        m[int(parts[0])] = (i, parts)
    return m


def assign_buckets(branches, bus_i, bus_map, n_parts):
    """Assign branches connected to bus_i into n_parts buckets by voltage level."""
    by_kv = defaultdict(list)
    for idx, br in enumerate(branches):
        fb = int(br[0]); tb = int(br[1])
        if fb == bus_i:
            other = tb
        elif tb == bus_i:
            other = fb
        else:
            continue
        other_kv = float(bus_map[other][1][9])
        by_kv[round(other_kv)].append(idx)

    buckets = [[] for _ in range(n_parts)]
    for kv, idxs in sorted(by_kv.items()):
        for j, idx in enumerate(idxs):
            buckets[j % n_parts].append(idx)
    return buckets


def fmt_line(parts):
    return '\t' + '\t'.join(parts) + ';'


def rebuild_section(content, keyword, lines):
    pattern = rf'({keyword}\s*=\s*\[)(.*?)(\];)'
    repl = r'\1\n' + '\n'.join(lines) + r'\n\3'
    return re.sub(pattern, repl, content, count=1, flags=re.DOTALL)


def main():
    print("=" * 60)
    print("Hub Node Split Script")
    print("=" * 60)

    # 1. Read
    print(f"\nReading: {INPUT_FILE}")
    with open(INPUT_FILE, 'r', encoding='utf-8') as f:
        content = f.read()

    buses = parse_section(content, r'mpc\.bus')
    gens = parse_section(content, r'mpc\.gen')
    branches = parse_section(content, r'mpc\.branch')
    print(f"  Buses: {len(buses)}, Gens: {len(gens)}, Branches: {len(branches)}")

    all_buses = list(buses)
    all_branches = list(branches)
    all_gens = list(gens)
    new_bus_total = 0
    new_br_total = 0

    max_id = max(int(b[0]) for b in all_buses)
    next_id = max_id + 1

    # 2. Split each hub
    for bus_i, n_parts in SPLIT_PLAN.items():
        bus_map = build_bus_map(all_buses)
        _, orig = bus_map[bus_i]
        kv = float(orig[9])
        pd = float(orig[2])
        qd = float(orig[3])
        btype = int(orig[1])
        has_gen = bus_i in {int(g[0]) for g in all_gens}

        print(f"\nSplitting BUS{bus_i} ({kv}kV, type={btype}): into {n_parts}")
        print(f"  Has gen: {has_gen}, Pd={pd}, Qd={qd}")

        buckets = assign_buckets(all_branches, bus_i, bus_map, n_parts)
        print(f"  Branch dist: {' | '.join(str(len(b)) for b in buckets)}")

        # Create child buses
        child_ids = [bus_i]
        for _ in range(1, n_parts):
            child_ids.append(next_id)
            next_id += 1

        # Child bus entries (except first = original)
        for cid in child_ids[1:]:
            cp = copy.deepcopy(orig)
            cp[0] = str(cid)
            cp[2] = '0'; cp[3] = '0'; cp[4] = '0'; cp[5] = '0'
            if has_gen:
                cp[1] = '1'  # PQ
            all_buses.append(cp)
            new_bus_total += 1

        # Redirect branches
        for k, bucket in enumerate(buckets):
            target = child_ids[k]
            for idx in bucket:
                br = all_branches[idx]
                if int(br[0]) == bus_i:
                    br[0] = str(target)
                if int(br[1]) == bus_i:
                    br[1] = str(target)

        # Add link branches (chain)
        for k in range(n_parts - 1):
            link = [
                str(child_ids[k]), str(child_ids[k+1]),
                f'{LINK_R:.6f}', f'{LINK_X:.6f}', f'{LINK_B:.6f}',
                '0', '0', '0', '1.0', '0', '1', '-360', '360'
            ]
            all_branches.append(link)
            new_br_total += 1
        print(f"  Link branches: {n_parts - 1}")

    # 3. Rebuild content
    bus_lines = [fmt_line(b) for b in all_buses]
    gen_lines = [fmt_line(g) for g in all_gens]
    br_lines = [fmt_line(b) for b in all_branches]

    new_content = content
    new_content = rebuild_section(new_content, r'mpc\.bus', bus_lines)
    new_content = rebuild_section(new_content, r'mpc\.gen', gen_lines)
    new_content = rebuild_section(new_content, r'mpc\.branch', br_lines)
    new_content = new_content.replace('case2016fd_clean_renum', 'case2016fd_clean_split')
    new_content = re.sub(r'Bus count: \d+.*', f'Bus count: {len(all_buses)} (split hub nodes)', new_content)
    new_content = re.sub(r'Gen count: \d+.*', f'Gen count: {len(all_gens)}', new_content)
    new_content = re.sub(r'Branch count: \d+.*', f'Branch count: {len(all_branches)}', new_content)

    # 4. Write
    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_FILE, 'w', encoding='utf-8') as f:
        f.write(new_content)

    print(f"\nOutput: {OUTPUT_FILE}")
    print(f"  Buses: {len(all_buses)} (+{new_bus_total})")
    print(f"  Branches: {len(all_branches)} (+{new_br_total} links)")
    print(f"  Gens: {len(all_gens)} (unchanged)")

    # 5. Verify
    print("\n=== Verification ===")
    bus_ids = {int(b[0]) for b in all_buses}

    orphan_gen = [g for g in all_gens if int(g[0]) not in bus_ids]
    print(f"Orphan gen refs: {len(orphan_gen)}" + (f" {orphan_gen}" if orphan_gen else " OK"))

    orphan_br = 0
    for br in all_branches:
        if int(br[0]) not in bus_ids or int(br[1]) not in bus_ids:
            orphan_br += 1
    print(f"Orphan branch refs: {orphan_br}" + (" FAIL" if orphan_br else " OK"))

    deg = defaultdict(int)
    for br in all_branches:
        deg[int(br[0])] += 1
        deg[int(br[1])] += 1
    over50 = [(b, d) for b, d in deg.items() if d > 50]
    print(f"Nodes >50 branches: {len(over50)}" + (f" {over50}" if over50 else " OK"))

    # Check split nodes specifically
    for bus_i in SPLIT_PLAN:
        children = [bus_i] + [c for c in range(max_id+1, next_id) if c in bus_ids]
        for c in children:
            if c in deg:
                print(f"  BUS{c}: {deg[c]} branches")

    print("\nDone!")


if __name__ == '__main__':
    main()
