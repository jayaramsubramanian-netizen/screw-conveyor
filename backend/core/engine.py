"""
screw_conveyor_engine.py
========================
Core physics engine — Python translation of the JS calcEngine.
All formulas are identical to the validated JS version.
Inputs:  EngineInput (Pydantic model)
Outputs: EngineResult (Pydantic model)

Rule: This file is the SINGLE SOURCE OF TRUTH for all calculations.
      The frontend never computes physics — it only calls this API.
"""
import math
from typing import Optional, List, Dict, Any
from ..models.schemas import EngineInput, EngineResult, CapResult, PowerResult


# ── CONSTANTS ─────────────────────────────────────────────────────
MOTOR_SZ = [0.37,0.55,0.75,1.1,1.5,2.2,3,4,5.5,7.5,11,15,18.5,22,30,37,
             45,55,75,90,110,132,160,200,250,315]
SHAFT_STD_MM = [25,30,35,40,45,50,55,60,65,70,75,80,90,100,110,120,130,140,160,180,200]
C_367 = 3600 / 9.81          # = 366.97 — CEMA unit conversion (documented)
PSZ_FROM_CLASS = {
    "A200": 0.075, "A100": 0.15, "A40": 0.42, "B6": 6.0,
    "C1/2": 12.0, "D3": 75.0, "D7": 180.0
}


def nxt_motor(kw: float) -> float:
    for s in MOTOR_SZ:
        if s >= kw:
            return s
    return 315.0


def psz_of(mat: dict) -> float:
    return PSZ_FROM_CLASS.get(mat.get("particle_class", "B6"), 6.0)


# ── INCLINATION FACTOR aFact(θ) ────────────────────────────────────
# CEMA stepped model (default) or continuous exponential.
# Matches JS aFact() exactly.

def mat_recs(mat: dict, is_pipe: bool = False, duty_h: float = 16) -> dict:
    """Material and surface recommendations from the material AND the design.

    Depends on the shaft selection (hollow pipe vs. solid screw shaft) and the
    duty hours, not just the material — so the shaft rows and the special
    additions (hard-facing, wear liners) track what the design actually is.
    """
    abr   = mat.get("abr", "Low")
    cls   = mat.get("cls", "I")
    moist = mat.get("moist", 0)
    temp  = mat.get("temp_max", 200)
    wc    = calc_wc(mat)

    high = abr in ("High", "Very High")
    med  = abr == "Medium"
    long_life = duty_h >= 16

    trough = []
    flight = []
    shaft  = []
    treats = []
    notes  = []

    # Trough
    if high:
        trough.append("Hardox 450 / AR400 (6–10 mm) — abrasion-resistant plate")
    elif med:
        trough.append("Carbon steel S355 (6–8 mm)")
    else:
        if moist > 10:
            trough.append("Stainless 304 (4–6 mm) — moisture/corrosion resistance")
        else:
            trough.append("Carbon steel S355 (4–6 mm) — standard duty")

    if temp > 300:
        trough.append("Heat-resistant steel 1.4878 or refractory lining for T > 300°C")
    elif temp > 150:
        trough.append("Thermal insulation jacket recommended for T > 150°C")

    # Flights (base material — hard-facing lives under Treatments)
    if high:
        flight.append("S355 base plate 6–8 mm")
    elif med:
        flight.append("S355 / AISI 4140 — standard flight steel")
    else:
        flight.append("S355 / AISI 1045 — standard flights")

    if moist > 20:
        flight.append("Stainless 316L for sticky/wet materials")

    # Shaft — tracks the pipe vs. solid selection
    if is_pipe:
        shaft.append("EN10210 S355J2H structural pipe — hollow screw shaft")
        shaft.append("Solid stub shafts (AISI 1045, 42CrMo4 for high torque) "
                     "turned to journals, stepped up to the pipe bore")
    else:
        shaft.append("S355 / AISI 1045 solid bar — standard duty")
        if cls in ("III", "IV"):
            shaft.append("EN10210 S355J2H pipe viable for light duty")
    if temp > 200:
        shaft.append("42CrMo4 alloy steel for T > 200°C service")

    # Surface treatments & special additions — hard-facing and wear liners,
    # with the consumable/liner material called out.
    if high:
        treats.append("Hard-face flight OD: EN14700-T Fe16 overlay, 58–62 HRC")
        treats.append("Replaceable bolt-on wear liners (Hardox 450), full length")
        treats.append("Flame/induction harden flight edges to 50–55 HRC")
        treats.append("Flame harden lower trough to 48–52 HRC")
    elif med:
        treats.append("Hard-face flight OD: EN14700-T Fe8 overlay (~55 HRC) "
                      "for >8,000 h target life")
        treats.append("Bolt-on wear liners (AR400) at inlet & outlet impact zones")
        if long_life:
            treats.append("Flame harden flight OD to 50–55 HRC")
    else:
        if wc > 1.0:
            treats.append("Optional flight-edge hard-facing (Fe8 overlay) "
                          "for extended service")

    if moist > 15:
        treats.append("Hot-dip galvanise trough exterior")
        treats.append("Epoxy coat internal surfaces — food-grade if applicable")

    # Notes
    if cls in ("III", "IV"):
        notes.append(f"CEMA Class {cls} — elevated power factor, hardened components advised")
    if wc > 2.0:
        notes.append("High wear coefficient — inspect flights every 2,000 h")
    if is_pipe:
        notes.append("Hollow pipe shaft: confirm stub-shaft journal sizing and "
                     "bearing bore fit")

    return {
        "trough":     trough,
        "flight":     flight,
        "shaft":      shaft,
        "treatments": treats,
        "notes":      notes,
    }


def a_fact(ang_deg: float, mat: Optional[dict] = None, continuous: bool = False) -> float:
    b = abs(ang_deg)
    if continuous:
        # Exponential decay: f = exp(-k * ang)
        k = 0.018
        if mat:
            psz = psz_of(mat)
            moist = mat.get("moist", 5)
            wc = calc_wc(mat)
            k = 0.022 if psz > 25 else 0.012 if moist > 20 else 0.018 if wc > 2 else 0.015
        return math.exp(-k * b)
    # CEMA stepped table
    if b <= 0:   return 1.00
    if b <= 5:   return 0.94
    if b <= 10:  return 0.90
    if b <= 15:  return 0.85
    if b <= 20:  return 0.78
    if b <= 25:  return 0.70
    if b <= 30:  return 0.60
    if b <= 35:  return 0.48
    if b <= 40:  return 0.38
    return 0.28


# ── COMPUTED MATERIAL PROPERTIES ───────────────────────────────────
def calc_wc(mat: dict) -> float:
    """Wear coefficient — from abr category + particle size."""
    base = {"Low": 0.25, "Medium": 0.70, "High": 1.40, "Very High": 2.30}.get(
        mat.get("abr", "Medium"), 0.50)
    return min(max(base * (1 + psz_of(mat) / 100), 0.10), 4.50)


def calc_ks(mat: dict) -> float:
    """CEMA Ks conveyability factor."""
    base = {1: 1.0, 2: 0.88, 3: 0.72, 4: 0.55}.get(mat.get("flowability", 2), 0.80)
    coh_penalty = max(0.50, 1 - mat.get("cohesion", 0.2) / 10)
    return max(0.30, min(base * coh_penalty, 1.0))


def calc_lambda(mat: dict) -> float:
    """λ resistance factor — 60% DB reference + 40% parametric."""
    psz = psz_of(mat)
    wc  = calc_wc(mat)
    base = 1.80 if psz < 0.5 else 1.40 if psz < 5.0 else 1.00
    moist = mat.get("moist", 0)
    moist_f = 1.20 if moist > 30 else 0.95 if moist > 20 else 0.98 if moist > 10 else 1.00
    abr_f   = 1.25 if wc > 3 else 1.15 if wc > 2 else 1.05 if wc > 1 else 1.00
    parametric = base * moist_f * abr_f
    blended = 0.6 * (mat.get("lambda_ref") or 1.0) + 0.4 * parametric
    return max(0.4, min(blended, 3.5))


def calc_fill(mat: dict, ang_deg: float = 0, cont_a_fact: bool = False) -> float:
    """Effective fill fraction with inclination + moisture + bridging corrections."""
    fill_max = mat.get("fill_max") or {1: 0.45, 2: 0.40, 3: 0.32, 4: 0.25}.get(
        mat.get("flowability", 2), 0.30)
    f_theta = a_fact(ang_deg, mat, cont_a_fact)
    moist_penalty  = 0.85 if mat.get("moist", 0) > 25 else 0.92 if mat.get("moist", 0) > 15 else 1.0
    bridge_penalty = 0.93 if mat.get("bridging_risk", 0) > 0.40 else 0.97 if mat.get("bridging_risk", 0) > 0.20 else 1.0
    return min(fill_max * f_theta * moist_penalty * bridge_penalty, fill_max)


# ── TIP SPEED LIMIT ────────────────────────────────────────────────
def suggested_tip_limit(mat: dict) -> Optional[float]:
    """
    Suggested circumferential (tip) speed limit in m/s for a material, or
    None if unconstrained.

    Driven by the material's hazard flags, not a separate DB column:
      'X' explosive  → 0.75 m/s  (ATEX/NFPA: dense mass, no dust cloud, no
                                   incendive sparks, no frictional hot spots)
      'U' dusty      → 1.00 m/s  (limit airborne dust generation)
    Abrasive materials get a mild cap so a fast, small screw can't be chosen
    purely on tonnage when wear would be severe:
      Very High abr  → 1.50 m/s
    The most restrictive applicable limit wins. This is a SUGGESTED default
    the user can override per design; coal fines (flagged 'X') land at
    0.75 m/s, matching the common customer requirement.
    """
    flags = (mat.get("flags") or "").upper()
    limits = []
    if "X" in flags:
        limits.append(0.75)
    if "U" in flags:
        limits.append(1.00)
    if mat.get("abr") == "Very High":
        limits.append(1.50)
    return min(limits) if limits else None


# ── SHAFT UTILITIES ────────────────────────────────────────────────
def startup_factor(abr: str, temp_c: float = 20, moist: float = 0) -> float:
    sf = 1.5 if abr in ("High", "Very High") else 2.0 if moist > 30 else 1.8 if moist > 20 else 1.5
    if temp_c < 0:    sf += 0.5
    elif temp_c < 5:  sf += 0.25
    return sf


def temp_correction(tau_allow: float, temp_c: float) -> float:
    if temp_c > 300: return tau_allow * 0.55
    if temp_c > 200: return tau_allow * 0.70
    if temp_c > 150: return tau_allow * 0.80
    if temp_c > 100: return tau_allow * 0.90
    return tau_allow


def shaft_wt_solid(od_m: float) -> float:
    return math.pi * od_m**3 / 16


def shaft_wt_pipe(od_m: float, id_m: float) -> float:
    return math.pi * (od_m**4 - id_m**4) / (16 * od_m)


def req_shaft_dia(T_Nm: float, tau_allow_mpa: float) -> float:
    """Minimum solid shaft diameter from torsion."""
    if tau_allow_mpa <= 0 or T_Nm <= 0:
        return 0.025
    return (16 * T_Nm / (math.pi * tau_allow_mpa * 1e6)) ** (1/3)


def auto_select_shaft(T_Nm: float, tau_allow: float, prefer_pipe: bool = False):
    req_m = req_shaft_dia(T_Nm, tau_allow)
    req_mm = req_m * 1000
    sel_mm = next((s for s in SHAFT_STD_MM if s >= req_mm), SHAFT_STD_MM[-1])
    od_m = sel_mm / 1000
    Wt = shaft_wt_solid(od_m)
    tau_act = T_Nm / max(Wt, 1e-12) / 1e6
    sf = tau_allow / max(tau_act, 0.001)
    # Pipe option for shaft OD >= 50 mm
    pipe_opt = None
    if sel_mm >= 50:
        wall = max(6, round(sel_mm * 0.12))
        id_mm = sel_mm - 2 * wall
        if id_mm > 20:
            do_m, di_m = od_m, id_mm / 1000
            Wt_p = shaft_wt_pipe(do_m, di_m)
            tau_p = T_Nm / max(Wt_p, 1e-12) / 1e6
            wt_save = round((1 - (do_m**2 - di_m**2) / do_m**2) * 100)
            pipe_opt = {"od_mm": sel_mm, "wall_mm": wall, "id_mm": id_mm,
                        "tau_mpa": tau_p, "wt_save_pct": wt_save,
                        "ok": tau_p <= tau_allow}
    return {"sel_mm": sel_mm, "req_mm": req_mm, "sf": sf, "od_m": od_m,
            "tau_act": tau_act, "pipe_opt": pipe_opt}


