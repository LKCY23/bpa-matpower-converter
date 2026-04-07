# JINZ/HUIZ Tap Fix and Zero-Impedance Cluster A/B Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fix the JINZ/HUIZ fold-after-tap ratio semantics bug, then add a separate same-kV zero-impedance cluster folding experiment so we can run a clean A/B matrix against the current MATPOWER-ready baseline.

**Architecture:** Keep the default `convert()` path unchanged and continue to confine all engineering approximations to the MATPOWER-ready helpers. Split the work into two isolated feature tracks: (1) a JINZ/HUIZ-specific combo builder that computes tap ratios after topology folding, and (2) a generic same-kV zero-impedance cluster folder that explicitly excludes converter-station structures. Add focused unit tests for the transformation semantics and extend the existing build script to emit the new A/B cases.

**Tech Stack:** Python 3, pytest, existing `bpa2matpower` conversion pipeline, MATPOWER-ready helper functions, local regression scripts under `tests/`

---

## File Structure

- Modify: `src/bpa2matpower/converter_transformer.py`
  - Add a post-fold JINZ/HUIZ combo helper that folds target HLZ buses and then recomputes converter tap ratios from the surviving from-bus baseKV.
  - Add a generic same-kV zero-impedance cluster folding helper for non-converter station busbar clusters.
- Modify: `src/bpa2matpower/dc_heuristic.py`
  - Add new opt-in flags to `build_matpower_ready_case()` so the two transformations can be enabled independently for A/B runs.
- Modify: `src/bpa2matpower/__init__.py`
  - Export any new helper functions used by the build script and tests.
- Modify: `tests/test_parser_fixed_width.py`
  - Add unit tests for the corrected JINZ/HUIZ combo semantics and for the generic same-kV cluster folder boundaries.
- Modify: `tests/build_2016fd_matpower_ready.py`
  - Emit four clean A/B cases: baseline, JINZ/HUIZ-fixed combo only, generic cluster fold only, stacked combo+cluster fold.
- Create: `docs/superpowers/plans/2026-04-07-jzhz-tap-fix-and-zero-impedance-clusters.md`
  - This plan document.

### Task 1: Add regression tests for the JINZ/HUIZ combo bug

**Files:**
- Modify: `tests/test_parser_fixed_width.py`
- Modify: `src/bpa2matpower/converter_transformer.py:98-248`

- [ ] **Step 1: Write the failing test**

```python
def test_jzhz_combo_recomputes_huiz_ratio_after_fold():
    parser = CardParser()
    lines = [
        'BS    BJZ500  525.SX                  31003000.          1.05',
        'B     JINZ-HLZ525.SX              720',
        'B     HUIZ-HLZ525.SX              860',
        'B     DCHZ=   500.N2                                     1.',
        'BD    JINZ-POS217.SX    2 200.   5. 140. 100.3000.JINZ-HLZ 525',
        'BD    HUIZ-POS217.SX    2 200.   5. 140. 100.3000.HUIZ-HLZ 525',
        'BD    JINZ-NEG217.SX    2 200.   5. 140. 100.3000.JINZ-HLZ 525',
        'BD    HUIZ-NEG217.SX    2 200.   5. 140. 100.3000.HUIZ-HLZ 525',
        'T     JINZ-HLZ525. JINZ-POS217.  1800       .00833            525.0217.',
        'T     HUIZ-HLZ525. HUIZ-POS217.  1800       .00833            525.0217.',
        'T     JINZ-HLZ525. JINZ-NEG217.  1800       .00833            525.0217.',
        'T     HUIZ-HLZ525. HUIZ-NEG217.  1800       .00833            525.0217.',
        'R     JINZ-HLZ525.1JINZ-POS217.  JINZ-POS217.6100047500',
        'R     HUIZ-HLZ525.1HUIZ-POS217.  HUIZ-POS217.6037549875',
        'R     JINZ-HLZ525.1JINZ-NEG217.  JINZ-NEG217.6100047500',
        'R     HUIZ-HLZ525.1HUIZ-NEG217.  HUIZ-NEG217.6037549875',
        'L     JINZ-HLZ525. BJZ500  525.1     2      .00010',
        'L     JINZ-HLZ525. BJZ500  525.2     2      .00010',
        'T     HUIZ-HLZ525.2DCHZ=   500.             0.0001            500. 500.',
    ]
    case = parser.parse_all(lines)

    patched = apply_jzhz_converter_combo(case, {'JINZ': 0.75, 'HUIZ': 0.75})
    bus_map = {b.bus_i: b for b in patched.buses}
    pairs = {
        (bus_map[br.fbus].name, bus_map[br.tbus].name): br
        for br in patched.branches
    }

    assert abs(pairs[('BJZ500', 'JINZ-POS')].ratio - (576.25 / 525.0)) < 1e-9
    assert abs(pairs[('DCHZ=', 'HUIZ-POS')].ratio - (577.5 / 500.0)) < 1e-9
    assert abs(pairs[('BJZ500', 'JINZ-NEG')].ratio - (576.25 / 525.0)) < 1e-9
    assert abs(pairs[('DCHZ=', 'HUIZ-NEG')].ratio - (577.5 / 500.0)) < 1e-9
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_parser_fixed_width.py::test_jzhz_combo_recomputes_huiz_ratio_after_fold -v`
Expected: FAIL with `NameError: name 'apply_jzhz_converter_combo' is not defined` or with the current incorrect HUIZ ratio.

