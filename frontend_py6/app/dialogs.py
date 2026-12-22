"""
app/dialogs.py — small application dialogs
═══════════════════════════════════════════════════════════════════════════
ProjectInfoDialog  — capture/edit project metadata (name, client, job no…)
AboutDialog        — product identity and version
ShortcutsDialog    — keyboard-shortcut reference

All three are theme-aware (colours read live from core.theme) and modal.
"""

from __future__ import annotations

from typing import Optional

from PySide6.QtWidgets import (
    QDialog, QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QGridLayout,
    QLabel, QLineEdit, QPlainTextEdit, QPushButton, QFrame,
)
from PySide6.QtCore import Qt

from core.theme import BG, PANEL, PANEL2, BORDER, TEXT, TEXT2, MUTED, PRIMARY, ACCENT
from core.app_meta import (
    APP_NAME, APP_TAGLINE, APP_VERSION, APP_VENDOR, APP_ENGINE,
)
from .project_io import ProjectMeta


def _btn_qss(primary: bool = False) -> str:
    bg = PRIMARY if primary else PANEL2
    fg = "white" if primary else TEXT
    return (
        f"QPushButton {{ background-color: {bg}; color: {fg}; border: 1px solid "
        f"{BORDER}; border-radius: 6px; padding: 7px 18px; font-size: 15px; "
        f"font-weight: 600; }}"
        f"QPushButton:hover {{ background-color: {PRIMARY}; color: white; }}"
    )


class _BaseDialog(QDialog):
    def __init__(self, title: str, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.setStyleSheet(
            f"QDialog {{ background-color: {BG}; }}"
            f"QLabel {{ color: {TEXT}; font-size: 15px; border: none; }}"
            f"QLineEdit, QPlainTextEdit {{ background-color: {PANEL}; color: {TEXT}; "
            f"border: 1px solid {BORDER}; border-radius: 6px; padding: 6px; "
            f"font-size: 15px; }}"
            f"QLineEdit:focus, QPlainTextEdit:focus {{ border: 1px solid {PRIMARY}; }}"
        )


class ProjectInfoDialog(_BaseDialog):
    """Collect/edit the project metadata saved with a design and shown on the
    report header."""

    def __init__(self, meta: Optional[ProjectMeta] = None,
                 parent: Optional[QWidget] = None):
        super().__init__("Project Information", parent)
        self.setMinimumWidth(460)
        meta = meta or ProjectMeta()

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 18)
        root.setSpacing(14)

        head = QLabel("Project Information")
        head.setStyleSheet(
            f"color: {ACCENT}; font-size: 18px; font-weight: 800; border: none;")
        root.addWidget(head)

        form = QFormLayout()
        form.setSpacing(10)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        self._name = QLineEdit(meta.name)
        self._client = QLineEdit(meta.client)
        self._job = QLineEdit(meta.job_no)
        self._designer = QLineEdit(meta.designer)
        self._rev = QLineEdit(meta.revision)
        self._notes = QPlainTextEdit(meta.notes)
        self._notes.setFixedHeight(72)
        self._name.setPlaceholderText("e.g. Cement plant feed conveyor")
        self._job.setPlaceholderText("e.g. JVC-2026-0142")
        form.addRow("Project name", self._name)
        form.addRow("Client", self._client)
        form.addRow("Job number", self._job)
        form.addRow("Designer", self._designer)
        form.addRow("Revision", self._rev)
        form.addRow("Notes", self._notes)
        root.addLayout(form)

        btns = QHBoxLayout()
        btns.addStretch()
        cancel = QPushButton("Cancel")
        cancel.setStyleSheet(_btn_qss(False))
        cancel.clicked.connect(self.reject)
        save = QPushButton("Save")
        save.setStyleSheet(_btn_qss(True))
        save.setDefault(True)
        save.clicked.connect(self.accept)
        btns.addWidget(cancel)
        btns.addWidget(save)
        root.addLayout(btns)

    def get_meta(self) -> ProjectMeta:
        return ProjectMeta(
            name=self._name.text().strip(),
            client=self._client.text().strip(),
            job_no=self._job.text().strip(),
            designer=self._designer.text().strip(),
            revision=self._rev.text().strip() or "0",
            notes=self._notes.toPlainText().strip(),
        )


