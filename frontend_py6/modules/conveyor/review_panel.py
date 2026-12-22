"""
modules/conveyor/review_panel.py — design-review workflow
═══════════════════════════════════════════════════════════════════════════
The in-app design review: status, designer / checker / approver sign-offs with
dates, review notes, and a checklist auto-built from the design-health checks
that the reviewer acknowledges. Persisted per model number (review_store), and
fed into the internal report's sign-off block.

Also the launch point for the two report scopes (internal / external).
"""

from __future__ import annotations

from datetime import date
from typing import Optional

from PySide6.QtWidgets import (
    QWidget, QFrame, QLabel, QVBoxLayout, QHBoxLayout, QGridLayout,
    QLineEdit, QComboBox, QTextEdit, QPushButton, QScrollArea, QCheckBox,
)
from PySide6.QtCore import Qt, Signal

from core.theme import (
    BG, PANEL, PANEL2, BORDER, TEXT, TEXT2, TEXT3, MUTED,
    PRIMARY, SUCCESS, WARNING, DANGER, ACCENT, rgba,
)
from core import icons
from core.review_store import blank_review, load_review, save_review, STATUSES
from .design_checks import compliance_rows

try:
    from .model_number import generate_model_number
except Exception:  # pragma: no cover
    generate_model_number = None  # type: ignore

_STATUS_COL = {"Draft": MUTED, "In Review": WARNING,
               "Approved": SUCCESS, "Released": PRIMARY}


def _card(title: str) -> tuple[QFrame, QVBoxLayout]:
    f = QFrame(); f.setObjectName("revCard")
    f.setStyleSheet(f"#revCard {{ background: {PANEL}; border: 1px solid {BORDER}; "
                    f"border-radius: 10px; }}")
    lay = QVBoxLayout(f); lay.setContentsMargins(12, 10, 12, 12); lay.setSpacing(8)
    t = QLabel(title.upper())
    t.setStyleSheet(f"color: {ACCENT}; font-size: 14px; font-weight: 800; letter-spacing: .5px;")
    lay.addWidget(t)
    return f, lay


