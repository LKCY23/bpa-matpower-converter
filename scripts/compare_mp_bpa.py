#!/usr/bin/env python3
"""Compare MATPOWER .m and BPA .dat data for ACTIVSg70k."""
import sys, io, re, math
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

# === Parse MATPOWER ===
with open(r'C:\Users\admin\Downloads\case_ACTIVSg70k.m', 'r', encoding='utf-8', errors='replace') as f:
    content = f.read()

gen_match = re.search(r'mpc\.gen\s*=\s*\[(.*?)\];', content, re.DOTALL)
gen_lines = [l.strip() for l in gen_match.group(1).split('\n') if l.strip() and not l.strip().startswith('%')]
branch_match = re.search(r'mpc\.branch\s*=\s*\[(.*?)\];', content, re.DOTALL)
branch_lines = [l.strip() for l in branch_match.group(1).split('\n') if l.strip() and not l.strip().startswith('%')]

mp_gen = {}
for line in gen_lines:
    p = line.replace(';','').split()
    bus_i = int(p[0])
    pg, qg, qmax, qmin, vg = float(p[1]), float(p[2]), float(p[3]), float(p[4]), float(p[5])
    status = int(p[7]) if len(p)>7 else 1
    pmax = float(p[8]) if len(p)>8 else pg
    if status > 0:
        if bus_i not in mp_gen:
            mp_gen[bus_i] = {'pg':0,'pmax':0,'qmax':0,'qmin':0,'qg':0,'vg':vg}
        mp_gen[bus_i]['pg'] += pg
        mp_gen[bus_i]['pmax'] += pmax
        mp_gen[bus_i]['qmax'] += qmax
        mp_gen[bus_i]['qmin'] += qmin
        mp_gen[bus_i]['qg'] += qg
        mp_gen[bus_i]['vg'] = vg

mp_branch = {}
for line in branch_lines:
    p = line.replace(';','').split()
    fbus, tbus, r, x, b_val = int(p[0]), int(p[1]), float(p[2]), float(p[3]), float(p[4])
    tap = float(p[8]) if len(p)>8 and float(p[8])!=0 else 1.0
    status = int(p[10]) if len(p)>10 else 1
    if status > 0:
        key = (fbus, tbus) if fbus < tbus else (tbus, fbus)
        mp_branch[key] = {'r': r, 'x': x, 'b': b_val, 'tap': tap}

# === Parse BPA ===
with open(r'G:\Large-scale Grid Power Flow Calculation Example Project\output\case_ACTIVSg70k_for_bpa_v5.dat', 'r', encoding='utf-8', errors='replace') as f:
    dat = f.read()

bpa_gen = {}
bpa_branch = {}

for line in dat.split('\n'):
    if not line: continue
    card = line[0]

    if card == 'B':
        subtype = line[1]
        header = line[6:20]
        name = header[:8].strip()
        bus_i = None
        if name.startswith('BUS'):
            try: bus_i = int(name[3:])
            except: pass
        elif name.startswith('B') and len(name) <= 7:
            try: bus_i = int(name[1:])
            except: pass
        if bus_i is None: continue

        if subtype in ('S', 'Q', 'L'):
            pg_str = line[42:47].strip() if len(line)>42 else ''
            pmax_str = line[38:42].strip() if len(line)>38 else ''
            qmax_str = line[47:52].strip() if len(line)>47 else ''
            qmin_str = line[52:57].strip() if len(line)>52 else ''
            vset_str = line[57:61].strip() if len(line)>57 else ''
            pg = float(pg_str) if pg_str else 0
            pmax = float(pmax_str) if pmax_str else 0
            qmax = float(qmax_str) if qmax_str else 0
            qmin = float(qmin_str) if qmin_str else 0
            if vset_str:
                try:
                    vset_raw = float(vset_str)
                    vset = vset_raw/1000.0 if vset_raw > 100 else vset_raw
                except:
                    vset = 1.0
            else:
                vset = 1.0
            bpa_gen[bus_i] = {'pg':pg,'pmax':pmax,'qmax':qmax,'qmin':qmin,'vset':vset,'type':subtype}

    elif card in ('L', 'T'):
        if len(line) < 50: continue
        name1 = line[6:14].strip()
        name2 = line[19:27].strip()

        bus1 = None
        if name1.startswith('BUS'):
            try: bus1 = int(name1[3:])
            except: pass
        elif name1.startswith('B') and len(name1) <= 7:
            try: bus1 = int(name1[1:])
            except: pass

        bus2 = None
        if name2.startswith('BUS'):
            try: bus2 = int(name2[3:])
            except: pass
        elif name2.startswith('B') and len(name2) <= 7:
            try: bus2 = int(name2[1:])
            except: pass

        if bus1 is None or bus2 is None: continue

        r_str = line[38:44].strip() if len(line)>38 else ''
        x_str = line[44:50].strip() if len(line)>44 else ''

        try: r = float(r_str) if r_str else 0
        except: r = 0
        try: x = float(x_str) if x_str else 0
        except: x = 0

        b_val = 0
        if card == 'L' and len(line) > 56:
            b_str = line[56:62].strip()
            try:
                b_val = float(b_str) if b_str else 0
                b_val = b_val * 2  # BPA B/2 -> B
            except: pass

        key = (bus1, bus2) if bus1 < bus2 else (bus2, bus1)
        bpa_branch[key] = {'r': r, 'x': x, 'b': b_val, 'card': card}

