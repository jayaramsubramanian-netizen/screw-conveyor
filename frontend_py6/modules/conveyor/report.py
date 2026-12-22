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

from .design_checks import compliance_rows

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


def _compliance_table(results: dict, payload: dict, st: dict, scope: str) -> Table:
    """External: Requirement | Delivered | Met. Internal: + the limit column."""
    rows = compliance_rows(results, payload)
    style = [
        ("GRID", (0, 0), (-1, -1), 0.4, _GRID),
        ("BACKGROUND", (0, 0), (-1, 0), _INK),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 2.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
    ]
    if scope == "external":
        data = [[Paragraph(h, st["cellh"]) for h in ("Requirement", "Delivered", "Status")]]
        for label, value, _req, ok in rows:
            met = "Met" if ok else ("Not met" if ok is False else "—")
            col = _OK if ok else (_FAIL if ok is False else _MUTED)
            data.append([Paragraph(label, st["cell"]), Paragraph(value, st["cell"]),
                         Paragraph(f'<font color="#{col.hexval()[2:]}"><b>{met}</b></font>', st["cell"])])
        t = Table(data, colWidths=[64 * mm, 50 * mm, 28 * mm])
    else:
        data = [[Paragraph(h, st["cellh"]) for h in ("Check", "Value", "Requirement", "Status")]]
        for label, value, req, ok in rows:
            txt, col = _flag(ok)
            data.append([Paragraph(label, st["cell"]), Paragraph(value, st["cell"]),
                         Paragraph(req, st["cell"]),
                         Paragraph(f'<font color="#{col.hexval()[2:]}"><b>{txt}</b></font>', st["cell"])])
        t = Table(data, colWidths=[42 * mm, 34 * mm, 44 * mm, 22 * mm])
    t.setStyle(TableStyle(style))
    return t


def _simplified_bom(results: dict, payload: dict, st: dict) -> Optional[Table]:
    """Component | Qty | Material — no masses, cost or fab/bought-out split."""
    if build_bom is None:
        return None
    try:
        bom = build_bom(results, payload)
    except Exception:
        return None
    if not bom.items:
        return None
    data = [[Paragraph(h, st["cellh"]) for h in ("Component", "Qty", "Material")]]
    for it in bom.items:
        data.append([Paragraph(it.component, st["cell"]),
                     Paragraph(f"{it.qty:g} {it.unit}", st["cell"]),
                     Paragraph(it.material, st["cell"])])
    t = Table(data, colWidths=[78 * mm, 26 * mm, 46 * mm])
    t.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.4, _GRID),
        ("BACKGROUND", (0, 0), (-1, 0), _INK),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ]))
    return t


def _review_block(story, st, review: dict) -> None:
    """Design-review sign-off block for the internal report."""
    story.append(Paragraph("Design Review &amp; Sign-off", st["h2"]))
    status = review.get("status", "Draft")
    scol = {"Approved": _OK, "Released": colors.HexColor("#1766d6"),
            "In Review": colors.HexColor("#9a6700")}.get(status, _MUTED)
    story.append(Paragraph(
        f'Status: <font color="#{scol.hexval()[2:]}"><b>{status}</b></font>'
        f'  ·  Revision {review.get("rev", "0")}', st["body"]))
    rows = []
    for role, title in (("designer", "Designed by"), ("checker", "Checked by"),
                        ("approver", "Approved by")):
        d = review.get(role, {}) or {}
        who = d.get("name") or "—"
        when = d.get("date") or "—"
        rows.append((title, f"{who}    ({when})"))
    story.append(_kv_table(rows, st))
    notes = (review.get("notes") or "").strip()
    if notes:
        story.append(Spacer(1, 3))
        story.append(Paragraph(f"<b>Review notes:</b> {notes}", st["body"]))
    acks = review.get("acks") or {}
    checked = [k for k, v in acks.items() if v]
    if checked:
        story.append(Spacer(1, 2))
        story.append(Paragraph(
            "Acknowledged: " + ", ".join(checked), st["sub"]))


