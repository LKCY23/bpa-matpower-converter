# 2016FD MATPOWER-First Feasibility Case Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a large-scale MATPOWER-format case from `2016fd.dat` that preserves the MATPOWER-supported AC/DC network structure and can be made to converge as a plain static power-flow case.

**Architecture:** Keep `convert()` conservative and unchanged as the raw BPA parser. Add a separate MATPOWER-first feasibility pipeline that (1) constructs a static MATPOWER-compatible skeleton from the existing parser plus the existing ready-case helpers, (2) fills only the static fields MATPOWER needs when BPA does not provide them, (3) audits every defaulted field so the approximation surface stays visible, (4) runs PF first and then OPF as a fallback, and (5) backfills the solved operating point into a static exported case for final `runpf` validation.

**Tech Stack:** Python 3, pytest, existing `bpa2matpower` conversion pipeline, existing MATPOWER `.m` exporter, MATPOWER/Octave validation scripts under `tests/`, existing `matpower2bpa.parser.mpc_reader`

---

## Agreed Scope for the MVP

### Preserve directly in MATPOWER
- `B/BQ/BS/BD/BM` bus records as MATPOWER `bus`
- BPA static generation data as MATPOWER `gen`
- `L/T` as MATPOWER `branch`
- `E` and `L+` effects as bus/branch shunt terms when explicitly mapped
- `LD/BD/BM` DC metadata as MATPOWER `dcline` plus static terminal quantities only
- Existing `+A` / `PA` / `PZ` scaling behavior already handled by the parser

### Explicitly drop for the MVP
- `GX` plant-level control semantics
- `R/LTC` dynamic tap-following behavior
- BPA outer-loop clearing logic
- Station-level master/follower coordination that MATPOWER does not natively represent
- Any attempt to reproduce BPA control process chronology

### Default-fill rules
- **Bus:** if `baseKV <= 0`, set `110.0`; if `area/zone <= 0`, set `1`; if `Vm <= 0`, set `1.0`; if `Vmax/Vmin` invalid, set `1.1/0.9`
- **Generator:** if `mBase <= 0`, set `case.baseMVA`; if `Vg <= 0`, set the bus `Vm` or `1.0`; if `Qmax <= Qmin`, set `+9999/-9999`; if `Pmax < Pg`, set `Pmax = max(Pg, 1.0)`; if `Pmin > Pg`, set `Pmin = min(0.0, Pg)`
- **Branch:** if `rateA/B/C <= 0`, set `9999.0`; if `angmin >= angmax`, set `-360/360`; do **not** invent off-nominal taps—leave `ratio = 0` unless BPA already gives a fixed static ratio
- **Audit:** every defaulted field must be logged to a text report so the final case can be reviewed for approximation density

### PF → OPF → Backfill workflow
1. Build one static MATPOWER MVP case.
2. Run `runpf` on the exported case with `dcline` enabled and `pf.enforce_q_lims = 1`.
3. If PF converges, save that solved case and skip OPF.
4. If PF fails, run `runopf` on the same case.
5. Save the solved MATPOWER case (`*_pf_solved.m` or `*_opf_solved.m`).
6. Backfill solved `bus/gen/dcline` operating-point data into a fresh exported static case.
7. Re-run `runpf` on the baked case. `success = 1` is the delivery gate.

## File Structure

- Create: `src/bpa2matpower/feasibility.py`
  - New home for MATPOWER-first helpers that sit above raw BPA parsing: audit/default-fill, MVP case builder, solved-case backfill, audit report writing.
- Modify: `src/bpa2matpower/__init__.py`
  - Export the new feasibility helpers so scripts and tests use one stable import surface.
- Modify: `src/matpower2bpa/parser/mpc_reader.py`
  - Parse optional solved `dcline` matrices so OPF/PF results can be backfilled into static exported cases.
- Modify: `tests/test_bpa2matpower.py`
  - Add focused regression tests for default filling, audit logging, solved-case parsing, and backfill semantics.
- Create: `tools/build_2016fd_matpower_mvp_case.py`
  - Single-purpose builder for the new teacher-approved MVP path; outputs one `.m` case plus audit/summary artifacts.
- Create: `tests/run_2016fd_mvp_pf_opf.m`
  - MATPOWER runner that tries PF first, falls back to OPF, saves solved artifacts, and writes a plain-text report.
- Create: `tools/backfill_2016fd_from_solved_case.py`
  - Rebuild the MVP case from source, backfill solved MATPOWER operating-point values, and emit a baked static case for final PF validation.
