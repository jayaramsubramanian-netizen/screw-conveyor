"""
report.py — PDF design report for a screw-conveyor calculation.

Turns the engine's result dict (plus the inputs that produced it) into a
single-file, print-ready PDF a reviewer or customer can read without the app.
Everything is pulled from the live result — nothing is recomputed here — so the
report can never disagree with the design-health panel.

Public API:
    build_report(payload: dict, results: dict, path: str) -> str
        Write a PDF to `path` and return the path.

Defensive by contract: every field is read with .get() and rendered as "—" when
absent, so a partial result (or a module that only half-ran) still produces a
report instead of raising.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable,
    PageBreak,
)

try:
    from .bom import build_bom
except Exception:  # pragma: no cover
    build_bom = None  # type: ignore

try:
    from .model_number import generate_model_number
except Exception:  # pragma: no cover - model number is a nicety, not required
    generate_model_number = None  # type: ignore

# Brand palette — kept local so the report does not depend on the Qt theme.
_INK     = colors.HexColor("#1a2332")
_ACCENT  = colors.HexColor("#c8102e")   # VECTOMEC red
_MUTED   = colors.HexColor("#5b6472")
_OK      = colors.HexColor("#1b7f3b")
_FAIL    = colors.HexColor("#c0392b")
_GRID    = colors.HexColor("#c9d1dc")
_BANDBG  = colors.HexColor("#eef2f7")


# ── small formatting helpers ──────────────────────────────────────────────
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


def _flag(ok: Optional[bool]) -> tuple[str, colors.Color]:
    if ok is True:
        return "PASS", _OK
    if ok is False:
        return "FAIL", _FAIL
    return "—", _MUTED


def _styles() -> dict:
    ss = getSampleStyleSheet()
    out = {
        "title": ParagraphStyle("t", parent=ss["Title"], fontName="Helvetica-Bold",
                                 fontSize=18, textColor=_INK, spaceAfter=2),
        "sub": ParagraphStyle("s", parent=ss["Normal"], fontName="Helvetica",
                              fontSize=9, textColor=_MUTED, spaceAfter=2),
        "h2": ParagraphStyle("h2", parent=ss["Heading2"], fontName="Helvetica-Bold",
                             fontSize=11, textColor=_ACCENT, spaceBefore=10, spaceAfter=4),
        "body": ParagraphStyle("b", parent=ss["Normal"], fontName="Helvetica",
                               fontSize=9, textColor=_INK, leading=12),
        "cell": ParagraphStyle("c", parent=ss["Normal"], fontName="Helvetica",
                               fontSize=8.5, textColor=_INK, leading=11),
        "cellb": ParagraphStyle("cb", parent=ss["Normal"], fontName="Helvetica-Bold",
                                fontSize=8.5, textColor=_INK, leading=11),
        "cellh": ParagraphStyle("ch", parent=ss["Normal"], fontName="Helvetica-Bold",
                                fontSize=8.5, textColor=colors.white, leading=11),
    }
    return out


def _kv_table(rows: list[tuple[str, str]], st: dict, col0=58 * mm, col1=92 * mm) -> Table:
    """Two-column key/value table."""
    data = [[Paragraph(k, st["cellb"]), Paragraph(v, st["cell"])] for k, v in rows]
    t = Table(data, colWidths=[col0, col1])
    t.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.4, _GRID),
        ("ROWBACKGROUNDS", (0, 0), (-1, -1), [colors.white, _BANDBG]),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 2.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
    ]))
    return t


def _checks_table(results: dict, payload: dict, st: dict) -> Table:
    """Design-health checks, read from the same result keys the status panel uses."""
    cap = results.get("cap", {}) or {}
    tor = results.get("tor", {}) or {}
    brg = results.get("brg_r", {}) or {}
    gbx = results.get("gbx_r", {}) or {}
    eff = results.get("eff", {}) or {}
    tip = results.get("tip", {}) or {}
    fl  = results.get("flooding", {}) or {}
    sallow = payload.get("sallow", 40)
    defl = (results.get("deflection") or 0) * 1000
    defl_lim = (results.get("defl_limit") or 0) * 1000

    rows = [
        ("Capacity", f"{_f(cap.get('Qt'), 1)} t/h",
         f"≥ {_i(cap.get('req', payload.get('cap')))} t/h", cap.get("ok")),
        ("Tip speed", f"{_f(tip.get('v_tip'), 2)} m/s",
         (f"≤ {_f(tip.get('limit'), 2)} m/s" if tip.get("limit") is not None else "no limit"),
         (None if tip.get("limit") is None else tip.get("ok"))),
        ("Shaft stress", f"{_f(tor.get('tau'), 1)} MPa", f"≤ {sallow} MPa", tor.get("shOk")),
        ("Gearbox torque", f"{_i(tor.get('Ts'))} Nm",
         f"≤ {_i(gbx.get('Tn_derated') or gbx.get('Tn'))} Nm", gbx.get("tOk")),
        ("Bearing L10", f"{_i(brg.get('L10'))} h",
         f"≥ {_i(brg.get('L10_target', 20000))} h", brg.get("ok")),
        ("Shaft deflection", f"{_f(defl, 2)} mm", f"≤ {_f(defl_lim, 2)} mm",
         results.get("deflection_ok")),
        ("Energy", f"{_f(eff.get('kWh_t'), 3)} kWh/t", "< 1.0 optimal",
         ((eff.get("kWh_t") or 9) < 1)),
        ("Flooding (transient)", f"{_f(fl.get('P_flood_motor_kW'), 1)} kW peak",
         f"≤ {_f((fl.get('overload_factor') or 2) * 100, 0)}% motor OL",
         (fl.get("ok") if fl else None)),
    ]

    head = [Paragraph("Check", st["cellh"]), Paragraph("Value", st["cellh"]),
            Paragraph("Requirement", st["cellh"]), Paragraph("Status", st["cellh"])]
    data = [head]
    style = [
        ("GRID", (0, 0), (-1, -1), 0.4, _GRID),
        ("BACKGROUND", (0, 0), (-1, 0), _INK),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 2.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
    ]
    for r, (label, val, req, ok) in enumerate(rows, start=1):
        txt, col = _flag(ok)
        data.append([Paragraph(label, st["cell"]), Paragraph(val, st["cell"]),
                     Paragraph(req, st["cell"]),
                     Paragraph(f'<font color="#{col.hexval()[2:]}"><b>{txt}</b></font>', st["cell"])])
    t = Table(data, colWidths=[42 * mm, 36 * mm, 42 * mm, 22 * mm])
    t.setStyle(TableStyle(style))
    return t


def _section(story, st, title):
    story.append(Paragraph(title, st["h2"]))


def _bom_table(results: dict, payload: dict, st: dict) -> Optional[Table]:
    if build_bom is None:
        return None
    try:
        bom = build_bom(results, payload)
    except Exception:
        return None
    if not bom.items:
        return None
    head = [Paragraph(h, st["cellh"]) for h in
            ("#", "Component", "Specification", "Material", "Qty", "")]
    data = [head]
    last = None
    for it in bom.items:
        if it.group != last:
            gi = len(data)
            data.append([Paragraph(it.group.upper(), st["cellb"]), "", "", "", "", ""])
            last = it.group
        data.append([
            Paragraph(str(it.item), st["cell"]), Paragraph(it.component, st["cell"]),
            Paragraph(it.spec, st["cell"]), Paragraph(it.material, st["cell"]),
            Paragraph(f"{it.qty:g}", st["cell"]), Paragraph(it.unit, st["cell"]),
        ])
    t = Table(data, colWidths=[8 * mm, 42 * mm, 62 * mm, 26 * mm, 12 * mm, 12 * mm])
    style = [
        ("GRID", (0, 0), (-1, -1), 0.4, _GRID),
        ("BACKGROUND", (0, 0), (-1, 0), _INK),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ]
    # shade the group sub-header rows
    r = 1
    last = None
    for it in bom.items:
        if it.group != last:
            style.append(("BACKGROUND", (0, r), (-1, r), _BANDBG))
            style.append(("SPAN", (0, r), (-1, r)))
            last = it.group
            r += 1
        r += 1
    t.setStyle(TableStyle(style))
    return t


def build_report(payload: dict, results: dict, path: str) -> str:
    """Render the design report PDF to `path`; return `path`."""
    payload = payload or {}
    results = results or {}
    st = _styles()

    cap = results.get("cap", {}) or {}
    pwr = results.get("pwr", {}) or {}
    tor = results.get("tor", {}) or {}
    brg = results.get("brg_r", {}) or {}
    eff = results.get("eff", {}) or {}
    fl  = results.get("flooding", {}) or {}
    warns = results.get("warns", {}) or {}

    model = ""
    if generate_model_number is not None:
        try:
            model = generate_model_number(results).full_string
        except Exception:
            model = ""

    doc = SimpleDocTemplate(
        path, pagesize=A4,
        leftMargin=18 * mm, rightMargin=18 * mm,
        topMargin=16 * mm, bottomMargin=16 * mm,
        title="Screw Conveyor Design Report",
    )
    story: list = []

    # ── Header ─────────────────────────────────────────────────────────────
    story.append(Paragraph("VECTOMEC™ Screw Conveyor — Design Report", st["title"]))
    ts = datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M %Z")
    sub = f"Jayveecons Group · AkshayVipra El-Mec"
    if model:
        sub += f" · Model {model}"
    sub += f" · Generated {ts}"
    story.append(Paragraph(sub, st["sub"]))
    story.append(Spacer(1, 2))
    story.append(HRFlowable(width="100%", thickness=1.2, color=_ACCENT))
    story.append(Spacer(1, 4))

    # ── Headline ───────────────────────────────────────────────────────────
    meets = cap.get("ok")
    verdict_txt, verdict_col = _flag(meets)
    story.append(Paragraph(
        f'Duty: <b>{_i(payload.get("cap"))} t/h</b> · delivered '
        f'<b>{_f(cap.get("Qt"), 1)} t/h</b> · '
        f'<font color="#{verdict_col.hexval()[2:]}"><b>{verdict_txt}</b></font>',
        st["body"]))

    # ── Design inputs ───────────────────────────────────────────────────────
    story.append(Paragraph("Design Inputs", st["h2"]))
    story.append(_kv_table([
        ("Material", str(payload.get("mat", "—"))),
        ("Capacity required", f"{_i(payload.get('cap'))} t/h"),
        ("Screw diameter D", f"{_f((payload.get('D') or 0) * 1000, 0)} mm"),
        ("Pitch P", f"{_f((payload.get('P') or payload.get('D') or 0) * 1000, 0)} mm"),
        ("Length L", f"{_f(payload.get('L'), 2)} m"),
        ("Speed N", f"{_i(payload.get('N'))} rpm"),
        ("Inclination", f"{_f(payload.get('ang'), 0)}°"),
        ("Shaft", f"{payload.get('shaft_mode','auto')} / {payload.get('shtype','bar')}"),
    ], st))

    # ── Geometry & dimensions ────────────────────────────────────────────────
    tor = results.get("tor", {}) or {}
    story.append(Paragraph("Geometry & Dimensions", st["h2"]))
    shaft_desc = (f"Ø{_f(tor.get('eff_od_mm'), 0)} × "
                  f"{_f(((tor.get('eff_od_mm') or 0) - (tor.get('eff_id_mm') or 0)) / 2, 0)} mm wall pipe"
                  if tor.get("pipe")
                  else f"Ø{_f(tor.get('eff_od_mm'), 0)} mm solid bar")
    story.append(_kv_table([
        ("Screw outside diameter", f"{_f((payload.get('D') or 0) * 1000, 0)} mm"),
        ("Pitch", f"{_f((payload.get('P') or payload.get('D') or 0) * 1000, 0)} mm"),
        ("Overall length", f"{_f(payload.get('L'), 2)} m"),
        ("Screw shaft", shaft_desc),
        ("Radial clearance (screw↔trough)", f"{_f(payload.get('radial_clear_mm', 6), 0)} mm"),
        ("Hanger bearings", f"{_i((results.get('hgr', {}) or {}).get('count'))}"
                            f" (span {_f((results.get('hgr', {}) or {}).get('span'), 2)} m)"),
        ("Inclination", f"{_f(payload.get('ang'), 0)}°"),
    ], st))

    # ── Capacity & power ─────────────────────────────────────────────────────
    story.append(Paragraph("Capacity, Power & Drive", st["h2"]))
    story.append(_kv_table([
        ("Delivered capacity", f"{_f(cap.get('Qt'), 1)} t/h"),
        ("Operating fill", f"{_f((cap.get('fill_actual') or 0) * 100, 1)} %"),
        ("Shaft power Ps", f"{_f(pwr.get('Ps'), 2)} kW"),
        ("Motor — normal duty", f"{_f(pwr.get('motor_normal'), 2)} kW"),
        ("Motor — flood floor", f"{_f(pwr.get('motor_flood_min'), 2)} kW"),
        ("Motor selected", f"{_f(pwr.get('motor'), 1)} kW "
                           f"(governed by {pwr.get('motor_governed_by','—')})"),
        ("Running torque Tr", f"{_i(tor.get('Tr'))} Nm"),
        ("Start torque Ts", f"{_i(tor.get('Ts'))} Nm"),
    ], st))

    # ── Drive train ───────────────────────────────────────────────────────────
    gbx = results.get("gbx_r", {}) or {}
    story.append(Paragraph("Drive Train", st["h2"]))
    story.append(_kv_table([
        ("Speed", f"{_i(payload.get('N'))} rpm"),
        ("Gear reducer", str(gbx.get("model", "—"))),
        ("Reducer rated torque", f"{_i(gbx.get('Tn_derated') or gbx.get('Tn'))} Nm"),
        ("AGMA service factor", f"{_f(gbx.get('agma_sf'), 2)}"),
        ("Torque check", "OK" if gbx.get("tOk") else "review"),
        ("Motor", f"{_f(pwr.get('motor'), 1)} kW "
                  f"(governed by {pwr.get('motor_governed_by', '—')})"),
    ], st))

    # ── Shaft, bearings & structural ──────────────────────────────────────────
    brg = results.get("brg_r", {}) or {}
    stub = results.get("stub_shaft") or {}
    defl_mm = (results.get("deflection") or 0) * 1000
    defl_lim_mm = (results.get("defl_limit") or 0) * 1000
    sa = results.get("shaft_auto", {}) or {}
    story.append(Paragraph("Shaft, Bearings & Structural", st["h2"]))
    rows = [
        ("Shaft torsional stress", f"{_f(tor.get('tau'), 1)} MPa "
                                   f"(allow {_i(payload.get('sallow', 40))} MPa)"),
        ("Shaft deflection", f"{_f(defl_mm, 2)} mm (limit {_f(defl_lim_mm, 2)} mm)"),
        ("Critical-speed ratio", f"{_f(results.get('nc_ratio'), 2)} "
                                 f"(Nc {_i(results.get('nc'))} rpm)"),
    ]
    if sa.get("governed_by"):
        rows.append(("Auto-sizing basis", str(sa.get("governed_by"))))
    if stub:
        rows.append(("Stub shaft journal", f"Ø{_f(stub.get('journal_mm'), 0)} mm "
                                           f"(τ {_f(stub.get('journal_tau_mpa'), 1)} MPa)"))
    rows += [
        ("Bearing", str(brg.get("name", "—"))),
        ("Bearing L10 life", f"{_i(brg.get('L10'))} h (target {_i(brg.get('L10_target', 20000))} h)"),
        ("Bearing bore fit", f"bore {_f(brg.get('bore_mm'), 0)} mm ≥ seat "
                             f"{_f(brg.get('bore_min_mm'), 0)} mm"
                             + ("" if brg.get("bore_ok", True) else "  — TOO SMALL")),
    ]
    story.append(_kv_table(rows, st))

    # ── Flooding transient ────────────────────────────────────────────────────
    if fl:
        story.append(Paragraph("Flooding Transient (P_flooding)", st["h2"]))
        story.append(Paragraph(
            "An instantaneous surge (like starting torque), not a continuous "
            "duty — ridden out on the motor's short-term overload, not added "
            "to the thermal rating.", st["body"]))
        story.append(Spacer(1, 3))
        story.append(_kv_table([
            ("Flood zone", f"{fl.get('mode','—')} "
                          f"(L_flood = {_f(fl.get('L_flood_m'), 1)} of {_f(fl.get('L_total_m'), 1)} m)"),
            ("Bulk volume", f"{_f(fl.get('V_m3'), 2)} m3  ({_i(fl.get('mass_kg'))} kg)"),
            ("Bulk weight", f"{_f((fl.get('weight_N') or 0) / 1000, 1)} kN"),
            ("Churn torque", f"{_i(fl.get('T_Nm'))} Nm  (K = {_f(fl.get('K_churn'), 2)}, "
                            f"R_eff = {_f(fl.get('R_eff_m'), 2)} m)"),
            ("Peak power (motor)", f"{_f(fl.get('P_flood_motor_kW'), 1)} kW"),
            ("Overload demand", f"{_f((fl.get('overload_demand') or 0) * 100, 0)} % of rating "
                               f"(limit {_f((fl.get('overload_factor') or 2) * 100, 0)} %)"),
        ], st))

    # ── Wear & service life ───────────────────────────────────────────────────
    wear = results.get("wear", {}) or {}
    if wear:
        story.append(Paragraph("Wear & Service Life", st["h2"]))
        story.append(_kv_table([
            ("Tip (circumferential) speed", f"{_f(wear.get('v_tip'), 2)} m/s"),
            ("Wear rate", f"{_f(wear.get('wrate_mm_h'), 4)} mm/h"),
            ("Contact pressure", f"{_f(wear.get('P_contact_kPa'), 1)} kPa"),
            ("Hardfacing deposit", f"{_f(wear.get('thick_mm'), 1)} mm "
                                   f"(400–450 BHN overlay, carrying edge)"),
            ("Estimated liner life", f"{_f(wear.get('life_h'), 0)} h"
                                     f"  (~{_f(wear.get('life_t'), 0)} t throughput)"),
        ], st))

    # ── Material properties ───────────────────────────────────────────────────
    mat = results.get("mat") or {}
    if mat:
        flags = mat.get("flags") or []
        story.append(Paragraph("Material Properties", st["h2"]))
        story.append(_kv_table([
            ("Material", str(mat.get("name", payload.get("mat", "—")))),
            ("Bulk density", f"{_f(mat.get('rho'), 2)} t/m3"),
            ("CEMA code", str(mat.get("cema_code", "—"))),
            ("Abrasiveness", str(mat.get("abr", "—"))),
            ("Flowability", str(mat.get("flowability", "—"))),
            ("Max trough loading (class)", f"{_f((mat.get('fill_max') or 0) * 100, 0)} %"),
            ("Hazard flags", ", ".join(flags) if flags else "none"),
        ], st))

    # ── Trough supports ───────────────────────────────────────────────────────
    tsup = results.get("trough_support") or {}
    if tsup:
        story.append(Paragraph("Trough Supports", st["h2"]))
        story.append(_kv_table([
            ("External supports", f"{_i(tsup.get('n_supports'))} saddles/legs"),
            ("Support spacing", f"{_f(tsup.get('support_span_m'), 2)} m "
                               f"(≤ {_f(tsup.get('max_span_m'), 2)} m, "
                               f"{tsup.get('governed_by', '—')})"),
            ("Load per support", f"{_f(tsup.get('support_load_kN'), 1)} kN"),
        ], st))

    # ── Sealing & gaskets ─────────────────────────────────────────────────────
    seal = results.get("sealing") or {}
    if seal:
        story.append(Paragraph("Sealing & Gaskets", st["h2"]))
        story.append(_kv_table([
            ("Sealing class", str(seal.get("class_label", "—"))),
            ("Cover gasket", f"{seal.get('gasket', '—')} "
                             f"({_f(seal.get('gasket_t_mm'), 0)} mm)"),
            ("Shaft seal", str(seal.get("shaft_seal", "—"))),
            ("Cover bolt spacing", f"{seal.get('cover_bolt_mm', '—')} mm "
                                   f"(≤ {seal.get('max_bolt_mm', '—')} mm required)"
                                   + ("" if seal.get("bolt_ok", True) else "  — TIGHTEN")),
        ], st))

    # ── Bill of materials ─────────────────────────────────────────────────────
    bom_tbl = _bom_table(results, payload, st)
    if bom_tbl is not None:
        story.append(PageBreak())
        story.append(Paragraph("Bill of Materials", st["h2"]))
        story.append(bom_tbl)

    # ── Design-health checks ──────────────────────────────────────────────────
    story.append(Paragraph("Design-Health Checks", st["h2"]))
    story.append(_checks_table(results, payload, st))

    # ── Warnings ──────────────────────────────────────────────────────────────
    crit = warns.get("crit") or []
    adv = warns.get("adv") or []
    if crit or adv:
        story.append(Paragraph("Engineering Notes", st["h2"]))
        for c in crit:
            story.append(Paragraph(f'<font color="#{_FAIL.hexval()[2:]}">{c}</font>', st["body"]))
        for a in adv:
            story.append(Paragraph(f'<font color="#{_MUTED.hexval()[2:]}">• {a}</font>', st["body"]))

    story.append(Spacer(1, 8))
    story.append(HRFlowable(width="100%", thickness=0.6, color=_GRID))
    story.append(Paragraph(
        "Generated by VECTRIX™ — figures are engine output for the stated "
        "inputs; confirm against project specifications before manufacture.",
        st["sub"]))

    doc.build(story)
    return path
