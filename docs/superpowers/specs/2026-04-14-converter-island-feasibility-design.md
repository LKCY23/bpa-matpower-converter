# 2016FD MATPOWER Converter-Island Feasibility Design

Date: 2026-04-14
Status: Draft for user review

## Goal

Make the 2016FD MATPOWER-first feasibility case more likely to converge in plain MATPOWER power flow by removing isolated converter-station AC islands that MATPOWER treats as disconnected electrical subsystems.

This design is deliberately scoped to the current project goal:

- prioritize a **static, solvable MATPOWER case**
- do **not** reproduce BPA converter control chronology
- do **not** add fictitious AC transmission corridors
- do **not** turn this into a general BPA-to-MATPOWER converter feature for every case

The target is the 2016FD feasibility workflow only.

## Current Problem

The current MVP case builds successfully, but MATPOWER power flow diverges. Investigation found a critical structural issue in the AC network:

- the AC graph contains small connected components that do **not** include the main REF bus
- one such island contains the `BJZ500 / JINZ-HLZ / JINZ-POS / JINZ-NEG` converter-station family
- that island contains a large generator (`BJZ500`, about 3000 MW)
- the island is only connected internally by station-link / converter-side branches
- the corresponding DC transfer is represented by MATPOWER `dcline`, which transfers power but does **not** AC-connect the island to the main synchronous network

From MATPOWER’s perspective, this leaves a disconnected AC island containing substantial generation but no proper AC integration into the main solved network. That is numerically dangerous and is a likely cause of the observed Newton divergence.

## Design Decision

Treat converter-station internal AC islands as **feasibility-only internal structure**, not as independent AC subsystems that must remain intact in the final MATPOWER-first static case.

For the feasibility case, isolated converter-station AC islands will be **folded into a main-network-side equivalent representation** rather than preserved as standalone AC islands.

This is the chosen direction because the user explicitly prefers **solver convergence over preserving every original internal structure**.

## Non-Goals

This design will not:

- preserve BPA station-internal geometry when it conflicts with MATPOWER solvability
- add artificial AC lines merely to force topological connectivity
- reintroduce BPA-style converter outer-loop logic
- model dynamic LTC / GX / master-follower station behavior
- solve every possible disconnected-island case in arbitrary BPA inputs

## Options Considered

### Option A — Fold converter islands into a main-network equivalent (recommended)

Detect isolated converter-station AC islands and migrate their effective injections to a main-network-side anchor bus, while demoting the isolated island nodes to non-driving placeholder structure.

**Pros**
- best aligned with the project goal of a static solvable MATPOWER case
- does not invent non-physical AC corridors
- directly addresses the root cause: isolated high-impact AC subgraphs
- generalizes beyond a single hard-coded bus name

**Cons**
- loses some converter-station internal topology details
- introduces a feasibility-specific structural heuristic

### Option B — Move only the isolated generator(s)

Patch the immediate issue by moving `BJZ500` generation to a nearby main-network node while leaving the rest of the island mostly intact.

**Pros**
- smaller change
- may unblock convergence quickly

**Cons**
- patch-like and fragile
- likely to miss related island structures
- harder to explain and maintain than an explicit island-folding rule

### Option C — Add virtual AC tie lines

Create artificial AC branches to reconnect isolated converter islands to the main network.

**Pros**
- simple mechanically
- may make the graph connected quickly

**Cons**
- least physically defensible
- creates AC transfer paths not present in BPA data
- risks hiding data-structure problems behind made-up topology

### Recommendation

Use **Option A**.

## High-Level Architecture

Add one new feasibility-stage transformation to the MATPOWER-first builder pipeline:

1. Build the MATPOWER-ready case from existing parser + heuristics
2. Detect isolated AC islands
3. Identify which isolated islands are converter-station internal islands
4. Fold those islands into a main-network-side equivalent
5. Apply default filling / audit updates
6. Export the feasibility case
7. Re-run PF / OPF validation

This keeps the raw `convert()` path conservative and unchanged. The new behavior belongs only in the feasibility pipeline.

## Proposed Code Changes

### 1. `src/bpa2matpower/feasibility.py`

Add a new helper family here, because this is a MATPOWER-first feasibility concern:

- `find_ac_connected_components(case)`
- `is_converter_internal_island(component, case)`
- `choose_converter_island_anchor(component, case)`
- `fold_converter_islands_for_feasibility(case, *, preferred_ref_name=None) -> tuple[MATPOWERCase, FeasibilityAudit]`

`build_matpower_feasibility_case()` will call this new folding step before final export.

### 2. `tests/test_bpa2matpower.py`

Add focused tests for:

- detecting a disconnected converter-station island
- classifying converter-station islands by metadata / naming / topology
- migrating island generation to the selected anchor bus
- disabling or neutralizing the island’s participation in the solved AC network
- preserving non-converter disconnected structures untouched

### 3. Optional script verification updates

The builder script itself may not need interface changes, but the summary or audit file should report when converter islands were folded.

## Detection Rules

A disconnected AC component will be treated as a converter-station internal island only if it satisfies structural evidence, not just one string match.

A component is a candidate when:

1. it does **not** contain the main REF bus
2. it is small relative to the full network
3. its buses are dominated by converter-station markers such as:
   - `HLZ`
   - `POS`
   - `NEG`
   - known DC bus metadata from `dc_bus_cards`