# === COMPARISON ===
print('=' * 60)
print('GENERATOR COMPARISON')
print('=' * 60)
print(f'MATPOWER gen buses: {len(mp_gen)}, BPA gen buses: {len(bpa_gen)}')

# Check for missing generators
mp_set = set(mp_gen.keys())
bpa_set = set(bpa_gen.keys())
missing_in_bpa = mp_set - bpa_set
extra_in_bpa = bpa_set - mp_set

if missing_in_bpa:
    print(f'Generators MISSING in BPA: {len(missing_in_bpa)}')
    for bus_i in sorted(missing_in_bpa)[:10]:
        mp = mp_gen[bus_i]
        print(f'  BUS {bus_i}: Pg={mp["pg"]:.0f} MW, Pmax={mp["pmax"]:.0f} MW')
if extra_in_bpa:
    print(f'Extra generators in BPA (not in MATPOWER): {len(extra_in_bpa)}')
    for bus_i in sorted(extra_in_bpa)[:10]:
        print(f'  BUS {bus_i}')

# Compare values
pg_diffs = []
pmax_diffs = []
qmax_diffs = []
for bus_i in mp_set & bpa_set:
    mp = mp_gen[bus_i]
    bpa = bpa_gen[bus_i]
    pg_diffs.append((bus_i, mp['pg'], bpa['pg'], abs(mp['pg'] - bpa['pg'])))
    pmax_diffs.append((bus_i, mp['pmax'], bpa['pmax'], abs(mp['pmax'] - bpa['pmax'])))
    qmax_diffs.append((bus_i, mp['qmax'], bpa['qmax'], abs(mp['qmax'] - bpa['qmax'])))

pg_big = [(b, m, p, d) for b, m, p, d in pg_diffs if d > 1]
pmax_big = [(b, m, p, d) for b, m, p, d in pmax_diffs if d > 1]
qmax_big = [(b, m, p, d) for b, m, p, d in qmax_diffs if d > 1]

print(f'\nPg mismatches > 1 MW: {len(pg_big)}')
print(f'Pmax mismatches > 1 MW: {len(pmax_big)}')
print(f'Qmax mismatches > 1 MVAr: {len(qmax_big)}')

if pg_big:
    print('\nLargest Pg mismatches:')
    for bus_i, mp_v, bpa_v, d in sorted(pg_big, key=lambda x: -x[3])[:10]:
        print(f'  BUS {bus_i}: MP={mp_v:.1f}, BPA={bpa_v:.0f}, diff={d:.1f}')

if pmax_big:
    print('\nLargest Pmax mismatches:')
    for bus_i, mp_v, bpa_v, d in sorted(pmax_big, key=lambda x: -x[3])[:10]:
        bpa_type = bpa_gen[bus_i]['type']
        print(f'  BUS {bus_i} ({bpa_type}): MP={mp_v:.1f}, BPA={bpa_v:.0f}, diff={d:.1f}')

