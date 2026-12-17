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
)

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
            ("Bulk volume", f"{_f(fl.get('V_m3'), 2)} m³  ({_i(fl.get('mass_kg'))} kg)"),
            ("Bulk weight", f"{_f((fl.get('weight_N') or 0) / 1000, 1)} kN"),
            ("Churn torque", f"{_i(fl.get('T_Nm'))} Nm  (K = {_f(fl.get('K_churn'), 2)}, "
                            f"R_eff = {_f(fl.get('R_eff_m'), 2)} m)"),
            ("Peak power (motor)", f"{_f(fl.get('P_flood_motor_kW'), 1)} kW"),
            ("Overload demand", f"{_f((fl.get('overload_demand') or 0) * 100, 0)} % of rating "
                               f"(limit {_f((fl.get('overload_factor') or 2) * 100, 0)} %)"),
        ], st))

    # ── Design-health checks ──────────────────────────────────────────────────
    story.append(Paragraph("Design-Health Checks", st["h2"]))
    story.append(_checks_table(results, payload, st))

    # ── Warnings ──────────────────────────────────────────────────────────────
    crit = warns.get("crit") or []
    adv = warns.get("adv") or []
    if crit or adv:
        story.append(Paragraph("Engineering Notes", st["h2"]))
        for c in crit:
            story.append(Paragraph(f'<font color="#{_FAIL.hexval()[2:]}">⛔ {c}</font>', st["body"]))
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