def shaft_deflection_I(w_N_m: float, span_m: float, I_m4: float, E: float = 2.1e11) -> float:
    if I_m4 <= 0 or span_m <= 0:
        return 0.0
    return 5 * w_N_m * span_m**4 / (384 * E * I_m4)


def critical_speed_IA(I_m4: float, A_m2: float, L_m: float,
                       E: float = 2.1e11, support: str = "pinfix") -> float:
    if I_m4 <= 0 or A_m2 <= 0 or L_m <= 0:
        return 9999
    K = 2.00 if support == "fixed" else 1.00 if support == "pinned" else 1.57
    rho_steel = 7850
    omega = (K**2 * math.pi**2 / L_m**2) * math.sqrt((E * I_m4) / (rho_steel * A_m2))
    return omega * 60 / (2 * math.pi)


def _pipe_for_deflection(Ts, tau_allow, w_nonshaft_N_m, span_m, defl_limit, D,
                         tors_mm, E=2.1e11, min_wall_mm=6.0):
    """Size a hollow pipe screw shaft to the deflection limit.

    Called when no standard SOLID bar is stiff enough: a pipe reaches the same
    (or higher) second moment I at a fraction of the weight, which is how large
    screws are actually built. Walks candidate ODs upward, solves the bore that
    just meets the deflection limit (iterating the pipe's own self-weight),
    enforces a minimum wall and the torsion limit, and returns the first pipe
    that satisfies both. Reports governed_by so the UI can explain the choice.
    """
    start = max(int(tors_mm), int(round(0.20 * D * 1000 / 10) * 10), 60)
    for od_mm in range(start, int(0.6 * D * 1000) + 10, 10):
        od = od_mm / 1000.0
        w = w_nonshaft_N_m
        id_m = None
        for _ in range(5):                       # converge on self-weight
            I_req = 5 * w * span_m ** 4 / (384 * E * defl_limit)
            rhs = od ** 4 - 64 * I_req / math.pi
            if rhs <= 0:                         # even a solid of this OD is too soft
                id_m = None
                break
            id_try = rhs ** 0.25
            max_id = od - 2 * min_wall_mm / 1000.0   # respect minimum wall
            id_m = min(id_try, max_id)
            if id_m <= 0.02:
                id_m = None
                break
            A = math.pi / 4 * (od ** 2 - id_m ** 2)
            w = w_nonshaft_N_m + A * 7850 * 9.81
        if id_m is None:
            continue
        # Torsion check — thicken the wall (reduce bore) if the stiffness-driven
        # pipe is too thin to carry startup torque.
        Wt = shaft_wt_pipe(od, id_m)
        tau = Ts / max(Wt, 1e-12) / 1e6
        if tau > tau_allow:
            Wt_req = Ts / (tau_allow * 1e6)
            id4 = od ** 4 - Wt_req * 16 * od / math.pi
            if id4 <= 0:
                continue
            id_m = min(id_m, id4 ** 0.25)
        A = math.pi / 4 * (od ** 2 - id_m ** 2)
        I = math.pi * (od ** 4 - id_m ** 4) / 64
        w = w_nonshaft_N_m + A * 7850 * 9.81
        defl = shaft_deflection_I(w, span_m, I)
        Wt = shaft_wt_pipe(od, id_m)
        tau = Ts / max(Wt, 1e-12) / 1e6
        if defl <= defl_limit and tau <= tau_allow:
            return {"od_mm": float(od_mm), "id_mm": round(id_m * 1000, 0),
                    "od_m": od, "id_m": id_m, "pipe": True,
                    "governed_by": "deflection-pipe", "req_mm": tors_mm,
                    "wall_mm": round((od - id_m) / 2 * 1000, 0),
                    "tau_act": tau, "sf": tau_allow / max(tau, 0.001),
                    "deflection": defl}
    # Nothing within 0.6·D worked — return the largest solid bar as best effort.
    od_m = SHAFT_STD_MM[-1] / 1000.0
    w = w_nonshaft_N_m + (math.pi / 4 * od_m ** 2) * 7850 * 9.81
    return {"od_mm": float(SHAFT_STD_MM[-1]), "id_mm": 0.0, "od_m": od_m,
            "id_m": 0.0, "pipe": False, "governed_by": "deflection-exceeded",
            "req_mm": tors_mm,
            "tau_act": Ts / max(shaft_wt_solid(od_m), 1e-12) / 1e6, "sf": 0.0,
            "deflection": shaft_deflection_I(w, span_m, math.pi * od_m ** 4 / 64)}


def auto_select_shaft_stiff(Ts, tau_allow, w_nonshaft_N_m, span_m, defl_limit, D,
                            E=2.1e11):
    """Auto-select a screw shaft satisfying BOTH torsion and deflection.

    The torque-only selector (auto_select_shaft) picks a thin bar for a large
    screw and then fails the deflection check downstream. This grows the solid
    bar until deflection passes, and when no listed solid bar is stiff enough,
    falls back to a deflection-sized pipe. Returns the selection plus the
    governing criterion (torque / deflection / deflection-pipe).
    """
    req_mm = req_shaft_dia(Ts, tau_allow) * 1000.0
    tors_mm = next((s for s in SHAFT_STD_MM if s >= req_mm), SHAFT_STD_MM[-1])

    def _defl_solid(od_mm):
        od = od_mm / 1000.0
        I = math.pi * od ** 4 / 64.0
        w = w_nonshaft_N_m + (math.pi / 4 * od ** 2) * 7850 * 9.81
        return shaft_deflection_I(w, span_m, I)

    sel_mm = tors_mm
    governed = "torque"
    if defl_limit and defl_limit > 0:
        picked = False
        for s in SHAFT_STD_MM:
            if s < tors_mm:
                continue
            if _defl_solid(s) <= defl_limit:
                sel_mm = s
                governed = "deflection" if s > tors_mm else "torque"
                picked = True
                break
        if not picked:
            return _pipe_for_deflection(Ts, tau_allow, w_nonshaft_N_m, span_m,
                                        defl_limit, D, tors_mm, E)
    od_m = sel_mm / 1000.0
    Wt = shaft_wt_solid(od_m)
    tau_act = Ts / max(Wt, 1e-12) / 1e6
    return {"od_mm": float(sel_mm), "id_mm": 0.0, "od_m": od_m, "id_m": 0.0,
            "pipe": False, "governed_by": governed, "req_mm": req_mm,
            "tau_act": tau_act, "sf": tau_allow / max(tau_act, 0.001),
            "deflection": _defl_solid(sel_mm)}


def outlet_layout(L: float, P: float, n_outlets: int = 1,
                  n_doors: int = 0) -> dict:
    """Place discharge outlets and inspection doors along the trough and check
    the CEMA clear-distance rule.

    Rule: the clear (edge-to-edge) distance between adjacent discharge outlets
    must be at least 1.5 × pitch so the flights can re-establish flow between
    them. Outlets are taken as one-pitch openings; they sit between a feed zone
    at the inlet (~1.5 P) and an end clearance (~1 P). Inspection doors default
    to roughly one per 2 m and must stay within reach (≤ 3 m spacing).
    """
    P = max(P, 1e-6)
    inlet_zone = 1.5 * P
    end_zone = 1.0 * P
    usable = max(0.0, L - inlet_zone - end_zone)
    w_out = 1.0 * P                      # outlet opening ≈ one pitch
    min_gap = 1.5 * P                    # required clear distance
    n = max(1, int(n_outlets or 1))

    if n == 1:
        centers = [max(0.0, L - end_zone - w_out / 2)]
        clear_gap = None
        gap_ok = True
        required_L = w_out
    else:
        required_L = n * w_out + (n - 1) * min_gap
        c2c = (usable - w_out) / (n - 1) if usable > w_out else 0.0
        centers = [inlet_zone + w_out / 2 + i * c2c for i in range(n)]
        clear_gap = c2c - w_out
        gap_ok = clear_gap >= min_gap - 1e-6
    fits = required_L <= usable + 1e-6

    doors = int(n_doors or 0)
    if doors <= 0:
        doors = max(1, round(L / 2.0))   # ~1 per 2 m when not specified
    door_spacing = L / (doors + 1)
    door_positions = [door_spacing * (i + 1) for i in range(doors)]
    door_ok = door_spacing <= 3.0 + 1e-6

    return {
        "n_outlets": n,
        "outlet_centers_m": [round(c, 3) for c in centers],
        "outlet_width_m": round(w_out, 3),
        "clear_gap_m": round(clear_gap, 3) if clear_gap is not None else None,
        "min_gap_m": round(min_gap, 3),
        "gap_ok": gap_ok and fits,
        "fits": fits,
        "required_L_m": round(required_L, 3),
        "usable_L_m": round(usable, 3),
        "n_doors": doors,
        "door_positions_m": [round(d, 3) for d in door_positions],
        "door_spacing_m": round(door_spacing, 3),
        "door_ok": door_ok,
    }


_SEAL_RULES = {
    "standard": {"max_bolt_mm": 200, "label": "Standard (spillage control)"},
    "dust":     {"max_bolt_mm": 150, "label": "Dust-tight (100% sealed)"},
    "weather":  {"max_bolt_mm": 100, "label": "Weather-tight"},
    "gas":      {"max_bolt_mm": 75,  "label": "Gas / vapour-tight"},
}


def seal_spec(mat: dict, sealing_class: str, cover_bp_mm: float) -> dict:
    """Gasket + shaft-seal recommendation and the cover-bolt-spacing check for
    the required sealing class.

    A 100% seal needs the cover bolts close enough to keep the gasket evenly
    compressed; the tighter the class, the smaller the maximum spacing. The
    gasket and shaft-seal materials follow the material's hazard flags
    (X dusty/ATEX, U dusty, M moist, O oily) and temperature.
    """
    cls = sealing_class if sealing_class in _SEAL_RULES else "dust"
    rule = _SEAL_RULES[cls]
    flags = str(mat.get("flags", "") or "")
    temp = float(mat.get("temp_max", 80) or 80)

    if "O" in flags:
        gasket = "Nitrile (NBR) — oil resistant"
    elif temp > 120:
        gasket = "Graphite / silicone — high temp"
    elif "M" in flags:
        gasket = "EPDM — weather/moisture"
    else:
        gasket = "Neoprene (CR) sponge"

    if "X" in flags or cls == "gas":
        shaft_seal = "Purged gland or mechanical seal"
    elif "M" in flags or cls == "weather":
        shaft_seal = "Lip seal + gland packing"
    else:
        shaft_seal = "Gland packing (adjustable)"

    max_bolt = rule["max_bolt_mm"]
    bp = float(cover_bp_mm or 0)
    bolt_ok = (bp <= max_bolt) if bp > 0 else True
    return {
        "class": cls,
        "class_label": rule["label"],
        "gasket": gasket,
        "gasket_t_mm": 3.0,
        "shaft_seal": shaft_seal,
        "max_bolt_mm": max_bolt,
        "cover_bolt_mm": round(bp),
        "bolt_ok": bolt_ok,
    }


