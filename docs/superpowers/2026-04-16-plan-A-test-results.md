# 2016FD Plan A Test Results - Threshold 0.01

## Test Date
2026-04-16

## Threshold Applied
Intended: x_min = 0.01
KV ratio handling: kv_ratio/100 for ratio > 50

## Build Results

- Bus count: 11639 (target: 11639) ✓
- Branch count: 14110
- Generator count: 1265
- DC line count: 16
- Total load: 122,750.44 MW
- Total generation: 125,877.30 MW

## Impedance Distribution After Fix

**UNEXPECTED RESULT: Threshold NOT properly applied**

- min_x: 0.000100 (should be ≥ 0.01)
- x<0.01: 1185 branches (should be ~0) ✗
- x<0.001: Same as min_x (0.0001)
- median_x: 0.0288

Original values (before fix):
- Original min_x: 0.0001
- Original x<0.01: 4789 branches
- Original x<0.001: 1185 branches

**Progress: Reduced from 4789 to 1185 (75% reduction), but NOT complete**

## Extreme KV Ratio Handling

- KV ratio > 1.5: 6227 branches
- KV ratio > 50: 207 branches ✓ (correctly identified)
- Example branches:
  - Branch 11436: KV ratio=1150.0, x=0.7860 (applied correctly)
  - Branch 9329: KV ratio=230.0, x=2.3000 (applied correctly)
  - Branch 9333: KV ratio=115.0, x=1.1500 (applied correctly)

**KV ratio handling appears to work correctly for branches with ratio > 50**

## Root Cause of Threshold Failure

Investigation found:
- Code has correct threshold parameter (x_pu=0.01)
- Function signature verified: `regularize_zero_impedance_branches(case, x_pu=0.01)`
- But output file still has branches with x=0.0001

**Hypothesis: Two-stage regularization conflict**

Looking at code:
1. `regularize_zero_impedance_branches` uses x_pu=0.01
2. `fill_matpower_defaults` uses min_x_pu=1e-4 (0.0001)

The lower threshold in `fill_matpower_defaults` may be overriding or creating new low-impedance branches.

## NR Convergence Test

- success: 0 ✗ FAILED
- iterations: 10
- Vm range: 0.0000 - 25981.2297 ✗ (completely unrealistic)

**MATLAB warnings (translated from Chinese):**
```
Warning: Matrix is close to singular or badly scaled.
Results may be inaccurate. RCOND = 7.68e-17
```

Severe numerical conditioning problems (RCOND values e-17 to e-20).

## Status

✗ FAILED - Plan A Stage 1 did NOT achieve convergence

**Critical issues:**
1. Threshold not fully applied (1185 branches still with x < 0.01)
2. Severe numerical instability (Vm range 0-26000)
3. Jacobian near-singular (RCOND ~1e-17)

## Analysis

**Plan A parameter fixes partially worked but NOT sufficient:**

1. **Progress made:**
   - Bus count retained: 11639/11639 ✓
   - KV ratio handling: 207 branches correctly adjusted ✓
   - Low-impedance branches reduced: 4789 → 1185 (75% reduction)

2. **Remaining problems:**
   - 1185 branches with x=0.0001 (threshold NOT applied to all)
   - Threshold conflict between two regularization functions
   - Severe numerical instability persists

3. **Next steps needed:**
   - Fix threshold application bug (investigate `fill_matpower_defaults` conflict)
   - Verify ALL branches receive x_min=0.01 threshold
   - Re-test convergence with proper threshold application
   - If still failing, proceed to Task 11 progressive threshold testing (0.01 → 0.05 → 0.1)

**This is NOT a failure of the approach, but a bug in implementation.**

The KV ratio handling demonstrates the concept works (207 branches successfully adjusted).
The threshold concept also shows progress (75% reduction in low-impedance branches).
The issue is incomplete application, not incorrect approach.

## Recommendations

