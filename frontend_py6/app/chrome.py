"""
app/chrome.py — VECTRIX™ application chrome
═══════════════════════════════════════════════════════════════════════════
AppTitleBar  48 px  brand + module switcher + backend status + PDF button
PageMenuBar  28 px  Conveyor / Process / Reference pull-down menus
TopNav       76 px  app dropdown + tab pills + KPI chips

Moved here from components/shell.py in step 4 and renamed: "shell" now
means app/shell.py (ShellWindow, the workspace host), while this file is
only the frame drawn around a workspace. Nothing here knows about any
specific module — TopNav's tabs arrive via set_tabs() from whichever
workspace is active, rather than being built from the conveyor's CALC_TABS
at construction as they were before.

Pylance fixes applied:
  - QAction constructed with parent only; shortcut/triggered wired separately
    (PySide6 ≥ 6.4 removed keyword-argument overloads for QAction.__init__)
  - All Optional[] annotations added to parent parameters
  - QLayout.takeAt() returns Optional[QLayoutItem]; guarded before .widget()
"""

from __future__ import annotations

from typing import Optional

from PySide6.QtWidgets import (
    QFrame, QWidget, QHBoxLayout, QVBoxLayout,
    QLabel, QPushButton, QMenu,
)
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QAction, QKeySequence

from core.theme import (
    BG, PANEL, PANEL2, BORDER, TEXT, TEXT2, TEXT3, MUTED,
    PRIMARY, SUCCESS, WARNING, DANGER, ACCENT, BRAND_RED,
    CALC_TABS, PAGE_META, PAGE_GROUPS,
    TAB_PILL_HEIGHT, TAB_PILL_RADIUS,
    MODULE_PILL_HEIGHT, MODULE_PILL_RADIUS,
    current_mode,
)
from core import icons
from core.widgets import (
    ColHeader, NavTabButton, ModulePill, KpiChip, fail_warn_badges,
)


# ── helpers ───────────────────────────────────────────────────────────────

def _action(
    label: str,
    parent: QWidget,
    shortcut: Optional[str] = None,
    slot=None,
) -> QAction:
    """
    Build a QAction without using removed keyword overloads.
    PySide6 ≥ 6.4: QAction(parent) is the safe constructor;
    everything else is set via setters.
    """
    act = QAction(label, parent)
    if shortcut:
        act.setShortcut(QKeySequence(shortcut))
    if slot is not None:
        act.triggered.connect(slot)
    return act


