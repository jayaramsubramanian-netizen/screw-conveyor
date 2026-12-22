"""
app/main.py — entry point
═══════════════════════════════════════════════════════════════════════════
Startup only: QApplication, font, window. All behaviour lives in
app/shell.py and the modules.

Renamed from frontend_py6/main.py deliberately. Three files named main.py
previously sat in this repo — the legacy root main.py, backend/main.py, and
this one — so `import main` resolved to whichever came first on sys.path.
That shadowing broke tooling and test harnesses in ways that looked like
missing dependencies (`ModuleNotFoundError: No module named 'pydantic'`
raised from the wrong main.py entirely).

Run from the frontend_py6 directory:   python -m app.main
"""

from __future__ import annotations

import os
import sys

# Allow `python app/main.py` (script style) as well as `python -m app.main`:
# in script style __package__ is empty and `import app...` would fail, so put
# the frontend_py6 root (this file's grandparent) on sys.path first.
if __package__ in (None, ""):
    sys.path.insert(
        0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFont, QPalette, QColor

import core.theme as theme
from app.shell import ShellWindow


def _apply_palette(app: QApplication) -> None:
    """Drive Qt's base palette from the active theme.

    Fusion otherwise inherits the OS palette, so on a dark-system-theme machine
    the internal line edits of spin boxes / combos render with a near-white
    Text role — invisible on our light input fields. Setting the palette
    explicitly makes every palette-driven widget match the chosen theme.
    """
    c = QColor
    p = QPalette()
    p.setColor(QPalette.ColorRole.Window, c(theme.BG))
    p.setColor(QPalette.ColorRole.WindowText, c(theme.TEXT))
    p.setColor(QPalette.ColorRole.Base, c(theme.PANEL2))
    p.setColor(QPalette.ColorRole.AlternateBase, c(theme.PANEL))
    p.setColor(QPalette.ColorRole.Text, c(theme.TEXT))
    p.setColor(QPalette.ColorRole.Button, c(theme.PANEL2))
    p.setColor(QPalette.ColorRole.ButtonText, c(theme.TEXT))
    p.setColor(QPalette.ColorRole.BrightText, c("#ffffff"))
    p.setColor(QPalette.ColorRole.PlaceholderText, c(theme.MUTED))
    p.setColor(QPalette.ColorRole.Highlight, c(theme.PRIMARY))
    p.setColor(QPalette.ColorRole.HighlightedText, c("#ffffff"))
    p.setColor(QPalette.ColorRole.ToolTipBase, c(theme.PANEL))
    p.setColor(QPalette.ColorRole.ToolTipText, c(theme.TEXT))
    dim = c(theme.TEXT3)
    for role in (QPalette.ColorRole.Text, QPalette.ColorRole.WindowText,
                 QPalette.ColorRole.ButtonText):
        p.setColor(QPalette.ColorGroup.Disabled, role, dim)
    app.setPalette(p)


def main() -> None:
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    _apply_palette(app)
    font = QFont("Segoe UI", 10)
    font.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
    app.setFont(font)

    window = ShellWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()