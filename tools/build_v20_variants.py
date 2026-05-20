"""
build_v20_variants.py

Generate two variants from V20:
  V20_50iter: increased Newton iterations (25 -> 50)
  V21:        MATPOWER solution injected as Vm/Va into BPA cards
"""

from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent
V20_FILE = PROJECT_ROOT / "output" / "case2016fd_for_bpa_v20.dat"
VMVA_FILE = PROJECT_ROOT / "output" / "v20_solution_vmva.txt"
V20_50_OUT = PROJECT_ROOT / "output" / "case2016fd_for_bpa_v20_50iter.dat"
V21_OUT = PROJECT_ROOT / "output" / "case2016fd_for_bpa_v21.dat"


def build_v20_50iter():
    """Copy V20, increase Newton iterations to 50."""
    print("=" * 60)
    print("Building V20_50iter (NEWTON=50)")

    with open(V20_FILE, 'r', encoding='utf-8') as f:
        content = f.read()

    content = content.replace('NEWTON=25', 'NEWTON=50')
    content = content.replace('DECOUPLED=30', 'DECOUPLED=60')
    content = content.replace('CASEID=2016FD_CLEAN_SPLIT', 'CASEID=2016FD_CLEAN_50ITER')
    content = content.replace('PROJECT=2016FD_CLEAN_SPLIT_CONVERTED', 'PROJECT=2016FD_CLEAN_50ITER')
    content = content.replace('2016FD_CLEAN_SPLIT.BSE', '2016FD_CLEAN_50ITER.BSE')
    content = content.replace('2016FD_CLEAN_SPLIT.MAP', '2016FD_CLEAN_50ITER.MAP')

    with open(V20_50_OUT, 'w', encoding='utf-8') as f:
        f.write(content)

    print(f"  Iterations: DECOUPLED=60, NEWTON=50")
    print(f"  Written: {V20_50_OUT}")


def build_v21():
    """Inject MATPOWER Vm/Va into B/BQ/BS cards."""
    print("=" * 60)
    print("Building V21 (MATPOWER warm start)")

    # Load MATPOWER solution
    vm_map = {}
    va_map = {}
    with open(VMVA_FILE, 'r') as f:
        for line in f:
            parts = line.strip().split('\t')
            if len(parts) >= 3:
                bus_i = int(float(parts[0]))
                vm_map[bus_i] = float(parts[1])
                va_map[bus_i] = float(parts[2])
    print(f"  Loaded {len(vm_map)} bus voltages (Vm range: {min(vm_map.values()):.3f}-{max(vm_map.values()):.3f})")

    # Load V20 BPA file
    with open(V20_FILE, 'r', encoding='utf-8') as f:
        lines = f.readlines()

    # Build bus name -> bus_i mapping
    bus_name_map = {}
    for line in lines:
        if line.startswith('B     ') or line.startswith('BQ    ') or line.startswith('BS    '):
            name = line[6:14].strip()
            if name.startswith('BUS'):
                try:
                    bus_name_map[name] = int(name[3:])
                except ValueError:
                    pass
    print(f"  Mapped {len(bus_name_map)} bus names")

    # Inject Vm (F4.3, 0-idx cols 57-60) and Va (F4.3, 0-idx cols 61-64)
    # BPA 1-idx: Vm/Vset at 58-61, Va/Vmin at 62-65
    # For BQ/BS: cols 57-60 already have VSET, overwrite with converged Vm
    # For B cards: cols 57-60 currently empty/spaces, write Vm as Vmax
    patched = 0
    skipped = 0
    output_lines = []

    for line in lines:
        if (line.startswith('B     ') or line.startswith('BQ    ') or line.startswith('BS    ')):
            name = line[6:14].strip()
            bus_i = bus_name_map.get(name)

            if bus_i and bus_i in vm_map:
                vm = vm_map[bus_i]
                va = va_map[bus_i]

                # Ensure line is long enough (pad to 80 cols if needed)
                line = line.rstrip('\n').rstrip('\r')
                if len(line) < 65:
                    line = line + ' ' * (65 - len(line))

                # Vm at 0-idx 57-60: F4.3, 4 chars, right-justified, truncate if overflow
                vm_str = f'{vm:.3f}'[:4].rjust(4)
                # Va at 0-idx 61-64: F4.2, 4 chars, right-justified, truncate if overflow
                va_str = f'{va:.2f}'[:4].rjust(4)

                # Rebuild line
                prefix = line[:57]
                suffix = line[65:]
                line = prefix + vm_str + va_str + suffix + '\n'
                patched += 1
            else:
                skipped += 1

        output_lines.append(line)

    print(f"  Patched: {patched}, Skipped: {skipped}")

    # Update header
    content = ''.join(output_lines)
    content = content.replace('CASEID=2016FD_CLEAN_SPLIT', 'CASEID=2016FD_CLEAN_WARM')
    content = content.replace('PROJECT=2016FD_CLEAN_SPLIT_CONVERTED', 'PROJECT=2016FD_CLEAN_WARM')
    content = content.replace('2016FD_CLEAN_SPLIT.BSE', '2016FD_CLEAN_WARM.BSE')
    content = content.replace('2016FD_CLEAN_SPLIT.MAP', '2016FD_CLEAN_WARM.MAP')
    # Also increase iterations
    content = content.replace('NEWTON=25', 'NEWTON=50')
    content = content.replace('DECOUPLED=30', 'DECOUPLED=60')
    content = content.replace('>LTC=ON<', '>LTC=OFF<')
    content = content.replace('>AI_CONTROL=CON<', '>AI_CONTROL=OFF<')

    with open(V21_OUT, 'w', encoding='utf-8') as f:
        f.write(content)

    print(f"  Also: DECOUPLED=60, NEWTON=50, LTC=OFF, AI_CONTROL=OFF")
    print(f"  Written: {V21_OUT}")


if __name__ == '__main__':
    build_v20_50iter()
    print()
    build_v21()
    print()
    print("Done!")
