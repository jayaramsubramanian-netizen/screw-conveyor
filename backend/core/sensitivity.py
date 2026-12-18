"""
backend/core/sensitivity.py — design sensitivity sweeps
═══════════════════════════════════════════════════════════════════════════
Re-runs the sizing engine across a range of each key operating / supply
variable and reports how the governing margin responds, so an engineer can see
how robust a design is and where its safe operating window ends.

Four sweeps:
  • surge   — feed surge above nominal → power required vs installed motor
  • voltage — supply voltage (motor torque ∝ V²) → start torque vs required
  • flood   — flooded length (inlet→full) → P_flooding peak vs motor overload
  • speed   — screw speed (VFD range) → capacity vs required (+ tip-speed line)

Each sweep returns: x, x_label, nominal_x, a list of series, horizontal limit
lines, the contiguous safe-x window and a pass/warn status — everything the UI
needs to draw one annotated chart with no further computation.

The installed motor is held fixed at the base design's selection, so a sweep
shows when demand outgrows the *chosen* motor rather than the engine quietly
up-sizing it.
"""

from __future__ import annotations

from typing import Any, Callable, Optional

from .engine import calc_engine


def _lin(a: float, b: float, n: int) -> list[float]:
    if n <= 1 or b <= a:
        return [a]
    return [round(a + (b - a) * i / (n - 1), 4) for i in range(n)]


def _safe_window(xs: list[float], ys: list[float], limit: float,
                 below: bool) -> Optional[list[float]]:
    """Contiguous x-range where the metric stays on the safe side of limit.

    'below' True → safe when y ≤ limit (power/flood), False → y ≥ limit
    (torque/capacity). The swept metrics are monotonic, so the first/last safe
    index bound a single window.
    """
    ok = [(y <= limit) if below else (y >= limit) for y in ys]
    idx = [i for i, o in enumerate(ok) if o]
    if not idx:
        return None
    return [xs[idx[0]], xs[idx[-1]]]


def _status(safe: Optional[list[float]], nominal: Optional[float]) -> str:
    """fail if nothing is safe, warn if the nominal point sits near an edge."""
    if safe is None:
        return "fail"
    if nominal is None:
        return "ok"
    lo, hi = safe
    if not (lo <= nominal <= hi):
        return "fail"
    span = hi - lo
    if span <= 0:
        return "ok"
    margin = min(nominal - lo, hi - nominal) / span
    return "warn" if margin < 0.15 else "ok"