def trough_supports(L: float, trough_w_m: float, w_total_kN_m: float,
                    plate_mm: float) -> dict:
    """Recommend external trough support (saddle/leg) spacing.

    The shaft hanger bearings carry the screw; the trough shell itself is a
    beam that must be supported from below. Span is the smaller of a
    deflection-limited span (trough bottom plate treated conservatively as a
    flat beam, δ ≤ span/360) and a practical 3 m (standard trough section
    length). Reports the support count and the load each one carries.
    """
    E = 2.1e11
    t = max(plate_mm, 1.0) / 1000.0
    b = max(trough_w_m, 0.05)
    I = b * t ** 3 / 12.0                       # flat-plate (conservative)
    w_N = max(w_total_kN_m, 0.01) * 1000.0      # N/m
    # δ = 5 w span⁴ / (384 E I) ≤ span/360  →  span³ ≤ 384 E I / (5 w · 360)
    span_defl = (384 * E * I / (5 * w_N * 360.0)) ** (1.0 / 3.0)
    practical = 3.0
    support_span = max(0.5, min(practical, span_defl, L))
    n_supports = max(2, math.ceil(L / support_span) + 1)
    support_span = L / (n_supports - 1) if n_supports > 1 else L
    support_load = w_total_kN_m * support_span
    governed = "deflection" if span_defl < practical else "section length"
    return {
        "n_supports": n_supports,
        "support_span_m": round(support_span, 3),
        "max_span_m": round(min(practical, span_defl), 3),
        "span_defl_m": round(span_defl, 3),
        "support_load_kN": round(support_load, 2),
        "governed_by": governed,
        "ok": support_span <= min(practical, span_defl) + 1e-6,
    }


def hanger_count(L_m: float, D_m: float, mat_abr: str, ang_deg: float) -> dict:
    max_span = 3.6 if D_m >= 0.45 else 3.0 if D_m >= 0.30 else 2.4
    if mat_abr in ("High", "Very High"):
        max_span *= 0.85
    if ang_deg > 20:
        max_span *= 0.90
    count = max(0, math.ceil(L_m / max_span) - 1)
    span  = L_m / (count + 1) if count > 0 else L_m
    return {"count": count, "span": span, "max_span": max_span}


def calc_multi_pitch(L_m, P_in, P_body, P_out, L_in_pct, L_out_pct):
    L_in  = L_m * L_in_pct / 100
    L_out = L_m * L_out_pct / 100
    L_bod = L_m - L_in - L_out
    if L_bod < 0:
        L_bod, L_in, L_out = L_m, 0, 0
    P_eff = (L_in * P_in + L_bod * P_body + L_out * P_out) / L_m
    return {"P_eff": P_eff, "L_in": L_in, "L_body": L_bod, "L_out": L_out}


def gearbox_service_factor(mat: dict, hours_per_day: int = 8) -> float:
    sf = (1.00 if hours_per_day <= 4 else 1.25 if hours_per_day <= 8
          else 1.50 if hours_per_day <= 16 else 1.75)
    if mat.get("abr") in ("High", "Very High") or mat.get("moist", 0) > 20:
        sf += 0.25
    return sf


_GBX_COLS = ["model", "Tn", "Pkw", "type", "eta", "ratio_min", "ratio_max"]


def auto_select_gearbox(db, Ts_Nm: float, service_factor: float,
                        reduction_req: float | None = None) -> dict | None:
    """Pick the smallest catalogue gearbox adequate for the duty.

    'Adequate' means its rated torque, derated by the service factor, still
    covers the startup torque — i.e. Tn ≥ Ts × SF (so Tn/SF ≥ Ts, the same
    test the drive checks apply). Among the torque-adequate units, prefer the
    smallest one whose reduction range can also cover the required reduction,
    when that is known. Returns a gbx dict shaped like get_gbx(), or None when
    no catalogue is available. If nothing is big enough, returns the largest
    unit so the downstream check still fails honestly rather than silently
    passing on an undersized box.
    """
    if db is None:
        return None
    try:
        from backend.models.tables import Gearbox
    except Exception:
        return None

    rows = db.query(Gearbox).order_by(Gearbox.Tn).all()
    if not rows:
        return None

    def to_dict(g) -> dict:
        return {k: getattr(g, k, None) for k in _GBX_COLS}

    need = Ts_Nm * max(service_factor, 1e-6)          # required rated torque
    adequate = [g for g in rows if (g.Tn or 0) >= need - 1e-6]
    if not adequate:
        return to_dict(rows[-1])                      # largest; will flag FAIL

    if reduction_req and reduction_req > 0:
        ratio_fit = [
            g for g in adequate
            if (g.ratio_min or 0) <= reduction_req <= (g.ratio_max or 1e12)
        ]
        if ratio_fit:
            return to_dict(ratio_fit[0])              # smallest Tn that fits ratio
    return to_dict(adequate[0])                       # smallest torque-adequate


# ── DRIVE TRAIN ────────────────────────────────────────────────────
def drive_train(
    motor: dict,
    gbx: dict,
    screw_N: float,
    Ts_Nm: float,
    Tr_Nm: float,
    Ps_kW: float,
    D_m: float,
    v_tip_limit: Optional[float] = None,
    config: str = "gearmotor",
    belt_ratio: float = 1.0,
    hz: int = 50,
    service_factor: float = 1.25,
) -> dict:
    """
    Motor → (belt) → gearbox → screw compatibility analysis.

    config: "gearmotor" or "direct" (motor rigid to gearbox input, belt 1:1)
            or "belt" (vee-belt stage between motor and gearbox).

    The reduction chain is:
        motor_rpm → [belt_ratio] → gearbox_input → [gearbox ratio] → screw_N
    The TOTAL required reduction is motor_rpm / screw_N. With a belt stage
    taking belt_ratio of it, the gearbox must supply the remainder, and that
    remainder must lie within the gearbox's ratio_min..ratio_max.

    Checks (all must pass for drive_ok):
      ratio_fit    gearbox can produce the required reduction
      power_ok     motor rated kW ≥ required shaft power × service factor
      start_ok     motor breakaway torque (at its shaft) ≥ startup torque
                   reflected back through the drive
      gbx_torque   gearbox rated torque ≥ startup torque (screw side)
      tip_ok       the delivered screw speed keeps tip speed within limit

    Also reports the ACTUAL delivered screw rpm and tip speed for the chosen
    components — closing the loop from motor selection back to the duty.
    """
    out: dict = {"config": config}

    motor_rpm = float(motor.get("rpm60" if hz == 60 else "rpm50", 0) or 0)
    motor_kw = float(motor.get("kW", 0) or 0)
    tq_start_pct = float(motor.get("tq_start_pct", 150) or 150)
    motor_tq_rated = (9550.0 * motor_kw / motor_rpm) if motor_rpm > 0 else 0.0
    motor_tq_start = motor_tq_rated * tq_start_pct / 100.0

    belt_ratio = max(belt_ratio, 1e-6) if config == "belt" else 1.0
    belt_eff = 0.95 if config == "belt" else 1.0   # vee-belt loss

    # Required total reduction and the part the gearbox must cover.
    total_reduction = motor_rpm / screw_N if screw_N > 0 else 0.0
    gbx_reduction_req = total_reduction / belt_ratio if belt_ratio > 0 else 0.0

    r_min = float(gbx.get("ratio_min", 1) or 1)
    r_max = float(gbx.get("ratio_max", 10000) or 10000)
    ratio_fit = r_min <= gbx_reduction_req <= r_max
    # Clamp to an achievable gearbox ratio to compute the DELIVERED speed.
    gbx_ratio_used = min(max(gbx_reduction_req, r_min), r_max)
    delivered_N = motor_rpm / (belt_ratio * gbx_ratio_used) if gbx_ratio_used > 0 else 0.0
    delivered_v_tip = math.pi * D_m * delivered_N / 60.0

    # Power: motor must cover shaft power × SF, through the drive efficiency.
    gbx_eta = float(gbx.get("eta", 90) or 90) / 100.0
    drive_eta = gbx_eta * belt_eff
    power_req_motor = (Ps_kW * service_factor) / max(drive_eta, 0.1)
    power_ok = motor_kw >= power_req_motor - 1e-6

    # Startup torque reflected to the motor shaft (divide by total reduction
    # and drive efficiency; the motor sees the screw torque reduced by the
    # ratio but must overcome drive losses to deliver it).
    start_tq_at_motor = (Ts_Nm / max(total_reduction, 1e-6)) / max(drive_eta, 0.1)
    start_ok = motor_tq_start >= start_tq_at_motor - 1e-6

    # Gearbox rated torque vs startup (screw side).
    Tn = float(gbx.get("Tn", 0) or 0)
    Tn_derated = Tn / max(service_factor, 1e-6)
    gbx_torque_ok = Ts_Nm <= Tn_derated + 1e-6

    tip_ok = (v_tip_limit is None) or (delivered_v_tip <= v_tip_limit + 1e-9)

    drive_ok = ratio_fit and power_ok and start_ok and gbx_torque_ok and tip_ok

    out.update({
        "motor_model": motor.get("model"), "motor_kW": motor_kw,
        "motor_rpm": motor_rpm, "hz": hz,
        "motor_tq_rated_Nm": round(motor_tq_rated, 1),
        "motor_tq_start_Nm": round(motor_tq_start, 1),
        "gbx_model": gbx.get("model"), "gbx_type": gbx.get("type"),
        "belt_ratio": round(belt_ratio, 3),
        "total_reduction_req": round(total_reduction, 2),
        "gbx_reduction_req": round(gbx_reduction_req, 2),
        "gbx_ratio_range": [r_min, r_max],
        "gbx_ratio_used": round(gbx_ratio_used, 2),
        "delivered_N": round(delivered_N, 2),
        "delivered_v_tip": round(delivered_v_tip, 3),
        "screw_N_target": screw_N,
        "power_req_motor_kW": round(power_req_motor, 3),
        "start_tq_at_motor_Nm": round(start_tq_at_motor, 2),
        "Tn_derated_Nm": round(Tn_derated),
        # individual checks
        "ratio_fit": ratio_fit,
        "power_ok": power_ok,
        "start_ok": start_ok,
        "gbx_torque_ok": gbx_torque_ok,
        "tip_ok": tip_ok,
        "drive_ok": drive_ok,
    })
    return out


# ── WEAR MODEL ─────────────────────────────────────────────────────
def wear_rate(mat: dict, fill_actual: float, D: float, N: float, temp_c: float = 20) -> dict:
    v_tip = math.pi * D * N / 60
    P_contact_kPa = fill_actual * mat.get("rho", 1.4) * 9.81 * D
    P_ref_kPa = 3.0
    temp_mult = (2.50 if temp_c > 300 else 1.80 if temp_c > 200
                 else 1.40 if temp_c > 150 else 1.15 if temp_c > 100 else 1.0)
    hardness = {"Very High": 1.60, "High": 1.30, "Medium": 1.00, "Low": 0.75}.get(
        mat.get("abr", "Medium"), 1.0)
    speed_f = (v_tip / 1.0) ** 1.1
    P_factor = max(0.1, P_contact_kPa / P_ref_kPa)
    K_base = 0.006
    wc = calc_wc(mat)
    wrate = K_base * wc * P_factor * speed_f * temp_mult * hardness
    return {"v_tip": v_tip, "P_contact_kPa": P_contact_kPa, "P_factor": P_factor,
            "wrate_mm_h": wrate, "wc": wc}


# ═══════════════════════════════════════════════════════════════════
# MAIN ENGINE
# ═══════════════════════════════════════════════════════════════════