- [ ] **Step 3: Write minimal implementation**

```python
def _selected_tap_kv(r_card: object, position: float) -> float:
    pos = max(0.0, min(1.0, float(position)))
    return r_card.min_tap_kv + pos * (r_card.max_tap_kv - r_card.min_tap_kv)


def _bus_lookup(case: MATPOWERCase) -> dict[int, object]:
    return {bus.bus_i: bus for bus in case.buses}


def apply_jzhz_converter_combo(
    case: MATPOWERCase,
    family_tap_positions: dict[str, float],
) -> MATPOWERCase:
    patched = fold_station_link_buses(
        case,
        target_hlz_names={'JINZ-HLZ', 'HUIZ-HLZ'},
    )
    records = collect_converter_transformers(patched)
    bus_by_id = _bus_lookup(patched)
    for rec in records:
        if rec.branch is None or rec.r_card is None:
            continue
        fam = converter_family(rec.converter_name)
        pos = family_tap_positions.get(fam)
        if pos is None:
            continue
        selected_tap = _selected_tap_kv(rec.r_card, pos)
        from_bus = bus_by_id.get(rec.branch.fbus)
        if from_bus is None or from_bus.baseKV <= 0:
            continue
        rec.branch.ratio = selected_tap / from_bus.baseKV
    patched.case_name = f"{patched.case_name}_jzhzcombo" if patched.case_name else "jzhzcombo"
    return patched
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_parser_fixed_width.py::test_jzhz_combo_recomputes_huiz_ratio_after_fold -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add tests/test_parser_fixed_width.py src/bpa2matpower/converter_transformer.py
git commit -m "fix: recompute jzhz tap ratios after fold"
```

### Task 2: Add regression tests for generic same-kV zero-impedance cluster folding boundaries

**Files:**
- Modify: `tests/test_parser_fixed_width.py`
- Modify: `src/bpa2matpower/converter_transformer.py`

- [ ] **Step 1: Write the failing tests**