def _sensitivity_section(story, st, sensitivity: dict) -> None:
    story.append(Paragraph("Design Sensitivity", st["h2"]))
    story.append(Paragraph(
        "Margin response as each variable moves off its design point "
        "(installed motor held fixed).", st["body"]))
    story.append(Spacer(1, 3))
    rows = []
    for key in ("surge", "voltage", "flood", "speed"):
        s = sensitivity.get(key)
        if not s or s.get("unavailable"):
            continue
        rows.append((s.get("label", key), s.get("note", "—")))
    if rows:
        story.append(_kv_table(rows, st, col0=42 * mm, col1=108 * mm))


def _assumptions_register(story, st, results: dict, payload: dict) -> None:
    fl = results.get("flooding", {}) or {}
    lay = results.get("layout", {}) or {}
    story.append(Paragraph("Assumptions Register", st["h2"]))
    items = [
        f"Capacity per CEMA 7th: Qt = (π/4)·D<super>2</super>·P·N·φ·ρ·60, with "
        f"pitch-efficiency derate past full pitch.",
        f"Trough loading (fill) capped at the material's CEMA class; operating "
        f"fill is feed-rate driven.",
        f"Flooding is an instantaneous transient (churn coefficient K = "
        f"{_f(fl.get('K_churn'), 2)}, effective radius 0.40·D), ridden out on motor "
        f"overload ({_f((fl.get('overload_factor') or 2) * 100, 0)}%), not the continuous rating.",
        f"Shaft deflection limited to the radial clearance "
        f"({_f(payload.get('radial_clear_mm', 6), 0)} mm) and span/300; auto-sizing "
        f"grows the shaft (bar→pipe) to meet it.",
        f"Outlet openings taken as one pitch; clear distance between outlets ≥ 1.5·pitch "
        f"(min {_f(lay.get('min_gap_m'), 2)} m).",
        f"Trough support span is the lesser of a deflection-limited span (δ ≤ span/360, "
        f"plate as a conservative flat beam) and 3 m section length.",
        f"Bearing life per ISO 281 (L10); flange/bolting per EN 1092-1 / ISO 898-1.",
    ]
    for it in items:
        story.append(Paragraph(f"• {it}", st["body"]))


def _calc_references(story, st) -> None:
    story.append(Paragraph("Calculation References", st["h2"]))
    refs = [
        ("Capacity", "CEMA 7th Ed. — Qt = (π/4)D<super>2</super>·P·N·φ·ρ·60 × pitch-eff"),
        ("Material power", "Pm = Qd·L·λ·Ks / 367 (λ, Ks material factors)"),
        ("Shaft torsion", "τ = T / Wt ; annular Wt for pipe shafts"),
        ("Deflection", "δ = 5·w·L<super>4</super> / (384·E·I)"),
        ("Critical speed", "Nc from I, A, span and support condition"),
        ("Bearing life", "L10 = (C/P)<super>p</super> · 10<super>6</super>/(60N), p = 10/3 (roller)"),
        ("Flooding torque", "T = K·W·R_eff ; P = T·ω / 0.9"),
        ("Flange / bolting", "EN 1092-1 flange, ISO 898-1 gr 8.8 bolts"),
    ]
    story.append(_kv_table([(a, b) for a, b in refs], st, col0=42 * mm, col1=108 * mm))