### Immediate fix (Task 14 continuation):
1. Investigate `fill_matpower_defaults` threshold conflict
2. Ensure single unified threshold throughout processing chain
3. Rebuild and re-test

### If still failing after fix:
1. Task 11: Progressive threshold testing (0.01 → 0.05 → 0.1)
2. Identify branches causing numerical instability
3. Consider selective branch disabling for problematic topologies

## Files Generated

- `output/case2016fd_matpower_mvp.m` - MVP case file
- `output/case2016fd_matpower_mvp_audit.txt` - Feasibility audit
- `output/case2016fd_matpower_mvp_summary.txt` - Case summary
- `output/analyze_impedance_after_fix.m` - Validation script

---

## Retest After Bug Fix (Threshold Unified)

### Bug Fixed
- Unified min_x_pu in feasibility.py from 1e-4 to 0.01
- Commit: b986dde
- Both dc_heuristic.py and feasibility.py now use 0.01 threshold

### Impedance Distribution (After Fix)

**Threshold fix SUCCESSFUL**

- min_x: 0.010000 ✓ (up from 0.0001)
- x<0.01: 0 branches ✓ (down from 1,185)
- x<0.1: 10,440 branches
- median_x: 0.0288

**Comparison:**
- Before fix: min_x=0.0001, x<0.01=1,185 branches
- After fix: min_x=0.01, x<0.01=0 branches
- **Threshold conflict resolved completely**

### Extreme KV Ratio Handling (After Fix)

- KV ratio > 1.5: 6,227 branches
- KV ratio > 50: 207 branches ✓ (correctly handled)
- Example branches with proper impedance:
  - Branch 11436: KV ratio=1150.0, x=0.7860
  - Branch 9329: KV ratio=230.0, x=2.3000
  - Branch 9333: KV ratio=115.0, x=1.1500

**KV ratio handling working correctly**

### NR Convergence (After Fix)

- success: 0 ✗ FAILED
- iterations: 10
- Vm range: 0.0000 - 832,338.1096 ✗ (worse than before)

**MATLAB warnings (translated):**
```
Warning: Matrix is close to singular or badly scaled.
Results may be inaccurate. RCOND = 1.90e-17 to 5.76e-20
```

**Severe numerical conditioning problems persist**

### Analysis After Bug Fix

**Threshold fix successful but convergence still failing:**

1. **Threshold objective ACHIEVED:**
   - x<0.01: 1,185 → 0 branches ✓
   - min_x: 0.0001 → 0.01 ✓
   - Complete unification of thresholds

2. **New problems revealed:**
   - Vm explosion WORSE: 25,981 → 832,338
   - Jacobian still near-singular (RCOND ~1e-17 to 1e-20)
   - Voltage collapse in Newton-Raphson

3. **Root cause shifted:**
   - No longer threshold conflict
   - Now facing fundamental network topology or parameter issues
   - Possible causes:
     - Extreme KV ratio branches (207 with ratio > 50)
     - Negative impedance branches (branches 6337, 6338 with x=-0.01)
     - Missing shunt data or incomplete topology
     - Generator reactive power limits

## Status

✗ STILL FAILED - Threshold unified but convergence worse

**Critical finding:** The threshold conflict was NOT the root cause of divergence. Fixing it revealed deeper issues:
- Voltage instability (Vm explosion to 832,338 V)
- Jacobian singularity (RCOND ~1e-20)
- Network topology problems

## Recommendations

**Task 11 progressive threshold testing now REQUIRED:**

1. **Increase threshold progressively:**
   - Current: 0.01 → Try: 0.05 → Try: 0.1
   - Test convergence at each level

2. **Investigate negative impedance branches:**
   - Branches 6337, 6338 have x=-0.01 (from sign preservation)
   - May need absolute value or special handling

3. **Consider additional diagnostic steps:**
   - Identify buses with voltage collapse
   - Check generator Q limits
   - Review extreme KV ratio branch impacts
   - Examine topology for isolated or weakly-connected areas

**Next action: Implement Task 11 progressive threshold testing**