if qmax_big:
    print('\nLargest Qmax mismatches:')
    for bus_i, mp_v, bpa_v, d in sorted(qmax_big, key=lambda x: -x[3])[:10]:
        bpa_type = bpa_gen[bus_i]['type']
        bpa_qmin = bpa_gen[bus_i]['qmin']
        print(f'  BUS {bus_i} ({bpa_type}): MP Qmax={mp_v:.1f}, BPA Qmax={bpa_v:.0f}, BPA Qmin={bpa_qmin:.0f}')

# Totals
mp_pg = sum(g['pg'] for g in mp_gen.values())
bpa_pg = sum(g['pg'] for g in bpa_gen.values())
mp_pmax = sum(g['pmax'] for g in mp_gen.values())
bpa_pmax = sum(g['pmax'] for g in bpa_gen.values())
print(f'\nTotal Pg:  MATPOWER={mp_pg:.1f} MW, BPA={bpa_pg:.1f} MW, diff={abs(mp_pg-bpa_pg):.1f} MW')
print(f'Total Pmax: MATPOWER={mp_pmax:.1f} MW, BPA={bpa_pmax:.1f} MW, diff={abs(mp_pmax-bpa_pmax):.1f} MW')

# === BRANCH COMPARISON ===
print('\n' + '=' * 60)
print('BRANCH COMPARISON')
print('=' * 60)
print(f'MATPOWER branches: {len(mp_branch)}, BPA branches: {len(bpa_branch)}')

mp_br_keys = set(mp_branch.keys())
bpa_br_keys = set(bpa_branch.keys())
br_missing = mp_br_keys - bpa_br_keys
br_extra = bpa_br_keys - mp_br_keys
print(f'Missing in BPA: {len(br_missing)}')
print(f'Extra in BPA: {len(br_extra)}')

if br_missing:
    print('Sample missing branches:')
    for key in sorted(br_missing)[:5]:
        mp = mp_branch[key]
        print(f'  {key}: R={mp["r"]:.6f}, X={mp["x"]:.6f}, B={mp["b"]:.6f}')

# Compare R and X
r_big = []
x_big = []
for key in mp_br_keys & bpa_br_keys:
    mp = mp_branch[key]
    bpa = bpa_branch[key]
    rd = abs(mp['r'] - bpa['r'])
    xd = abs(mp['x'] - bpa['x'])
    if rd > 0.00005:
        r_big.append((key, mp['r'], bpa['r'], rd))
    if xd > 0.00005:
        x_big.append((key, mp['x'], bpa['x'], xd))

print(f'\nR mismatches > 5e-5 pu: {len(r_big)}')
print(f'X mismatches > 5e-5 pu: {len(x_big)}')

if r_big:
    print('Largest R mismatches:')
    for key, mp_v, bpa_v, d in sorted(r_big, key=lambda x: -x[3])[:5]:
        print(f'  {key}: MP R={mp_v:.6f}, BPA R={bpa_v:.6f}, diff={d:.6f}')

if x_big:
    print('Largest X mismatches:')
    for key, mp_v, bpa_v, d in sorted(x_big, key=lambda x: -x[3])[:5]:
        print(f'  {key}: MP X={mp_v:.6f}, BPA X={bpa_v:.6f}, diff={d:.6f}')

# Dedup check
print(f'\nBPA branches total in file: {len(bpa_branch)}')
print(f'MATPOWER unique branch keys: {len(mp_branch)}')

# Check for dedup losses
if len(br_missing) > 0:
    # Check if missing branches are duplicates
    print(f'\nMissing branch analysis:')
    for key in sorted(br_missing)[:10]:
        fb, tb = key
        mp = mp_branch[key]
        # Check if there's a branch with same endpoints in BPA
        nearby = [k for k in bpa_br_keys if k[0]==fb and k[1]==tb]
        print(f'  {fb}-{tb}: R={mp["r"]:.6f}, X={mp["x"]:.6f} -> BPA has {len(nearby)} matches for this bus pair')