- Create: `docs/superpowers/plans/2026-04-13-2016fd-matpower-first-feasibility-case.md`
  - This plan document.

### Task 1: Add MATPOWER default-fill and audit helpers

**Files:**
- Create: `src/bpa2matpower/feasibility.py`
- Modify: `src/bpa2matpower/__init__.py`
- Modify: `tests/test_bpa2matpower.py`

- [ ] **Step 1: Write the failing tests**

```python
from bpa2matpower.feasibility import fill_matpower_defaults
from bpa2matpower.models.mpc import Branch, Bus, Generator, MATPOWERCase


def test_fill_matpower_defaults_sets_safe_static_values():
    case = MATPOWERCase(
        baseMVA=100.0,
        buses=[
            Bus(bus_i=1, type=3, baseKV=500.0, Vm=1.02, Va=0.0, name="REF"),
            Bus(bus_i=2, type=2, baseKV=0.0, Vm=0.0, Va=0.0, area=0, zone=0, Vmax=0.0, Vmin=0.0, name="GEN"),
        ],
        generators=[
            Generator(bus=2, Pg=300.0, Qmax=0.0, Qmin=0.0, Vg=0.0, mBase=0.0, Pmax=0.0, Pmin=500.0),
        ],
        branches=[
            Branch(fbus=1, tbus=2, r=0.01, x=0.10, b=0.0, rateA=0.0, rateB=0.0, rateC=0.0),
        ],
    )

    patched, audit = fill_matpower_defaults(case, default_branch_rate=9999.0, default_q_limit=9999.0)

    bus = patched.buses[1]
    gen = patched.generators[0]
    branch = patched.branches[0]

    assert bus.baseKV == 110.0
    assert bus.area == 1
    assert bus.zone == 1
    assert bus.Vm == 1.0
    assert bus.Vmax == 1.1
    assert bus.Vmin == 0.9
    assert gen.Vg == 1.0
    assert gen.mBase == 100.0
    assert gen.Qmax == 9999.0
    assert gen.Qmin == -9999.0
    assert gen.Pmax == 300.0
    assert gen.Pmin == 0.0
    assert branch.rateA == 9999.0
    assert branch.rateB == 9999.0
    assert branch.rateC == 9999.0
    assert len(audit.entries) >= 10


def test_fill_matpower_defaults_keeps_existing_values():
    case = MATPOWERCase(
        baseMVA=100.0,
        buses=[Bus(bus_i=1, type=3, baseKV=220.0, area=7, zone=8, Vm=1.01, Va=-2.0, Vmax=1.08, Vmin=0.92, name="REF")],
        generators=[Generator(bus=1, Pg=120.0, Qg=15.0, Qmax=80.0, Qmin=-40.0, Vg=1.01, mBase=100.0, Pmax=200.0, Pmin=50.0)],
        branches=[Branch(fbus=1, tbus=1, r=0.0, x=0.1, b=0.0, rateA=500.0, rateB=550.0, rateC=600.0, angmin=-20.0, angmax=20.0)],
    )

    patched, audit = fill_matpower_defaults(case, default_branch_rate=9999.0, default_q_limit=9999.0)

    assert patched.buses[0].baseKV == 220.0
    assert patched.buses[0].area == 7
    assert patched.buses[0].zone == 8
    assert patched.generators[0].Qmax == 80.0
    assert patched.generators[0].Qmin == -40.0
    assert patched.branches[0].rateA == 500.0
    assert patched.branches[0].angmin == -20.0
    assert patched.branches[0].angmax == 20.0
    assert audit.entries == []
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_bpa2matpower.py::test_fill_matpower_defaults_sets_safe_static_values tests/test_bpa2matpower.py::test_fill_matpower_defaults_keeps_existing_values -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'bpa2matpower.feasibility'`

- [ ] **Step 3: Write minimal implementation**