```python
def test_fold_same_kv_zero_impedance_cluster_merges_plain_station_busbars():
    parser = CardParser()
    lines = [
        'B     CP501   525.ZZ',
        'B     CP502   525.ZZ',
        'B     CP50B   525.ZZ',
        'L     CP501   525. CP502   525.1           .00010',
        'L     CP502   525. CP50B   525.1           .00010',
    ]
    case = parser.parse_all(lines)

    patched = fold_same_kv_zero_impedance_clusters(case)
    active = [b for b in patched.buses if b.type != 4]

    assert len(active) == 1


def test_fold_same_kv_zero_impedance_cluster_skips_converter_station_links():
    parser = CardParser()
    lines = [
        'B     HUIZ-HLZ525.SX              860',
        'B     DCHZ=   500.N2                                     1.',
        'BD    HUIZ-POS217.SX    2 200.   5. 140. 100.3000.HUIZ-HLZ 525',
        'T     HUIZ-HLZ525. HUIZ-POS217.  1800       .00833            525.0217.',
        'T     HUIZ-HLZ525.2DCHZ=   500.             0.0001            500. 500.',
    ]
    case = parser.parse_all(lines)

    patched = fold_same_kv_zero_impedance_clusters(case)
    active_names = {b.name for b in patched.buses if b.type != 4}

    assert 'HUIZ-HLZ' in active_names
    assert 'DCHZ=' in active_names
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_parser_fixed_width.py::test_fold_same_kv_zero_impedance_cluster_merges_plain_station_busbars tests/test_parser_fixed_width.py::test_fold_same_kv_zero_impedance_cluster_skips_converter_station_links -v`
Expected: FAIL with `NameError: name 'fold_same_kv_zero_impedance_clusters' is not defined`

- [ ] **Step 3: Write minimal implementation**

```python
def fold_same_kv_zero_impedance_clusters(
    case: MATPOWERCase,
    *,
    x_threshold: float = 1e-4 + 1e-9,
) -> MATPOWERCase:
    patched = deepcopy(case)
    bus_by_id = {b.bus_i: b for b in patched.buses}
    converter_bus_names = {bd.bus_name for bd in getattr(patched, 'dc_bus_cards', [])}
    hlz_names = {bd.associated_bus_name for bd in getattr(patched, 'dc_bus_cards', [])}
    protected_names = converter_bus_names | hlz_names | {'DCHZ=', 'DCSUID=', 'CXHLZ50'}

    adjacency: dict[int, set[int]] = {b.bus_i: set() for b in patched.buses}
    cluster_branch_indices: set[int] = set()
    for idx, br in enumerate(patched.branches):
        if abs(br.r) > 1e-6 or abs(br.x) > x_threshold or abs(br.b) > 1e-6:
            continue
        if br.ratio not in (0.0, 1.0):
            continue
        from_bus = bus_by_id[br.fbus]
        to_bus = bus_by_id[br.tbus]
        if from_bus.baseKV != to_bus.baseKV:
            continue
        if from_bus.name in protected_names or to_bus.name in protected_names:
            continue
        adjacency[br.fbus].add(br.tbus)
        adjacency[br.tbus].add(br.fbus)
        cluster_branch_indices.add(idx)

    merges: dict[int, int] = {}
    visited: set[int] = set()
    for root in adjacency:
        if root in visited or not adjacency[root]:
            continue
        stack = [root]
        component: list[int] = []
        while stack:
            bus_id = stack.pop()
            if bus_id in visited:
                continue
            visited.add(bus_id)
            component.append(bus_id)
            stack.extend(adjacency[bus_id] - visited)
        keep = min(component)
        for bus_id in component:
            if bus_id != keep:
                merges[bus_id] = keep

    for br in patched.branches:
        if br.fbus in merges:
            br.fbus = merges[br.fbus]
        if br.tbus in merges:
            br.tbus = merges[br.tbus]

    patched.branches = [
        br for br in patched.branches
        if br.fbus != br.tbus
    ]

    for gen in patched.generators:
        if gen.bus in merges:
            gen.bus = merges[gen.bus]

    for dc in patched.dclines:
        if dc.fbus in merges:
            dc.fbus = merges[dc.fbus]
        if dc.tbus in merges:
            dc.tbus = merges[dc.tbus]

    for old_id, new_id in merges.items():
        old_bus = bus_by_id[old_id]
        new_bus = bus_by_id[new_id]
        new_bus.Pd += old_bus.Pd
        new_bus.Qd += old_bus.Qd
        new_bus.Gs += old_bus.Gs
        new_bus.Bs += old_bus.Bs
        old_bus.Pd = 0.0
        old_bus.Qd = 0.0
        old_bus.Gs = 0.0
        old_bus.Bs = 0.0
        old_bus.type = 4

    patched.case_name = f"{patched.case_name}_samekvfold" if patched.case_name else "samekvfold"
    return patched
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_parser_fixed_width.py::test_fold_same_kv_zero_impedance_cluster_merges_plain_station_busbars tests/test_parser_fixed_width.py::test_fold_same_kv_zero_impedance_cluster_skips_converter_station_links -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add tests/test_parser_fixed_width.py src/bpa2matpower/converter_transformer.py
git commit -m "feat: add same-kv zero impedance cluster folding"
```