def build_warns(inp: dict, R_partial: dict, mat: dict) -> dict:
    """Build engineering warnings matching the HTML prototype logic."""
    crit, adv, opt = [], [], []

    D     = inp.get("D", 0.3)
    N     = inp.get("N", 60)
    L     = inp.get("L", 10)
    cap   = inp.get("cap", 0)
    ang   = inp.get("ang", 0)
    sallow= inp.get("sallow", 40)

    cap_r = R_partial.get("cap", {})
    tor_r = R_partial.get("tor", {})
    brg_r = R_partial.get("brg_r", {})
    eff_r = R_partial.get("eff", {})
    pwr_r = R_partial.get("pwr", {})
    hgr_r = R_partial.get("hgr", {})
    nc_r  = R_partial.get("nc", 9999)
    nc_ratio = R_partial.get("nc_ratio", 0)

    Qt      = cap_r.get("Qt", 0)
    fill    = cap_r.get("fill_actual", cap_r.get("fill", 0.3))
    shOk    = tor_r.get("shOk", True)
    tau     = tor_r.get("tau", 0)
    L10     = brg_r.get("L10", 99999)
    cap_util= eff_r.get("cap_util", 100)
    kWh_t   = eff_r.get("kWh_t", 0)
    abr     = mat.get("abr", "Medium")
    cls     = mat.get("cls", "I")

    # Tip speed limit — safety-critical for coal fines / explosive / dusty.
    tip_r = R_partial.get("tip", {})
    tip_limit = tip_r.get("limit")
    v_tip = tip_r.get("v_tip", 0)
    tip_exceeded = tip_r.get("ok") is False
    if tip_exceeded and tip_limit:
        d_min = tip_r.get("d_min_for_limit")
        src = "set" if tip_r.get("user_set") else "suggested for this material"
        crit.append(
            f"Tip speed {v_tip:.2f} m/s exceeds the {tip_limit:.2f} m/s limit "
            f"({src}). This is a dust-explosion / abrasive-wear control — "
            f"reduce speed or increase diameter"
            + (f" to ≥Ø{round((d_min or 0)*1000)}mm at this RPM." if d_min else ".")
        )

    # Capacity
    if Qt < cap * 0.98:
        D_mm = round(D * 1000)
        N_sug = min(300, round(N * (cap / max(Qt, 0.01)) ** 0.5))
        D_sug = [d for d in [150,200,250,300,350,400,450,500,600] if d > D_mm]
        # If a tip-speed limit is active, do NOT suggest raising speed past it;
        # steer to diameter instead, which is the whole point of the limit.
        n_cap = tip_r.get("n_max_for_limit")
        if tip_limit and n_cap and N_sug > n_cap:
            crit.append(
                f"Max capacity {Qt:.1f} t/h < required {cap} t/h, and speed "
                f"cannot rise past {n_cap:.0f} RPM without breaching the "
                f"{tip_limit:.2f} m/s tip-speed limit. "
                f"{'Increase to Ø' + str(D_sug[0]) + 'mm' if D_sug else 'Increase diameter'}."
            )
        else:
            crit.append(
                f"Max capacity {Qt:.1f} t/h < required {cap} t/h. "
                f"{'Suggest Ø' + str(D_sug[0]) + 'mm' if D_sug else 'Increase D'} "
                f"or increase speed to {N_sug} RPM."
            )

    # Utilisation
    if cap_util > 100:
        adv.append(
            f"Screw {cap_util:.0f}% utilised — undersized. "
            f"Suggest Ø{round((D+0.05)*1000/50)*50}mm or increase speed to "
            f"{min(300, round(N * (cap_util/100) ** 0.5))} RPM."
        )
    if cap_util < 70 and cap_util > 0:
        adv.append(
            f"Screw only {cap_util:.0f}% utilised — consider smaller diameter "
            f"for better efficiency."
        )

    # Near max capacity
    if 90 < cap_util <= 100:
        adv.append(
            f"Near max capacity ({cap_util:.0f}% util) — increase diameter one "
            f"CEMA step for reliability margin."
        )

    # Shaft stress
    if not shOk:
        crit.append(
            f"Shaft shear stress {tau:.1f} MPa exceeds allowable {sallow} MPa. "
            f"Increase shaft diameter or reduce torque."
        )

    # Shaft deflection (and auto-sizing governance)
    sh_auto = R_partial.get("shaft_auto", {}) or {}
    defl_mm = (R_partial.get("deflection", 0) or 0) * 1000
    defl_lim_mm = (R_partial.get("defl_limit", 0) or 0) * 1000
    gov = sh_auto.get("governed_by")
    if R_partial.get("deflection_ok") is False:
        crit.append(
            f"Shaft deflection {defl_mm:.2f} mm exceeds the {defl_lim_mm:.2f} mm "
            f"limit. Use a stiffer (larger/hollow) shaft or add a hanger bearing."
        )
    elif gov == "deflection-exceeded":
        crit.append(
            "Auto shaft sizing could not meet the deflection limit even with "
            "the largest section — add a hanger bearing, shorten the span, or "
            "reduce the screw diameter."
        )
    elif gov == "deflection-pipe":
        adv.append(
            f"Auto-sized a hollow pipe shaft Ø{sh_auto.get('sel_mm',0):.0f}×"
            f"{sh_auto.get('wall_mm', 0) or round((sh_auto.get('sel_mm',0)-sh_auto.get('id_mm',0))/2):.0f} mm "
            f"for stiffness (deflection {sh_auto.get('defl_mm',0):.2f} ≤ "
            f"{sh_auto.get('defl_limit_mm',0):.2f} mm) — a solid bar could not meet it."
        )
    elif gov == "deflection":
        adv.append(
            f"Auto shaft upsized to Ø{sh_auto.get('sel_mm',0):.0f} mm for "
            f"deflection ({sh_auto.get('defl_mm',0):.2f} ≤ "
            f"{sh_auto.get('defl_limit_mm',0):.2f} mm), beyond the torque requirement."
        )

    # Trough layout — outlet clear-distance and inspection-door reach
    lay = R_partial.get("layout", {}) or {}
    if lay.get("n_outlets", 1) > 1 and not lay.get("gap_ok", True):
        if not lay.get("fits", True):
            crit.append(
                f"{lay['n_outlets']} outlets need {lay['required_L_m']:.2f} m but only "
                f"{lay['usable_L_m']:.2f} m is usable — they cannot keep a {lay['min_gap_m']:.2f} m "
                f"(1.5× pitch) clear distance. Lengthen the conveyor or use fewer outlets."
            )
        else:
            crit.append(
                f"Clear distance between outlets {lay['clear_gap_m']:.2f} m < "
                f"{lay['min_gap_m']:.2f} m (1.5× pitch) — space the outlets further apart."
            )
    if not lay.get("door_ok", True):
        adv.append(
            f"Inspection-door spacing {lay.get('door_spacing_m', 0):.1f} m exceeds ~3 m — "
            f"add a door for access (currently {lay.get('n_doors', 0)})."
        )

    # Bearing L10
    if L10 < 10000:
        crit.append(f"Bearing L10 life {round(L10):,} h < 10,000 h minimum. Select larger bearing.")
    elif L10 < 20000:
        adv.append(f"Bearing L10 {round(L10):,} h below 20,000 h target. Consider larger bearing or reduce load.")

    # Critical speed
    if nc_ratio > 0.7:
        crit.append(f"Running speed {inp.get('N',0)} RPM is {nc_ratio*100:.0f}% of critical speed Nc={round(nc_r)} RPM. Reduce speed.")
    elif nc_ratio > 0.5:
        adv.append(f"Speed approaching critical ({nc_ratio*100:.0f}% of Nc={round(nc_r)} RPM). Verify shaft stiffness.")

    # Inclination
    if ang > 20:
        adv.append(f"Steep inclination {ang}° — use cleated/paddle flights and verify aFact slip correction.")
    if ang > 30:
        crit.append(f"Inclination {ang}° exceeds CEMA recommended 30° max for standard screw conveyors.")

    # Fill fraction
    if fill * 100 > 45:
        adv.append(f"Fill fraction {fill*100:.1f}% exceeds 45% — flooding risk. Reduce speed or increase diameter.")
    if fill * 100 < 12:
        adv.append(f"Fill fraction {fill*100:.1f}% very low — inefficient operation. Consider smaller diameter.")

    # Flooding transient — the selected motor must ride out the flood peak on
    # its short-term overload. If the peak exceeds that overload, the motor is
    # at burnout risk during a flood unless the feed is controlled.
    fl_r = R_partial.get("flooding", {})
    if fl_r:
        demand = fl_r.get("overload_demand", 0)
        ofac   = fl_r.get("overload_factor", 2.0)
        if not fl_r.get("ok", True):
            crit.append(
                f"Flooding transient demands {demand*100:.0f}% of motor rating "
                f"(P_flooding={fl_r.get('P_flood_motor_kW',0):.1f} kW over a "
                f"{fl_r.get('L_flood_m',0):.1f} m {fl_r.get('mode','inlet')} flood) — "
                f"exceeds the {ofac*100:.0f}% overload. Fit a larger motor "
                f"(≥{fl_r.get('motor_flood_min_kW',0):.1f} kW) or control the feed to prevent packing."
            )
        elif demand > 1.0:
            adv.append(
                f"Flooding transient draws {demand*100:.0f}% of motor rating "
                f"(within the {ofac*100:.0f}% overload) — instantaneous surge, "
                f"clears as the screw discharges."
            )

    # Energy
    if kWh_t > 2.0:
        adv.append(f"High energy intensity {kWh_t:.2f} kWh/t. Consider larger diameter at lower speed.")

    # Abrasiveness
    if abr in ("High", "Very High"):
        adv.append(f"Material abrasiveness '{abr}' — specify hardened flights (55 HRC) and AR-lined trough.")

    # CEMA class
    if cls in ("III", "IV"):
        adv.append(f"CEMA Class {cls} material — apply service factor to motor and gearbox (min SF 1.25).")

    # Hanger auto-select
    hgr_count = hgr_r.get("count", 0)
    hgr_span  = hgr_r.get("span", L)
    if hgr_count > 0:
        opt.append(
            f"Auto-selected {hgr_count} intermediate hanger bearing{'s' if hgr_count != 1 else ''} "
            f"at {hgr_span:.1f}m span (CEMA) — {hgr_count+1} spans, {hgr_count+2} total shaft supports."
        )

    # Gearbox auto-select / adequacy
    gbx_r = R_partial.get("gbx_r", {})
    Ts_val = tor_r.get("Ts")
    if gbx_r.get("auto_selected") and gbx_r.get("model"):
        opt.append(
            f"Auto-selected gearbox {gbx_r.get('model')} "
            f"(Tn {gbx_r.get('Tn', 0):,.0f} Nm, derated {gbx_r.get('Tn_derated', 0):,.0f} Nm "
            f"at SF {gbx_r.get('agma_sf', 0):.2f}) for Ts {Ts_val or 0:,.0f} Nm."
        )
    if gbx_r.get("tOk") is False:
        crit.append(
            f"Gearbox {gbx_r.get('model') or '(selected)'} rated torque "
            f"{gbx_r.get('Tn', 0):,.0f} Nm (derated {gbx_r.get('Tn_derated', 0):,.0f} Nm) "
            f"is below the {Ts_val or 0:,.0f} Nm startup torque — no catalogue unit "
            f"covers this duty; increase the shaft speed/diameter to cut torque or "
            f"add a larger gearbox to the database."
        )

    return {"crit": crit, "adv": adv, "opt": opt}