def build_report(payload: dict, results: dict, path: str,
                 scope: str = "internal", review: Optional[dict] = None,
                 sensitivity: Optional[dict] = None) -> str:
    """Render the design report PDF to `path`; return `path`.

    scope="internal" → full design record (calcs, margins, sensitivity,
    assumptions, review sign-off). scope="external" → IP-safe customer submittal
    (finished spec + compliance only, no methods/margins/assumptions).
    """
    payload = payload or {}
    results = results or {}
    external = (scope == "external")
    st = _styles()

    cap = results.get("cap", {}) or {}
    pwr = results.get("pwr", {}) or {}
    tor = results.get("tor", {}) or {}
    brg = results.get("brg_r", {}) or {}
    gbx = results.get("gbx_r", {}) or {}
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
        title=("Screw Conveyor Design Submittal" if external
               else "Screw Conveyor Design Record"),
    )
    story: list = []

    # ── Header ───────────────────────────────────────────────────────────────
    kind = "Design Submittal" if external else "Design Record"
    story.append(Paragraph(f"VECTOMEC™ Screw Conveyor — {kind}", st["title"]))
    ts = datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M %Z")
    sub = "Jayveecons Group · AkshayVipra El-Mec"
    if model:
        sub += f" · Model {model}"
    sub += f" · {ts}"
    if not external:
        sub += "  ·  CONFIDENTIAL — INTERNAL"
    story.append(Paragraph(sub, st["sub"]))
    story.append(Spacer(1, 2))
    story.append(HRFlowable(width="100%", thickness=1.2, color=_ACCENT))
    story.append(Spacer(1, 4))

    # ── Headline ─────────────────────────────────────────────────────────────
    meets = cap.get("ok")
    verdict_txt, verdict_col = _flag(meets)
    story.append(Paragraph(
        f'Duty: <b>{_i(payload.get("cap"))} t/h</b> · delivered '
        f'<b>{_f(cap.get("Qt"), 1)} t/h</b> · '
        f'<font color="#{verdict_col.hexval()[2:]}"><b>{verdict_txt}</b></font>',
        st["body"]))

    # ── Design review (internal, near top) ────────────────────────────────────
    if not external and review:
        _review_block(story, st, review)

    # ── Compliance (both) ─────────────────────────────────────────────────────
    story.append(Paragraph("Compliance" if external else "Compliance / Design Checks",
                           st["h2"]))
    story.append(_compliance_table(results, payload, st, scope))

    # ── Geometry & dimensions (both) ──────────────────────────────────────────
    shaft_desc = (f"Ø{_f(tor.get('eff_od_mm'), 0)} × "
                  f"{_f(((tor.get('eff_od_mm') or 0) - (tor.get('eff_id_mm') or 0)) / 2, 0)} mm wall pipe"
                  if tor.get("pipe")
                  else f"Ø{_f(tor.get('eff_od_mm'), 0)} mm solid bar")
    story.append(Paragraph("Geometry &amp; Dimensions", st["h2"]))
    story.append(_kv_table([
        ("Screw outside diameter", f"{_f((payload.get('D') or 0) * 1000, 0)} mm"),
        ("Pitch", f"{_f((payload.get('P') or payload.get('D') or 0) * 1000, 0)} mm"),
        ("Overall length", f"{_f(payload.get('L'), 2)} m"),
        ("Speed", f"{_i(payload.get('N'))} rpm"),
        ("Screw shaft", shaft_desc),
        ("Radial clearance", f"{_f(payload.get('radial_clear_mm', 6), 0)} mm"),
        ("Inclination", f"{_f(payload.get('ang'), 0)}°"),
    ], st))

    # ── Materials of construction (both) ──────────────────────────────────────
    wear = results.get("wear", {}) or {}
    story.append(Paragraph("Materials of Construction", st["h2"]))
    story.append(_kv_table([
        ("Screw flights", "IS 2062 Gr.B"),
        ("Screw shaft", "EN8"),
        ("Hardfacing", f"400–450 BHN overlay, D/10 band, {_f(wear.get('thick_mm'), 0)} mm"),
        ("Trough & covers", "IS 2062"),
    ], st))

    # ── Equipment schedule (both) ─────────────────────────────────────────────
    story.append(Paragraph("Equipment Schedule", st["h2"]))
    story.append(_kv_table([
        ("Motor", f"{_f(pwr.get('motor'), 1)} kW TEFC geared"),
        ("Gear reducer", str(gbx.get("model", "—"))),
        ("Bearings", str(brg.get("name", "—"))),
        ("Delivered capacity", f"{_f(cap.get('Qt'), 1)} t/h at {_i(payload.get('N'))} rpm"),
    ], st))

    # ── Trough layout & features (both) ───────────────────────────────────────
    lay = results.get("layout", {}) or {}
    seal = results.get("sealing", {}) or {}
    tsup = results.get("trough_support", {}) or {}
    rev = results.get("reverse_flights", {}) or {}
    story.append(Paragraph("Trough Layout &amp; Features", st["h2"]))
    story.append(_kv_table([
        ("Discharge outlets", f"{_i(lay.get('n_outlets'))}"),
        ("Inspection doors", f"{_i(lay.get('n_doors'))} at {_f(lay.get('door_spacing_m'), 2)} m"),
        ("Trough supports", f"{_i(tsup.get('n_supports'))} at {_f(tsup.get('support_span_m'), 2)} m"),
        ("Sealing", f"{seal.get('class_label', '—')} — {seal.get('gasket', '—')}; "
                    f"shaft seal {seal.get('shaft_seal', '—')}"),
        ("Reverse flights", "Both ends" if rev.get("enabled") else "None"),
    ], st))

    if external:
        # ── Simplified parts list ─────────────────────────────────────────────
        bt = _simplified_bom(results, payload, st)
        if bt is not None:
            story.append(Paragraph("Parts List", st["h2"]))
            story.append(bt)
        # ── Standards ─────────────────────────────────────────────────────────
        story.append(Paragraph("Design Standards", st["h2"]))
        story.append(Paragraph(
            "Designed to CEMA 7th Ed. (capacity &amp; power), IS 2062 (plate), "
            "EN 1092-1 (flanges), ISO 281 (bearing life) and ISO 898-1 (bolting).",
            st["body"]))
        story.append(Spacer(1, 8))
        story.append(HRFlowable(width="100%", thickness=0.6, color=_GRID))
        story.append(Paragraph(
            "VECTOMEC™ customer submittal. Specification figures for the stated "
            "duty; subject to the terms of supply.", st["sub"]))
        doc.build(story)
        return path

    # ═══════════════ INTERNAL-ONLY DETAIL ═══════════════
    story.append(Paragraph("Capacity, Power &amp; Drive", st["h2"]))
    story.append(_kv_table([
        ("Delivered capacity", f"{_f(cap.get('Qt'), 1)} t/h"),
        ("Operating fill", f"{_f((cap.get('fill_actual') or 0) * 100, 1)} %"),
        ("Empty-running Pe", f"{_f(pwr.get('Pe'), 3)} kW"),
        ("Material Pm", f"{_f(pwr.get('Pm'), 3)} kW"),
        ("Incline Pi", f"{_f(pwr.get('Pi'), 3)} kW"),
        ("Shaft power Ps", f"{_f(pwr.get('Ps'), 2)} kW"),
        ("Motor — normal duty", f"{_f(pwr.get('motor_normal'), 2)} kW"),
        ("Motor — flood floor", f"{_f(pwr.get('motor_flood_min'), 2)} kW"),
        ("Motor selected", f"{_f(pwr.get('motor'), 1)} kW "
                           f"(governed by {pwr.get('motor_governed_by', '—')})"),
        ("Running / start torque", f"{_i(tor.get('Tr'))} / {_i(tor.get('Ts'))} Nm"),
    ], st))

    story.append(Paragraph("Shaft, Bearings &amp; Structural", st["h2"]))
    stub = results.get("stub_shaft") or {}
    sa = results.get("shaft_auto", {}) or {}
    defl_mm = (results.get("deflection") or 0) * 1000
    defl_lim_mm = (results.get("defl_limit") or 0) * 1000
    srows = [
        ("Shaft torsional stress", f"{_f(tor.get('tau'), 1)} MPa "
                                   f"(allow {_i(payload.get('sallow', 40))} MPa)"),
        ("Shaft deflection", f"{_f(defl_mm, 2)} mm (limit {_f(defl_lim_mm, 2)} mm)"),
        ("Critical-speed ratio", f"{_f(results.get('nc_ratio'), 2)} "
                                 f"(Nc {_i(results.get('nc'))} rpm)"),
        ("Auto-sizing basis", str(sa.get("governed_by", "—"))),
        ("Bearing L10", f"{_i(brg.get('L10'))} h (target {_i(brg.get('L10_target', 20000))} h)"),
    ]
    if stub:
        srows.append(("Stub shaft journal", f"Ø{_f(stub.get('journal_mm'), 0)} mm"))
    story.append(_kv_table(srows, st))

    if fl:
        story.append(Paragraph("Flooding Transient (P_flooding)", st["h2"]))
        story.append(_kv_table([
            ("Flood zone", f"{fl.get('mode', '—')} (L_flood {_f(fl.get('L_flood_m'), 1)} m)"),
            ("Bulk volume / weight", f"{_f(fl.get('V_m3'), 2)} m3 / "
                                     f"{_f((fl.get('weight_N') or 0) / 1000, 1)} kN"),
            ("Churn torque", f"{_i(fl.get('T_Nm'))} Nm (K {_f(fl.get('K_churn'), 2)}, "
                            f"R_eff {_f(fl.get('R_eff_m'), 2)} m)"),
            ("Peak power / overload demand",
             f"{_f(fl.get('P_flood_motor_kW'), 1)} kW / "
             f"{_f((fl.get('overload_demand') or 0) * 100, 0)}%"),
        ], st))

    if wear:
        story.append(Paragraph("Wear &amp; Service Life", st["h2"]))
        story.append(_kv_table([
            ("Tip speed", f"{_f(wear.get('v_tip'), 2)} m/s"),
            ("Wear rate", f"{_f(wear.get('wrate_mm_h'), 4)} mm/h"),
            ("Estimated liner life", f"{_f(wear.get('life_h'), 0)} h "
                                     f"(~{_f(wear.get('life_t'), 0)} t)"),
        ], st))

    mat = results.get("mat") or {}
    mp = results.get("mat_props") or {}
    if mat:
        story.append(Paragraph("Material Properties &amp; Factors", st["h2"]))
        story.append(_kv_table([
            ("Material", str(mat.get("name", payload.get("mat", "—")))),
            ("Bulk density", f"{_f(mat.get('rho'), 2)} t/m3"),
            ("CEMA code", str(mat.get("cema_code", "—"))),
            ("Abrasiveness / flow", f"{mat.get('abr', '—')} / {mat.get('flowability', '—')}"),
            ("λ (material factor)", f"{_f(mp.get('lam'), 2)}"),
            ("Ks / Wc", f"{_f(mp.get('Ks'), 2)} / {_f(mp.get('wc'), 2)}"),
            ("Max trough loading", f"{_f((mat.get('fill_max') or 0) * 100, 0)} %"),
        ], st))

    story.append(Paragraph("Sealing &amp; Gaskets", st["h2"]))
    story.append(_kv_table([
        ("Sealing class", str(seal.get("class_label", "—"))),
        ("Cover gasket", f"{seal.get('gasket', '—')} ({_f(seal.get('gasket_t_mm'), 0)} mm)"),
        ("Shaft seal", str(seal.get("shaft_seal", "—"))),
        ("Cover bolt spacing", f"{seal.get('cover_bolt_mm', '—')} mm "
                               f"(≤ {seal.get('max_bolt_mm', '—')} mm)"),
    ], st))

    story.append(Paragraph("Trough Supports", st["h2"]))
    story.append(_kv_table([
        ("External supports", f"{_i(tsup.get('n_supports'))} saddles/legs"),
        ("Support spacing", f"{_f(tsup.get('support_span_m'), 2)} m "
                           f"(≤ {_f(tsup.get('max_span_m'), 2)} m, {tsup.get('governed_by', '—')})"),
        ("Load per support", f"{_f(tsup.get('support_load_kN'), 1)} kN"),
    ], st))

    if sensitivity:
        _sensitivity_section(story, st, sensitivity)

    story.append(PageBreak())
    _assumptions_register(story, st, results, payload)
    _calc_references(story, st)

    bom_tbl = _bom_table(results, payload, st)
    if bom_tbl is not None:
        story.append(Paragraph("Bill of Materials", st["h2"]))
        story.append(bom_tbl)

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
        "VECTRIX™ internal design record — CONFIDENTIAL. Engine output for the "
        "stated inputs; confirm against project standards before manufacture.",
        st["sub"]))

    doc.build(story)
    return path