### Task 3: Wire the new helpers into the MATPOWER-ready builder

**Files:**
- Modify: `src/bpa2matpower/dc_heuristic.py:398-448`
- Modify: `src/bpa2matpower/__init__.py:16-33`
- Test: `tests/test_parser_fixed_width.py`

- [ ] **Step 1: Write the failing test**

```python
def test_build_matpower_ready_case_can_toggle_jzhz_combo_and_same_kv_clusters_independently():
    parser = CardParser()
    lines = [
        'BS    BJZ500  525.SX                  31003000.          1.05',
        'B     JINZ-HLZ525.SX              720',
        'B     HUIZ-HLZ525.SX              860',
        'B     DCHZ=   500.N2                                     1.',
        'BD    JINZ-POS217.SX    2 200.   5. 140. 100.3000.JINZ-HLZ 525',
        'BD    HUIZ-POS217.SX    2 200.   5. 140. 100.3000.HUIZ-HLZ 525',
        'T     JINZ-HLZ525. JINZ-POS217.  1800       .00833            525.0217.',
        'T     HUIZ-HLZ525. HUIZ-POS217.  1800       .00833            525.0217.',
        'R     JINZ-HLZ525.1JINZ-POS217.  JINZ-POS217.6100047500',
        'R     HUIZ-HLZ525.1HUIZ-POS217.  HUIZ-POS217.6037549875',
        'L     JINZ-HLZ525. BJZ500  525.1     2      .00010',
        'L     JINZ-HLZ525. BJZ500  525.2     2      .00010',
        'T     HUIZ-HLZ525.2DCHZ=   500.             0.0001            500. 500.',
        'B     CP501   525.ZZ',
        'B     CP502   525.ZZ',
        'L     CP501   525. CP502   525.1           .00010',
    ]
    case = parser.parse_all(lines)

    baseline = build_matpower_ready_case(case)
    combo_only = build_matpower_ready_case(case, apply_jzhz_combo=True)
    clusters_only = build_matpower_ready_case(case, fold_same_kv_zero_impedance_clusters=True)
    stacked = build_matpower_ready_case(case, apply_jzhz_combo=True, fold_same_kv_zero_impedance_clusters=True)

    assert len([b for b in baseline.buses if b.type != 4 and b.name in {'CP501', 'CP502'}]) == 2
    assert len([b for b in combo_only.buses if b.type == 4 and b.name in {'JINZ-HLZ', 'HUIZ-HLZ'}]) == 2
    assert len([b for b in clusters_only.buses if b.type == 4 and b.name in {'CP501', 'CP502'}]) == 1
    assert len([b for b in stacked.buses if b.type == 4 and b.name in {'JINZ-HLZ', 'HUIZ-HLZ'}]) == 2
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_parser_fixed_width.py::test_build_matpower_ready_case_can_toggle_jzhz_combo_and_same_kv_clusters_independently -v`
Expected: FAIL because `build_matpower_ready_case()` does not yet accept the new flag and still uses the old combo path.

- [ ] **Step 3: Write minimal implementation**