4. its internal branches are mostly near-zero or station-link style branches
5. at least one of its buses participates in `dcline` endpoints or converter metadata
6. it contains generation or voltage-control structure that would materially affect PF if left isolated

The detection should be conservative: if the evidence is weak, do **not** fold the island automatically.

## Folding Rules

For each confirmed converter island:

### Step 1 — Select an anchor bus

Choose a bus in the main connected network that best represents the converter island’s electrical role in the simplified feasibility case.

Anchor selection priority:

1. a main-network bus explicitly linked by converter metadata
2. a preferred known station-side bus if metadata gives a unique answer
3. a deterministic fallback based on nearest associated converter family mapping

The selection must be auditable and deterministic.

### Step 2 — Re-home effective injections

Move the island’s effective AC participation to the anchor bus:

- migrate active generation from island generators to a generator at the anchor bus, or create a new feasibility generator there if needed
- migrate reactive capability consistently enough for MATPOWER PV/PQ handling
- preserve dispatched `Pg` totals in aggregate
- do not duplicate generation on both island and anchor sides

### Step 3 — Neutralize island influence

After migration, the isolated island must no longer drive the AC solve.

Possible implementation pattern:

- set island generators to status 0, or zero out their active participation after migration
- demote island buses to PQ where appropriate
- ensure the island has no REF/PV role that MATPOWER must honor
- leave the buses and branches present only if needed for traceability, but ensure they are solver-benign

The important invariant is: **no disconnected converter island may retain meaningful unsupplied generation or voltage-control authority**.

### Step 4 — Audit every fold

Add feasibility audit entries recording:

- which component was identified
- why it was classified as a converter island
- which anchor bus was selected
- which generators or injections were migrated
- which buses/generators were demoted or disabled

## Data-Flow Details

Input objects already available in the feasibility path:

- `buses`
- `generators`
- `branches`
- `dclines`
- `dc_bus_cards`
- converter-family naming patterns already used elsewhere in the project

The new folding logic should consume those existing structures rather than reparsing the BPA file.

The flow is:

1. build base feasibility candidate
2. compute AC connected components using `branch` topology only
3. identify the main component containing the REF bus
4. inspect every other component
5. if component is a converter island:
   - compute aggregate generation / control information
   - select anchor bus in main component
   - migrate the effective participation
   - neutralize the isolated component
   - log audit entries
6. continue with default filling and export

## Error Handling

This feature should fail safe.

If a disconnected component cannot be confidently classified or cannot be anchored deterministically:

- do **not** partially fold it
- leave it unchanged
- emit an audit entry or explicit warning in the summary/report

That avoids silent destructive heuristics.

## Testing Strategy

### Unit tests

Add targeted tests around synthetic mini-cases:

1. **Simple converter island with isolated generator**
   - disconnected island contains converter-pattern buses and one large generator
   - after folding, generator contribution appears at anchor bus
   - island generator is disabled or neutralized

2. **Non-converter disconnected island**
   - disconnected island without converter signatures
   - folding logic must leave it untouched

3. **Deterministic anchor selection**
   - same inputs always choose the same anchor

4. **Audit coverage**
   - audit must record fold reason, source component, and destination anchor

### Integration checks

For 2016FD specifically:

1. confirm the `BJZ/JINZ` island is no longer a live disconnected generation island
2. confirm no disconnected component retains large active generation
3. rerun MATPOWER PF
4. if PF still fails, rerun OPF fallback
5. if OPF succeeds, continue the baked-case workflow

## Validation Criteria

The design is successful when the following become true:

1. the feasibility builder can report converter-island folds in the audit
2. the `BJZ/JINZ` converter island no longer contains live isolated generation that MATPOWER must solve as a standalone AC island
3. the overall MATPOWER PF behavior improves from immediate numerical blow-up toward convergence or at least a more physically interpretable failure mode
4. the workflow remains scoped to the 2016FD MATPOWER-first feasibility path
5. no fictitious AC corridor is added

## Risks

### Risk 1 — Wrong anchor selection
If the anchor is chosen poorly, the generation shift may distort local voltage behavior.

**Mitigation:** require deterministic metadata-based selection and log every choice.

### Risk 2 — Over-classifying islands
A genuinely meaningful disconnected subsystem might be mistaken for converter internal structure.

**Mitigation:** use multi-signal classification, not a single naming rule.

### Risk 3 — Double counting injections
If migrated generation remains active on the island, power balance worsens.

**Mitigation:** explicitly disable or neutralize island generators after migration and test aggregate `Pg` preservation.

### Risk 4 — PF still fails after the island fix
The island issue may be only one of several convergence blockers.

**Mitigation:** treat this as one focused structural correction, then continue iterative diagnosis with the improved case.

## Implementation Boundary

This design is intentionally narrow.

It does not attempt to create a universal framework for arbitrary island reconciliation. It adds one feasibility-oriented heuristic for converter-station internal islands in the 2016FD MATPOWER-first workflow.

That boundary is important: the purpose is to make the current large case solvable, not to over-engineer a generic topology-repair subsystem.

## Proposed Next Step

After approval of this design:

1. write an implementation plan for the converter-island folding feature
2. implement the helper in `feasibility.py`
3. add focused tests
4. rebuild the 2016FD feasibility case
5. rerun MATPOWER PF / OPF validation
