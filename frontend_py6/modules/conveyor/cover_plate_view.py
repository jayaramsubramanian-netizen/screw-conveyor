"""
modules/conveyor/cover_plate_view.py — cover-plate plan (top) view
═══════════════════════════════════════════════════════════════════════════
Draws the trough cover plate from above, to scale, showing the feed inlet,
discharge outlets (with the CEMA clear-distance annotation), inspection doors,
and the cover-bolt pattern. Reads result["layout"] (enriched with L, pitch and
trough width) plus the cover bolt pitch from result["structural"].

Pure drawing — no engineering here.
"""

from __future__ import annotations

from typing import Optional

from PySide6.QtWidgets import QFrame, QSizePolicy
from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QPainter, QColor, QPen, QBrush, QFont

from core.theme import (
    PANEL, PANEL2, BORDER, TEXT, TEXT2, TEXT3, MUTED,
    ACCENT, PRIMARY, SUCCESS, DANGER, TEAL,
)


class CoverPlateView(QFrame):
    """Scale plan view of the trough cover plate."""

    def __init__(self, parent: Optional[QFrame] = None):
        super().__init__(parent)
        self._layout: dict = {}
        self._bolt_pitch_mm: float = 0.0
        self.setMinimumHeight(190)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setStyleSheet(
            f"background: {PANEL}; border: 1px solid {BORDER}; border-radius: 10px;")

    def set_data(self, result: dict) -> None:
        self._layout = (result or {}).get("layout", {}) or {}
        struct = (result or {}).get("structural", {}) or {}
        self._bolt_pitch_mm = float(struct.get("cover_bp")
                                    or struct.get("bolt_pitch") or 0.0)
        self.update()

    # ── drawing ─────────────────────────────────────────────────────────────
    def paintEvent(self, _ev) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        W, H = self.width(), self.height()

        lay = self._layout
        L = float(lay.get("L_m") or 0)
        tw = float(lay.get("trough_w_m") or 0)
        if L <= 0 or tw <= 0:
            p.setPen(QPen(QColor(MUTED)))
            p.setFont(QFont("", 10))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter,
                       "Run a calculation to view the cover-plate layout.")
            return

        # Title
        p.setPen(QPen(QColor(ACCENT)))
        f = QFont(); f.setPointSize(10); f.setBold(True); p.setFont(f)
        p.drawText(14, 22, "COVER PLATE — PLAN VIEW")

        # Drawing frame (leave room for title, dimension line, labels).
        mx, top, bottom = 48, 40, 46
        avail_w = W - 2 * mx
        avail_h = H - top - bottom
        # Keep length-to-width to scale but fit the box; plate is long & thin.
        plate_h = min(avail_h, max(26.0, avail_w * tw / L))
        y0 = top + (avail_h - plate_h) / 2.0
        x0 = mx
        sx = avail_w / L               # px per metre (length)

        def px(m: float) -> float:
            return x0 + m * sx

        # Plate body
        plate = QRectF(x0, y0, avail_w, plate_h)
        p.setPen(QPen(QColor(BORDER), 1.4))
        p.setBrush(QBrush(QColor(PANEL2)))
        p.drawRoundedRect(plate, 3, 3)

        # Feed-zone shading at the inlet (left).
        inlet = float(lay.get("inlet_zone_m") or 0)
        if inlet > 0:
            c = QColor(PRIMARY); c.setAlpha(28)
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(QBrush(c))
            p.drawRect(QRectF(x0, y0, inlet * sx, plate_h))
            p.setPen(QPen(QColor(PRIMARY)))
            fs = QFont(); fs.setPointSize(8); p.setFont(fs)
            p.drawText(QRectF(x0, y0, inlet * sx, plate_h),
                       Qt.AlignmentFlag.AlignCenter, "FEED")

        # Cover bolts along both long edges.
        if self._bolt_pitch_mm > 0:
            bp = self._bolt_pitch_mm / 1000.0
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(QBrush(QColor(TEXT3)))
            m = bp
            while m < L:
                for yy in (y0 + 4, y0 + plate_h - 4):
                    p.drawEllipse(QRectF(px(m) - 1.6, yy - 1.6, 3.2, 3.2))
                m += bp

        # Discharge outlets (openings in the plate).
        w_out = float(lay.get("outlet_width_m") or 0)
        centers = lay.get("outlet_centers_m") or []
        oc = QColor(ACCENT)
        for c in centers:
            ox = px(c - w_out / 2.0)
            r = QRectF(ox, y0 + 5, max(2.0, w_out * sx), plate_h - 10)
            fill = QColor(ACCENT); fill.setAlpha(40)
            p.setPen(QPen(oc, 1.6)); p.setBrush(QBrush(fill))
            p.drawRect(r)
            p.setPen(QPen(oc)); fs = QFont(); fs.setPointSize(8); p.setFont(fs)
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, "OUT")

        # Clear-distance annotation between the first two outlets.
        if len(centers) >= 2:
            gap_ok = lay.get("gap_ok", True)
            col = QColor(SUCCESS if gap_ok else DANGER)
            a = px(centers[0] + w_out / 2.0)
            b = px(centers[1] - w_out / 2.0)
            yb = y0 + plate_h + 12
            p.setPen(QPen(col, 1.3))
            p.drawLine(int(a), int(yb), int(b), int(yb))
            p.drawLine(int(a), int(yb - 3), int(a), int(yb + 3))
            p.drawLine(int(b), int(yb - 3), int(b), int(yb + 3))
            fs = QFont(); fs.setPointSize(8); fs.setBold(True); p.setFont(fs)
            gap = lay.get("clear_gap_m"); mn = lay.get("min_gap_m")
            txt = (f"clear {gap:.2f} m {'≥' if gap_ok else '<'} {mn:.2f} m min"
                   if gap is not None else "")
            p.drawText(QRectF(a, yb + 1, b - a, 14),
                       Qt.AlignmentFlag.AlignCenter, txt)

        # Inspection doors (small hatched squares on the plate).
        doors = lay.get("door_positions_m") or []
        ds = min(plate_h - 12, 14.0)
        dc = QColor(TEAL)
        for d in doors:
            rr = QRectF(px(d) - ds / 2, y0 + (plate_h - ds) / 2, ds, ds)
            fill = QColor(TEAL); fill.setAlpha(34)
            p.setPen(QPen(dc, 1.3)); p.setBrush(QBrush(fill))
            p.drawRect(rr)
            p.drawLine(int(rr.left()), int(rr.top()), int(rr.right()), int(rr.bottom()))

        # Length dimension line along the bottom.
        yd = y0 + plate_h + (30 if len(centers) >= 2 else 14)
        p.setPen(QPen(QColor(TEXT3), 1))
        p.drawLine(int(x0), int(yd), int(x0 + avail_w), int(yd))
        p.drawLine(int(x0), int(yd - 3), int(x0), int(yd + 3))
        p.drawLine(int(x0 + avail_w), int(yd - 3), int(x0 + avail_w), int(yd + 3))
        p.setPen(QPen(QColor(TEXT2))); fs = QFont(); fs.setPointSize(8); p.setFont(fs)
        p.drawText(QRectF(x0, yd + 1, avail_w, 14),
                   Qt.AlignmentFlag.AlignCenter, f"L = {L:.2f} m")

        # Legend (right side).
        lx = x0 + avail_w + 6
        if lx < W - 4:
            fs = QFont(); fs.setPointSize(7); p.setFont(fs)
            for i, (col, name) in enumerate(
                    [(ACCENT, "Outlet"), (TEAL, "Door"), (PRIMARY, "Feed")]):
                yy = y0 + i * 13
                p.setPen(Qt.PenStyle.NoPen); p.setBrush(QBrush(QColor(col)))
                p.drawRect(QRectF(lx, yy, 7, 7))
                p.setPen(QPen(QColor(TEXT3)))
                p.drawText(int(lx + 10), int(yy + 7), name)
        p.end()
