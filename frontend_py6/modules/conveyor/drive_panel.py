"""
modules/conveyor/drive_panel.py — Drive Train panel
═══════════════════════════════════════════════════════════════════════════
Displays the motor → (belt) → gearbox → screw compatibility analysis from
result["drive"] (engine drive_train()). Shows each check pass/fail, the
delivered screw rpm and resulting tip speed, and the reduction chain.

When no motor is selected the engine returns drive=None; the panel then
prompts the user to pick a motor to run the check. Display only.
"""

from __future__ import annotations

from typing import Optional, Any, TypeVar

from PySide6.QtWidgets import (
    QWidget, QFrame, QLabel, QVBoxLayout, QHBoxLayout, QScrollArea,
)
from PySide6.QtCore import Qt

from core.theme import (
    BG, PANEL, PANEL2, BORDER, TEXT, TEXT3, MUTED,
    ACCENT, SUCCESS, WARNING, DANGER, TEAL, rgba,
)

_W = TypeVar("_W", bound=QWidget)
_scope = [0]


def _scoped(w: QWidget, css: str) -> None:
    _scope[0] += 1
    oid = f"drv{_scope[0]}"
    w.setObjectName(oid)
    w.setStyleSheet(f"#{oid} {{ {css} }}")


def _f(v: Any, dp: int = 2) -> str:
    if v is None:
        return "—"
    try:
        return f"{float(v):.{dp}f}"
    except (TypeError, ValueError):
        return str(v)


class _Row(QWidget):
    def __init__(self, label: str, parent: Optional[QWidget] = None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 3, 0, 3)
        lay.setSpacing(6)
        k = QLabel(label)
        k.setStyleSheet(f"color: {MUTED}; font-size: 16px; border: none;")
        lay.addWidget(k)
        lay.addStretch()
        self._v = QLabel("—")
        self._v.setStyleSheet(
            f"color: {TEXT}; font-size: 16px; font-weight: 700; "
            f"font-family: 'Consolas', monospace; border: none;")
        lay.addWidget(self._v)

    def set(self, value: str, colour: str = TEXT) -> None:
        self._v.setText(value)
        self._v.setStyleSheet(
            f"color: {colour}; font-size: 16px; font-weight: 700; "
            f"font-family: 'Consolas', monospace; border: none;")


class _CheckRow(QWidget):
    """A pass/fail check line with ✓/✗."""

    def __init__(self, label: str, parent: Optional[QWidget] = None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 3, 0, 3)
        lay.setSpacing(8)
        self._icon = QLabel("•")
        self._icon.setFixedWidth(16)
        self._icon.setStyleSheet(f"font-size: 16px; border: none;")
        lay.addWidget(self._icon)
        self._k = QLabel(label)
        self._k.setStyleSheet(f"color: {TEXT}; font-size: 16px; border: none;")
        lay.addWidget(self._k)
        lay.addStretch()
        self._detail = QLabel("")
        self._detail.setStyleSheet(
            f"color: {TEXT3}; font-size: 16px; border: none; "
            f"font-family: 'Consolas', monospace;")
        lay.addWidget(self._detail)

    def set(self, ok: Optional[bool], detail: str = "") -> None:
        col = SUCCESS if ok else (DANGER if ok is False else TEXT3)
        self._icon.setText("✓" if ok else ("✗" if ok is False else "•"))
        self._icon.setStyleSheet(
            f"color: {col}; font-size: 16px; font-weight: 700; border: none;")
        self._detail.setText(detail)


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
            f"letter-spacing: .5px; border: none; background: transparent;")
        self._lay.addWidget(t)
        self._lay.addSpacing(4)

    def add(self, w: _W) -> _W:
        self._lay.addWidget(w)
        return w


