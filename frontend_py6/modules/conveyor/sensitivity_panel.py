"""
modules/conveyor/sensitivity_panel.py — design sensitivity sweeps
═══════════════════════════════════════════════════════════════════════════
Draws the four sweeps from POST /api/v1/sensitivity (surge, voltage, flood
length, speed) as a 2×2 grid of annotated charts. Each chart shows the swept
metric, a dashed limit line, a vertical nominal-design marker, and a shaded
safe-operating window, plus a status chip and a one-line takeaway.

The panel owns no engineering — it renders exactly what the backend returns.
"""

from __future__ import annotations

from typing import Optional

import pyqtgraph as pg
from PySide6.QtWidgets import (
    QWidget, QFrame, QLabel, QVBoxLayout, QGridLayout, QScrollArea, QHBoxLayout,
)
from PySide6.QtCore import Qt

from core.theme import (
    BG, PANEL, PANEL2, BORDER, TEXT, TEXT2, TEXT3, MUTED,
    PRIMARY, SUCCESS, WARNING, DANGER, ACCENT, TEAL, rgba,
)

pg.setConfigOptions(antialias=True, background=PANEL2, foreground=TEXT3)


def _qc(hex_color: str, alpha: float = 1.0):
    """(r, g, b, a0-255) tuple for pyqtgraph — it does not parse CSS rgba()."""
    h = hex_color.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16),
            int(max(0.0, min(1.0, alpha)) * 255))

_COLORS = {
    "ACCENT": ACCENT, "PRIMARY": PRIMARY, "SUCCESS": SUCCESS,
    "WARNING": WARNING, "DANGER": DANGER, "TEAL": TEAL,
}
_STATUS = {
    "ok":   (SUCCESS, "SAFE"),
    "warn": (WARNING, "MARGINAL"),
    "fail": (DANGER,  "AT RISK"),
}
_ORDER = ["surge", "voltage", "flood", "speed"]


class _SweepChart(QFrame):
    """One sweep: title + status chip, a plot, and a takeaway line."""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setObjectName("sweepCard")
        self.setStyleSheet(
            f"#sweepCard {{ background: {PANEL}; border: 1px solid {BORDER}; "
            f"border-radius: 10px; }}")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(6)

        head = QHBoxLayout()
        head.setSpacing(8)
        self._title = QLabel("—")
        self._title.setStyleSheet(
            f"color: {TEXT}; font-size: 16px; font-weight: 700;")
        self._chip = QLabel("")
        self._chip.setStyleSheet("font-size: 13px;")
        head.addWidget(self._title)
        head.addStretch()
        head.addWidget(self._chip)
        lay.addLayout(head)

        self._plot = pg.PlotWidget()
        self._plot.setBackground(PANEL2)
        self._plot.setMinimumHeight(190)
        self._plot.showGrid(x=True, y=True, alpha=0.14)
        for ax in ("left", "bottom"):
            self._plot.getAxis(ax).setPen(pg.mkPen(BORDER))
            self._plot.getAxis(ax).setTextPen(pg.mkPen(TEXT3))
        self._plot.addLegend(offset=(10, 6), labelTextColor=TEXT2,
                             brush=pg.mkBrush(_qc(PANEL, 0.90)),
                             pen=pg.mkPen(_qc(BORDER, 0.9)))
        lay.addWidget(self._plot)

        self._note = QLabel("")
        self._note.setWordWrap(True)
        self._note.setStyleSheet(f"color: {TEXT2}; font-size: 14px;")
        lay.addWidget(self._note)

    def set_unavailable(self, title: str, msg: str) -> None:
        self._title.setText(title)
        self._chip.setText("")
        self._plot.clear()
        self._plot.hide()
        self._note.setText(msg)
        self._note.setStyleSheet(f"color: {MUTED}; font-size: 14px; font-style: italic;")

    def set_sweep(self, s: dict) -> None:
        self._plot.show()
        self._plot.clear()
        self._title.setText(s.get("label", "—"))

        status = s.get("status", "ok")
        col, txt = _STATUS.get(status, _STATUS["ok"])
        self._chip.setText(txt)
        self._chip.setStyleSheet(
            f"color: {col}; background: {rgba(col, 0.14)}; border: 1px solid "
            f"{rgba(col, 0.4)}; border-radius: 9px; padding: 1px 9px; "
            f"font-size: 13px; font-weight: 700;")

        x = s.get("x", [])
        # Shaded safe window first (drawn under the curves).
        safe = s.get("safe_x")
        if safe and len(safe) == 2:
            region = pg.LinearRegionItem(
                values=safe, movable=False, brush=pg.mkBrush(_qc(SUCCESS, 0.10)),
                pen=pg.mkPen(None))
            region.setZValue(-10)
            self._plot.addItem(region)

        # Series curves.
        y_unit = ""
        for ser in s.get("series", []):
            color = _COLORS.get(ser.get("color", "ACCENT"), ACCENT)
            self._plot.plot(x, ser.get("y", []),
                            pen=pg.mkPen(color, width=2.4), name=ser.get("name"))
            y_unit = ser.get("unit", "")

        # Horizontal limit lines. Labels are staggered toward the right so they
        # clear the top-left legend and each other, and get an opaque background
        # so they read over the curves and gridlines.
        for i, lim in enumerate(s.get("limits", [])):
            val = lim.get("value")
            if val is None:
                continue
            color = _COLORS.get(lim.get("color", "DANGER"), DANGER)
            pos = max(0.18, 0.66 - 0.20 * i)
            line = pg.InfiniteLine(
                pos=val, angle=0,
                pen=pg.mkPen(color, width=1.5, style=Qt.PenStyle.DashLine),
                label=f"{lim.get('name')} ({val:g})",
                labelOpts={"color": color, "position": pos,
                           "fill": pg.mkBrush(_qc(PANEL, 0.88))})
            self._plot.addItem(line)

        # Vertical nominal-design marker — label at the bottom, clear of the
        # horizontal limit labels near the top.
        nom = s.get("nominal_x")
        if nom is not None:
            self._plot.addItem(pg.InfiniteLine(
                pos=nom, angle=90,
                pen=pg.mkPen(TEXT3, width=1, style=Qt.PenStyle.DotLine),
                label="design", labelOpts={"color": TEXT3, "position": 0.06,
                                           "fill": pg.mkBrush(_qc(PANEL, 0.88))}))

        self._plot.setLabel("bottom", s.get("x_label", ""),
                            color=TEXT3, **{"font-size": "11pt"})
        if y_unit:
            self._plot.setLabel("left", y_unit, color=TEXT3, **{"font-size": "11pt"})

        self._note.setText(s.get("note", ""))
        self._note.setStyleSheet(f"color: {TEXT2}; font-size: 14px;")