class AboutDialog(_BaseDialog):
    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(f"About {APP_NAME}", parent)
        self.setFixedWidth(420)
        root = QVBoxLayout(self)
        root.setContentsMargins(26, 24, 26, 20)
        root.setSpacing(6)

        def _line(text: str, size: int, color: str, weight: int = 400,
                  space: int = 0) -> None:
            lab = QLabel(text)
            lab.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            lab.setStyleSheet(
                f"color: {color}; font-size: {size}px; font-weight: {weight}; "
                f"border: none;")
            root.addWidget(lab)
            if space:
                root.addSpacing(space)

        _line(APP_NAME, 30, ACCENT, 800)
        _line(APP_TAGLINE.upper(), 13, MUTED, 700, space=8)
        _line(f"Version {APP_VERSION}", 15, TEXT, 600)
        _line(f"A {APP_VENDOR.split('·')[0].strip()} Engineering Platform",
              14, TEXT2, space=8)

        sep = QFrame()
        sep.setFixedHeight(1)
        sep.setStyleSheet(f"background-color: {BORDER}; border: none;")
        root.addWidget(sep)
        root.addSpacing(8)

        _line("Screw Conveyor · Process Modules · Material Database",
              13, TEXT2)
        _line(f"Powered by {APP_ENGINE}", 13, MUTED, space=4)
        _line("For engineering reference only.", 12, MUTED, space=12)

        btns = QHBoxLayout()
        btns.addStretch()
        close = QPushButton("Close")
        close.setStyleSheet(_btn_qss(True))
        close.setDefault(True)
        close.clicked.connect(self.accept)
        btns.addWidget(close)
        btns.addStretch()
        root.addLayout(btns)


class ShortcutsDialog(_BaseDialog):
    #: (keys, description) — keep in step with the QShortcuts wired in the shell.
    SHORTCUTS = [
        ("Ctrl+N", "New project"),
        ("Ctrl+O", "Open design…"),
        ("Ctrl+S", "Save design"),
        ("Ctrl+Shift+S", "Save design as…"),
        ("Ctrl+P", "Export PDF report"),
        ("Alt+1", "Screw Conveyor calculator"),
        ("Alt+2", "Family Designer"),
        ("Alt+3", "Process Modules"),
        ("Alt+4", "Material Database"),
        ("Alt+5", "User Manual"),
        ("F1", "This shortcuts list"),
        ("Ctrl+Q", "Exit"),
        ("Esc", "Close a dialog"),
    ]

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__("Keyboard Shortcuts", parent)
        self.setMinimumWidth(380)
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 18)
        root.setSpacing(14)

        head = QLabel("Keyboard Shortcuts")
        head.setStyleSheet(
            f"color: {ACCENT}; font-size: 18px; font-weight: 800; border: none;")
        root.addWidget(head)

        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(8)
        for row, (keys, desc) in enumerate(self.SHORTCUTS):
            kb = QLabel(keys)
            kb.setStyleSheet(
                f"color: {TEXT}; font-size: 14px; font-weight: 700; "
                f"font-family: 'Consolas', monospace; background-color: {PANEL2}; "
                f"border: 1px solid {BORDER}; border-radius: 5px; padding: 3px 8px;")
            kb.setAlignment(Qt.AlignmentFlag.AlignCenter)
            ds = QLabel(desc)
            ds.setStyleSheet(f"color: {TEXT2}; font-size: 15px; border: none;")
            grid.addWidget(kb, row, 0)
            grid.addWidget(ds, row, 1)
        grid.setColumnStretch(1, 1)
        root.addLayout(grid)

        btns = QHBoxLayout()
        btns.addStretch()
        close = QPushButton("Close")
        close.setStyleSheet(_btn_qss(True))
        close.setDefault(True)
        close.clicked.connect(self.accept)
        btns.addWidget(close)
        root.addLayout(btns)