```python
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from pathlib import Path

from .models.mpc import MATPOWERCase


@dataclass
class AuditEntry:
    category: str
    key: str
    field: str
    original: float | int | str
    applied: float | int | str
    reason: str


@dataclass
class FeasibilityAudit:
    entries: list[AuditEntry] = field(default_factory=list)

    def add(self, category: str, key: str, field: str, original: float | int | str, applied: float | int | str, reason: str) -> None:
        self.entries.append(AuditEntry(category, key, field, original, applied, reason))

    def to_text(self) -> str:
        if not self.entries:
            return "No defaulted MATPOWER fields."
        lines = ["Defaulted MATPOWER fields", "========================", ""]
        for entry in self.entries:
            lines.append(
                f"{entry.category}:{entry.key}:{entry.field} {entry.original!r} -> {entry.applied!r} ({entry.reason})"
            )
        return "\n".join(lines)


def fill_matpower_defaults(
    case: MATPOWERCase,
    *,
    default_branch_rate: float = 9999.0,
    default_q_limit: float = 9999.0,
) -> tuple[MATPOWERCase, FeasibilityAudit]:
    patched = deepcopy(case)
    audit = FeasibilityAudit()
    bus_by_id = {bus.bus_i: bus for bus in patched.buses}

    for bus in patched.buses:
        if bus.baseKV <= 0:
            audit.add("bus", bus.name or str(bus.bus_i), "baseKV", bus.baseKV, 110.0, "missing BPA baseKV")
            bus.baseKV = 110.0
        if bus.area <= 0:
            audit.add("bus", bus.name or str(bus.bus_i), "area", bus.area, 1, "MATPOWER area must be positive")
            bus.area = 1
        if bus.zone <= 0:
            audit.add("bus", bus.name or str(bus.bus_i), "zone", bus.zone, 1, "MATPOWER zone must be positive")
            bus.zone = 1
        if bus.Vm <= 0:
            audit.add("bus", bus.name or str(bus.bus_i), "Vm", bus.Vm, 1.0, "non-positive voltage guess")
            bus.Vm = 1.0
        if bus.Vmax <= 0:
            audit.add("bus", bus.name or str(bus.bus_i), "Vmax", bus.Vmax, 1.1, "invalid upper voltage limit")
            bus.Vmax = 1.1
        if bus.Vmin <= 0 or bus.Vmin >= bus.Vmax:
            audit.add("bus", bus.name or str(bus.bus_i), "Vmin", bus.Vmin, 0.9, "invalid lower voltage limit")
            bus.Vmin = 0.9

    for idx, gen in enumerate(patched.generators, start=1):
        key = f"gen{idx}@bus{gen.bus}"
        ref_bus = bus_by_id.get(gen.bus)
        if gen.mBase <= 0:
            audit.add("gen", key, "mBase", gen.mBase, patched.baseMVA, "missing generator base")
            gen.mBase = patched.baseMVA
        if gen.Vg <= 0:
            new_vg = ref_bus.Vm if ref_bus is not None and ref_bus.Vm > 0 else 1.0
            audit.add("gen", key, "Vg", gen.Vg, new_vg, "missing generator voltage target")
            gen.Vg = new_vg
        if gen.Qmax <= gen.Qmin:
            audit.add("gen", key, "Qmax", gen.Qmax, default_q_limit, "invalid Q range")
            audit.add("gen", key, "Qmin", gen.Qmin, -default_q_limit, "invalid Q range")
            gen.Qmax = default_q_limit
            gen.Qmin = -default_q_limit
        if gen.Pmax < gen.Pg:
            audit.add("gen", key, "Pmax", gen.Pmax, max(gen.Pg, 1.0), "Pmax below dispatched Pg")
            gen.Pmax = max(gen.Pg, 1.0)
        if gen.Pmin > gen.Pg:
            audit.add("gen", key, "Pmin", gen.Pmin, min(0.0, gen.Pg), "Pmin above dispatched Pg")
            gen.Pmin = min(0.0, gen.Pg)

    for idx, branch in enumerate(patched.branches, start=1):
        key = f"br{idx}:{branch.fbus}->{branch.tbus}"
        if branch.rateA <= 0:
            audit.add("branch", key, "rateA", branch.rateA, default_branch_rate, "missing branch thermal limit")
            branch.rateA = default_branch_rate
        if branch.rateB <= 0:
            audit.add("branch", key, "rateB", branch.rateB, default_branch_rate, "missing branch thermal limit")
            branch.rateB = default_branch_rate
        if branch.rateC <= 0:
            audit.add("branch", key, "rateC", branch.rateC, default_branch_rate, "missing branch thermal limit")
            branch.rateC = default_branch_rate
        if branch.angmin >= branch.angmax:
            audit.add("branch", key, "angmin", branch.angmin, -360.0, "invalid angle bounds")
            audit.add("branch", key, "angmax", branch.angmax, 360.0, "invalid angle bounds")
            branch.angmin = -360.0
            branch.angmax = 360.0

    return patched, audit
```

Also export the helper in `src/bpa2matpower/__init__.py`:

```python
from .feasibility import AuditEntry, FeasibilityAudit, fill_matpower_defaults
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_bpa2matpower.py::test_fill_matpower_defaults_sets_safe_static_values tests/test_bpa2matpower.py::test_fill_matpower_defaults_keeps_existing_values -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add tests/test_bpa2matpower.py src/bpa2matpower/feasibility.py src/bpa2matpower/__init__.py
git commit -m "feat: add matpower default-fill audit"
```

### Task 2: Parse solved MATPOWER `dcline` data and add static backfill helpers

**Files:**
- Modify: `src/matpower2bpa/parser/mpc_reader.py`
- Modify: `src/bpa2matpower/feasibility.py`
- Modify: `tests/test_bpa2matpower.py`

- [ ] **Step 1: Write the failing tests**

```python
from pathlib import Path

from bpa2matpower.feasibility import backfill_from_solved_matpower_case
from bpa2matpower.models.mpc import Branch, Bus, DCLine, Generator, MATPOWERCase
from matpower2bpa.parser.mpc_reader import MpcReader


def test_mpc_reader_parses_optional_dcline_matrix(tmp_path: Path):
    case_path = tmp_path / "case_tmp.m"
    case_path.write_text(
        """function mpc = case_tmp
mpc.version = '2';
mpc.baseMVA = 100;
mpc.bus = [
    1 3 0 0 0 0 1 1.01 0.0 500 1 1.1 0.9;
    2 1 80 20 0 0 1 0.98 -4.0 500 1 1.1 0.9;
];
mpc.gen = [
    1 120 10 200 -200 1.01 100 1 200 0;
];
mpc.branch = [
    1 2 0.01 0.10 0 0 0 0 0 0 1 -360 360;
];
mpc.dcline = [
    1 2 1 300 290 -120 -130 0.95 0.94 290 300 -200 200 -200 200 10 0;
];
""",
        encoding="utf-8",
    )

    parsed = MpcReader().parse(str(case_path))

    assert parsed["dcline"].shape == (1, 17)
    assert parsed["dcline"][0, 3] == 300
    assert parsed["dcline"][0, 7] == 0.95


def test_backfill_from_solved_matpower_case_updates_bus_gen_and_dcline(tmp_path: Path):
    solved_path = tmp_path / "case_solved.m"
    solved_path.write_text(
        """function mpc = case_solved
mpc.version = '2';
mpc.baseMVA = 100;
mpc.bus = [
    1 3 0 0 0 0 1 1.03 0.0 500 1 1.1 0.9;
    2 2 80 20 0 0 1 1.01 -3.5 500 1 1.1 0.9;
];
mpc.gen = [
    1 150 22 200 -200 1.03 100 1 200 0;
];
mpc.branch = [
    1 2 0.01 0.10 0 0 0 0 0 0 1 -360 360;
];
mpc.dcline = [
    1 2 1 320 310 -95 -105 0.96 0.95 300 330 -200 200 -200 200 10 0;
];
""",
        encoding="utf-8",
    )

    case = MATPOWERCase(
        case_name="demo",
        baseMVA=100.0,
        buses=[
            Bus(bus_i=1, type=3, Vm=1.00, Va=0.0, baseKV=500.0, name="REF"),
            Bus(bus_i=2, type=1, Vm=0.97, Va=-5.0, baseKV=500.0, name="LOAD"),
        ],
        generators=[Generator(bus=1, Pg=100.0, Qg=0.0, Qmax=200.0, Qmin=-200.0, Vg=1.0, mBase=100.0, Pmax=200.0, Pmin=0.0)],
        branches=[Branch(fbus=1, tbus=2, r=0.01, x=0.10, b=0.0)],
        dclines=[DCLine(fbus=1, tbus=2, Pf=300.0, Pt=290.0, Qf=-120.0, Qt=-130.0, Vf=0.95, Vt=0.94)],
    )

    patched = backfill_from_solved_matpower_case(case, str(solved_path))

    assert patched.case_name == "demo_baked"
    assert patched.buses[0].Vm == 1.03
    assert patched.buses[1].type == 2
    assert patched.generators[0].Pg == 150.0
    assert patched.generators[0].Qg == 22.0
    assert patched.dclines[0].Pf == 320.0
    assert patched.dclines[0].Qt == -105.0
    assert patched.dclines[0].Vt == 0.95
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_bpa2matpower.py::test_mpc_reader_parses_optional_dcline_matrix tests/test_bpa2matpower.py::test_backfill_from_solved_matpower_case_updates_bus_gen_and_dcline -v`
Expected: FAIL because `MpcReader` does not return `dcline` and `backfill_from_solved_matpower_case` is undefined

