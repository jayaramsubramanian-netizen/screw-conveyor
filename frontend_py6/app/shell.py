"""
app/shell.py — the application shell
═══════════════════════════════════════════════════════════════════════════
Renders chrome (title bar, menu bar, nav strip) and hosts exactly one
ModuleWorkspace beneath it. It has no column layout, no calculation logic,
and no knowledge of any specific module.

What changed in step 4
──────────────────────
The previous ShellWindow *was* the Screw Conveyor calculator. It owned a
four-column splitter in which col1 (equipment tree), col2 (the CEMA input
sidebar) and col4 (design health) were mounted permanently, and only col3
swapped between modules. Every non-conveyor module therefore rendered
inside the conveyor's frame, showing the conveyor's input sidebar next to
its own — two input rails, one belonging to a different machine.

Those columns now live in modules/conveyor/workspace.py, mounted only
while the conveyor is active. The shell swaps whole workspaces.

Deleted along with the old layout, because each existed only to work
around the conveyor being privileged:

    PROCESS_PAGES           the six-id set used to choose an endpoint —
                            each workspace now routes its own backend call
    CALC_TAB_INDEX/_LABELS   moved into the conveyor workspace
    _show_page()             the calc/not-calc branch
    _update_col3_header()    col3 is conveyor-internal now
    _swap_col3_header()      "
    run_calculation()        conveyor behaviour, not application behaviour
    _maybe_fetch_axial()     "
    _fetch_axial()           "
    _on_axial_refresh()      "
    _on_sidebar_calculate()  "
    _on_optimizer_apply()    "
    _fail_warn()             "

What the shell still owns: window chrome, the workspace stack, backend
health checking, and forwarding nav events to the active workspace.
"""

from __future__ import annotations

from typing import Optional

from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QStackedWidget,
)
from PySide6.QtCore import QThread, QObject, Signal
from PySide6.QtGui import QShortcut, QKeySequence

from core.theme import BG
from core.api_client import health_check
from core.app_meta import APP_NAME, PROJECT_EXT
from modules.base import ModuleWorkspace

from .chrome import AppTitleBar, PageMenuBar, TopNav
from .registry import MODULES, DEFAULT_MODULE, by_id
from .project_io import (
    ProjectMeta, save_project_file, load_project_file, ProjectError,
)
from .dialogs import ProjectInfoDialog, AboutDialog, ShortcutsDialog


class _HealthWorker(QObject):
    finished = Signal(bool)

    def run(self) -> None:
        self.finished.emit(health_check())


