"""
modules/conveyor/bom.py — Bill of Materials derivation
═══════════════════════════════════════════════════════════════════════════
Turns an engine result (plus the inputs that produced it) into a structured
bill of materials: fabricated steel items (screw flights, shaft, stub, trough,
covers, doors) and bought-out items (bearings, gearbox, motor). Quantities and
specifications are derived from the design dimensions the engine already
produced — nothing here re-does engineering, it only assembles.

Pure logic, no Qt. The panel (bom_panel.py) renders what build_bom returns.

Public API:
    build_bom(result: dict, payload: dict) -> BomResult
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass
class BomItem:
    item: int
    component: str
    spec: str
    material: str
    qty: float
    unit: str              # "off", "m", "set"
    group: str             # "Fabricated" | "Bought-out"


@dataclass
class BomResult:
    items: list[BomItem] = field(default_factory=list)
    steel_mass_kg: Optional[float] = None    # engine's total steel mass
    notes: list[str] = field(default_factory=list)


# ── helpers ────────────────────────────────────────────────────────────────
def _num(v: Any, default: float = 0.0) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _flight_thk_mm(d_mm: float) -> int:
    """Standard screw-flight plate thickness by diameter."""
    if d_mm <= 300:
        return 5
    if d_mm <= 500:
        return 6
    if d_mm <= 800:
        return 8
    if d_mm <= 1200:
        return 10
    return 12


def _trough_plate_mm(d_mm: float) -> int:
    if d_mm <= 400:
        return 4
    if d_mm <= 800:
        return 5
    if d_mm <= 1200:
        return 6
    return 8


def build_bom(result: dict, payload: dict) -> BomResult:
    """Assemble the BOM from an engine result and its inputs."""
    result = result or {}
    payload = payload or {}
    out = BomResult()
    n = 0

    def add(component: str, spec: str, material: str, qty: float,
            unit: str, group: str) -> None:
        nonlocal n
        n += 1
        out.items.append(BomItem(n, component, spec, material, qty, unit, group))

    D = _num(payload.get("D")) or _num(result.get("D"))
    P = _num(payload.get("P")) or D
    L = _num(payload.get("L")) or _num(result.get("L"))
    D_mm = D * 1000.0
    P_mm = P * 1000.0

    tor = result.get("tor", {}) or {}
    brg = result.get("brg_r", {}) or {}
    gbx = result.get("gbx_r", {}) or {}
    hgr = result.get("hgr", {}) or {}
    pwr = result.get("pwr", {}) or {}
    wear = result.get("wear", {}) or {}
    stub = result.get("stub_shaft") or {}
    mp = result.get("mp", {}) or {}
    cost = result.get("cost", {}) or {}
    is_pipe = bool(tor.get("pipe"))

    # ── Fabricated: screw flights ──────────────────────────────────────────
    L_body = _num(mp.get("L_body"), L)
    flight_thk = _flight_thk_mm(D_mm)
    turns = max(1, round(L_body / P)) if P > 0 else 1
    add("Screw flight (conveying)",
        f"Ø{D_mm:.0f} × {P_mm:.0f} pitch, {flight_thk} mm plate, RH",
        "IS 2062 Gr.B", turns, "turns", "Fabricated")

    # Reverse flights at inlet/outlet — explicit flag, or multi-pitch end zones.
    L_in = _num(mp.get("L_in"))
    L_out = _num(mp.get("L_out"))
    rev_enabled = bool((result.get("reverse_flights") or {}).get("enabled"))
    if rev_enabled or L_in > 0 or L_out > 0:
        rev = 2 if rev_enabled else (1 if L_in > 0 else 0) + (1 if L_out > 0 else 0)
        add("Reverse flight section (inlet/outlet)",
            f"Ø{D_mm:.0f}, LH, at feed/discharge ends",
            "IS 2062 Gr.B", rev, "off", "Fabricated")

    # Hardfacing on the carrying edge (wear band)
    wear_thk = _num(wear.get("thick_mm"), 5)
    band_mm = D_mm / 10.0
    add("Hardfacing overlay (carrying edge)",
        f"{band_mm:.0f} mm band × {wear_thk:.0f} mm deposit, carrying side",
        "400–450 BHN overlay", turns, "turns", "Fabricated")

    # ── Fabricated: screw shaft ────────────────────────────────────────────
    sh_od = _num(tor.get("eff_od_mm"))
    sh_id = _num(tor.get("eff_id_mm"))
    shaft_mat = "EN8" if payload.get("shtype") == "pipe" else "EN8"
    shaft_len = L + 0.3   # allow 150 mm each end into bearings/stubs
    if is_pipe and sh_id > 0:
        wall = (sh_od - sh_id) / 2.0
        add("Screw shaft (pipe)",
            f"Ø{sh_od:.0f} × {wall:.0f} mm wall × {shaft_len:.2f} m",
            shaft_mat, 1, "off", "Fabricated")
    else:
        add("Screw shaft (solid bar)",
            f"Ø{sh_od:.0f} × {shaft_len:.2f} m",
            shaft_mat, 1, "off", "Fabricated")

    # Stub shafts (hollow screw shaft only) — one each end
    if is_pipe and stub:
        add("Stub shaft (bearing journal)",
            f"Ø{_num(stub.get('step_up_mm')):.0f} → Ø{_num(stub.get('journal_mm')):.0f} mm journal",
            "EN8", 2, "off", "Fabricated")

    # ── Fabricated: trough, covers, doors, ends ────────────────────────────
    plate = _trough_plate_mm(D_mm)
    radial_clear = _num(payload.get("radial_clear_mm"), 6)
    trough_w = D_mm + 2 * radial_clear
    add("U-trough",
        f"Ø{trough_w:.0f} ID × {L:.2f} m, {plate} mm plate, flanged",
        "IS 2062", 1, "off", "Fabricated")

    add("Trough end plate",
        f"{plate + 2} mm, with shaft seal housing",
        "IS 2062", 2, "off", "Fabricated")

    cover_len = 2.0
    covers = max(1, math.ceil(L / cover_len)) if L > 0 else 1
    add("Trough cover (100% sealed)",
        f"{cover_len:.0f} m sections, gasketed, bolted",
        "IS 2062", covers, "off", "Fabricated")

    doors = _num(payload.get("inspection_doors"))
    if doors <= 0:
        doors = max(1, round(L / 2.0))   # ~1 per 2 m when not specified
    add("Inspection door",
        "Hinged, gasketed, on trough cover",
        "IS 2062", int(doors), "off", "Fabricated")

    # ── Bought-out: bearings, hangers, drive ───────────────────────────────
    brg_name = brg.get("adequate") if (brg.get("adequate") and not brg.get("bore_ok", True)) \
        else brg.get("name")
    if brg_name:
        add("End bearing (drive & tail)",
            f"{brg_name}, bore ≥ {_num(brg.get('bore_min_mm')):.0f} mm",
            "Bought-out", 2, "off", "Bought-out")

    hgr_count = int(_num(hgr.get("count")))
    if hgr_count > 0:
        add("Intermediate hanger bearing",
            f"At {_num(hgr.get('span')):.1f} m spacing",
            "Bought-out", hgr_count, "off", "Bought-out")

    gbx_model = gbx.get("model")
    if gbx_model:
        add("Gear reducer",
            f"{gbx_model}, rated {_num(gbx.get('Tn_derated') or gbx.get('Tn')):.0f} Nm",
            "Bought-out", 1, "off", "Bought-out")

    motor_kw = _num(pwr.get("motor"))
    if motor_kw > 0:
        gov = pwr.get("motor_governed_by", "")
        add("Geared motor",
            f"{motor_kw:.1f} kW TEFC"
            + (f" (sized by {gov})" if gov else ""),
            "Bought-out", 1, "off", "Bought-out")

    add("Shaft seal",
        "At each trough-end penetration, 100% sealing",
        "Bought-out", 2, "off", "Bought-out")

    add("Drive coupling / guard",
        "Motor–reducer–screw coupling with guard",
        "Bought-out", 1, "set", "Bought-out")

    # ── summary ─────────────────────────────────────────────────────────────
    mass = cost.get("mass")
    out.steel_mass_kg = _num(mass) if mass is not None else None
    if out.steel_mass_kg:
        out.notes.append(
            f"Estimated fabricated steel mass ≈ {out.steel_mass_kg:,.0f} kg "
            "(engine estimate; confirm from detailed fabrication drawings).")
    out.notes.append(
        "Quantities and sections are derived from the current design — a "
        "release-grade BOM needs detailed drawings and project standards.")
    return out
