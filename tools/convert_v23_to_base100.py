"""
convert_v23_to_base100.py

Take the working v23 case (baseMVA=100000, sf=10) and
convert to baseMVA=100 by properly scaling all per-unit values.

Z_pu_new = Z_pu_old * (100 / 100000) = Z_pu_old * 0.001
P_pu_new = P_pu_old * (100000 / 100) = P_pu_old * 1000

Input:  output/case2016fd_v23.m (baseMVA=100000)
Output: output/case2016fd_v23_base100.m (baseMVA=100)
"""

import re
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent
INPUT_FILE = PROJECT_ROOT / "output" / "case2016fd_v23.m"
OUTPUT_FILE = PROJECT_ROOT / "output" / "case2016fd_v23_base100.m"

OLD_BASE = 100000.0
NEW_BASE = 100.0
Z_SCALE = NEW_BASE / OLD_BASE  # 0.001
S_SCALE = OLD_BASE / NEW_BASE  # 1000


def format_float(val):
    if abs(val) < 1e-15:
        return '0'
    if abs(val) >= 100:
        return f'{val:.4f}'
    if abs(val) >= 10:
        return f'{val:.5f}'
    if abs(val) >= 1:
        return f'{val:.6f}'
    if abs(val) >= 0.1:
        return f'{val:.7f}'
    if abs(val) >= 0.01:
        return f'{val:.8f}'
    return f'{val:.10f}'


def main():
    print(f"Converting v23: baseMVA {OLD_BASE:.0f} -> {NEW_BASE:.0f}")
    print(f"  Z scale: {Z_SCALE}, S scale: {S_SCALE}")

    with open(INPUT_FILE, 'r', encoding='utf-8', errors='replace') as f:
        content = f.read()

    # 1. Change baseMVA
    content = re.sub(r'mpc\.baseMVA\s*=\s*[\d.]+;', f'mpc.baseMVA = {NEW_BASE:.1f};', content)

    # 2. Scale branch impedances
    m = re.search(r'(mpc\.branch\s*=\s*\[)(.*?)(\];)', content, re.DOTALL)
    br_lines_str = m.group(2)
    br_lines = [l.strip() for l in br_lines_str.split('\n') if l.strip() and not l.strip().startswith('%')]

    new_br_lines = []
    for l in br_lines:
        parts = l.replace(';', '').split()
        br = [float(x) for x in parts[:13]]
        br[2] *= Z_SCALE  # R
        br[3] *= Z_SCALE  # X
        br[4] *= Z_SCALE  # B (charging)

        # Format
        out = [str(int(br[0])), str(int(br[1])),
               format_float(br[2]), format_float(br[3]), format_float(br[4])]
        for j in range(5, 8):
            out.append(format_float(br[j]) if j < len(br) else '0')
        out.append(format_float(br[8]) if len(br) > 8 else '0')
        out.append(format_float(br[9]) if len(br) > 9 else '0')
        out.append(str(int(br[10])) if len(br) > 10 else '1')
        for j in range(11, 13):
            out.append(format_float(br[j]) if j < len(br) else ('-360' if j == 11 else '360'))
        new_br_lines.append('\t' + '\t'.join(out) + ';')

    new_br_text = '\n'.join(new_br_lines)
    content = content[:m.start(1)] + m.group(1) + '\n' + new_br_text + '\n' + m.group(3) + content[m.end(3):]

    # 3. Bus power values (Pd, Qd) and gen power values (Pg, Qg) are in PHYSICAL MW
    #    They do NOT change with baseMVA. Only per-unit impedances scale.
    #    So we keep bus and gen matrices as-is.

    # Update case name
    content = content.replace('2016FD_CLEAN_SPLIT', '2016FD_V23_BASE100')
    content = content.replace('2016FD_V23', '2016FD_V23_BASE100')

    with open(OUTPUT_FILE, 'w', encoding='utf-8', newline='\n') as f:
        f.write(content)

    # Verify
    X_pu = [float(l.replace(';','').split()[3]) for l in new_br_lines]
    # Parse gen and bus totals from original content
    gm = re.search(r'mpc\.gen\s*=\s*\[(.*?)\];', content, re.DOTALL)
    gen_lines_raw = [l.strip() for l in gm.group(1).split('\n') if l.strip() and not l.strip().startswith('%')] if gm else []
    bm = re.search(r'mpc\.bus\s*=\s*\[(.*?)\];', content, re.DOTALL)
    bus_lines_raw = [l.strip() for l in bm.group(1).split('\n') if l.strip() and not l.strip().startswith('%')] if bm else []
    Pg_MW = sum(float(l.replace(';','').split()[1]) for l in gen_lines_raw if len(l.replace(';','').split()) >= 2)
    Pd_MW = sum(float(l.replace(';','').split()[2]) for l in bus_lines_raw if len(l.replace(';','').split()) >= 3)

    print(f"Output: {OUTPUT_FILE} ({OUTPUT_FILE.stat().st_size / 1024:.0f} KB)")
    print(f"X_pu range: {min(X_pu):.6f} to {max(X_pu):.4f}, mean={sum(X_pu)/len(X_pu):.6f}")
    print(f"Pg={Pg_MW:.0f} MW ({Pg_MW/NEW_BASE:.1f} pu), Pd={Pd_MW:.0f} MW ({Pd_MW/NEW_BASE:.1f} pu)")
    print("Done")


if __name__ == '__main__':
    main()