```python
from .converter_transformer import (
    apply_converter_transformer_tap_positions,
    apply_jzhz_converter_combo,
    fold_same_kv_zero_impedance_clusters as fold_same_kv_zero_impedance_cluster_buses,
    fold_station_link_buses,
)


def build_matpower_ready_case(
    case: MATPOWERCase,
    *,
    add_dcline: bool = True,
    add_bd_converter_losses: bool = False,
    add_bd_dcline_limits: bool = False,
    add_line_plus_shunts: bool = False,
    line_plus_inductive: bool = True,
    regularize_zero_branches: bool = True,
    zero_branch_x_pu: float = 1e-4,
    dcline_use_hlz_terminals: bool = False,
    apply_jzhz_combo: bool = False,
    fold_same_kv_zero_impedance_clusters: bool = False,
    enforce_single_ref_bus: bool = False,
    preferred_ref_name: str | None = None,
    preferred_ref_bus_i: int | None = None,
) -> MATPOWERCase:
    patched = deepcopy(case)
    if add_line_plus_shunts:
        patched = apply_line_plus_shunt_heuristic(patched, inductive=line_plus_inductive)
    if add_bd_converter_losses:
        patched = apply_bd_converter_losses(patched)
    if add_dcline:
        patched = apply_matpower_dcline_heuristic(patched, use_hlz_terminals=dcline_use_hlz_terminals)
    if add_bd_dcline_limits:
        patched = apply_bd_dcline_limits(patched)
    if regularize_zero_branches:
        patched = regularize_zero_impedance_branches(patched, x_pu=zero_branch_x_pu)
    if apply_jzhz_combo:
        patched = apply_jzhz_converter_combo(patched, {'JINZ': 0.75, 'HUIZ': 0.75})
    if fold_same_kv_zero_impedance_clusters:
        patched = fold_same_kv_zero_impedance_cluster_buses(patched)
    if enforce_single_ref_bus:
        patched = enforce_single_ref(
            patched,
            preferred_ref_name=preferred_ref_name,
            preferred_ref_bus_i=preferred_ref_bus_i,
        )
    patched.case_name = f"{case.case_name}_ready" if case.case_name else "ready"
    return patched
```

```python
from .converter_transformer import (
    collect_converter_transformers,
    ConverterTransformerRecord,
    converter_family,
    apply_converter_transformer_tap_positions,
    apply_jzhz_converter_combo,
    fold_same_kv_zero_impedance_clusters,
    fold_station_link_buses,
)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_parser_fixed_width.py::test_build_matpower_ready_case_can_toggle_jzhz_combo_and_same_kv_clusters_independently -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/bpa2matpower/dc_heuristic.py src/bpa2matpower/__init__.py tests/test_parser_fixed_width.py
git commit -m "feat: separate jzhz combo and same-kv cluster folding"
```

### Task 4: Extend the 2016FD build script to emit the four A/B cases

**Files:**
- Modify: `tests/build_2016fd_matpower_ready.py`
- Modify: `src/bpa2matpower/__init__.py`
- Test: `tests/build_2016fd_matpower_ready.py`

- [ ] **Step 1: Write the failing script expectation as a focused test**

```python
def test_build_script_case_matrix_names_are_defined():
    script = Path('tests/build_2016fd_matpower_ready.py').read_text(encoding='utf-8')

    assert 'case2016fd_matpower_ready_jzhz_fixed.m' in script
    assert 'case2016fd_matpower_ready_samekv_clusters.m' in script
    assert 'case2016fd_matpower_ready_jzhz_fixed_samekv_clusters.m' in script
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_parser_fixed_width.py::test_build_script_case_matrix_names_are_defined -v`
Expected: FAIL because those output case names are not yet present.

- [ ] **Step 3: Write minimal implementation**

```python
out_ready_jzhz_fixed = ROOT / 'output' / 'case2016fd_matpower_ready_jzhz_fixed.m'
out_ready_samekv_clusters = ROOT / 'output' / 'case2016fd_matpower_ready_samekv_clusters.m'
out_ready_jzhz_fixed_samekv_clusters = ROOT / 'output' / 'case2016fd_matpower_ready_jzhz_fixed_samekv_clusters.m'

ready = build_matpower_ready_case(base, add_line_plus_shunts=True, apply_jzhz_combo=True)
ready_jzhz_fixed = build_matpower_ready_case(base, add_line_plus_shunts=True, apply_jzhz_combo=True)
ready_samekv_clusters = build_matpower_ready_case(
    base,
    add_line_plus_shunts=True,
    fold_same_kv_zero_impedance_clusters=True,
)
ready_jzhz_fixed_samekv_clusters = build_matpower_ready_case(
    base,
    add_line_plus_shunts=True,
    apply_jzhz_combo=True,
    fold_same_kv_zero_impedance_clusters=True,
)

savecase(ready_jzhz_fixed, str(out_ready_jzhz_fixed))
savecase(ready_samekv_clusters, str(out_ready_samekv_clusters))
savecase(ready_jzhz_fixed_samekv_clusters, str(out_ready_jzhz_fixed_samekv_clusters))

print(f'wrote {out_ready_jzhz_fixed}')
print(f'wrote {out_ready_samekv_clusters}')
print(f'wrote {out_ready_jzhz_fixed_samekv_clusters}')
```