def calc_engine(inp: dict, mat: dict, brg: dict, gbx: dict, lam_factor: float = 1.0, db=None) -> dict:
    """
    Full screw conveyor sizing engine.
    Identical physics to the validated JavaScript calcEngine.

    Parameters
    ----------
    inp : dict  — conveyor design inputs (matches EngineInput schema)
    mat : dict  — material record from DB (matches Material ORM)
    brg : dict  — bearing record from DB
    gbx : dict  — gearbox record from DB

    Returns
    -------
    dict — complete engineering result (matches EngineResult schema)
    """
    D   = inp["D"]
    L   = inp["L"]
    N   = inp["N"]
    ang = inp.get("ang", 0)
    ang_rad = ang * math.pi / 180
    P   = inp.get("P") or D
    surge = inp.get("surge", 1.2)
    is_pipe = inp.get("type", "screw") == "pipe"
    cont_a_fact = inp.get("contAFact", False)
    duty_h = int(inp.get("duty", 8))

    # ── Fill fraction ────────────────────────────────────────────
    f_theta = a_fact(ang, mat, cont_a_fact)
    if is_pipe:
        # D-06 FINAL: φ_pipe = 0.45 × 0.90 × f(θ) = 0.405 × f(θ)
        # Pipe fill is geometry-constrained, not material-limited.
        # 0.45 = max enclosed fill (pipe wall constraint)
        # 0.90 = service factor for pressure losses / non-uniform packing
        active_fill = 0.45 * 0.90 * f_theta   # = 0.405 at horizontal
    else:
        active_fill = calc_fill(mat, ang, cont_a_fact)

    # ── Tip (circumferential) speed limit ────────────────────────
    # v_tip = π·D·N/60. This couples diameter and speed: tonnage can be hit
    # by raising N OR D, but a tip-speed limit forces the diameter route.
    # Essential for coal fines and other explosive/dusty/abrasive materials
    # (ATEX/NFPA dust-explosion control, abrasive-wear control). The user's
    # per-design limit overrides the material-suggested default; a design
    # over the limit is a hard fail, like capacity or shaft stress.
    v_tip_cap    = math.pi * D * N / 60
    v_tip_sugg   = suggested_tip_limit(mat)
    _vt_user     = inp.get("v_tip_limit")
    v_tip_limit  = float(_vt_user) if _vt_user not in (None, "", 0) else v_tip_sugg
    tip_ok       = (v_tip_limit is None) or (v_tip_cap <= v_tip_limit + 1e-9)
    # Max speed/diameter that would satisfy the limit, for a helpful hint.
    if v_tip_limit is not None:
        n_max_for_limit = v_tip_limit * 60 / (math.pi * D) if D > 0 else None
        d_min_for_limit = v_tip_limit * 60 / (math.pi * N) if N > 0 else None
    else:
        n_max_for_limit = d_min_for_limit = None

    # ── Loading efficiency η_L ───────────────────────────────────
    eta_L_base  = 0.82 if is_pipe else 0.92
    eta_L_speed = max(0.80, 1.0 - (v_tip_cap - 3.0) * 0.04) if v_tip_cap > 3.0 else 1.0
    eta_L_angle = max(0.82, 1.0 - (ang - 20) * 0.006) if ang > 20 else 1.0
    eta_L_fill  = min(1.0, 0.85 + 0.30 * active_fill)
    eta_L = eta_L_base * eta_L_speed * eta_L_angle * eta_L_fill

    # ── Multi-pitch ──────────────────────────────────────────────
    use_mp = inp.get("use_multipitch", False)
    mp = calc_multi_pitch(
        L,
        inp.get("P_in") or P,
        P,
        inp.get("P_out") or P,
        inp.get("pct_in", 10),
        inp.get("pct_out", 10),
    )
    P_eff = mp["P_eff"]

    # ── Screw shaft displacement (capacity) ──────────────────────
    # Material rides in the ANNULUS between the trough and the centre shaft,
    # not the full bore. Capacity must use (π/4)(D² − d_shaft²), not
    # (π/4)D². Previously the full bore was used, overstating capacity — the
    # error grows with shaft size and is worst for large hollow pipe shafts.
    #
    # The shaft OD is known from the inputs for a manual shaft (pod). For an
    # auto shaft the final OD isn't known until torque is computed (below),
    # so a CEMA-style estimate of the coupling/pipe size as a fraction of
    # screw diameter is used here; it is close to the auto-selected size for
    # normal duties and keeps capacity from depending circularly on a torque
    # value that itself depends on capacity.
    _shaft_mode_cap = inp.get("shaft_mode", "auto")
    if _shaft_mode_cap == "manual":
        d_shaft_cap = max(0.0, float(inp.get("pod", 0) or 0) / 1000.0)
    else:
        # CEMA coupling/pipe OD ≈ 0.25·D for standard screws (the deflection
        # block below uses the same 0.2·D order of magnitude for mass).
        d_shaft_cap = 0.25 * D
    # Never let the shaft swallow the bore; clamp to a sane maximum so a bad
    # input can't drive the annulus to zero or negative.
    d_shaft_cap = min(d_shaft_cap, 0.80 * D)
    # Annulus-to-bore area ratio applied to every capacity term.
    shaft_area_factor = max(0.0, 1.0 - (d_shaft_cap / D) ** 2) if D > 0 else 1.0

    # ── Pitch efficiency (CEMA) ──────────────────────────────────
    # Capacity is NOT linear in pitch beyond full pitch (P = D). Standard
    # pitch (P/D = 1.0) is the CEMA reference at 100% conveying efficiency.
    # Beyond that, throughput rises less than proportionally: the material
    # is lifted at a steeper helix angle and an increasing fraction tumbles
    # back over the flight instead of advancing. Below full pitch the flow
    # stays essentially proportional (short-pitch screws are a standard,
    # well-behaved configuration).
    #
    # Modelled as a factor applied to the pitch term:
    #   P/D ≤ 1.0     → 1.00               (proportional, no penalty)
    #   1.0 < P/D     → 1 - 0.5·(P/D - 1)  (linear falloff of the EXCESS)
    # so at P/D = 1.25 the excess 0.25 of pitch contributes at ~87.5%, and
    # at P/D = 1.5 (a full half-pitch over) at 75%. This removes the
    # optimiser's ability to hit target capacity for free by stretching
    # pitch instead of raising speed, while leaving standard and short-pitch
    # screws unchanged. Applied per-zone so multi-pitch inlets/outlets each
    # get their own correction.
    def _pitch_eff(pitch: float) -> float:
        pd = pitch / D if D > 0 else 1.0
        if pd <= 1.0:
            return 1.0
        return max(0.5, 1.0 - 0.5 * (pd - 1.0))

    pe_body = _pitch_eff(P)
    pe_in   = _pitch_eff(inp.get("P_in") or P)
    pe_out  = _pitch_eff(inp.get("P_out") or P)
    pe_eff  = _pitch_eff(P_eff)

    # ── λ dynamic (clamped) ─────────────────────────────────────
    lam_raw = calc_lambda(mat)
    lam_dynamic = min(lam_raw, (mat.get("lambda_ref") or 1.0) * 1.40)

    # ── Per-zone capacity ────────────────────────────────────────
    # Capacity — CEMA formula: Qt = (π/4)·D²·P·N·φ·60·ρ
    # η_L (loading efficiency) is a POWER correction, NOT a capacity reduction.
    # Removing η_L from capacity makes engine match HTML prototype exactly.
    _zBase = (math.pi / 4) * D**2 * shaft_area_factor * N * active_fill * 60 * mat["rho"]
    Qt_body   = _zBase * P * pe_body
    Qt_inlet  = _zBase * (inp.get("P_in") or P) * pe_in if use_mp else Qt_body
    Qt_outlet = _zBase * (inp.get("P_out") or P) * pe_out if use_mp else Qt_body
    Qt_governing = min(Qt_body, Qt_inlet, Qt_outlet)

    # ── Feed-limited fill ────────────────────────────────────────
    cap_req = inp.get("cap", 30)
    feed_ratio  = min(1.0, cap_req / Qt_governing) if Qt_governing > 0 else 1.0
    fill_actual = active_fill * feed_ratio

    # ── Pipe transport derating ──────────────────────────────────
    pipe_derate = 0.88 if is_pipe else 1.0
    Qv  = (math.pi / 4) * D**2 * shaft_area_factor * P_eff * pe_eff * N * fill_actual * eta_L * 60 * pipe_derate
    Qt_raw = Qv * mat["rho"]

    # ── D-04 FINAL: Slip factor — v_axial ideal (capacity); t_res slip-corrected ─
    # Capacity Qt: uses ideal v_axial = P·N (no slip). Screw pushes volume forward.
    # Residence time t_res: uses slip-corrected denominator. Material lags the flight.
    # This is correct: without slip correction, dryer/reactor/mixer all overestimate.
    _sf_fill = 0.65 if fill_actual<0.20 else 0.80 if fill_actual<0.35 else 0.90 if fill_actual<0.50 else 0.85
    _sf_incl = 0.85 if ang>15 else 0.92 if ang>5 else 1.0
    slip_S   = max(0.60, min(0.95, _sf_fill * _sf_incl))
    v_axial  = P_eff * (N / 60)               # ideal axial velocity [m/s] — for capacity
    t_res    = L / max(P_eff * (N/60) * slip_S, 1e-6)  # slip-corrected [s] — for process modules

    # ── Flow regime ──────────────────────────────────────────────
    choke_fill = 0.45 if is_pipe else mat.get("fill_max", 0.30)
    Qt_pre = Qt_governing * 0.70 if active_fill > choke_fill else Qt_governing
    regime_Qt = 1.0; regime_Ps = 1.0; regime_name = "Normal"
    if fill_actual > choke_fill:
        regime_Qt, regime_Ps, regime_name = 0.75, 1.25, "Flooding"
    elif Qt_pre < cap_req * 0.95 and cap_req > 0:
        regime_Ps, regime_name = 1.15, "Choking"
    elif fill_actual < 0.12:
        regime_Ps, regime_name = 0.95, "Starved"
    Qt = min(Qt_pre * regime_Qt, Qt_pre)

    # ── Power ────────────────────────────────────────────────────
    Qd = cap_req * surge
    Ce = 0.58 if is_pipe else 0.50
    hgr_auto = hanger_count(L, D, mat.get("abr", "Medium"), ang)
    # User override: hangers=0 means auto, any positive integer = explicit count
    user_hangers_raw = inp.get("hangers")
    # Coerce once, up front. The previous form stored the None check in a
    # bool (`user_override`) and then called int(user_hangers_raw) on the
    # next line — narrowing does not survive that hop, so the int() call was
    # typed as possibly-None. Same runtime behaviour, checkable statically.
    user_hangers = int(user_hangers_raw) if user_hangers_raw is not None else 0
    user_override = user_hangers > 0
    hgr_count = user_hangers if user_override else hgr_auto["count"]
    # Recompute span from actual count: N hangers = N+1 spans
    hgr_span_actual = L / (hgr_count + 1) if hgr_count > 0 else L
    hgr = {
        "count":       hgr_count,
        "span":        hgr_span_actual,      # ← always recomputed from actual count
        "max_span":    hgr_auto["max_span"],
        "auto_count":  hgr_auto["count"],
        "auto_span":   hgr_auto["span"],
        "user_override": user_override,
    }
    # Trough layout — discharge outlets + inspection doors, with the CEMA
    # clear-distance (≥ 1.5 × pitch) check.
    layout = outlet_layout(L, P, inp.get("n_outlets", 1),
                           inp.get("inspection_doors", 0))
    layout["L_m"] = L
    layout["pitch_m"] = P
    layout["inlet_zone_m"] = round(1.5 * P, 3)
    layout["trough_w_m"] = round(D + 2 * (float(inp.get("radial_clear_mm", 6) or 6) / 1000.0), 3)

    # Reverse-flight end zones (opposite hand) at inlet + outlet.
    _rev = {
        "enabled": bool(inp.get("reverse_flights")),
        "zone_m": round(min(1.5 * P, 0.25 * L), 3),
    }

    hanger_factor = 1.0 if is_pipe else 1 + 0.05 * hgr_count
    Pe = Ce * N * math.sqrt(D) * L / 1000 * hanger_factor

    Ks = calc_ks(mat)
    # D-02: CEMA base Pm + optional fill_coupling (bounded ±15%)
    Pm_base = Qd * L * lam_dynamic * lam_factor * Ks / C_367
    if inp.get("use_fill_coupling", False):
        fill_max_ref = mat.get("fill_max") or 0.30
        fill_coupling = max(0.85, min(1.15,
            0.85 + 0.30 * (fill_actual / max(fill_max_ref, 0.01))))
    else:
        fill_coupling = 1.0  # default: pure CEMA (A=C)
    Pm = Pm_base * fill_coupling
    Pi = Qd * 9.81 * L * math.sin(ang_rad) / 3600
    Ps_ideal = (Pe + Pm + Pi) * regime_Ps

    v_tip_ps = math.pi * D * N / 60
    Pf_base  = 0.10 if is_pipe else 0.07
    Pf_speed = 0.04 * min(1, v_tip_ps / 4)
    Pf_mat   = 0.04 * min(1, calc_wc(mat) / 3)
    Pf_factor = min(0.20, Pf_base + Pf_speed + Pf_mat)
    Pf = (Pe + Pm) * Pf_factor
    Ps = Ps_ideal + Pf

    # ── AGMA SF + motor ─────────────────────────────────────────
    agma_sf_duty = (1.00 if duty_h <= 4 else 1.25 if duty_h <= 8
                    else 1.50 if duty_h <= 16 else 1.75)
    agma_sf_mat  = 0.25 if mat.get("abr") in ("High", "Very High") or mat.get("moist", 0) > 20 else 0.0
    agma_sf_inc  = 0.25 if ang > 15 else 0.0
    agma_sf      = agma_sf_duty + agma_sf_mat + agma_sf_inc
    motor_SF     = agma_sf
    Pt           = Ps / 0.9
    motor_normal = Pt * motor_SF

    # ── Flooding transient (P_flooding) ──────────────────────────
    # A flood is an INSTANTANEOUS/transient event, not a steady duty. If the
    # trough momentarily packs full — a surge at the inlet, or a start under a
    # standing column of material — the screw must shear and advance a full
    # annulus of bulk for the few seconds until it discharges and the retained
    # volume bleeds back to the metered operating fill. Like starting torque,
    # this is a short-term PEAK the motor rides out on its overload (breakdown)
    # capacity; it is NOT added to the continuous thermal rating. It is built
    # from first principles — volume → weight → churn torque → power — over a
    # flooded length that defaults to the inlet zone and can be set to the full
    # screw (discharge-jam case) or overridden directly.
    omega_flood = 2 * math.pi * N / 60
    flood_fill  = float(inp.get("flood_fill", 1.0) or 1.0)   # geometric fill (1.0 = packed)
    flood_mode  = inp.get("flood_mode", "inlet")             # "inlet" | "full"
    _Lflood_inlet = min(L, 1.5 * P)   # inlet zone ≈ 1.5 × pitch (min outlet-clear convention)
    if inp.get("flood_length_m"):
        L_flood = min(L, float(inp["flood_length_m"]))
    elif flood_mode == "full":
        L_flood = L
    else:
        L_flood = _Lflood_inlet

    # 1) Volume of bulk retained over the flooded length — annulus between the
    #    shaft OD and the screw OD, consistent with the capacity void deduction.
    V_flood = (math.pi / 4) * D**2 * shaft_area_factor * L_flood * flood_fill
    # 2) Mass and weight (rho is t/m³ → kg/m³ × 1000).
    m_flood = V_flood * mat["rho"] * 1000.0
    W_flood = m_flood * 9.81
    # 3) Churn/drag torque to rotate the flooded plug: a fraction of the
    #    retained weight bears frictionally on the trough wall at an effective
    #    radius.  T = K_churn · W · R_eff, with K_churn = wall-friction coeff
    #    (coal/steel ≈ 0.5) × the fraction of mass in active rotational drag at
    #    any instant (≈ 0.3–0.5) ⇒ ≈ 0.20 default; raise with measured data.
    R_eff   = 0.40 * D
    K_churn = float(inp.get("flood_churn_k", 0.20) or 0.20)
    T_flood = K_churn * W_flood * R_eff
    # 4) Power of the transient, at the screw and referred back to the motor.
    P_flood_shaft = T_flood * omega_flood / 1000.0          # kW at screw
    P_flood_motor = P_flood_shaft / 0.9                     # kW at motor

    # Continuous thermal rating is the metered operating duty × service factor.
    # The flood peak is carried on overload, so it sets only a FLOOR on the
    # motor: the smallest frame whose short-term overload (breakdown torque,
    # ~200% of rated per IEC/NEMA, good for the seconds a flood lasts) covers
    # the peak. The larger of the two governs selection.
    overload_factor = float(inp.get("flood_overload_factor", 2.0) or 2.0)
    motor_flood_min = P_flood_motor / overload_factor
    motor_rated  = max(motor_normal, motor_flood_min)
    motor_governed_by = "flooding" if motor_flood_min > motor_normal else "normal"
    motor        = nxt_motor(motor_rated)

    # Does the SELECTED motor's overload actually cover the flood peak?
    flood_overload_demand = P_flood_motor / motor if motor > 0 else 0.0   # × rated
    flood_ok = flood_overload_demand <= overload_factor

    # ── Torque ───────────────────────────────────────────────────
    omega = 2 * math.pi * N / 60
    Tr     = (Ps * 1000) / omega if omega > 0 else 0
    Tr_max = Tr * 1.25
    temp_c = inp.get("temp_c", 20)
    sf_startup = startup_factor(mat.get("abr", "Medium"), temp_c, mat.get("moist", 0))
    Ts = Tr_max * sf_startup

    # ── Shaft ────────────────────────────────────────────────────
    tau_allow  = temp_correction(inp.get("sallow", 40), temp_c)
    shAuto     = auto_select_shaft(Ts, tau_allow, inp.get("prefer_pipe", False))

    # Deflection-driving load (shaft-independent part) and the deflection
    # limit, computed up-front so auto mode can size the shaft for STIFFNESS,
    # not torque alone. These mirror the deflection block below exactly; that
    # block reuses them so there is a single source of the load.
    _nturns_e   = L / max(P_eff, 0.01)
    _ds_e       = D * 0.2
    _mass_fl    = (_nturns_e * (math.pi / 4) * (D**2 - _ds_e**2) * inp.get("ft", 0.008) * 7850
                   + math.pi * D * L * 0.75 * 0.004 * 7850)
    flight_kg_m = _mass_fl / max(L, 0.001)
    mat_kg_m    = (math.pi / 4) * D**2 * fill_actual * mat["rho"] * 1000
    w_nonshaft_N_m = (flight_kg_m + mat_kg_m) * 9.81
    span_m      = hgr["span"]
    # Deflection must stay below the radial clearance or the screw rubs the
    # trough; the classic span/300 beam limit is the other cap. (Previously
    # min(span/300, D/8), where D/8 was far larger than the clearance and let
    # a shaft that would physically contact the trough pass.)
    _radial_clear_m = max(0.001, float(inp.get("radial_clear_mm", 6.0) or 6.0) / 1000.0)
    defl_limit  = min(span_m / 300, _radial_clear_m)

    # Manual override support — mirrors HTML prototype exactly
    shaft_mode = inp.get("shaft_mode", "auto")
    shtype     = inp.get("shtype", "bar")
    pod_mm     = float(inp.get("pod", 80) or 80)
    pwall_mm   = float(inp.get("pwall", 8) or 8)

    if shaft_mode == "manual":
        sh_od_m   = max(0.020, pod_mm / 1000)
        if shtype == "pipe":
            sh_id_m = max(0.0, sh_od_m - 2 * pwall_mm / 1000)
        else:
            sh_id_m = 0.0
    else:
        # Auto mode now sizes for torsion AND deflection, falling back to a
        # pipe when no standard solid bar is stiff enough (large screws).
        _ssel = auto_select_shaft_stiff(Ts, tau_allow, w_nonshaft_N_m,
                                        span_m, defl_limit, D)
        sh_od_m = _ssel["od_m"]
        sh_id_m = _ssel["id_m"]          # may be > 0 now (deflection pipe)
        # Reflect the actual auto selection back into shAuto for display.
        shAuto = {**shAuto, "sel_mm": _ssel["od_mm"], "od_m": _ssel["od_m"],
                  "id_mm": _ssel.get("id_mm", 0.0),
                  "wall_mm": _ssel.get("wall_mm"), "pipe": _ssel["pipe"],
                  "governed_by": _ssel["governed_by"],
                  "defl_mm": round(_ssel["deflection"] * 1000, 3),
                  "defl_limit_mm": round(defl_limit * 1000, 3),
                  "tau_act": _ssel["tau_act"], "sf": _ssel["sf"]}

    # Section modulus Wt and second moment I — hollow if pipe, solid if bar
    if sh_id_m > 0:
        sh_Wt = shaft_wt_pipe(sh_od_m, sh_id_m)
        I_shaft = math.pi * (sh_od_m**4 - sh_id_m**4) / 64
        A_shaft = math.pi / 4 * (sh_od_m**2 - sh_id_m**2)
    else:
        sh_Wt = shaft_wt_solid(sh_od_m)
        I_shaft = math.pi * sh_od_m**4 / 64
        A_shaft = math.pi / 4 * sh_od_m**2

    tau     = Ts / max(sh_Wt, 1e-12) / 1e6     # startup shear stress (peak)
    tau_run = Tr_max / max(sh_Wt, 1e-12) / 1e6  # running shear
    sh_ok   = tau <= tau_allow

    # Pipe option (always compute both directions for display)
    if shaft_mode == "manual" and shtype == "bar":
        # Show what hollow pipe of same OD would give
        _wall = max(6, round(pod_mm * 0.12))
        _id = pod_mm - 2 * _wall
        if _id > 20:
            _do, _di = pod_mm / 1000, _id / 1000
            _Wt_p = shaft_wt_pipe(_do, _di)
            _tau_p = Ts / max(_Wt_p, 1e-12) / 1e6
            _wt_save = round((1 - (_do**2 - _di**2) / _do**2) * 100)
            shaft_pipe_opt = {"od_mm": pod_mm, "wall_mm": _wall, "id_mm": _id,
                              "tau_mpa": _tau_p, "wt_save_pct": _wt_save,
                              "ok": _tau_p <= tau_allow}
        else:
            shaft_pipe_opt = None
    elif shaft_mode == "manual" and shtype == "pipe":
        # Show solid bar of same OD for reverse comparison
        _do = sh_od_m
        _Wt_bar = shaft_wt_solid(_do)
        _tau_bar = Ts / max(_Wt_bar, 1e-12) / 1e6
        _area_pipe = A_shaft
        _area_bar = math.pi / 4 * _do**2
        _wt_save = round((1 - _area_pipe / _area_bar) * 100)
        shaft_pipe_opt = {"od_mm": pod_mm, "wall_mm": pwall_mm, "id_mm": pod_mm - 2 * pwall_mm,
                          "tau_mpa": tau, "wt_save_pct": _wt_save,
                          "ok": tau <= tau_allow, "vs_bar_tau": _tau_bar,
                          "is_pipe_showing_saving": True}
    else:
        shaft_pipe_opt = shAuto.get("pipe_opt")

    # ── Stub (journal) shaft for a hollow pipe screw shaft ───────
    # A hollow pipe screw shaft does not run directly in the bearings. A
    # solid stub shaft is fitted into each end and turned down to a journal
    # that the bearing mounts on. Two diameters matter:
    #   journal  — the turned bearing seat, sized for the SAME startup torque
    #              Ts in SOLID shear (req_shaft_dia), snapped up to a standard
    #              size. This is what the bearing bore must accept.
    #   step_up  — a larger collar/boss that transitions the journal up toward
    #              the pipe shaft bore so the stub can be welded/pinned into
    #              the pipe. Recommended as the next standard size at or above
    #              the pipe shaft's inner bore, so there is real material to
    #              make the joint.
    # Only a hollow (pipe) screw shaft needs this; a solid screw shaft is its
    # own journal.
    stub_shaft = None
    if sh_id_m > 0:
        journal_req_mm = req_shaft_dia(Ts, tau_allow) * 1000.0
        pipe_id_mm = sh_id_m * 1000.0
        # The journal can be turned anywhere from the calc minimum (torque-
        # limited) up to the pipe bore it fits inside. Offer the standard sizes
        # across that band so the designer can step it; default to the minimum.
        j_min = next((s for s in SHAFT_STD_MM if s >= journal_req_mm),
                     SHAFT_STD_MM[-1])
        j_max = next((s for s in SHAFT_STD_MM if s >= pipe_id_mm),
                     SHAFT_STD_MM[-1])
        j_max = max(j_max, j_min)
        options = [s for s in SHAFT_STD_MM if j_min <= s <= j_max]
        chosen = inp.get("stub_journal_mm")
        if chosen and options:
            journal_mm = min(options, key=lambda s: abs(s - float(chosen)))
        else:
            journal_mm = j_min
        # Step-up collar transitions the journal toward the pipe bore joint.
        step_up_mm = max(j_max, journal_mm)
        _Wt_journal = shaft_wt_solid(journal_mm / 1000.0)
        stub_shaft = {
            "journal_mm": journal_mm,
            "journal_req_mm": round(journal_req_mm, 1),
            "journal_min_mm": j_min,
            "journal_max_mm": j_max,
            "journal_options": options,
            "journal_tau_mpa": round(Ts / max(_Wt_journal, 1e-12) / 1e6, 1),
            "step_up_mm": step_up_mm,
            "pipe_id_mm": round(pipe_id_mm, 1),
            "pipe_od_mm": round(sh_od_m * 1000.0, 1),
            "note": ("Solid stub shaft fitted into the hollow screw-shaft "
                     "pipe end; journal sized for startup torque, stepped up "
                     "to the pipe bore for the joint."),
        }

    # ── Deflection & critical speed ──────────────────────────────
    # Reuses flight_kg_m, mat_kg_m, w_nonshaft_N_m, span_m and defl_limit from
    # the shaft block above (single source of the load); only the actual
    # shaft's self-weight is added here now that the section is known.
    shaft_kg_m  = A_shaft * 7850
    w_N_m       = w_nonshaft_N_m + shaft_kg_m * 9.81
    impact_f    = 1.5 if calc_wc(mat) > 2 else 1.35 if calc_wc(mat) > 1 else 1.2
    w_end_kN    = w_N_m * L / 2 * impact_f / 1000
    load        = max(inp.get("bload") or w_end_kN, 0.001)
    support_cond = inp.get("support_cond", "pinfix")
    nc          = critical_speed_IA(I_shaft, A_shaft, span_m, support=support_cond)
    nc_ratio    = N / max(nc, 1)
    deflection  = shaft_deflection_I(w_N_m, span_m, I_shaft)
    defl_ok     = deflection <= defl_limit

    # ── Bearing L10 ─────────────────────────────────────────────
    L10_target = 20000 if duty_h <= 8 else 40000 if duty_h <= 16 else 60000
    mount_dia_mm  = (stub_shaft["journal_mm"] if stub_shaft is not None
                     else sh_od_m * 1000.0)
    p_brg = brg.get("p", 3) if brg else 3

    # Auto-size when no bearing was chosen (name "auto"/blank/unknown — get_brg
    # hands us {"auto": True}). Pick the least-oversized bearing that meets the
    # L10 target AND accepts the shaft seat; mirrors the gearbox auto-sizing.
    brg_auto_selected = False
    if db is not None and (not brg or brg.get("auto") or brg.get("C") is None):
        from backend.models.tables import Bearing as BrgTable
        needed_C0 = load * (L10_target * 60 * N / 1e6) ** (1 / p_brg)
        row = (db.query(BrgTable)
               .filter(BrgTable.C >= needed_C0, BrgTable.bore >= mount_dia_mm)
               .order_by(BrgTable.C).first())
        if row is None:   # nothing meets both → largest that fits the seat
            row = (db.query(BrgTable).filter(BrgTable.bore >= mount_dia_mm)
                   .order_by(BrgTable.C.desc()).first()
                   or db.query(BrgTable).order_by(BrgTable.C.desc()).first())
        if row is not None:
            brg = {k: getattr(row, k) for k in
                   ["name", "C", "C0", "p", "bore", "speed_g", "seal", "role"]}
            brg_auto_selected = True

    C_brg = brg.get("C", 43)
    p_brg = brg.get("p", 3)
    L10   = (C_brg / max(load, 0.001)) ** p_brg * 1e6 / (60 * N)

    # ── Bearing bore fit ─────────────────────────────────────────
    # A bearing must physically accept the shaft that mounts in it, not just
    # carry the load. The mounting diameter is the stub journal when the
    # screw shaft is a hollow pipe, or the solid screw-shaft OD otherwise.
    brg_bore_mm   = float(brg.get("bore", 0) or 0)
    bore_ok       = brg_bore_mm >= mount_dia_mm - 1e-6
    brg_bore_min  = mount_dia_mm      # the shaft seat the bore must accept
    # Find the smallest adequate bearing: meets L10_target AND accepts the
    # shaft seat (bore ≥ mount_dia). Triggered when EITHER check fails, so a
    # bearing that carries the load but is too small to fit the shaft still
    # gets a usable suggestion.
    brg_adequate = None
    needed_C = load * (L10_target * 60 * N / 1e6) ** (1 / p_brg)
    if db is not None and not (L10 >= L10_target and bore_ok):
        from backend.models.tables import Bearing as BrgTable
        # Least-oversized adequate bearing: smallest dynamic rating C that still
        # meets the L10 target AND accepts the shaft seat (bore ≥ mount_dia).
        # Ordering by C (not bore) avoids recommending a seat-fitting bearing
        # whose load/life rating is far above what the duty needs.
        brg_row = (db.query(BrgTable)
                   .filter(BrgTable.C >= needed_C,
                           BrgTable.bore >= mount_dia_mm)
                   .order_by(BrgTable.C).first())
        if brg_row:
            brg_adequate = brg_row.name

    # ── Gearbox ─────────────────────────────────────────────────
    # Auto-size when no gearbox was chosen (model "auto", blank, or unknown —
    # get_gbx() hands us {"auto": True} for those). Size to the startup torque
    # and, when a motor is known, the required reduction.
    gbx_auto_selected = False
    if not gbx or gbx.get("auto"):
        _mrec = inp.get("_motor_rec")
        reduction_req = None
        if _mrec and N > 0:
            _hz = int(inp.get("supply_hz", 50) or 50)
            _m_rpm = float(_mrec.get("rpm60" if _hz == 60 else "rpm50", 0) or 0)
            _belt = (float(inp.get("belt_ratio", 1.0) or 1.0)
                     if inp.get("drive_config") == "belt" else 1.0)
            if _m_rpm > 0 and _belt > 0:
                reduction_req = (_m_rpm / N) / _belt
        _sel = auto_select_gearbox(db, Ts, agma_sf, reduction_req)
        if _sel:
            gbx = _sel
            gbx_auto_selected = True
        elif not gbx:
            gbx = {}

    Tn_gbx      = gbx.get("Tn", 40000)
    Tn_derated  = round(Tn_gbx / agma_sf)
    gbx_ok      = Ts <= Tn_derated

    # ── Drive train (motor → belt → gearbox → screw) ─────────────
    # Optional: only analysed when a motor is supplied. Checks that the
    # selected motor + gearbox + drive config can actually deliver the screw
    # speed and torque, and reports the DELIVERED rpm / tip speed.
    drive = None
    _motor_rec = inp.get("_motor_rec")   # full motor dict, injected by route
    if _motor_rec:
        drive = drive_train(
            _motor_rec, gbx, screw_N=N, Ts_Nm=Ts, Tr_Nm=Tr, Ps_kW=Ps,
            D_m=D, v_tip_limit=v_tip_limit,
            config=inp.get("drive_config", "gearmotor"),
            belt_ratio=float(inp.get("belt_ratio", 1.0) or 1.0),
            hz=int(inp.get("supply_hz", 50) or 50),
            service_factor=agma_sf,
        )

    # ── Wear ─────────────────────────────────────────────────────
    wr = wear_rate(mat, fill_actual, D, N, temp_c)
    thick_mm = (inp.get("ft", 0.008) - inp.get("wa", 0.003)) * 1000
    life_h   = thick_mm / max(wr["wrate_mm_h"], 1e-8)
    life_t   = life_h * max(Qt, 0)

    # ── Efficiency ───────────────────────────────────────────────
    fill_pct  = fill_actual * 100
    cap_util  = min(200, cap_req / max(Qt, 0.001) * 100)
    kWh_t     = Pt / max(Qt, 0.001)

    # ── Suggested geometry for low utilisation ───────────────────
    target_Qt = cap_req * 1.25
    D_opt_mm  = round(math.sqrt(target_Qt / max(
        (math.pi / 4) * P_eff * N * active_fill * 60 * mat["rho"] * eta_L, 0.001)) * 1000)
    CEMA_D_MM = [150,200,250,300,350,400,450,500,600,650]
    D_next_sm = next((d for d in reversed(CEMA_D_MM)
                      if d < D * 1000 and
                      (math.pi/4)*(d/1000)**2*P_eff*N*active_fill*eta_L*60*mat["rho"] >= cap_req*1.10),
                     None)
    N_opt = round(target_Qt / max(
        (math.pi/4)*D**2*P_eff*active_fill*eta_L*60*mat["rho"], 0.001))

    # ── Vibration risk score (0–10) ──────────────────────────────
    vri_speed = 4.0 if nc_ratio > 0.9 else 3.0 if nc_ratio > 0.8 else 2.0 if nc_ratio > 0.7 else 1.0 if nc_ratio > 0.5 else 0
    vri_defl  = min(3, max(0, deflection/max(defl_limit,1e-9) - 1) * 2)
    vri_len   = min(2, L / 20 * 2)
    vri_mat   = 1.0 if calc_wc(mat) > 3 else 0.5 if calc_wc(mat) > 1 else 0
    vib_risk  = round(min(10, vri_speed + vri_defl + vri_len + vri_mat) * 10) / 10
    vri_label = "Low" if vib_risk < 3 else "Moderate" if vib_risk < 6 else "High" if vib_risk < 8 else "Severe"

    # ── Assemble result ──────────────────────────────────────────
    result = {
        "D": D, "L": L, "N": N, "ang": ang, "is_pipe": is_pipe,
        "P_eff": P_eff, "mp": mp,
        "cap": {
            # Volumetric reported consistent with the headline Qt (Qt = Qv·ρ).
            # η_L stays a POWER correction only, so the displayed capacity and
            # volumetric reconcile. Qv_oper keeps the η_L-derated operating value.
            "Qt": Qt, "Qv": (Qt / mat["rho"] if mat.get("rho") else Qv),
            "Qv_oper": Qv, "Qt_raw": Qt_raw,
            "Qt_body": Qt_body, "Qt_inlet": Qt_inlet,
            "Qt_outlet": Qt_outlet, "Qt_governing": Qt_governing,
            "fill": active_fill, "fill_actual": fill_actual,
            "feed_ratio": feed_ratio, "eta_L": eta_L,
            "pipe_transport_derate": pipe_derate,
            "ok": Qt >= cap_req, "req": cap_req,
            "lam_used": lam_dynamic,
            "slip_S": slip_S, "v_axial": v_axial, "t_res": t_res,
        },
        "tip": {
            "v_tip": v_tip_cap,
            "limit": v_tip_limit,
            "suggested": v_tip_sugg,
            "user_set": _vt_user not in (None, "", 0),
            "ok": tip_ok,
            "n_max_for_limit": n_max_for_limit,
            "d_min_for_limit": d_min_for_limit,
        },
        "pwr": {
            "Pe": Pe, "Pm": Pm, "Pm_base": Pm_base, "fill_coupling": fill_coupling, "Pi": Pi, "Pf": Pf,
            "Pf_factor": Pf_factor, "Ps_ideal": Ps_ideal,
            "Ps": Ps, "Pt": Pt,
            "motor": motor, "motor_rated": motor_rated, "motor_SF": motor_SF,
            "motor_normal": motor_normal,
            "motor_flood_min": motor_flood_min,
            "motor_governed_by": motor_governed_by,
        },
        "flooding": {
            "transient": True,
            "mode": flood_mode,
            "flood_fill": flood_fill,
            "L_flood_m": L_flood,
            "L_total_m": L,
            "V_m3": V_flood,
            "mass_kg": m_flood,
            "weight_N": W_flood,
            "R_eff_m": R_eff,
            "K_churn": K_churn,
            "omega_rad_s": omega_flood,
            "T_Nm": T_flood,
            "P_flood_kW": P_flood_shaft,          # at the screw shaft
            "P_flood_motor_kW": P_flood_motor,    # referred to the motor
            "overload_factor": overload_factor,
            "motor_flood_min_kW": motor_flood_min,
            "overload_demand": flood_overload_demand,  # × selected motor rating
            "ok": flood_ok,
        },
        "tor": {
            "Tr": Tr, "Tr_max": Tr_max, "Ts": Ts,
            "od": shAuto["sel_mm"], "tau": tau, "tau_run": tau_run,
            "shOk": sh_ok,
            "eff_od_mm": sh_od_m * 1000,
            "eff_id_mm": sh_id_m * 1000,
            "pipe": sh_id_m > 0,
            "I_m4": I_shaft, "A_m2": A_shaft,
        },
        "shaft_auto": {**shAuto, "pipe_opt": shaft_pipe_opt},
        "stub_shaft": stub_shaft,
        "shaft_area_factor": shaft_area_factor,
        "shaft_mode": shaft_mode,
        "brg_r": {
            "name": brg.get("name"), "C": C_brg, "load": load,
            "load_auto": w_end_kN, "L10": L10, "L10_target": L10_target,
            # Adequate = meets load life AND physically fits the shaft seat.
            "ok": (L10 >= L10_target) and bore_ok,
            "life_ok": L10 >= L10_target,
            "bore_ok": bore_ok,
            "bore_mm": brg_bore_mm,
            "bore_min_mm": round(brg_bore_min, 1),
            "mount_dia_mm": round(mount_dia_mm, 1),
            "adequate": brg_adequate,
            "auto_selected": brg_auto_selected,
            "C0": brg.get("C0"), "needed_C": round(needed_C, 1),
        },
        "hgr": hgr,   # span/count already correct from user override logic
        "layout": layout,
        "reverse_flights": _rev,
        "deflection": deflection, "defl_limit": defl_limit,
        "deflection_ok": defl_ok,
        "nc": nc, "nc_ratio": nc_ratio,
        "vibration_risk": vib_risk, "vri_label": vri_label,
        "wear": {
            **wr, "thick_mm": thick_mm,
            "life_h": life_h, "life_t": life_t,
        },
        "gbx_r": {
            "model": gbx.get("model"), "Tn": Tn_gbx,
            "Tn_derated": Tn_derated, "tOk": gbx_ok,
            "pOk": Pt <= gbx.get("Pkw", 999),
            "agma_sf": agma_sf,
            "auto_selected": gbx_auto_selected,
            "ratio_min": gbx.get("ratio_min"), "ratio_max": gbx.get("ratio_max"),
        },
        "drive": drive,
        "eff": {
            "fill_pct": fill_pct, "cap_util": cap_util,
            "kWh_t": kWh_t,
            "sug_geom": {
                "D_opt_mm": D_opt_mm, "D_next_sm": D_next_sm, "N_opt": N_opt,
                "target_Qt": target_Qt,
            },
        },
    }

    # ── Cost estimate ──────────────────────────────────────────
    abr = mat.get("abr", "Medium")
    if abr == "Low" and (mat.get("moist", 0) or 0) > 10:
        steel_grade = "Stainless 304"
    elif calc_wc(mat) > 2.0:
        steel_grade = "WearLiner"
    else:
        steel_grade = "Steel"
    cost_usd_per_kg = {"Steel": 2.0, "Stainless 304": 5.0, "WearLiner": 6.0,
                       "Hardox 450": 9.0, "Stainless 316": 7.5}.get(steel_grade, 2.0)
    n_turns = L / max(P_eff, 0.01)
    ds = D * 0.2
    flight_mass = 7850 * math.pi * (D**2 / 4 - ds**2 / 4) * (P_eff * 0.015) * n_turns
    trough_mass = 7850 * math.pi * D * 0.006 * L
    screw_mass  = round(flight_mass + trough_mass)
    cost_total  = round(screw_mass * cost_usd_per_kg)

    # ── Efficiency score ───────────────────────────────────────
    Qt_max    = max(Qt, 0.001)
    load_ratio = min(inp.get("cap", Qt) / Qt_max, 1.5)
    eta_load   = load_ratio / 0.3 * 0.5 if load_ratio < 0.3 else (0.95 if load_ratio > 0.95 else load_ratio)
    kWh_t_val  = Pt / Qt_max
    eta_energy = (1.0 if kWh_t_val < 0.3 else
                  0.95 if kWh_t_val < 1.0 else
                  0.75 if kWh_t_val < 2.0 else
                  0.5  if kWh_t_val < 4.0 else 0.2)
    eta_incline = 1 - abs(inp.get("ang", 0)) / 45
    eff_score  = min(100, round(40 * eta_load + 35 * eta_energy + 25 * eta_incline))
    cap_util   = min(200, inp.get("cap", Qt) / Qt_max * 100)

    warns = build_warns(inp, result, mat)
    result.update({
        "regime": {"name": regime_name},
        "mat": mat,
        "warns": warns,
        "cost": {
            "steel": steel_grade,
            "uc": cost_usd_per_kg,
            "mass": screw_mass,
            "total": cost_total,
        },
        "recs": mat_recs(mat, is_pipe=is_pipe, duty_h=duty_h),
        "eff": {
            "fill_pct": fill_pct,
            "cap_util": cap_util,
            "kWh_t": kWh_t_val,
            "eta_load": eta_load,
            "eta_energy": eta_energy,
            "eta_incline": eta_incline,
            "score": eff_score,
            "sug_geom": {
                "D_opt_mm": D_opt_mm, "D_next_sm": D_next_sm,
                "N_opt": N_opt, "target_Qt": target_Qt,
            },
        },
    })
    return result


