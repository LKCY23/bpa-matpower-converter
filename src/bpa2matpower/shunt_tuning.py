# -*- coding: utf-8 -*-
"""
Helpers for small, local shunt tuning experiments on MATPOWER-ready cases.

These helpers are opt-in and only used for diagnostics / targeted
experiments. They do not affect default conversion behavior.
"""

from __future__ import annotations

from copy import deepcopy

from .models.mpc import MATPOWERCase


def apply_bus_bs_offsets(case: MATPOWERCase, offsets_mvar: dict[str, float]) -> MATPOWERCase:
    """
    Apply fixed Bs offsets by bus name on a copy of the case.
    """
    patched = deepcopy(case)
    for bus in patched.buses:
        delta = offsets_mvar.get(bus.name)
        if delta is None:
            continue
        bus.Bs += delta
    patched.case_name = f"{patched.case_name}_bstune" if patched.case_name else "bstune"
    return patched