class ShellWindow(QMainWindow):

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("VECTRIX™ — Design Platform")
        self.resize(1440, 900)
        self.setStyleSheet(f"background-color: {BG};")

        self._active: Optional[ModuleWorkspace] = None
        self._active_id: Optional[str] = None

        # Current design-project document (local *.vxproj file).
        self._project_path: Optional[str] = None
        self._project_meta: ProjectMeta = ProjectMeta()

        self._build_chrome()
        self._build_workspaces()
        self._assemble()
        self._wire_shortcuts()
        self._show_module(DEFAULT_MODULE)
        self._check_backend()

    # ── chrome ────────────────────────────────────────────────────────────

    def _build_chrome(self) -> None:
        self.title_bar = AppTitleBar()
        self.menu_bar_w = PageMenuBar(current_page=DEFAULT_MODULE)
        self.top_nav = TopNav()

        self.title_bar.pdf_requested.connect(self._on_pdf_requested)
        self.title_bar.theme_toggle_requested.connect(self._on_theme_toggle)
        self.menu_bar_w.page_changed.connect(self._show_module)
        self.top_nav.tab_changed.connect(self._on_tab_changed)
        self.top_nav.new_project_requested.connect(self._on_new_project)
        self.top_nav.open_design_requested.connect(self._on_open_design)
        self.top_nav.save_design_requested.connect(self._on_save_design)
        self.top_nav.save_design_as_requested.connect(self._on_save_design_as)
        self.top_nav.about_requested.connect(self._on_about)
        self.top_nav.shortcuts_requested.connect(self._on_shortcuts)

    # ── workspaces ────────────────────────────────────────────────────────

    def _build_workspaces(self) -> None:
        """
        Instantiate every registered workspace up front and keep them in a
        QStackedWidget, so switching modules preserves each one's state
        (entered values, fetched results) instead of rebuilding it.

        by_id() raises on a duplicate page_id, so a registration mistake
        fails at startup rather than silently dropping a module from the
        menu.
        """
        by_id()          # validate before building
        self._stack = QStackedWidget()
        self._workspaces: dict[str, ModuleWorkspace] = {}

        for cls in MODULES:
            w = cls()
            w.kpis_changed.connect(self.top_nav.update_kpis)
            w.fail_count_changed.connect(self.top_nav.update_fail_badge)
            w.apply_requested.connect(self._on_apply_requested)
            w.set_peer_resolver(self._peer_payload)
            self._stack.addWidget(w)
            self._workspaces[cls.page_id] = w

    def _assemble(self) -> None:
        container = QWidget()
        outer = QVBoxLayout(container)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self.title_bar)
        outer.addWidget(self.menu_bar_w)
        outer.addWidget(self.top_nav)
        outer.addWidget(self._stack, 1)
        self.setCentralWidget(container)

    # ── module switching ──────────────────────────────────────────────────

    def _show_module(self, page_id: str) -> None:
        w = self._workspaces.get(page_id)
        if w is None or page_id == self._active_id:
            return

        if self._active is not None:
            self._active.on_deactivate()

        self._active = w
        self._active_id = page_id
        self._stack.setCurrentWidget(w)
        self.menu_bar_w.set_active_page(page_id)

        # Chrome reflects the incoming module, not the outgoing one.
        self.top_nav.clear_kpis()
        self.top_nav.set_tabs(w.tabs())
        self._update_title()

        w.on_activate()

    def _update_title(self) -> None:
        """Window title = product — module — project name (when named)."""
        label = self._active.meta.label if self._active is not None else ""
        name = self._project_meta.name.strip()
        proj = name if name else "Untitled"
        self.setWindowTitle(f"{APP_NAME} — {label} — {proj}")

    def _on_tab_changed(self, tab_id: str) -> None:
        if self._active is not None:
            self._active.on_tab_changed(tab_id)

    # ── cross-module exchange ─────────────────────────────────────────────

    def _peer_payload(self, page_id: str) -> dict:
        """Resolver handed to every workspace. Returns a peer's current
        inputs as plain data — never the widget — so modules stay decoupled."""
        w = self._workspaces.get(page_id)
        return w.export_payload() if w is not None else {}

    def _on_apply_requested(self, target_id: str, payload: dict) -> None:
        """Hand a design from one module to another and switch to it.

        The switch is deliberate: applying a design the user cannot see the
        effect of is a silent state change. FamilyPage.tsx gets this free
        because both pages read one store; here the move has to be explicit.
        """
        target = self._workspaces.get(target_id)
        if target is None:
            return
        target.receive_payload(payload)
        self._show_module(target_id)

    # ── keyboard shortcuts ────────────────────────────────────────────────

    def _wire_shortcuts(self) -> None:
        """Global shortcuts. Menu actions already own Ctrl+N/O/S/Q and F1 via
        their QActions; these add module-switch keys and the PDF export, and
        are documented 1:1 in ShortcutsDialog.SHORTCUTS."""
        def sc(seq: str, slot) -> None:
            s = QShortcut(QKeySequence(seq), self)
            s.activated.connect(slot)

        sc("Ctrl+P", self._on_pdf_requested)
        # Alt+1..5 jump to a module by group, matching the old React app.
        sc("Alt+1", lambda: self._show_module("calc"))
        sc("Alt+2", lambda: self._show_module("family"))
        sc("Alt+3", lambda: self._show_module(self._first_in_group("process")))
        sc("Alt+4", lambda: self._show_module("db"))
        sc("Alt+5", lambda: self._show_module("help"))

    def _first_in_group(self, group: str) -> str:
        """page_id of the first registered module in a chrome group."""
        for cls in MODULES:
            if getattr(cls.meta, "group", "") == group:
                return cls.page_id
        return self._active_id or DEFAULT_MODULE

    # ── project document (save / open / new) ──────────────────────────────

    def _on_new_project(self) -> None:
        from PySide6.QtWidgets import QMessageBox
        resp = QMessageBox.question(
            self, "New Project",
            "Start a new project?\n\nThis clears the current project details "
            "and resets the active module's inputs to defaults.",
            QMessageBox.StandardButton.Ok | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if resp != QMessageBox.StandardButton.Ok:
            return
        self._project_path = None
        self._project_meta = ProjectMeta()
        reset = getattr(self._active, "reset_inputs", None)
        if callable(reset):
            reset()
        self._update_title()

    def _on_open_design(self) -> None:
        from PySide6.QtWidgets import QFileDialog, QMessageBox
        path, _ = QFileDialog.getOpenFileName(
            self, "Open Design", "",
            f"VECTRIX project (*{PROJECT_EXT});;All files (*)")
        if not path:
            return
        try:
            doc = load_project_file(path)
        except ProjectError as exc:
            QMessageBox.critical(self, "Open Design", str(exc))
            return

        # Switch to the saved module if it isn't the active one.
        if doc.module and doc.module in self._workspaces and doc.module != self._active_id:
            self._show_module(doc.module)
        target = self._active
        if target is None:
            return
        try:
            target.receive_payload(doc.inputs)
        except Exception as exc:  # pragma: no cover - surfaced to the user
            QMessageBox.critical(
                self, "Open Design",
                f"The project opened but its inputs could not be applied:\n{exc}")
            return
        self._project_path = path
        self._project_meta = doc.meta
        self._update_title()

    def _on_save_design(self) -> None:
        """Save to the current file, or fall back to Save As when there is
        none yet (first save also captures the project details)."""
        if not self._project_path:
            self._on_save_design_as()
            return
        self._write_project(self._project_path)

    def _on_save_design_as(self) -> None:
        from PySide6.QtWidgets import QFileDialog, QMessageBox
        if self._active is None:
            return

        # Capture / confirm the project details first.
        dlg = ProjectInfoDialog(self._project_meta, self)
        if dlg.exec() != dlg.DialogCode.Accepted:
            return
        self._project_meta = dlg.get_meta()

        # Sensible default filename from job number, then project name, then module.
        stem = (self._project_meta.job_no or self._project_meta.name
                or self._active.meta.label or "design")
        stem = "".join(c if (c.isalnum() or c in " _-") else "_" for c in stem).strip()
        default_name = f"{stem or 'design'}{PROJECT_EXT}"
        start = self._project_path or default_name

        path, _ = QFileDialog.getSaveFileName(
            self, "Save Design As", start,
            f"VECTRIX project (*{PROJECT_EXT})")
        if not path:
            return
        if not path.lower().endswith(PROJECT_EXT):
            path += PROJECT_EXT
        if self._write_project(path):
            self._project_path = path
            self._update_title()

    def _write_project(self, path: str) -> bool:
        from PySide6.QtWidgets import QMessageBox
        if self._active is None:
            return False
        try:
            inputs = self._active.export_payload()
            save_project_file(
                path, module=self._active_id or "",
                module_label=self._active.meta.label,
                inputs=inputs, meta=self._project_meta)
        except Exception as exc:  # pragma: no cover - surfaced to the user
            QMessageBox.critical(self, "Save Design",
                                 f"Could not save the project:\n{exc}")
            return False
        return True

    def _on_about(self) -> None:
        AboutDialog(self).exec()

    def _on_shortcuts(self) -> None:
        ShortcutsDialog(self).exec()

    # ── backend health ────────────────────────────────────────────────────

    def _check_backend(self) -> None:
        self._health_thread = QThread()
        self._health_worker = _HealthWorker()
        self._health_worker.moveToThread(self._health_thread)
        self._health_thread.started.connect(self._health_worker.run)
        self._health_worker.finished.connect(self._on_health_result)
        self._health_worker.finished.connect(self._health_thread.quit)
        self._health_thread.start()

    def _on_health_result(self, online: bool) -> None:
        self.title_bar.set_backend_status(online)
        if online and self._active is not None:
            # Re-run activation now that the backend is known reachable.
            # on_activate() is idempotent by contract — the conveyor guards
            # on a _combos_loaded flag — so calling it twice is safe and
            # avoids a module doing network work before there is a backend.
            self._active.on_activate()

    def closeEvent(self, event) -> None:
        """
        Wait for the health probe before tearing down.

        Qt aborts the process if a QThread is destroyed while still running
        ("QThread: Destroyed while thread is still running"). The probe is a
        blocking HTTP call with a timeout, so closing the window during app
        start — or any time the backend is unreachable and the request is
        still waiting — would otherwise crash on exit rather than close.
        """
        thread = getattr(self, "_health_thread", None)
        if thread is not None and thread.isRunning():
            thread.quit()
            thread.wait(3000)
        super().closeEvent(event)

    # ── misc ──────────────────────────────────────────────────────────────

    def _on_theme_toggle(self) -> None:
        """Switch dark/light. Colours are baked at import, so persist the
        choice and relaunch — the app comes back in the new theme."""
        import os
        import sys
        from PySide6.QtWidgets import QMessageBox
        from core import theme

        new_mode = "light" if theme.current_mode() == "dark" else "dark"
        theme.save_mode(new_mode)

        resp = QMessageBox.question(
            self, "Switch theme",
            f"Switch to the {new_mode} theme?\n\nThe app will relaunch to apply it.",
            QMessageBox.StandardButton.Ok | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Ok,
        )
        if resp != QMessageBox.StandardButton.Ok:
            return
        # Relaunch this process so every widget rebuilds against the new palette.
        try:
            QApplication.quit()
            os.execv(sys.executable, self._relaunch_command())
        except Exception:
            # Fallback: ask the user to restart manually.
            QMessageBox.information(
                self, "Switch theme",
                f"Please restart the app to apply the {new_mode} theme.")

    @staticmethod
    def _relaunch_command() -> list[str]:
        """Rebuild the command that started this app, preserving how it was
        launched. A plain [exe] + sys.argv relaunch breaks a `python -m app.main`
        start: argv[0] is then main.py's path, so the child runs it as a loose
        script and `import app` fails. Detect the launch style instead."""
        import sys
        if getattr(sys, "frozen", False):
            # PyInstaller/py2exe bundle — argv[0] is the app exe itself.
            return [sys.executable] + sys.argv[1:]
        spec = getattr(sys.modules.get("__main__"), "__spec__", None)
        if spec is not None and spec.name:
            # Launched via `python -m <pkg.mod>` — re-run the same module.
            return [sys.executable, "-m", spec.name] + sys.argv[1:]
        # Launched as a script: `python path/to/main.py`.
        return [sys.executable] + sys.argv

    def _on_pdf_requested(self) -> None:
        """Generate the PDF design report for the active module and open it.

        Pulls inputs+results from the active workspace's report_context()
        (None for modules without a report, or before any calc has run), lets
        the user choose a destination, renders via report.py, then opens the
        file in the OS default viewer.
        """
        from PySide6.QtWidgets import QFileDialog, QMessageBox

        ctx = self._active.report_context() if self._active is not None else None
        if not ctx:
            QMessageBox.information(
                self, "PDF Report",
                "Run a calculation first — there's no design to report yet.")
            return

        # Ask which report to produce. Internal = full design record (calcs,
        # margins, sensitivity, review sign-off); External = IP-safe customer
        # submittal (finished spec + compliance only).
        box = QMessageBox(self)
        box.setWindowTitle("PDF Report")
        box.setText("Which report do you want to generate?")
        box.setInformativeText(
            "Internal — full design record: calculations, margins, sensitivity "
            "and the design-review sign-off.\n\n"
            "External — customer submittal: finished specification and compliance "
            "only, with methods and margins withheld.")
        internal_btn = box.addButton("Internal (full)", QMessageBox.AcceptRole)
        external_btn = box.addButton("External (customer)", QMessageBox.AcceptRole)
        box.addButton(QMessageBox.Cancel)
        box.exec()
        clicked = box.clickedButton()
        if clicked not in (internal_btn, external_btn):
            return
        scope = "internal" if clicked is internal_btn else "external"

        # Prefer the active workspace's own generator — it pulls in the design
        # review record and sensitivity sweeps for the internal scope.
        gen = getattr(self._active, "_generate_report", None)
        if callable(gen):
            gen(scope)
            return

        # Fallback for workspaces without a dedicated generator.
        default_name = f"ScrewConveyor_{scope}.pdf"
        try:
            from modules.conveyor.model_number import generate_model_number
            mn = generate_model_number(ctx["results"]).full_string
            if mn:
                default_name = f"{mn.replace('/', '-').replace(' ', '_')}_{scope}.pdf"
        except Exception:
            pass

        path, _ = QFileDialog.getSaveFileName(
            self, f"Save {scope.capitalize()} Report", default_name, "PDF files (*.pdf)")
        if not path:
            return
        if not path.lower().endswith(".pdf"):
            path += ".pdf"

        try:
            from modules.conveyor.report import build_report
            build_report(ctx["payload"], ctx["results"], path, scope=scope)
        except Exception as exc:  # pragma: no cover - surfaced to the user
            QMessageBox.critical(self, "PDF Report",
                                 f"Could not generate the report:\n{exc}")
            return

        self._open_file(path)

    @staticmethod
    def _open_file(path: str) -> None:
        """Open a file in the OS default application, cross-platform."""
        import os
        import subprocess
        import sys
        try:
            if sys.platform.startswith("win"):
                os.startfile(path)  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.Popen(["open", path])
            else:
                subprocess.Popen(["xdg-open", path])
        except Exception:
            pass