# ── AppTitleBar ───────────────────────────────────────────────────────────
class AppTitleBar(QFrame):
    """48 px platform bar — brand | module switcher | backend status | PDF."""

    pdf_requested = Signal()
    theme_toggle_requested = Signal()

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setFixedHeight(48)
        self.setStyleSheet(
            f"QFrame {{" f"background-color: {PANEL}; border-bottom: 1px solid {BORDER};" f"}}"
        )
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 0, 14, 0)
        layout.setSpacing(14)

        # Brand icon
        icon = QLabel()
        icon.setFixedSize(30, 30)
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon.setPixmap(icons.pixmap("screw", "#ffffff", 18))
        icon.setStyleSheet(
            f"QLabel {{ background-color: {BRAND_RED}; border-radius: 7px; }}"
        )
        layout.addWidget(icon)

        # Brand text
        brand_box = QVBoxLayout()
        brand_box.setSpacing(0)
        brand_title = QLabel("VECTRIX™")
        brand_title.setStyleSheet(
            f"color: {TEXT}; font-size: 17px; font-weight: 700;"
        )
        brand_sub = QLabel("DESIGN PLATFORM")
        brand_sub.setStyleSheet(
            f"color: {TEXT3}; font-size: 16px; font-weight: 600; letter-spacing: 1px;"
        )
        brand_box.addWidget(brand_title)
        brand_box.addWidget(brand_sub)
        layout.addLayout(brand_box)

        # Module switcher
        module_bar = QFrame()
        module_bar.setStyleSheet(
            f"QFrame {{" f"background-color: {BG}; border: 1px solid {BORDER}; border-radius: 999px;" f"}}"
        )
        module_layout = QHBoxLayout(module_bar)
        module_layout.setContentsMargins(3, 3, 3, 3)
        module_layout.setSpacing(2)

        sc_pill = ModulePill("screw", "Screw Conveyor", active=True, enabled=True)
        module_layout.addWidget(sc_pill)

        badge = QLabel("VECTOMEC™")
        badge.setStyleSheet(
            f"QFrame {{" f"background-color: rgba(255,255,255,.18); color: white; "
            f"border-radius: 999px; padding: 2px 8px; "
            f"font-size: 16px; font-weight: 700;"
         f"}}"
        )
        module_layout.addWidget(badge)

        layout.addWidget(module_bar)
        layout.addStretch()

        # Backend status dot
        self._backend_dot = QLabel("●")
        self._backend_dot.setToolTip("Backend: checking…")
        self._backend_dot.setStyleSheet(f"color: {MUTED}; font-size: 18px;")
        layout.addWidget(self._backend_dot)

        backend_lbl = QLabel("Backend")
        backend_lbl.setStyleSheet(f"color: {TEXT3}; font-size: 16px;")
        layout.addWidget(backend_lbl)

        _btn_qss = (
            f"QPushButton {{"
            f"background-color: {PANEL2}; color: {TEXT2}; "
            f"border: 1px solid {BORDER}; border-radius: {MODULE_PILL_RADIUS}px; "
            f"padding: 0px 14px; font-size: 17px; font-weight: 600;"
            f"}} QPushButton:hover {{ background-color: {BORDER}; color: {TEXT}; }}"
        )

        # Dark / light theme toggle (applies on relaunch)
        _is_dark = current_mode() == "dark"
        theme_btn = QPushButton("  Light" if _is_dark else "  Dark")
        theme_btn.setIcon(icons.icon("sun" if _is_dark else "moon", TEXT2, 17))
        theme_btn.setFixedHeight(MODULE_PILL_HEIGHT)
        theme_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        theme_btn.setStyleSheet(_btn_qss)
        theme_btn.setToolTip("Switch to " + ("light" if _is_dark else "dark")
                             + " theme (relaunches the app)")
        theme_btn.clicked.connect(self.theme_toggle_requested)
        layout.addWidget(theme_btn)

        # PDF button
        pdf_btn = QPushButton("  PDF Report")
        pdf_btn.setIcon(icons.icon("file-text", TEXT2, 17))
        pdf_btn.setFixedHeight(MODULE_PILL_HEIGHT)
        pdf_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        pdf_btn.setStyleSheet(_btn_qss)
        pdf_btn.clicked.connect(self.pdf_requested)
        layout.addWidget(pdf_btn)

        # Version label
        version_lbl = QLabel("JAYVEECONS GROUP  ·  V1.0")
        version_lbl.setStyleSheet(
            f"color: {TEXT3}; font-size: 16px; font-weight: 600; letter-spacing: .5px;"
        )
        layout.addWidget(version_lbl)

    def set_backend_status(self, online: bool) -> None:
        if online:
            self._backend_dot.setStyleSheet(f"color: {SUCCESS}; font-size: 18px;")
            self._backend_dot.setToolTip("Backend: connected")
        else:
            self._backend_dot.setStyleSheet(f"color: {DANGER}; font-size: 18px;")
            self._backend_dot.setToolTip(
                "Backend: offline — run: uvicorn backend.main:app --reload"
            )


