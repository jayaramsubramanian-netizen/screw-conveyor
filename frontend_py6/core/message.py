"""
core/message.py — theme-aware message boxes
═══════════════════════════════════════════════════════════════════════════
QMessageBox inherits almost nothing from the app's per-widget stylesheets, so
the stock question/information/critical dialogs render with no contrast in the
light theme (pale text on a pale background). These helpers build the same
dialogs with an explicit palette so they read in both themes.

Lives in core/ (not app/) so module workspaces can use it too — app/ must not
be imported by modules/.
"""

from __future__ import annotations

from typing import Optional

from PySide6.QtWidgets import QMessageBox, QWidget

import core.theme as theme


def _qss() -> str:
    # Read colours at call time so the dialog matches the active palette.
    return (
        f"QMessageBox {{ background-color: {theme.BG}; }}"
        f"QMessageBox QLabel {{ color: {theme.TEXT}; background: transparent; "
        f"font-size: 15px; }}"
        f"QMessageBox QPushButton {{ background-color: {theme.PANEL2}; "
        f"color: {theme.TEXT}; border: 1px solid {theme.BORDER}; "
        f"border-radius: 6px; padding: 6px 16px; font-size: 14px; "
        f"font-weight: 600; min-width: 80px; }}"
        f"QMessageBox QPushButton:hover {{ background-color: {theme.PRIMARY}; "
        f"color: white; }}"
        f"QMessageBox QPushButton:default {{ background-color: {theme.PRIMARY}; "
        f"color: white; }}"
    )


def style_msgbox(box: QMessageBox) -> QMessageBox:
    """Apply the themed stylesheet to a caller-built QMessageBox."""
    box.setStyleSheet(_qss())
    return box


def _box(parent: Optional[QWidget], icon: QMessageBox.Icon, title: str,
         text: str, informative: Optional[str]) -> QMessageBox:
    box = QMessageBox(parent)
    box.setIcon(icon)
    box.setWindowTitle(title)
    box.setText(text)
    if informative:
        box.setInformativeText(informative)
    return box


def confirm(parent: Optional[QWidget], title: str, text: str,
            informative: Optional[str] = None, default_ok: bool = False) -> bool:
    """OK/Cancel confirmation. Returns True on OK."""
    box = _box(parent, QMessageBox.Icon.Question, title, text, informative)
    box.setStandardButtons(
        QMessageBox.StandardButton.Ok | QMessageBox.StandardButton.Cancel)
    box.setDefaultButton(
        QMessageBox.StandardButton.Ok if default_ok
        else QMessageBox.StandardButton.Cancel)
    style_msgbox(box)
    return box.exec() == QMessageBox.StandardButton.Ok


def info(parent: Optional[QWidget], title: str, text: str,
         informative: Optional[str] = None) -> None:
    box = _box(parent, QMessageBox.Icon.Information, title, text, informative)
    box.setStandardButtons(QMessageBox.StandardButton.Ok)
    style_msgbox(box)
    box.exec()


def warn(parent: Optional[QWidget], title: str, text: str,
         informative: Optional[str] = None) -> None:
    box = _box(parent, QMessageBox.Icon.Warning, title, text, informative)
    box.setStandardButtons(QMessageBox.StandardButton.Ok)
    style_msgbox(box)
    box.exec()


def error(parent: Optional[QWidget], title: str, text: str,
          informative: Optional[str] = None) -> None:
    box = _box(parent, QMessageBox.Icon.Critical, title, text, informative)
    box.setStandardButtons(QMessageBox.StandardButton.Ok)
    style_msgbox(box)
    box.exec()
