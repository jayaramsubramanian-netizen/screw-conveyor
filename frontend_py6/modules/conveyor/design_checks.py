"""
modules/conveyor/design_checks.py — shared compliance / check rows
═══════════════════════════════════════════════════════════════════════════
Single source of the design-health checks, used by the review checklist and by
both report scopes so they never drift. Each row is (label, delivered,
requirement, ok) read straight from the engine result.
"""

from __future__ import annotations

from typing import Any, Optional


def _f(v: Any, nd: int = 2) -> str:
    try:
        return f"{float(v):,.{nd}f}"
    except (TypeError, ValueError):
        return "—"


def _i(v: Any) -> str:
    try:
        return f"{float(v):,.0f}"
    except (TypeError, ValueError):
        return "—"


def compliance_rows(results: dict, payload: dict) -> list[tuple[str, str, str, Optional[bool]]]:
    """Return (label, delivered value, requirement, ok) for every design check."""
    results = results or {}
    payload = payload or {}
    cap = results.get("cap", {}) or {}
    tor = results.get("tor", {}) or {}
    brg = results.get("brg_r", {}) or {}
    gbx = results.get("gbx_r", {}) or {}
    eff = results.get("eff", {}) or {}
    tip = results.get("tip", {}) or {}
    fl = results.get("flooding", {}) or {}
    lay = results.get("layout", {}) or {}
    seal = results.get("sealing", {}) or {}
    tsup = results.get("trough_support", {}) or {}
    sallow = payload.get("sallow", 40)
    defl = (results.get("deflection") or 0) * 1000
    defl_lim = (results.get("defl_limit") or 0) * 1000

    rows: list[tuple[str, str, str, Optional[bool]]] = [
        ("Capacity", f"{_f(cap.get('Qt'), 1)} t/h",
         f"\u2265 {_i(cap.get('req', payload.get('cap')))} t/h", cap.get("ok")),
        ("Tip speed", f"{_f(tip.get('v_tip'), 2)} m/s",
         (f"\u2264 {_f(tip.get('limit'), 2)} m/s" if tip.get("limit") is not None else "no limit"),
         (None if tip.get("limit") is None else tip.get("ok"))),
        ("Shaft stress", f"{_f(tor.get('tau'), 1)} MPa", f"\u2264 {sallow} MPa", tor.get("shOk")),
        ("Gearbox torque", f"{_i(tor.get('Ts'))} Nm",
         f"\u2264 {_i(gbx.get('Tn_derated') or gbx.get('Tn'))} Nm", gbx.get("tOk")),
        ("Bearing L10", f"{_i(brg.get('L10'))} h",
         f"\u2265 {_i(brg.get('L10_target', 20000))} h", brg.get("ok")),
        ("Shaft deflection", f"{_f(defl, 2)} mm", f"\u2264 {_f(defl_lim, 2)} mm",
         results.get("deflection_ok")),
        ("Energy", f"{_f(eff.get('kWh_t'), 3)} kWh/t", "< 1.0 optimal",
         ((eff.get("kWh_t") or 9) < 1)),
        ("Flooding (transient)", f"{_f(fl.get('P_flood_motor_kW'), 1)} kW peak",
         f"\u2264 {_f((fl.get('overload_factor') or 2) * 100, 0)}% motor OL",
         (fl.get("ok") if fl else None)),
    ]
    if lay:
        if (lay.get("n_outlets") or 1) > 1:
            rows.append(("Outlet clear distance", f"{_f(lay.get('clear_gap_m'), 2)} m",
                         f"\u2265 {_f(lay.get('min_gap_m'), 2)} m", lay.get("gap_ok")))
        rows.append(("Inspection-door reach", f"{_f(lay.get('door_spacing_m'), 2)} m",
                     "\u2264 3 m", lay.get("door_ok")))
    if seal:
        rows.append(("Cover seal bolt spacing", f"{seal.get('cover_bolt_mm', '\u2014')} mm",
                     f"\u2264 {seal.get('max_bolt_mm', '\u2014')} mm", seal.get("bolt_ok")))
    if tsup:
        rows.append(("Trough support span", f"{_f(tsup.get('support_span_m'), 2)} m",
                     f"\u2264 {_f(tsup.get('max_span_m'), 2)} m", tsup.get("ok")))
    return rows