def run_sensitivity(inp: dict, mat: dict, brg: dict, gbx: dict,
                    lam_factor: float = 1.0, db: Any = None,
                    n: int = 16) -> dict:
    """Run all sweeps against the base design and return structured series."""

    def run(**over) -> dict:
        p = dict(inp)
        p.update(over)
        return calc_engine(p, mat, brg, gbx, lam_factor=lam_factor, db=db)

    base = run()
    motor_rating = float((base.get("pwr", {}) or {}).get("motor") or 0.0)
    out: dict[str, Any] = {"base": {"motor_kW": motor_rating}}

    # ── 1) Feed surge ───────────────────────────────────────────────────────
    s0 = float(inp.get("surge", 1.2) or 1.2)
    xs = _lin(1.0, max(2.5, s0 * 1.5), n)
    ys = [float((run(surge=s).get("pwr", {}) or {}).get("motor_normal") or 0.0)
          for s in xs]
    safe = _safe_window(xs, ys, motor_rating, below=True)
    out["surge"] = {
        "label": "Feed surge", "x_label": "Surge factor (× nominal feed)",
        "x": xs, "nominal_x": s0,
        "series": [{"name": "Power required", "unit": "kW", "y": ys, "color": "ACCENT"}],
        "limits": [{"name": "Installed motor", "value": motor_rating,
                    "unit": "kW", "color": "DANGER"}],
        "safe_x": safe, "status": _status(safe, s0),
        "note": ("Design power stays within the installed motor up to a surge of "
                 f"{safe[1]:.2f}×." if safe else
                 "Design power exceeds the installed motor across the range."),
    }

    # ── 2) Supply voltage (motor torque ∝ V²) ───────────────────────────────
    drive = base.get("drive") or {}
    req_start = float(drive.get("start_tq_at_motor_Nm") or 0.0)
    avail0 = float(drive.get("motor_tq_start_Nm") or 0.0)
    if req_start > 0 and avail0 > 0:
        xs = _lin(0.80, 1.10, n)
        ys = [round(avail0 * v * v, 1) for v in xs]
        safe = _safe_window(xs, ys, req_start, below=False)
        out["voltage"] = {
            "label": "Supply voltage", "x_label": "Supply voltage (× nominal)",
            "x": xs, "nominal_x": 1.0,
            "series": [{"name": "Available start torque", "unit": "Nm",
                        "y": ys, "color": "PRIMARY"}],
            "limits": [{"name": "Required to start", "value": round(req_start, 1),
                        "unit": "Nm", "color": "DANGER"}],
            "safe_x": safe, "status": _status(safe, 1.0),
            "note": (f"Motor starts down to {safe[0] * 100:.0f}% of nominal voltage."
                     if safe else
                     "Motor cannot develop starting torque even at nominal voltage."),
        }
    else:
        out["voltage"] = {"label": "Supply voltage",
                          "unavailable": "Select a motor to analyse voltage sensitivity."}

    # ── 3) Flooded length (inlet → full) ────────────────────────────────────
    L = float(inp.get("L", 6) or 6)
    P = float(inp.get("P", inp.get("D", 0.3)) or 0.3)
    fl0 = base.get("flooding", {}) or {}
    ofac = float(fl0.get("overload_factor", 2.0) or 2.0)
    overload_cap = motor_rating * ofac
    xs = _lin(min(0.5 * P, L), L, n)
    ys = [float((run(flood_length_m=lf).get("flooding", {}) or {}).get("P_flood_motor_kW") or 0.0)
          for lf in xs]
    safe = _safe_window(xs, ys, overload_cap, below=True)
    out["flood"] = {
        "label": "Flood length", "x_label": "Flooded length (m)",
        "x": xs, "nominal_x": fl0.get("L_flood_m"),
        "series": [{"name": "P_flooding peak", "unit": "kW", "y": ys, "color": "TEAL"}],
        "limits": [{"name": f"Motor overload ({ofac * 100:.0f}%)",
                    "value": round(overload_cap, 2), "unit": "kW", "color": "DANGER"}],
        "safe_x": safe, "status": _status(safe, fl0.get("L_flood_m")),
        "note": (f"Flood peak stays within motor overload up to {safe[1]:.1f} m flooded."
                 if safe else
                 "Flood peak exceeds the motor overload across the range — control the feed."),
    }

    # ── 4) Screw speed (VFD range) ──────────────────────────────────────────
    N0 = float(inp.get("N", 60) or 60)
    cap_req = float(inp.get("cap", 0) or (base.get("cap", {}) or {}).get("req", 0) or 0)
    xs = _lin(max(1.0, 0.3 * N0), 2.0 * N0, n)
    caps, tips = [], []
    for nn in xs:
        r = run(N=nn)
        caps.append(float((r.get("cap", {}) or {}).get("Qt") or 0.0))
        tips.append(float((r.get("tip", {}) or {}).get("v_tip") or 0.0))
    safe = _safe_window(xs, caps, cap_req, below=False)
    tip_limit = (base.get("tip", {}) or {}).get("limit")
    # Highest speed whose tip speed stays within the limit (if a limit is set).
    tip_max_N = None
    if tip_limit:
        under = [x for x, t in zip(xs, tips) if t <= tip_limit]
        tip_max_N = max(under) if under else None
    out["speed"] = {
        "label": "Screw speed", "x_label": "Speed N (rpm)",
        "x": xs, "nominal_x": N0,
        "series": [{"name": "Capacity", "unit": "t/h", "y": caps, "color": "SUCCESS"}],
        "limits": [{"name": "Required capacity", "value": round(cap_req, 1),
                    "unit": "t/h", "color": "DANGER"}],
        "safe_x": safe, "status": _status(safe, N0),
        "tip_max_N": tip_max_N, "tip_limit": tip_limit,
        "note": (f"Meets capacity at ≥ {safe[0]:.0f} rpm"
                 + (f"; tip-speed limit caps speed at {tip_max_N:.0f} rpm." if tip_max_N else ".")
                 if safe else "Cannot meet required capacity across the speed range."),
    }

    return out