- [ ] **Step 3: Write minimal implementation**

Add optional `dcline` parsing to `src/matpower2bpa/parser/mpc_reader.py`:

```python
class MpcReader:
    def __init__(self):
        self.version = '2'
        self.base_mva = 100.0
        self.bus = np.ndarray
        self.gen = np.ndarray
        self.branch = np.ndarray
        self.dcline = np.ndarray
        self.bus_name = []
        self.case_id = 'CASE'
        self.metadata = {}

    def parse(self, filepath: str) -> dict:
        with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
            content = f.read()

        self.bus = self._parse_matrix(content, 'bus')
        self.gen = self._parse_matrix(content, 'gen')
        self.branch = self._parse_matrix(content, 'branch')
        self.dcline = self._parse_matrix(content, 'dcline')

        return {
            'version': self.version,
            'base_mva': self.base_mva,
            'case_id': self.case_id,
            'bus': self.bus,
            'gen': self.gen,
            'branch': self.branch,
            'dcline': self.dcline,
            'bus_name': self.bus_name,
        }
```

Add solved-case backfill to `src/bpa2matpower/feasibility.py`:

```python
from matpower2bpa.parser.mpc_reader import MpcReader


def backfill_from_solved_matpower_case(case: MATPOWERCase, solved_case_path: str) -> MATPOWERCase:
    reader = MpcReader()
    parsed = reader.parse(solved_case_path)
    patched = deepcopy(case)
    bus_by_id = {bus.bus_i: bus for bus in patched.buses}

    for row in parsed.get('bus', []):
        bus = bus_by_id.get(int(row[0]))
        if bus is None:
            continue
        bus.type = int(row[1])
        bus.Vm = float(row[7])
        bus.Va = float(row[8])

    for gen, row in zip(patched.generators, parsed.get('gen', [])):
        gen.Pg = float(row[1])
        gen.Qg = float(row[2])
        gen.Vg = float(row[5])

    dcline_rows = parsed.get('dcline')
    if getattr(patched, 'dclines', None) and dcline_rows is not None and len(dcline_rows) > 0:
        for dcline, row in zip(patched.dclines, dcline_rows):
            dcline.Pf = float(row[3])
            dcline.Pt = float(row[4])
            dcline.Qf = float(row[5])
            dcline.Qt = float(row[6])
            dcline.Vf = float(row[7])
            dcline.Vt = float(row[8])
            dcline.Pmin = float(row[9])
            dcline.Pmax = float(row[10])
            dcline.QminF = float(row[11])
            dcline.QmaxF = float(row[12])
            dcline.QminT = float(row[13])
            dcline.QmaxT = float(row[14])
            dcline.Loss0 = float(row[15])
            dcline.Loss1 = float(row[16])

    patched.case_name = f"{patched.case_name}_baked" if patched.case_name else "baked"
    return patched
```

Also export it in `src/bpa2matpower/__init__.py`:

```python
from .feasibility import backfill_from_solved_matpower_case
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_bpa2matpower.py::test_mpc_reader_parses_optional_dcline_matrix tests/test_bpa2matpower.py::test_backfill_from_solved_matpower_case_updates_bus_gen_and_dcline -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add tests/test_bpa2matpower.py src/bpa2matpower/feasibility.py src/matpower2bpa/parser/mpc_reader.py src/bpa2matpower/__init__.py
git commit -m "feat: add solved matpower backfill helpers"
```

### Task 3: Add the MATPOWER-first MVP builder and artifact writer

**Files:**
- Modify: `src/bpa2matpower/feasibility.py`
- Modify: `src/bpa2matpower/__init__.py`
- Create: `tools/build_2016fd_matpower_mvp_case.py`
- Modify: `tests/test_bpa2matpower.py`

- [ ] **Step 1: Write the failing tests**