class ReviewPanel(QScrollArea):

    internal_report_requested = Signal()
    external_report_requested = Signal()

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setStyleSheet(f"QScrollArea {{ background: {BG}; border: none; }}")
        self._model_key = ""
        self._review = blank_review()
        self._ack_boxes: dict[str, QCheckBox] = {}

        body = QWidget(); body.setStyleSheet(f"background: {BG};")
        outer = QVBoxLayout(body)
        outer.setContentsMargins(12, 12, 12, 12); outer.setSpacing(10)

        self._le = {
            "designer": QLineEdit(), "checker": QLineEdit(), "approver": QLineEdit(),
        }
        self._date = {
            "designer": QLabel("—"), "checker": QLabel("—"), "approver": QLabel("—"),
        }

        # ── Header: model + status ───────────────────────────────────────────
        hdr, hl = _card("Design Review")
        row = QHBoxLayout()
        self._model_lbl = QLabel("—")
        self._model_lbl.setStyleSheet(f"color: {TEXT2}; font-size: 15px;")
        row.addWidget(QLabel("Model:")); row.addWidget(self._model_lbl); row.addStretch()
        row.addWidget(self._lbl("Status"))
        self._status = QComboBox(); self._status.addItems(STATUSES)
        self._status.setStyleSheet(self._combo_qss())
        self._status.currentTextChanged.connect(self._paint_status)
        row.addWidget(self._status)
        self._rev = QLineEdit("0"); self._rev.setFixedWidth(44)
        self._rev.setStyleSheet(self._le_qss())
        row.addWidget(self._lbl("Rev")); row.addWidget(self._rev)
        hl.addLayout(row)
        for k in self._le:
            self._le[k].setStyleSheet(self._le_qss())
        outer.addWidget(hdr)

        # ── Sign-offs ─────────────────────────────────────────────────────────
        sc, sl = _card("Sign-offs")
        grid = QGridLayout(); grid.setSpacing(7)
        grid.addWidget(self._lbl("Role"), 0, 0)
        grid.addWidget(self._lbl("Name"), 0, 1)
        grid.addWidget(self._lbl("Date"), 0, 2)
        self._sign_btn: dict[str, QPushButton] = {}
        self._role_title = {"designer": "Designed by", "checker": "Checked by",
                            "approver": "Approved by"}
        for i, (role, title) in enumerate(
                [("designer", "Designed by"), ("checker", "Checked by"),
                 ("approver", "Approved by")], start=1):
            grid.addWidget(self._lbl(title), i, 0)
            self._le[role].setPlaceholderText("unsigned")
            grid.addWidget(self._le[role], i, 1)
            self._date[role].setStyleSheet(f"color: {TEXT2}; font-size: 14px;")
            grid.addWidget(self._date[role], i, 2)
            b = QPushButton("Sign"); b.setStyleSheet(self._btn_qss(SUCCESS))
            b.clicked.connect(lambda _c=False, r=role: self._sign(r))
            self._sign_btn[role] = b
            grid.addWidget(b, i, 3)
        grid.setColumnStretch(1, 1)
        sl.addLayout(grid)
        outer.addWidget(sc)

        # ── Checklist ─────────────────────────────────────────────────────────
        cc, self._check_lay = _card("Review Checklist")
        self._check_host = QVBoxLayout(); self._check_host.setSpacing(3)
        self._check_lay.addLayout(self._check_host)
        outer.addWidget(cc)

        # ── Notes ─────────────────────────────────────────────────────────────
        nc, nl = _card("Review Notes")
        self._notes = QTextEdit(); self._notes.setFixedHeight(80)
        self._notes.setStyleSheet(
            f"QTextEdit {{ background: {BG}; border: 1px solid {BORDER}; "
            f"border-radius: 5px; color: {TEXT}; font-size: 15px; padding: 5px; }}")
        nl.addWidget(self._notes)
        outer.addWidget(nc)

        # ── Actions ───────────────────────────────────────────────────────────
        act = QHBoxLayout()
        self._save_btn = QPushButton("  Save Review")
        self._save_btn.setIcon(icons.icon("check-circle", SUCCESS, 16))
        self._save_btn.setStyleSheet(self._btn_qss(SUCCESS, big=True))
        self._save_btn.clicked.connect(self._save)
        act.addWidget(self._save_btn)
        act.addStretch()
        self._int_btn = QPushButton("  Internal Report")
        self._int_btn.setIcon(icons.icon("file-text", ACCENT, 16))
        self._int_btn.setStyleSheet(self._btn_qss(ACCENT, big=True))
        self._int_btn.clicked.connect(self.internal_report_requested)
        self._ext_btn = QPushButton("  External Report")
        self._ext_btn.setIcon(icons.icon("file-text", PRIMARY, 16))
        self._ext_btn.setStyleSheet(self._btn_qss(PRIMARY, big=True))
        self._ext_btn.clicked.connect(self.external_report_requested)
        act.addWidget(self._int_btn); act.addWidget(self._ext_btn)
        outer.addLayout(act)

        self._status_hint = QLabel("")
        self._status_hint.setStyleSheet(f"color: {MUTED}; font-size: 13px;")
        outer.addWidget(self._status_hint)
        outer.addStretch()
        self.setWidget(body)
        self._paint_status(self._status.currentText())

    # ── styling helpers ──────────────────────────────────────────────────────
    def _lbl(self, t: str) -> QLabel:
        q = QLabel(t); q.setStyleSheet(f"color: {TEXT3}; font-size: 13px;")
        return q

    def _le_qss(self) -> str:
        return (f"QLineEdit {{ background: {BG}; border: 1px solid {BORDER}; "
                f"border-radius: 4px; color: {TEXT}; font-size: 15px; padding: 4px 7px; }}")

    def _combo_qss(self) -> str:
        return (f"QComboBox {{ background: {BG}; border: 1px solid {BORDER}; "
                f"border-radius: 4px; color: {TEXT}; font-size: 15px; padding: 4px 8px; }}"
                f"QComboBox QAbstractItemView {{ background: {PANEL2}; color: {TEXT}; "
                f"selection-background-color: {PRIMARY}; }}")

    def _btn_qss(self, col: str, big: bool = False) -> str:
        pad = "7px 16px" if big else "4px 10px"
        return (f"QPushButton {{ background: {rgba(col, 0.14)}; color: {col}; "
                f"border: 1px solid {rgba(col, 0.4)}; border-radius: 6px; "
                f"padding: {pad}; font-size: 14px; font-weight: 700; }}"
                f"QPushButton:hover {{ background: {rgba(col, 0.24)}; }}")

    # ── data ─────────────────────────────────────────────────────────────────
    def set_data(self, result: dict, payload: dict) -> None:
        self._payload = payload or {}
        self._result = result or {}
        key = ""
        if generate_model_number is not None and result:
            try:
                key = generate_model_number(result).full_string
            except Exception:
                key = ""
        self._model_key = key or "unsaved-design"
        self._model_lbl.setText(self._model_key)

        stored = load_review(self._model_key)
        self._review = stored or blank_review()
        self._apply_review(self._review)
        self._build_checklist(compliance_rows(result, payload))

    def _apply_review(self, rv: dict) -> None:
        self._status.setCurrentText(rv.get("status", "Draft"))
        self._rev.setText(str(rv.get("rev", "0")))
        self._notes.setPlainText(rv.get("notes", ""))
        for role in ("designer", "checker", "approver"):
            d = rv.get(role, {}) or {}
            name = d.get("name", "")
            when = d.get("date") or ""
            if name and when:
                self._set_signed(role, name, when)
            else:
                self._set_unsigned(role)
                if name:
                    self._le[role].setText(name)

    def _build_checklist(self, rows) -> None:
        while self._check_host.count():
            w = self._check_host.takeAt(0).widget()
            if w:
                w.deleteLater()
        self._ack_boxes = {}
        acks = self._review.get("acks", {})
        for label, value, req, ok in rows:
            r = QWidget(); hl = QHBoxLayout(r); hl.setContentsMargins(0, 0, 0, 0); hl.setSpacing(8)
            box = QCheckBox(label)
            box.setChecked(bool(acks.get(label, False)))
            box.setStyleSheet(f"QCheckBox {{ color: {TEXT}; font-size: 14px; }}")
            self._ack_boxes[label] = box
            col = SUCCESS if ok else (DANGER if ok is False else MUTED)
            txt = "PASS" if ok else ("FAIL" if ok is False else "—")
            flag = QLabel(f"{value}   {txt}")
            flag.setStyleSheet(f"color: {col}; font-size: 13px; font-weight: 600;")
            hl.addWidget(box, 1); hl.addWidget(flag)
            self._check_host.addWidget(r)

    def get_review(self) -> dict:
        """Collect the current review state (not necessarily saved)."""
        rv = dict(self._review)
        rv["status"] = self._status.currentText()
        rv["rev"] = self._rev.text().strip() or "0"
        rv["notes"] = self._notes.toPlainText()
        for role in ("designer", "checker", "approver"):
            rv.setdefault(role, {})
            rv[role] = {"name": self._le[role].text().strip(),
                        "date": self._date[role].text() if self._date[role].text() != "—" else ""}
        rv["acks"] = {lbl: b.isChecked() for lbl, b in self._ack_boxes.items()}
        return rv

    # ── sign-off (separation of duties) ────────────────────────────────────
    def _le_qss_locked(self) -> str:
        return (f"QLineEdit {{ background: {PANEL2}; border: 1px solid {BORDER}; "
                f"border-radius: 4px; color: {TEXT2}; font-size: 15px; "
                f"padding: 4px 7px; }}")

    def _signed_names(self, exclude_role: str = "") -> dict:
        """casefolded signer name -> role, for roles already signed."""
        out: dict[str, str] = {}
        for role in ("designer", "checker", "approver"):
            if role == exclude_role:
                continue
            if self._date[role].text() not in ("", "—"):
                nm = self._le[role].text().strip().casefold()
                if nm:
                    out[nm] = role
        return out

    def _set_signed(self, role: str, name: str, when: str) -> None:
        self._le[role].setText(name)
        self._le[role].setReadOnly(True)
        self._le[role].setStyleSheet(self._le_qss_locked())
        self._date[role].setText(when)
        self._sign_btn[role].setText("Revoke")
        self._sign_btn[role].setStyleSheet(self._btn_qss(DANGER))

    def _set_unsigned(self, role: str) -> None:
        self._le[role].setReadOnly(False)
        self._le[role].setStyleSheet(self._le_qss())
        self._le[role].clear()
        self._date[role].setText("—")
        self._sign_btn[role].setText("Sign")
        self._sign_btn[role].setStyleSheet(self._btn_qss(SUCCESS))

    def _sign(self, role: str) -> None:
        import getpass
        from PySide6.QtWidgets import QInputDialog
        from core.message import warn

        # Already signed → revoke.
        if self._date[role].text() not in ("", "—"):
            self._set_unsigned(role)
            return

        default = self._le[role].text().strip()
        if not default:
            try:
                default = getpass.getuser()
            except Exception:
                default = ""
        name, ok = QInputDialog.getText(
            self, "Sign-off",
            f"Name of the person signing as {self._role_title[role]}:",
            text=default)
        if not ok:
            return
        name = name.strip()
        if not name:
            warn(self, "Sign-off", "A signer name is required.")
            return

        # Separation of duties — one person cannot sign two roles.
        taken = self._signed_names(exclude_role=role)
        if name.casefold() in taken:
            other = self._role_title[taken[name.casefold()]]
            warn(self, "Sign-off blocked",
                 f"{name} has already signed as “{other}”. Separation of duties "
                 f"requires a different person for each sign-off.")
            return

        self._set_signed(role, name, date.today().isoformat())

    def _paint_status(self, text: str) -> None:
        col = _STATUS_COL.get(text, MUTED)
        self._status.setStyleSheet(
            self._combo_qss() + f"QComboBox {{ color: {col}; font-weight: 700; }}")

    def _save(self) -> None:
        self._review = self.get_review()
        ok = save_review(self._model_key, self._review)
        self._status_hint.setText(
            f"Saved review for {self._model_key}." if ok else "Could not save review.")
