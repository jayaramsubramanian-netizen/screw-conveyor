"""
modules/conveyor/stub_shaft_panel.py — Stub Shaft design panel
═══════════════════════════════════════════════════════════════════════════
A hollow pipe screw shaft does not run directly in its bearings. A solid
stub shaft is fitted into each pipe end and turned down to a journal the
bearing mounts on. This panel designs that stub from the engine result and,
when the selected bearing's bore cannot accept the journal, surfaces the
mismatch with the engine's suggested bearing — so the user resolves it here
rather than only seeing a red "bearing fail".

Reads result["stub_shaft"] and result["brg_r"] (engine-computed). Computes
no engineering of its own.

For a solid screw shaft there is no stub (the shaft is its own journal); the
panel then shows only the bore-fit status of the bearing against the shaft
OD, and a short note that no stub is required.
"""

from __future__ import annotations

from typing import Optional, Any, TypeVar

from PySide6.QtWidgets import (
    QWidget, QFrame, QLabel, QVBoxLayout, QHBoxLayout, QGridLayout, QScrollArea,
    QComboBox,
)
from PySide6.QtCore import Qt, Signal

from core.theme import (
    BG, PANEL, PANEL2, BORDER, TEXT, TEXT3, MUTED,
    ACCENT, SUCCESS, WARNING, DANGER, TEAL, rgba,
)

_W = TypeVar("_W", bound=QWidget)

_scope = [0]


def _scoped(w: QWidget, css: str) -> None:
    _scope[0] += 1
    oid = f"stub{_scope[0]}"
    w.setObjectName(oid)
    w.setStyleSheet(f"#{oid} {{ {css} }}")


def _f(v: Any, dp: int = 0) -> str:
    if v is None:
        return "—"
    try:
        return f"{float(v):.{dp}f}"
    except (TypeError, ValueError):
        return str(v)


class _Row(QWidget):
    """label ......... value unit, value colour-coded."""

    def __init__(self, label: str, parent: Optional[QWidget] = None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 3, 0, 3)
        lay.setSpacing(6)
        self._k = QLabel(label)
        self._k.setStyleSheet(f"color: {MUTED}; font-size: 16px; border: none;")
        lay.addWidget(self._k)
        lay.addStretch()
        self._v = QLabel("—")
        self._v.setStyleSheet(
            f"color: {TEXT}; font-size: 16px; font-weight: 700; "
            f"font-family: 'Consolas', monospace; border: none;"
        )
        lay.addWidget(self._v)

    def set(self, value: str, colour: str = TEXT) -> None:
        self._v.setText(value)
        self._v.setStyleSheet(
            f"color: {colour}; font-size: 16px; font-weight: 700; "
            f"font-family: 'Consolas', monospace; border: none;"
        )


class _Card(QFrame):
    def __init__(self, title: str, accent: str, parent: Optional[QWidget] = None):
        super().__init__(parent)
        _scoped(self, f"background-color: {PANEL}; border: 1px solid {BORDER}; "
                      f"border-radius: 8px;")
        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(12, 10, 12, 10)
        self._lay.setSpacing(2)
        t = QLabel(title.upper())
        t.setStyleSheet(
            f"color: {accent}; font-size: 16px; font-weight: 800; "
            f"letter-spacing: .5px; border: none; background: transparent;"
        )
        self._lay.addWidget(t)
        self._lay.addSpacing(4)

    def add(self, w: _W) -> _W:
        self._lay.addWidget(w)
        return w