# ═══════════════════════════════════════════════════════════════════════════
# STRUCTURAL — trough plate, flange, bolt, weld, hanger sizing
# ═══════════════════════════════════════════════════════════════════════════
# Ported verbatim from calcStructural() in CalcPage.tsx (which itself matches
# the HTML prototype exactly). This is real stress physics — Barlow pressure
# containment, beam bending between hangers, EN 1092-1 flange, ISO 898-1 bolt,
# AWS D1.1 weld — that previously ran client-side in the React app, in
# violation of "engine.py is the single source of truth for all calculations."
# STRUCTURAL_REVIEW_NOTE.md (option 1) called for exactly this backend port.
#
# The arithmetic is line-for-line identical to the .tsx. Any deviation would
# be a bug: the HTML prototype is the authoritative spec for the equations.
# Values already available from calc_engine() (screw_mass, hanger span) are
# recomputed here rather than shared, because calc_structural derives them
# under its own worst-case assumptions (fill=0.35 default, temp derating) and
# coupling the two would make one silently drift when the other changed.

_PLATE_SERIES_MM = [3, 4, 5, 6, 8, 10, 12, 14, 16, 20, 25, 30]

# ISO 898-1 tensile stress areas (m²), keyed by nominal bolt diameter (mm).
_BOLT_SERIES = [
    {"d": 8,  "A": 36.6e-6},
    {"d": 10, "A": 58.0e-6},
    {"d": 12, "A": 84.3e-6},
    {"d": 16, "A": 157e-6},
    {"d": 20, "A": 245e-6},
    {"d": 24, "A": 353e-6},
]