```python
from bpa2matpower.feasibility import build_matpower_feasibility_case
from bpa2matpower.models.mpc import Branch, Bus, Generator, MATPOWERCase


def test_build_matpower_feasibility_case_enforces_single_ref_and_defaults():
    case = MATPOWERCase(
        case_name="tiny",
        baseMVA=100.0,
        buses=[
            Bus(bus_i=1, type=3, baseKV=500.0, Vm=1.00, name="REF"),
            Bus(bus_i=2, type=3, baseKV=0.0, Vm=0.0, name="EXTRA_REF"),
        ],
        generators=[Generator(bus=1, Pg=80.0, Qmax=0.0, Qmin=0.0, Vg=0.0, mBase=0.0, Pmax=0.0, Pmin=100.0)],
        branches=[Branch(fbus=1, tbus=2, r=0.0, x=0.0, b=0.0, rateA=0.0, rateB=0.0, rateC=0.0)],
    )

    patched, audit = build_matpower_feasibility_case(
        case,
        add_line_plus_shunts=False,
        dcline_use_hlz_terminals=False,
        preferred_ref_name="REF",
    )

    assert patched.case_name == "tiny_mvp"
    assert sum(bus.type == 3 for bus in patched.buses) == 1
    assert patched.get_slack_bus().name == "REF"
    assert patched.buses[1].type in (1, 2)
    assert patched.branches[0].x >= 1e-4
    assert patched.generators[0].Qmax == 9999.0
    assert len(audit.entries) > 0
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_bpa2matpower.py::test_build_matpower_feasibility_case_enforces_single_ref_and_defaults -v`
Expected: FAIL because `build_matpower_feasibility_case` is undefined

- [ ] **Step 3: Write minimal implementation**

Add the builder helpers to `src/bpa2matpower/feasibility.py`:

```python
from .dc_heuristic import build_matpower_ready_case


def build_matpower_feasibility_case(
    case: MATPOWERCase,
    *,
    add_line_plus_shunts: bool = True,
    dcline_use_hlz_terminals: bool = False,
    preferred_ref_name: str | None = "YANTAG1",
    default_branch_rate: float = 9999.0,
    default_q_limit: float = 9999.0,
) -> tuple[MATPOWERCase, FeasibilityAudit]:
    patched = build_matpower_ready_case(
        case,
        add_dcline=True,
        add_bd_converter_losses=False,
        add_bd_dcline_limits=False,
        add_line_plus_shunts=add_line_plus_shunts,
        regularize_zero_branches=True,
        dcline_use_hlz_terminals=dcline_use_hlz_terminals,
        apply_jzhz_combo=False,
        enforce_single_ref_bus=True,
        preferred_ref_name=preferred_ref_name,
    )
    patched, audit = fill_matpower_defaults(
        patched,
        default_branch_rate=default_branch_rate,
        default_q_limit=default_q_limit,
    )
    patched.case_name = f"{case.case_name}_mvp" if case.case_name else "mvp"
    return patched, audit


def write_feasibility_audit(audit: FeasibilityAudit, path: str | Path) -> None:
    path = Path(path)
    path.write_text(audit.to_text() + "\n", encoding="utf-8")
```

Create `tools/build_2016fd_matpower_mvp_case.py`:

```python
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
```

Also export the new helpers in `src/bpa2matpower/__init__.py`:

```python
from .feasibility import build_matpower_feasibility_case, write_feasibility_audit
```

- [ ] **Step 4: Run tests and the builder**

Run: `pytest tests/test_bpa2matpower.py::test_build_matpower_feasibility_case_enforces_single_ref_and_defaults -v && python tools/build_2016fd_matpower_mvp_case.py`
Expected:
- pytest: PASS
- script output contains:
  - `wrote G:/Large-scale Grid Power Flow Calculation Example Project/output/case2016fd_matpower_mvp.m`
  - `wrote G:/Large-scale Grid Power Flow Calculation Example Project/output/case2016fd_matpower_mvp_audit.txt`
  - `wrote G:/Large-scale Grid Power Flow Calculation Example Project/output/case2016fd_matpower_mvp_summary.txt`

- [ ] **Step 5: Commit**

```bash
git add tests/test_bpa2matpower.py src/bpa2matpower/feasibility.py src/bpa2matpower/__init__.py tools/build_2016fd_matpower_mvp_case.py
git commit -m "feat: add 2016fd matpower mvp builder"
```

### Task 4: Add the MATPOWER PF-first / OPF-fallback runner

**Files:**
- Create: `tests/run_2016fd_mvp_pf_opf.m`

- [ ] **Step 1: Write the failing smoke command**

```matlab
addpath('G:/Large-scale Grid Power Flow Calculation Example Project/tests');
run_2016fd_mvp_pf_opf;
```

- [ ] **Step 2: Run it to verify it fails**

Run: `octave --quiet --eval "addpath('G:/Large-scale Grid Power Flow Calculation Example Project/tests'); run_2016fd_mvp_pf_opf"`
Expected: FAIL with `undefined` / `not found` because `run_2016fd_mvp_pf_opf.m` does not exist yet

- [ ] **Step 3: Write the MATPOWER runner**