class SensitivityPanel(QScrollArea):
    """2×2 grid of sensitivity sweeps."""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setStyleSheet(f"QScrollArea {{ background: {BG}; border: none; }}")

        body = QWidget()
        body.setStyleSheet(f"background: {BG};")
        outer = QVBoxLayout(body)
        outer.setContentsMargins(12, 12, 12, 12)
        outer.setSpacing(10)

        title = QLabel("DESIGN SENSITIVITY")
        title.setStyleSheet(
            f"color: {ACCENT}; font-size: 16px; font-weight: 800; letter-spacing: .5px;")
        outer.addWidget(title)
        sub = QLabel("How the governing margin responds as each variable moves "
                     "off its design point. Shaded band = safe operating window.")
        sub.setWordWrap(True)
        sub.setStyleSheet(f"color: {MUTED}; font-size: 14px;")
        outer.addWidget(sub)

        self._banner = QLabel("Run a calculation to generate the sensitivity sweeps.")
        self._banner.setWordWrap(True)
        self._banner.setStyleSheet(f"color: {MUTED}; font-size: 16px; padding: 6px;")
        outer.addWidget(self._banner)

        self._grid = QGridLayout()
        self._grid.setSpacing(10)
        self._charts: dict[str, _SweepChart] = {}
        for i, key in enumerate(_ORDER):
            ch = _SweepChart()
            self._charts[key] = ch
            self._grid.addWidget(ch, i // 2, i % 2)
            ch.hide()
        outer.addLayout(self._grid)
        outer.addStretch()
        self.setWidget(body)

    def set_loading(self) -> None:
        self._banner.setText("Running sensitivity sweeps…")
        self._banner.show()

    def set_error(self, msg: str) -> None:
        self._banner.setText(msg)
        self._banner.setStyleSheet(f"color: {DANGER}; font-size: 16px; padding: 6px;")
        self._banner.show()

    def set_data(self, data: dict) -> None:
        if not data or data.get("error"):
            self.set_error(str((data or {}).get("message", "No data.")))
            return
        self._banner.hide()
        titles = {"surge": "Feed surge", "voltage": "Supply voltage",
                  "flood": "Flood length", "speed": "Screw speed"}
        for key in _ORDER:
            ch = self._charts[key]
            s = data.get(key)
            ch.show()
            if not s or s.get("unavailable"):
                ch.set_unavailable(titles[key],
                                   (s or {}).get("unavailable", "Not available."))
            else:
                ch.set_sweep(s)