def _first_plate_ge(value: float, fallback: float = 30) -> float:
    """First standard plate thickness ≥ value; .tsx `PLATE.find(...) || 30`."""
    for t in _PLATE_SERIES_MM:
        if t >= value:
            return t
    return fallback


def calc_structural(
    D_m: float,
    L_m: float,
    rho: float,
    ang: float,
    fill: float = 0.35,
    abr: str = "Medium",
    temp: float = 20,
) -> dict:
    """
    Preliminary structural sizing for a U-trough screw conveyor.

    Direct port of calcStructural(D_m, L_m, rho, ang, fill, abr, temp) in
    CalcPage.tsx. Signature, intermediate variable names, and the returned
    keys are all preserved so the frontend port is a pure display of this
    result with no recomputation.

    Returns plate/cover thickness, flange geometry, bolt spec + adequacy,
    weld throat, hanger span, support reactions, and component masses.
    """
    rk = rho * 1000.0
    g = 9.81

    # Allowable stress derates with temperature (MPa → Pa).
    sa = 100e6 if temp > 200 else 120e6 if temp > 150 else 160e6
    sw = sa * 0.7          # weld allowable
    sb = 144e6             # bolt allowable (gr 8.8)

    # Janssen-style fill depth and hydrostatic + surge pressure.
    fd = D_m * fill * 1.3
    Ph = rk * g * fd
    Pd = Ph * 1.3

    # Hanger span capped by diameter band.
    hs = min(L_m, 3.6 if D_m >= 0.45 else 3.0 if D_m >= 0.3 else 2.4)

    # Distributed weight: material + trough self-weight.
    wm = rk * (math.pi / 4) * D_m * D_m * fill * g
    wt = 22 * D_m * g * (1 + 0.1 * temp / 200)
    ww = wm + wt

    # Simply-supported bending moment between hangers.
    Mm = ww * hs * hs / 8.0
    tb = math.sqrt(4 * Mm / (math.pi * D_m * sa))

    Dm = D_m * 1000.0                       # diameter in mm
    tcm = (3 if Dm < 150 else 4 if Dm < 250 else 5 if Dm < 400
           else 6 if Dm < 600 else 8 if Dm < 900 else 10)   # CEMA code minimum
    wa2 = 4 if abr in ("High", "Very High") else 3 if abr == "Medium" else 2

    # Trough plate: max of beam bending and Barlow pressure, + wear allowance,
    # floored at code minimum, snapped up to a standard plate.
    tc = max(tb, Pd * D_m / (2 * sa)) * 1000.0
    tp = _first_plate_ge(max(math.ceil(tc + wa2), tcm))

    # Cover plate: flat-plate bending under a point maintenance load.
    Pc = 1200 * g / (0.06 * D_m) + 2000
    tcc = math.sqrt(3 * Pc * D_m * D_m / (16 * sa)) * 1000.0
    tc2 = _first_plate_ge(max(tcc + 2, tcm + 1), fallback=12)

    # Flange bolt circle and bolt count (multiple of 4, ~160 mm pitch).
    PCD = D_m + 2 * (tp / 1000.0) + 0.05
    nb = math.ceil(
        math.ceil(max(4, 4 * math.ceil(math.pi * PCD * 1000 / 160)) / 4) * 4
    )
    bp = math.pi * PCD * 1000 / nb

    # End-flange separating force → per-bolt load → required area → bolt.
    Fp = Pd * (math.pi / 4) * D_m * D_m + 2 * math.pi * (D_m / 2) * 0.015 * 6895
    Fe = Fp / nb
    Ab = Fe / sb
    dr = math.sqrt(4 * Ab / math.pi) * 1000.0
    bs = next((b for b in _BOLT_SERIES if b["d"] >= max(dr, 8)),
              _BOLT_SERIES[-1])
    sb_act = Fe / bs["A"] / 1e6

    # Support count and per-support reaction.
    ns = max(2, math.ceil(L_m / hs) + 1)
    Rs = ww * L_m / ns

    # Fillet weld throat (AWS D1.1), min 3 mm.
    wh = max(3, math.ceil(Pd * D_m / (2 * sw * 0.707) * 1000))

    # Component masses.
    sm = round(7850 * math.pi * D_m * 0.006 * L_m
               + (math.pi / 4 * D_m * D_m * L_m * fill * rk))
    tm = round(7850 * math.pi * D_m * (tp / 1000.0) * L_m)

    return {
        "w_total":      round(ww / 1000.0, 3),
        "M_max":        round(Mm / 1000.0, 3),
        "hanger_span":  round(hs, 2),
        "t_plate":      tp,
        "t_cover":      tc2,
        "bolt_size":    f"M{bs['d']} gr.8.8",
        "n_bolts":      nb,
        "bolt_pitch":   round(bp),
        "bolt_ok":      sb_act <= 144,
        "bolt_cap":     round(bs["A"] * 144e6 * nb / 1000.0, 1),
        "pressure_load": round(Fe / 1000.0, 1),
        "weld_size":    wh,
        "flange_t":     _first_plate_ge(max(tp, 11), fallback=14),
        "flange_w":     round(Dm * 0.12 + 20),
        "cover_bp":     round(min(150, Dm / 3)),
        "n_supports":   ns,
        "R_kN":         round(Rs / 1000.0, 1),
        "screw_mass":   sm,
        "trough_mass":  tm,
        "end_react":    round((ww * L_m / 2) / 1000.0, 1),
        "sigma_allow":  round(sa / 1e6),
        "key_b":        28 if Dm >= 100 else 25 if Dm >= 85 else 20 if Dm >= 70 else 16,
    }