```matlab
function run_2016fd_mvp_pf_opf(case_path)
root_dir = 'G:/Large-scale Grid Power Flow Calculation Example Project';
if nargin == 0
    case_path = fullfile(root_dir, 'output', 'case2016fd_matpower_mvp.m');
end

[case_dir, case_name, ~] = fileparts(case_path);
report_file = fullfile(case_dir, [case_name '_pf_opf_report.txt']);
pf_save = fullfile(case_dir, [case_name '_pf_solved.m']);
opf_save = fullfile(case_dir, [case_name '_opf_solved.m']);

fid = fopen(report_file, 'w', 'n', 'UTF-8');
if fid == -1
    error('Cannot open report file: %s', report_file);
end
cleanupObj = onCleanup(@() fclose(fid)); %#ok<NASGU>

matpower_candidates = {
    'C:/Users/admin/Downloads/matpower8.1/matpower8.1'
    'C:/Users/admin/Downloads/matpower8.1'
};
mp_root = '';
for k = 1:numel(matpower_candidates)
    if exist(matpower_candidates{k}, 'dir')
        mp_root = matpower_candidates{k};
        break;
    end
end
if isempty(mp_root)
    error('MATPOWER root not found in known candidate paths.');
end
addpath(genpath(mp_root));

fprintf(fid, 'case_path: %s\n', case_path);
fprintf(fid, 'matpower_root: %s\n', mp_root);

mpc = loadcase(case_path);
if isfield(mpc, 'dcline') && ~isempty(mpc.dcline) && exist('toggle_dcline', 'file')
    mpc = toggle_dcline(mpc, 'on');
    fprintf(fid, 'toggle_dcline: enabled\n');
else
    fprintf(fid, 'toggle_dcline: skipped\n');
end

pfopt = mpoption('verbose', 0, 'out.all', 0, 'pf.enforce_q_lims', 1);
pf_results = runpf(mpc, pfopt);
fprintf(fid, 'runpf_success: %d\n', pf_results.success);
if isfield(pf_results, 'iterations')
    fprintf(fid, 'runpf_iterations: %d\n', pf_results.iterations);
end
fprintf(fid, 'runpf_vm_min: %.6f\n', min(pf_results.bus(:, 8)));
fprintf(fid, 'runpf_vm_max: %.6f\n', max(pf_results.bus(:, 8)));

if pf_results.success
    savecase(pf_save, pf_results);
    fprintf(fid, 'saved_pf_case: %s\n', pf_save);
    fprintf('Wrote %s\n', report_file);
    return;
end

opfopt = mpoption('verbose', 0, 'out.all', 0, 'opf.ac.solver', 'MIPS');
opf_results = runopf(mpc, opfopt);
fprintf(fid, 'runopf_success: %d\n', opf_results.success);
if opf_results.success
    savecase(opf_save, opf_results);
    fprintf(fid, 'saved_opf_case: %s\n', opf_save);
    fprintf(fid, 'opf_vm_min: %.6f\n', min(opf_results.bus(:, 8)));
    fprintf(fid, 'opf_vm_max: %.6f\n', max(opf_results.bus(:, 8)));
    fprintf(fid, 'opf_total_gen_mw: %.6f\n', sum(opf_results.gen(:, 2)));
end

fprintf('Wrote %s\n', report_file);
end
```

- [ ] **Step 4: Run the MATPOWER runner**

Run: `octave --quiet --eval "addpath('G:/Large-scale Grid Power Flow Calculation Example Project/tests'); run_2016fd_mvp_pf_opf"`
Expected:
- stdout contains `Wrote G:/Large-scale Grid Power Flow Calculation Example Project/output/case2016fd_matpower_mvp_pf_opf_report.txt`
- report file contains `runpf_success: 0` or `runpf_success: 1`
- if PF fails but OPF succeeds, report also contains `runopf_success: 1` and `saved_opf_case:`

- [ ] **Step 5: Commit**

```bash
git add tests/run_2016fd_mvp_pf_opf.m
git commit -m "feat: add matpower pf opf fallback runner"
```

### Task 5: Add the solved-case backfill tool and final baked-case validation

**Files:**
- Create: `tools/backfill_2016fd_from_solved_case.py`
- Modify: `src/bpa2matpower/__init__.py`

- [ ] **Step 1: Write the failing smoke command**

```bash
python tools/backfill_2016fd_from_solved_case.py
```

- [ ] **Step 2: Run it to verify it fails**

Run: `python tools/backfill_2016fd_from_solved_case.py`
Expected: FAIL because the tool does not exist yet