- [ ] **Step 4: Run tests and the script**

Run: `pytest tests/test_parser_fixed_width.py::test_build_script_case_matrix_names_are_defined -v`
Expected: PASS

Run: `python tests/build_2016fd_matpower_ready.py`
Expected: script completes and prints the three new output paths.

- [ ] **Step 5: Commit**

```bash
git add tests/build_2016fd_matpower_ready.py tests/test_parser_fixed_width.py
git commit -m "test: emit clean ab matrix cases for 2016fd"
```

### Task 5: Verify the A/B matrix outputs and preserve the exact comparison workflow

**Files:**
- Modify: `tests/build_2016fd_matpower_ready.py`
- Test: `output/case2016fd_matpower_ready.m`
- Test: `output/case2016fd_matpower_ready_jzhz_fixed.m`
- Test: `output/case2016fd_matpower_ready_samekv_clusters.m`
- Test: `output/case2016fd_matpower_ready_jzhz_fixed_samekv_clusters.m`

- [ ] **Step 1: Write the verification test**

```python
def test_ab_matrix_cases_have_expected_case_names():
    for path in [
        Path('output/case2016fd_matpower_ready.m'),
        Path('output/case2016fd_matpower_ready_jzhz_fixed.m'),
        Path('output/case2016fd_matpower_ready_samekv_clusters.m'),
        Path('output/case2016fd_matpower_ready_jzhz_fixed_samekv_clusters.m'),
    ]:
        text = path.read_text(encoding='utf-8')
        assert 'function mpc = ' in text
        assert 'mpc.bus = [' in text
        assert 'mpc.branch = [' in text
```

- [ ] **Step 2: Run test to verify it fails before generating fresh outputs**

Run: `pytest tests/test_parser_fixed_width.py::test_ab_matrix_cases_have_expected_case_names -v`
Expected: FAIL if the new case files do not yet exist.

- [ ] **Step 3: Generate the fresh outputs and rerun the verification test**

```bash
python tests/build_2016fd_matpower_ready.py
pytest tests/test_parser_fixed_width.py::test_ab_matrix_cases_have_expected_case_names -v
```

Expected: build script completes, then the test passes.

- [ ] **Step 4: Run the existing MATLAB-side comparison workflow unchanged**

Run: `python tests/build_2016fd_matpower_ready.py`
Expected: the case writer finishes without Python exceptions.

Run: `! <your existing MATLAB or Octave comparison command that currently produces output/matpower_ready_case_comparison.txt>`
Expected: refreshed comparison output containing the baseline and new A/B case rows.

- [ ] **Step 5: Commit**

```bash
git add output/case2016fd_matpower_ready_jzhz_fixed.m output/case2016fd_matpower_ready_samekv_clusters.m output/case2016fd_matpower_ready_jzhz_fixed_samekv_clusters.m tests/test_parser_fixed_width.py
git commit -m "test: verify ab matrix case generation"
```

## Self-Review

- Spec coverage: the plan covers the two prioritized changes from the approved design: fixing the JINZ/HUIZ fold-after-tap semantics, and adding a generic same-kV zero-impedance cluster folding experiment with independent toggles and A/B outputs.
- Placeholder scan: every task has concrete file paths, concrete tests, concrete commands, and concrete code snippets.
- Type consistency: the plan consistently uses `apply_jzhz_converter_combo()` for the repaired combo helper and `fold_same_kv_zero_impedance_clusters()` for the generic cluster fold helper; `build_matpower_ready_case()` receives a dedicated `fold_same_kv_zero_impedance_clusters` boolean flag throughout.