# ── PageMenuBar ───────────────────────────────────────────────────────────
class PageMenuBar(QFrame):
    """28 px Windows-style pull-down menu row — Conveyor / Process / Reference."""

    page_changed = Signal(str)

    _MENU_QSS = f"""
        QMenu {{
            background-color: {PANEL2}; color: {TEXT2};
            border: 1px solid {BORDER}; border-radius: 8px; padding: 4px;
        }}
        QMenu::item {{ padding: 5px 22px 5px 12px; border-radius: 4px; font-size: 17px; }}
        QMenu::item:selected {{ background-color: {PRIMARY}; color: white; }}
        QMenu::separator {{ height: 1px; background-color: {BORDER}; margin: 3px 6px; }}
    """
    _BTN_QSS = f"""
        QPushButton {{
            background-color: transparent; color: {TEXT2};
            border-style: none; padding: 0px 12px; font-size: 17px;
        }}
        QPushButton:hover {{ background-color: {PANEL2}; }}
        QPushButton::menu-indicator {{ image: none; }}
    """

    def __init__(self, current_page: str = "calc", parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._current = current_page
        self.setFixedHeight(28)
        self.setStyleSheet(
            f"QFrame {{" f"background-color: {BG}; border-bottom: 1px solid {BORDER};" f"}}"
        )
        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 0, 6, 0)
        layout.setSpacing(0)

        for group_id, group in PAGE_GROUPS.items():
            btn = QPushButton(group["label"] + "  ▾")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setFixedHeight(28)
            btn.setStyleSheet(self._BTN_QSS)

            menu = QMenu(btn)
            menu.setStyleSheet(self._MENU_QSS)

            for page_id in group["pages"]:
                meta = PAGE_META[page_id]
                act = _action(meta['label'], self)
                if meta.get('icon') in icons.available():
                    act.setIcon(icons.icon(meta['icon'], TEXT2, 16))
                act.triggered.connect(
                    lambda checked, pid=page_id: self.page_changed.emit(pid)
                )
                menu.addAction(act)

            btn.setMenu(menu)
            layout.addWidget(btn)

        layout.addStretch()

        self._active_lbl = QLabel()
        self._active_lbl.setStyleSheet(
            f"color: {ACCENT}; font-size: 16px; font-weight: 700; "
            f"letter-spacing: .5px; padding-right: 8px;"
        )
        self.set_active_page(current_page)
        layout.addWidget(self._active_lbl)

    def set_active_page(self, page_id: str) -> None:
        self._current = page_id
        meta = PAGE_META.get(page_id, {})
        self._active_lbl.setText(meta.get('label', page_id))