- [ ] **Step 3: Write the backfill tool**

```python
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from bpa2matpower import backfill_from_solved_matpower_case, build_matpower_feasibility_case, convert, savecase  # noqa: E402


def main() -> None:
    solved_candidates = [
        ROOT / "output" / "case2016fd_matpower_mvp_pf_solved.m",
        ROOT / "output" / "case2016fd_matpower_mvp_opf_solved.m",
    ]
    solved_path = next((path for path in solved_candidates if path.exists()), None)
    if solved_path is None:
        raise FileNotFoundError(
            "No solved MATPOWER case found. Expected case2016fd_matpower_mvp_pf_solved.m or case2016fd_matpower_mvp_opf_solved.m in output/."
        )

    base = convert(str(ROOT / "data" / "2016fd.dat"), validate=False)
    mvp_case, _ = build_matpower_feasibility_case(
        base,
        add_line_plus_shunts=True,
        dcline_use_hlz_terminals=False,
        preferred_ref_name="YANTAG1",
    )
    baked = backfill_from_solved_matpower_case(mvp_case, str(solved_path))

    out_case = ROOT / "output" / "case2016fd_matpower_mvp_baked.m"
    out_summary = ROOT / "output" / "case2016fd_matpower_mvp_baked_summary.txt"
    savecase(baked, str(out_case))

    summary = baked.summary()
    lines = [
        "2016FD MATPOWER baked case summary",
        "=================================",
        f"source_solution: {solved_path.name}",
        f"case_name: {summary['case_name']}",
        f"bus_count: {summary['bus_count']}",
        f"gen_count: {summary['gen_count']}",
        f"branch_count: {summary['branch_count']}",
        f"dcline_count: {summary['dcline_count']}",
        f"slack_bus: {summary['slack_bus']}",
        f"total_load_mw: {summary['total_load_MW']:.3f}",
        f"total_generation_mw: {summary['total_generation_MW']:.3f}",
    ]
    out_summary.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {out_case}")
    print(f"wrote {out_summary}")


if __name__ == "__main__":
    main()
```

Also export the builder helper if not already exported in `src/bpa2matpower/__init__.py`:

```python
from .feasibility import build_matpower_feasibility_case, backfill_from_solved_matpower_case
```

- [ ] **Step 4: Run the backfill tool and final PF validation**

Run:

```bash
python tools/backfill_2016fd_from_solved_case.py && octave --quiet --eval "addpath('G:/Large-scale Grid Power Flow Calculation Example Project/tests'); run_2016fd_mvp_pf_opf('G:/Large-scale Grid Power Flow Calculation Example Project/output/case2016fd_matpower_mvp_baked.m')"
```

Expected:
- Python output contains `wrote G:/Large-scale Grid Power Flow Calculation Example Project/output/case2016fd_matpower_mvp_baked.m`
- MATLAB/Octave output contains `Wrote G:/Large-scale Grid Power Flow Calculation Example Project/output/case2016fd_matpower_mvp_baked_pf_opf_report.txt`
- Final baked-case report contains `runpf_success: 1`

- [ ] **Step 5: Commit**

```bash
git add tools/backfill_2016fd_from_solved_case.py src/bpa2matpower/__init__.py
git commit -m "feat: add solved-case bake-back workflow"
```

## Success Criteria

- `python tools/build_2016fd_matpower_mvp_case.py` writes one canonical MVP case and one audit report.
- The audit report shows every non-BPA default that was introduced for MATPOWER compatibility.
- `tests/run_2016fd_mvp_pf_opf.m` can evaluate the MVP case without manual editing.
- If PF fails on the MVP case, the OPF fallback writes a solved MATPOWER case.
- `python tools/backfill_2016fd_from_solved_case.py` creates a baked static case from the solved MATPOWER output.
- Re-running `runpf` on the baked case succeeds with `success = 1`.
- No task adds back `GX`, iterative LTC control, or external BPA-style outer loops.

## Risks to watch during implementation

- `MpcReader` currently parses text matrices loosely; keep the new `dcline` support optional and tolerant of absent blocks.
- MATPOWER `toggle_dcline` can change REF/PV typing; always log REF count before and after enabling `dcline` when debugging solver failures.
- The default-fill layer must never overwrite valid BPA-derived values. Only fill missing/invalid MATPOWER-required fields.
- OPF may find a feasible point that is numerically brittle for PF. The backfill tool must preserve solved `Vm/Va/Pg/Qg` exactly so the final PF rerun is testing the baked operating point, not a partially reconstructed one.