class StubShaftPanel(QScrollArea):
    """Stub-shaft design + bearing bore-fit resolution."""

    #: emitted when the designer steps the journal Ø (mm) — the workspace
    #: re-runs the calculation with this as the stub_journal_mm override.
    journal_changed = Signal(float)

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._journal_combo: Optional[QComboBox] = None
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setStyleSheet(f"QScrollArea {{ background: {BG}; border: none; }}")
        body = QWidget()
        body.setStyleSheet(f"background: {BG};")
        self._lay = QVBoxLayout(body)
        self._lay.setContentsMargins(12, 12, 12, 12)
        self._lay.setSpacing(10)
        self.setWidget(body)

        self._banner = QLabel("Run a calculation to design the stub shaft.")
        self._banner.setWordWrap(True)
        self._banner.setStyleSheet(f"color: {MUTED}; font-size: 16px; padding: 6px;")
        self._lay.addWidget(self._banner)

        self._host = QWidget()
        self._host_lay = QVBoxLayout(self._host)
        self._host_lay.setContentsMargins(0, 0, 0, 0)
        self._host_lay.setSpacing(10)
        self._lay.addWidget(self._host)
        self._lay.addStretch()

    def set_data(self, R: dict, payload: Optional[dict] = None) -> None:
        if not R or R.get("error"):
            return
        # clear
        while self._host_lay.count():
            it = self._host_lay.takeAt(0)
            if it is None:
                break
            w = it.widget()
            if w is not None:
                w.deleteLater()

        stub = R.get("stub_shaft")
        brg = R.get("brg_r", {}) or {}
        tor = R.get("tor", {}) or {}
        is_pipe_shaft = bool(tor.get("pipe"))

        bore_ok = brg.get("bore_ok", True)
        # ── Status banner ────────────────────────────────────────
        if bore_ok:
            self._banner.setStyleSheet(
                f"color: {SUCCESS}; font-size: 16px; font-weight: 700; "
                f"background: {rgba(SUCCESS, 0.08)}; border: 1px solid "
                f"{rgba(SUCCESS, 0.30)}; border-radius: 6px; padding: 8px 10px;")
            self._banner.setText(
                "✓ Bearing bore accepts the shaft seat — mounting is valid.")
        else:
            self._banner.setStyleSheet(
                f"color: {DANGER}; font-size: 16px; font-weight: 700; "
                f"background: {rgba(DANGER, 0.10)}; border: 1px solid "
                f"{rgba(DANGER, 0.45)}; border-radius: 6px; padding: 8px 10px;")
            sug = brg.get("adequate")
            self._banner.setText(
                f"BEARING TOO SMALL FOR THE SHAFT\n"
                f"The {brg.get('name','selected bearing')} bore is "
                f"{_f(brg.get('bore_mm'),0)} mm but the shaft seat needs "
                f"≥ {_f(brg.get('bore_min_mm'),0)} mm. "
                + (f"Suggested: {sug} (fits the seat and carries the load)."
                   if sug else "Select a larger-bore bearing."))

        # ── Bearing fit card ─────────────────────────────────────
        fit = _Card("Bearing Bore Fit", ACCENT)
        r_name = fit.add(_Row("Bearing"))
        r_bore = fit.add(_Row("Bearing bore"))
        r_need = fit.add(_Row("Shaft seat needs"))
        r_life = fit.add(_Row("L10 life"))
        r_name._v.setText(str(brg.get("name", "—")))
        r_bore.set(f"{_f(brg.get('bore_mm'),0)} mm",
                   SUCCESS if bore_ok else DANGER)
        r_need.set(f"≥ {_f(brg.get('bore_min_mm'),0)} mm")
        life_ok = brg.get("life_ok", True)
        r_life.set(f"{_f(brg.get('L10'),0)} h  (≥{_f(brg.get('L10_target'),0)})",
                   SUCCESS if life_ok else DANGER)
        if brg.get("adequate") and not bore_ok:
            r_sug = fit.add(_Row("Suggested bearing"))
            r_sug.set(str(brg.get("adequate")), ACCENT)
        self._host_lay.addWidget(fit)

        # ── Stub shaft design card ───────────────────────────────
        if stub:
            d = _Card("Stub Shaft Design", TEAL)
            intro = QLabel(
                "The hollow pipe screw shaft mounts on a solid stub fitted "
                "into each end:")
            intro.setWordWrap(True)
            intro.setStyleSheet(f"color: {TEXT3}; font-size: 16px; border: none;")
            d.add(intro)
            d.add(QLabel(" "))
            # Journal Ø — stepable from the calc minimum up to the pipe bore.
            options = stub.get("journal_options") or []
            jrow = QWidget(); jl = QHBoxLayout(jrow)
            jl.setContentsMargins(0, 0, 0, 0); jl.setSpacing(8)
            jlbl = QLabel("Journal Ø (bearing seat)")
            jlbl.setStyleSheet(f"color: {TEXT3}; font-size: 16px; border: none;")
            jl.addWidget(jlbl); jl.addStretch()
            if len(options) > 1:
                combo = QComboBox()
                combo.setStyleSheet(
                    f"QComboBox {{ background: {PANEL2}; color: {TEAL}; "
                    f"border: 1px solid {BORDER}; border-radius: 4px; "
                    f"padding: 2px 8px; font-size: 15px; font-weight: 700; }}"
                    f"QComboBox QAbstractItemView {{ background: {PANEL2}; "
                    f"color: {TEXT}; selection-background-color: {ACCENT}; }}")
                cur = stub.get("journal_mm")
                for s in options:
                    combo.addItem(f"{s:g} mm", float(s))
                i = combo.findData(float(cur)) if cur is not None else 0
                combo.blockSignals(True)
                combo.setCurrentIndex(i if i >= 0 else 0)
                combo.blockSignals(False)
                combo.currentIndexChanged.connect(
                    lambda _i, c=combo: self.journal_changed.emit(float(c.currentData())))
                self._journal_combo = combo
                jl.addWidget(combo)
            else:
                v = QLabel(f"{_f(stub.get('journal_mm'),0)} mm")
                v.setStyleSheet(f"color: {TEAL}; font-size: 16px; font-weight: 700; "
                                f"font-family: 'Consolas', monospace; border: none;")
                jl.addWidget(v)
            d.add(jrow)
            r2 = d.add(_Row("  range (min → pipe bore)"))
            r2.set(f"{_f(stub.get('journal_min_mm'),0)} → "
                   f"{_f(stub.get('journal_max_mm'),0)} mm  "
                   f"(req {_f(stub.get('journal_req_mm'),1)})")
            r3 = d.add(_Row("  journal stress"))
            r3.set(f"{_f(stub.get('journal_tau_mpa'),1)} MPa")
            r4 = d.add(_Row("Step-up Ø (to pipe joint)"))
            r4.set(f"{_f(stub.get('step_up_mm'),0)} mm", ACCENT)
            r5 = d.add(_Row("  pipe shaft bore"))
            r5.set(f"{_f(stub.get('pipe_id_mm'),1)} mm")
            r6 = d.add(_Row("  pipe shaft OD"))
            r6.set(f"{_f(stub.get('pipe_od_mm'),1)} mm")
            note = QLabel(
                "Journal is turned to the bearing bore; the step-up collar "
                "transitions up to the pipe bore so the stub can be welded or "
                "pinned into the screw-shaft pipe.")
            note.setWordWrap(True)
            note.setStyleSheet(
                f"color: {TEXT3}; font-size: 16px; border: none; padding-top: 6px;")
            d.add(note)
            self._host_lay.addWidget(d)
        elif is_pipe_shaft:
            self._note("Hollow shaft detected but stub data unavailable — "
                       "re-run the calculation.")
        else:
            self._note("Solid screw shaft — no stub required; the shaft is its "
                       "own bearing journal. The bore-fit check above applies "
                       "to the shaft OD directly.")

    def _note(self, text: str) -> None:
        lbl = QLabel(text)
        lbl.setWordWrap(True)
        lbl.setStyleSheet(
            f"color: {TEXT3}; font-size: 16px; background: {PANEL}; "
            f"border: 1px solid {BORDER}; border-radius: 8px; padding: 12px;")
        self._host_lay.addWidget(lbl)