# ── TopNav ────────────────────────────────────────────────────────────────
class TopNav(QFrame):
    """76 px page-level bar — app dropdown + tab pills + KPI chips."""

    tab_changed = Signal(str)
    new_project_requested = Signal()
    open_design_requested = Signal()
    save_design_requested = Signal()
    save_design_as_requested = Signal()
    about_requested = Signal()
    shortcuts_requested = Signal()

    _MENU_QSS = f"""
        QMenu {{
            background-color: {PANEL2}; color: {TEXT2};
            border: 1px solid {BORDER}; border-radius: 8px; padding: 4px;
        }}
        QMenu::item {{ padding: 6px 24px 6px 14px; border-radius: 5px; font-size: 17px; }}
        QMenu::item:selected {{ background-color: {PRIMARY}; color: white; }}
        QMenu::separator {{ height: 1px; background-color: {BORDER}; margin: 4px 8px; }}
    """

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setFixedHeight(76)
        self.setStyleSheet(
            f"QFrame {{" f"background-color: {PANEL}; border-bottom: 1px solid {BORDER};" f"}}"
        )
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(2)

        # App dropdown
        app_btn = QPushButton("Screw Conveyor  ▾")
        app_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        app_btn.setFixedHeight(TAB_PILL_HEIGHT)
        app_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: transparent; color: {TEXT2};
                border-style: none; border-radius: {TAB_PILL_RADIUS}px;
                padding: 0px 16px; font-size: 17px; font-weight: 600;
            }}
            QPushButton:hover {{ background-color: {PANEL2}; }}
            QPushButton::menu-indicator {{ image: none; }}
        """)

        app_menu = QMenu(app_btn)
        app_menu.setStyleSheet(self._MENU_QSS)

        # Maximize toggle — needs instance reference so store it
        self._act_maximize = _action("Maximize", self, slot=self._toggle_maximize)

        app_menu.addAction(
            _action("Minimize", self, slot=lambda: self.window().showMinimized())
        )
        app_menu.addAction(self._act_maximize)
        app_menu.addSeparator()
        app_menu.addAction(
            _action("New Project…", self, shortcut="Ctrl+N",
                    slot=self.new_project_requested.emit)
        )
        app_menu.addAction(
            _action("Open Design…", self, shortcut="Ctrl+O",
                    slot=self.open_design_requested.emit)
        )
        app_menu.addAction(
            _action("Save Design", self, shortcut="Ctrl+S",
                    slot=self.save_design_requested.emit)
        )
        app_menu.addAction(
            _action("Save Design As…", self, shortcut="Ctrl+Shift+S",
                    slot=self.save_design_as_requested.emit)
        )
        app_menu.addSeparator()
        app_menu.addAction(
            _action("Keyboard Shortcuts", self, shortcut="F1",
                    slot=self.shortcuts_requested.emit)
        )
        app_menu.addAction(
            _action("About VECTRIX™", self, slot=self.about_requested.emit)
        )
        app_menu.addSeparator()
        app_menu.addAction(
            _action("Exit", self, shortcut="Ctrl+Q",
                    slot=lambda: self.window().close())
        )
        app_btn.setMenu(app_menu)
        layout.addWidget(app_btn)

        # Separator
        sep = QFrame()
        sep.setFixedWidth(1)
        sep.setStyleSheet(f"background-color: {BORDER};")
        layout.addWidget(sep)

        # Tab pills — populated per-module by set_tabs(). Previously this
        # loop ran over CALC_TABS at construction, hardwiring the conveyor
        # calculator's seven tabs into the chrome for every module.
        self._tab_row = QHBoxLayout()
        self._tab_row.setSpacing(2)
        self._tab_row.setContentsMargins(0, 0, 0, 0)
        self.tab_buttons: dict[str, NavTabButton] = {}
        self._tab_labels: dict[str, str] = {}
        layout.addLayout(self._tab_row)

        layout.addStretch()

        # KPI chips
        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(10)
        self.kpi_chips: dict[str, KpiChip] = {}
        for label, unit in (("Q", "t/h"), ("P", "kW"), ("η", "%")):
            chip = KpiChip(label, unit)
            kpi_row.addWidget(chip)
            self.kpi_chips[label] = chip
        layout.addLayout(kpi_row)

    # ── public update slots ───────────────────────────────────────────────
    def update_kpis(self, results: dict) -> None:
        r = results or {}

        qt = r.get("Qt")
        if qt is not None:
            cap_ok = r.get("cap_ok")
            col = SUCCESS if cap_ok else (DANGER if cap_ok is False else TEXT3)
            self.kpi_chips["Q"].set_value(f"{qt:.1f}", col)

        pt = r.get("Pt")
        if pt is not None:
            self.kpi_chips["P"].set_value(f"{pt:.2f}", WARNING)

        score = r.get("eff_score")
        if score is not None:
            col = SUCCESS if score >= 70 else (WARNING if score >= 45 else DANGER)
            self.kpi_chips["η"].set_value(str(int(score)), col)

    def set_tabs(self, tabs, active: str | None = None) -> None:
        """
        Replace the tab strip with the active module's tabs.

        `tabs` is a sequence of modules.base.TabSpec. An empty sequence
        clears the strip entirely, which is what a module with no tabs
        (Mixer, the stubs) wants — previously they inherited the conveyor's
        Results / Optimizer / Checks / … pills, which did nothing when
        clicked because the tab handler was guarded on page == "calc".
        """
        while self._tab_row.count():
            item = self._tab_row.takeAt(0)
            # takeAt() is typed Optional[QLayoutItem]. count() > 0 makes None
            # unreachable in practice, but the guard keeps the static type
            # honest rather than suppressing the diagnostic.
            if item is None:
                break
            w = item.widget()
            if w is not None:
                w.deleteLater()
        self.tab_buttons.clear()
        self._tab_labels.clear()

        for spec in tabs:
            btn = NavTabButton(spec.label)
            btn.clicked.connect(
                lambda checked, tid=spec.tab_id: self._select_tab(tid)
            )
            self._tab_row.addWidget(btn)
            self.tab_buttons[spec.tab_id] = btn
            self._tab_labels[spec.tab_id] = spec.label

        target = active if active in self.tab_buttons else (
            next(iter(self.tab_buttons), None)
        )
        if target:
            self.tab_buttons[target].setChecked(True)

    def clear_kpis(self) -> None:
        """Blank the chips — called on every module change so one module's
        numbers never linger under another module's name."""
        for chip in self.kpi_chips.values():
            chip.set_value("—", TEXT3)

    def update_fail_badge(self, n_fail: int) -> None:
        btn = self.tab_buttons.get("checks")
        if btn is None:
            return          # active module has no Checks tab
        base = self._tab_labels.get("checks", "Checks")
        btn.setText(f"{base}  ·{n_fail}" if n_fail > 0 else base)
        btn._apply_style()

    # ── internals ─────────────────────────────────────────────────────────
    def _select_tab(self, tab_id: str) -> None:
        for tid, btn in self.tab_buttons.items():
            btn.setChecked(tid == tab_id)
        self.tab_changed.emit(tab_id)

    def _toggle_maximize(self) -> None:
        win = self.window()
        if win.isMaximized():
            win.showNormal()
            self._act_maximize.setText("Maximize")
        else:
            win.showMaximized()
            self._act_maximize.setText("Restore")