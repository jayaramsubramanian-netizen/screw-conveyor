"""
modules/conveyor/bom_panel.py — Bill of Materials panel
═══════════════════════════════════════════════════════════════════════════
Renders the BOM that bom.build_bom() derives from the current design. A single
table, grouped by Fabricated / Bought-out, plus a summary line with the steel
mass. Reads the engine result only through build_bom — no engineering here.
"""

from __future__ import annotations

from typing import Optional

from PySide6.QtWidgets import (
    QWidget, QFrame, QLabel, QVBoxLayout, QScrollArea,
    QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView,
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor

from core.theme import (
    BG, PANEL, BORDER, TEXT, TEXT3, MUTED, ACCENT, TEAL, SUCCESS, rgba,
)
from .bom import build_bom, BomItem

_COLS = ["#", "Component", "Specification", "Material", "Qty", "Unit"]


class BomPanel(QScrollArea):
    """Bill of Materials for the current screw-conveyor design."""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setStyleSheet(f"QScrollArea {{ background: {BG}; border: none; }}")

        body = QWidget()
        body.setStyleSheet(f"background: {BG};")
        self._lay = QVBoxLayout(body)
        self._lay.setContentsMargins(12, 12, 12, 12)
        self._lay.setSpacing(10)
        self.setWidget(body)

        title = QLabel("BILL OF MATERIALS")
        title.setStyleSheet(
            f"color: {ACCENT}; font-size: 16px; font-weight: 800; "
            f"letter-spacing: .5px; border: none;")
        self._lay.addWidget(title)

        self._banner = QLabel("Run a calculation to generate the bill of materials.")
        self._banner.setWordWrap(True)
        self._banner.setStyleSheet(f"color: {MUTED}; font-size: 16px; padding: 6px;")
        self._lay.addWidget(self._banner)

        self._table = QTableWidget(0, len(_COLS))
        self._table.setHorizontalHeaderLabels(_COLS)
        self._table.verticalHeader().setVisible(False)
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self._table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._table.setShowGrid(False)
        self._table.setWordWrap(True)
        # The outer QScrollArea scrolls the whole panel; the table itself grows
        # to fit its rows rather than opening a second, nested scrollbar.
        self._table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._table.setStyleSheet(
            f"QTableWidget {{ background: {PANEL}; border: 1px solid {BORDER}; "
            f"border-radius: 8px; color: {TEXT}; font-size: 15px; gridline-color: {BORDER}; }}"
            f"QHeaderView::section {{ background: {rgba(ACCENT, 0.12)}; color: {TEXT}; "
            f"font-weight: 700; border: none; border-bottom: 1px solid {BORDER}; padding: 6px; }}"
            f"QTableWidget::item {{ padding: 5px 6px; border-bottom: 1px solid {rgba(BORDER, 0.5)}; }}"
        )
        hh = self._table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        hh.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        hh.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        self._table.setColumnWidth(1, 220)
        self._table.hide()
        self._lay.addWidget(self._table)

        self._summary = QLabel("")
        self._summary.setWordWrap(True)
        self._summary.setStyleSheet(
            f"color: {TEXT3}; font-size: 14px; border: none; padding-top: 4px;")
        self._summary.hide()
        self._lay.addWidget(self._summary)
        self._lay.addStretch()

    # ── data ────────────────────────────────────────────────────────────────
    def set_data(self, R: dict, payload: Optional[dict] = None) -> None:
        if not R or R.get("error"):
            return
        bom = build_bom(R, payload or {})
        if not bom.items:
            return

        self._banner.hide()
        self._table.show()
        self._summary.show()

        # Build rows with a group sub-header before each group's first row.
        self._table.setRowCount(0)
        last_group = None
        for it in bom.items:
            if it.group != last_group:
                self._add_group_header(it.group)
                last_group = it.group
            self._add_item_row(it)

        # Size the table to all its rows so the outer panel scrolls as one.
        self._table.resizeRowsToContents()
        h = self._table.horizontalHeader().height() + 2 * self._table.frameWidth()
        for r in range(self._table.rowCount()):
            h += self._table.rowHeight(r)
        self._table.setFixedHeight(h)

        n_fab = sum(1 for i in bom.items if i.group == "Fabricated")
        n_buy = len(bom.items) - n_fab
        mass = (f" · steel ≈ {bom.steel_mass_kg:,.0f} kg"
                if bom.steel_mass_kg else "")
        self._summary.setText(
            f"{len(bom.items)} line items — {n_fab} fabricated, "
            f"{n_buy} bought-out{mass}.\n" + "  ".join(bom.notes[-1:]))

    # ── row builders ─────────────────────────────────────────────────────────
    def _add_group_header(self, group: str) -> None:
        r = self._table.rowCount()
        self._table.insertRow(r)
        self._table.setSpan(r, 0, 1, len(_COLS))
        cell = QTableWidgetItem(group.upper())
        cell.setForeground(QColor(TEAL if group == "Fabricated" else ACCENT))
        f = cell.font()
        f.setBold(True)
        cell.setFont(f)
        cell.setBackground(QColor(rgba(BORDER, 0.25)))
        self._table.setItem(r, 0, cell)

    def _add_item_row(self, it: BomItem) -> None:
        r = self._table.rowCount()
        self._table.insertRow(r)
        vals = [str(it.item), it.component, it.spec, it.material,
                f"{it.qty:g}", it.unit]
        for c, v in enumerate(vals):
            cell = QTableWidgetItem(v)
            if c == 0:
                cell.setForeground(QColor(MUTED))
            elif c == 1:
                f = cell.font(); f.setBold(True); cell.setFont(f)
            elif c == 4:
                cell.setForeground(QColor(SUCCESS))
                f = cell.font(); f.setBold(True); cell.setFont(f)
            if c in (0, 4, 5):
                cell.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self._table.setItem(r, c, cell)
        self._table.resizeRowToContents(r)