class DrivePanel(QScrollArea):
    """Motor → gearbox → screw drive-train analysis."""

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

        self._banner = QLabel("Select a motor to run the drive-train check.")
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
        while self._host_lay.count():
            it = self._host_lay.takeAt(0)
            if it is None:
                break
            w = it.widget()
            if w is not None:
                w.deleteLater()

        d = R.get("drive")
        if not d:
            self._banner.setStyleSheet(
                f"color: {MUTED}; font-size: 16px; "
                f"background: {PANEL}; border: 1px solid {BORDER}; "
                f"border-radius: 6px; padding: 10px;")
            self._banner.setText(
                "No motor selected. Pick a motor in the sidebar (Drive & "
                "Bearings → Motor) to check that it, the gearbox and the drive "
                "configuration can deliver the required screw speed and torque.")
            return

        ok = d.get("drive_ok")
        if ok:
            self._banner.setStyleSheet(
                f"color: {SUCCESS}; font-size: 16px; font-weight: 700; "
                f"background: {rgba(SUCCESS, 0.08)}; border: 1px solid "
                f"{rgba(SUCCESS, 0.30)}; border-radius: 6px; padding: 8px 10px;")
            self._banner.setText(
                f"✓ DRIVE OK — {d.get('motor_model')} + {d.get('gbx_model')} "
                f"delivers {_f(d.get('delivered_N'), 0)} rpm "
                f"({_f(d.get('delivered_v_tip'))} m/s tip).")
        else:
            self._banner.setStyleSheet(
                f"color: {DANGER}; font-size: 16px; font-weight: 700; "
                f"background: {rgba(DANGER, 0.10)}; border: 1px solid "
                f"{rgba(DANGER, 0.45)}; border-radius: 6px; padding: 8px 10px;")
            fails = []
            if not d.get("ratio_fit"):  fails.append("gear ratio out of range")
            if not d.get("power_ok"):   fails.append("motor underpowered")
            if not d.get("start_ok"):   fails.append("startup torque short")
            if not d.get("gbx_torque_ok"): fails.append("gearbox torque short")
            if not d.get("tip_ok"):     fails.append("tip speed over limit")
            self._banner.setText("⚠ DRIVE NOT VALID — " + "; ".join(fails) + ".")

        # ── Chain card ───────────────────────────────────────────
        chain = _Card("Reduction Chain", ACCENT)
        chain.add(_Row("Motor")).set(
            f"{d.get('motor_model')}  {_f(d.get('motor_kW'),2)} kW")
        chain.add(_Row("Motor speed")).set(f"{_f(d.get('motor_rpm'),0)} rpm "
                                           f"({d.get('hz')} Hz)")
        cfg = d.get("config", "gearmotor")
        chain.add(_Row("Drive config")).set(cfg)
        if cfg == "belt":
            chain.add(_Row("Belt ratio")).set(f"{_f(d.get('belt_ratio'))} : 1")
        chain.add(_Row("Total reduction")).set(
            f"{_f(d.get('total_reduction_req'))} : 1")
        chain.add(_Row("Gearbox")).set(
            f"{d.get('gbx_model')} ({d.get('gbx_type')})")
        rng = d.get("gbx_ratio_range", [0, 0])
        chain.add(_Row("Gearbox ratio")).set(
            f"{_f(d.get('gbx_ratio_used'))} : 1  (range {rng[0]}–{rng[1]})",
            SUCCESS if d.get("ratio_fit") else DANGER)
        chain.add(_Row("Delivered speed")).set(
            f"{_f(d.get('delivered_N'), 1)} rpm "
            f"(target {_f(d.get('screw_N_target'), 0)})", TEAL)
        chain.add(_Row("Delivered tip speed")).set(
            f"{_f(d.get('delivered_v_tip'))} m/s",
            SUCCESS if d.get("tip_ok") else DANGER)
        self._host_lay.addWidget(chain)

        # ── Checks card ──────────────────────────────────────────
        checks = _Card("Compatibility Checks", TEAL)
        c1 = checks.add(_CheckRow("Gear ratio fits gearbox"))
        c1.set(d.get("ratio_fit"),
               f"{_f(d.get('gbx_reduction_req'))} in {rng[0]}–{rng[1]}")
        c2 = checks.add(_CheckRow("Motor power ≥ required"))
        c2.set(d.get("power_ok"),
               f"{_f(d.get('motor_kW'),2)} ≥ {_f(d.get('power_req_motor_kW'),2)} kW")
        c3 = checks.add(_CheckRow("Motor start torque ≥ startup"))
        c3.set(d.get("start_ok"),
               f"{_f(d.get('motor_tq_start_Nm'),0)} ≥ "
               f"{_f(d.get('start_tq_at_motor_Nm'),0)} Nm")
        c4 = checks.add(_CheckRow("Gearbox torque ≥ startup"))
        c4.set(d.get("gbx_torque_ok"),
               f"≤ {_f(d.get('Tn_derated_Nm'),0)} Nm")
        c5 = checks.add(_CheckRow("Tip speed within limit"))
        c5.set(d.get("tip_ok"), f"{_f(d.get('delivered_v_tip'))} m/s")
        self._host_lay.addWidget(checks)
