"""
modules/conveyor/workspace.py — Screw Conveyor calculator workspace
═══════════════════════════════════════════════════════════════════════════
The conveyor calculator as a ModuleWorkspace, owning its own four-column
body rather than being the shape the application shell is built around.

What moved here, and why it matters
───────────────────────────────────
Until step 4 these four columns lived directly in ShellWindow:

    col1  200 px  equipment / project tree
    col2  280 px  InputSidebarPanel — all EngineInput fields
    col3  flex    calc tab stack (Results / Optimizer / Axial / …)
    col4  260 px  StatusPanel — design health

Only col3 swapped when the user changed module. Columns 1, 2 and 4 stayed
mounted no matter what, so every other module rendered inside the
conveyor's frame — the Screw Mixer displayed the conveyor's CEMA input
sidebar and design-health column alongside its own input rail. Two input
sidebars, one of them belonging to a different machine.

Moving them here fixes that by construction: they are conveyor widgets in
the conveyor package, mounted only while the conveyor is the active
workspace. The shell no longer has a column layout at all.

Also moved off the shell, for the same reason — they are conveyor
behaviour, not application behaviour:

    run_calculation()      fetch_design + fetch_calculate_multi routing
    _maybe_fetch_axial()   lazy axial-profile fetch with payload-signature cache
    _fetch_axial()         axial fetch + error surface
    _on_sidebar_calculate  sidebar → recalc
    _on_optimizer_apply    optimizer candidate → sidebar → recalc
    _swap_col3_header()    col3 header + fail/warn badges

The `if self._current_page == "calc"` guards that wrapped most of
run_calculation() are all gone. They existed only because the conveyor's
result distribution ran inside a shell shared with every other module.
Here there is nothing else to guard against.

Physics note: nothing in this file computes engineering values. It routes
payloads to the backend and distributes results to panels.
"""

from __future__ import annotations

from typing import Optional, Sequence

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QSplitter, QStackedWidget,
)
from PySide6.QtCore import Qt

from core.theme import BG, BORDER, PRIMARY, CALC_TABS, DEFAULT_PAYLOAD
from core.widgets import ColHeader, Placeholder, fail_warn_badges
from core.api_client import (
    fetch_design, fetch_calculate_multi, fetch_axial_profile, fetch_sensitivity,
)
from modules.base import ModuleWorkspace, ModuleMeta, TabSpec

from .sidebar import InputSidebarPanel
from .results_panel import ResultsPanel
from .axial_panel import AxialProfilePanel
from .status_panel import StatusPanel
from .optimizer_panel import AutoOptimizerPanel
from .equipment_tree import EquipmentTree
from .stub_shaft_panel import StubShaftPanel
from .drive_panel import DrivePanel
from .bom_panel import BomPanel
from .sensitivity_panel import SensitivityPanel
from .review_panel import ReviewPanel
from .detail_panels import (
    ChecksPanel, WearPanel, StructuralPanel, MaterialsPanel,
)


_CALC_TAB_INDEX = {t["id"]: i for i, t in enumerate(CALC_TABS)}
_CALC_TAB_LABELS = {t["id"]: t["label"] for t in CALC_TABS}


class ConveyorWorkspace(ModuleWorkspace):

    page_id = "calc"
    meta = ModuleMeta(
        label="Screw Conveyor",
        icon="screw",
        subtitle="CEMA 7th Ed. · slip-corrected capacity · axial power decomposition",
        group="conveyor",
    )

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._current_tab = "design"
        self._last_results: dict = {}
        self._last_payload = dict(DEFAULT_PAYLOAD)
        self._axial_loaded_for: Optional[str] = None
        self._combos_loaded = False

        self.setStyleSheet(f"background-color: {BG};")

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self._build_columns()

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setStyleSheet(f"""
            QSplitter::handle {{ background-color: {BORDER}; }}
            QSplitter::handle:hover {{ background-color: {PRIMARY}; }}
        """)
        splitter.setHandleWidth(2)
        for col in (self._col1, self._col2, self._col3, self._col4):
            splitter.addWidget(col)
        splitter.setSizes([200, 280, 720, 260])
        for i, stretch in enumerate((0, 0, 1, 0)):
            splitter.setStretchFactor(i, stretch)
        self._splitter = splitter
        root.addWidget(splitter)

    # ── column construction ───────────────────────────────────────────────

    def _build_columns(self) -> None:
        # col1 — equipment tree (still a placeholder; unchanged by this step)
        self._col1 = QWidget()
        c1 = QVBoxLayout(self._col1)
        c1.setContentsMargins(0, 0, 0, 0)
        c1.setSpacing(0)
        c1.addWidget(ColHeader("Equipment", "SC-001"))
        self._equipment = EquipmentTree()
        c1.addWidget(self._equipment)

        # col2 — input sidebar
        self._col2 = QWidget()
        c2 = QVBoxLayout(self._col2)
        c2.setContentsMargins(0, 0, 0, 0)
        c2.setSpacing(0)
        c2.addWidget(ColHeader("Parameters", "CEMA 7th Ed."))
        self._sidebar = InputSidebarPanel()
        self._sidebar.calculate.connect(self._on_sidebar_calculate)
        self._sidebar.copy_design_requested.connect(self._on_copy_design)
        c2.addWidget(self._sidebar)

        # col3 — tab stack
        self._col3 = QWidget()
        self._c3l = QVBoxLayout(self._col3)
        self._c3l.setContentsMargins(0, 0, 0, 0)
        self._c3l.setSpacing(0)
        self._col3_header = ColHeader("Results")
        self._c3l.addWidget(self._col3_header)

        self._tab_stack = QStackedWidget()
        self._results_panel: Optional[ResultsPanel] = None
        self._axial_panel: Optional[AxialProfilePanel] = None
        self._optimizer_panel: Optional[AutoOptimizerPanel] = None
        self._checks_panel: Optional[ChecksPanel] = None
        self._wear_panel: Optional[WearPanel] = None
        self._structural_panel: Optional[StructuralPanel] = None
        self._materials_panel: Optional[MaterialsPanel] = None
        self._stub_panel: Optional[StubShaftPanel] = None
        self._drive_panel: Optional[DrivePanel] = None
        self._bom_panel: Optional[BomPanel] = None
        self._sensitivity_panel: Optional[SensitivityPanel] = None
        self._sensitivity_loaded_for: Optional[str] = None
        self._review_panel: Optional[ReviewPanel] = None

        for t in CALC_TABS:
            if t["id"] == "design":
                self._results_panel = ResultsPanel(
                    get_base_payload=self._sidebar.get_payload,
                )
                self._tab_stack.addWidget(self._results_panel)
            elif t["id"] == "axial":
                self._axial_panel = AxialProfilePanel()
                self._axial_panel.refresh_requested.connect(self._on_axial_refresh)
                self._tab_stack.addWidget(self._axial_panel)
            elif t["id"] == "optimizer":
                self._optimizer_panel = AutoOptimizerPanel(
                    get_base_payload=self._sidebar.get_payload,
                    apply_overrides=self._on_optimizer_apply,
                )
                self._tab_stack.addWidget(self._optimizer_panel)
            elif t["id"] == "checks":
                checks = ChecksPanel()
                self._checks_panel = checks
                self._tab_stack.addWidget(checks)
            elif t["id"] == "sensitivity":
                sens = SensitivityPanel()
                self._sensitivity_panel = sens
                self._tab_stack.addWidget(sens)
            elif t["id"] == "wear":
                wear = WearPanel()
                self._wear_panel = wear
                self._tab_stack.addWidget(wear)
            elif t["id"] == "structural":
                structural = StructuralPanel()
                self._structural_panel = structural
                self._tab_stack.addWidget(structural)
            elif t["id"] == "stub":
                stub = StubShaftPanel()
                self._stub_panel = stub
                stub.journal_changed.connect(self._on_stub_journal)
                self._tab_stack.addWidget(stub)
            elif t["id"] == "drive":
                drive = DrivePanel()
                self._drive_panel = drive
                self._tab_stack.addWidget(drive)
            elif t["id"] == "components":
                bom = BomPanel()
                self._bom_panel = bom
                self._tab_stack.addWidget(bom)
            elif t["id"] == "review":
                review = ReviewPanel()
                self._review_panel = review
                review.internal_report_requested.connect(
                    lambda: self._generate_report("internal"))
                review.external_report_requested.connect(
                    lambda: self._generate_report("external"))
                self._tab_stack.addWidget(review)
            elif t["id"] == "materials":
                materials = MaterialsPanel()
                self._materials_panel = materials
                self._tab_stack.addWidget(materials)
            else:
                self._tab_stack.addWidget(Placeholder(
                    t["label"], f"CalcPage › {t['label']} — next session",
                ))
        self._c3l.addWidget(self._tab_stack)

        # col4 — design health
        self._col4 = QWidget()
        c4 = QVBoxLayout(self._col4)
        c4.setContentsMargins(0, 0, 0, 0)
        c4.setSpacing(0)
        self._status_panel = StatusPanel()
        c4.addWidget(self._status_panel)

    # ── ModuleWorkspace contract ──────────────────────────────────────────

    def tabs(self) -> Sequence[TabSpec]:
        return tuple(
            TabSpec(
                tab_id=t["id"],
                label=(f"{t['label']}  ·{t['badge']}" if t.get("badge")
                       else t["label"]),
            )
            for t in CALC_TABS
        )

    def on_tab_changed(self, tab_id: str) -> None:
        self._current_tab = tab_id
        self._tab_stack.setCurrentIndex(_CALC_TAB_INDEX.get(tab_id, 0))
        if tab_id == "axial":
            self._maybe_fetch_axial()
        elif tab_id == "sensitivity":
            self._maybe_fetch_sensitivity()
        self._update_header(tab_id)

    def on_activate(self) -> None:
        """
        Populate combos and fire the first calculation the first time this
        workspace is shown, not at application start. Previously this ran
        from the shell's backend health check, which meant the conveyor
        always paid that cost even if the user went straight to the Mixer.
        """
        if not self._combos_loaded:
            self._sidebar.load_combos()
            self._combos_loaded = True
            self.run_calculation(self._last_payload)
        else:
            # Re-publish cached headline numbers so the chips repopulate
            # after the shell blanked them on page change.
            self._publish_kpis(self._last_results)

    # ── slots ─────────────────────────────────────────────────────────────

    def _on_sidebar_calculate(self, payload: dict) -> None:
        self._last_payload = payload
        self.run_calculation(payload)

    def _on_optimizer_apply(self, overrides: dict) -> None:
        """
        Apply a swept candidate. set_payload is a partial update — it only
        touches keys present in the dict — then the recalculation runs on
        the full merged sidebar state, not on the overrides alone.
        """
        self._sidebar.set_payload(overrides)
        self.run_calculation(self._sidebar.get_payload())

    # ── calculation ───────────────────────────────────────────────────────

    def _on_stub_journal(self, mm: float) -> None:
        """Designer stepped the stub-shaft journal Ø — re-run with the override
        (a smaller journal lets a smaller bearing fit the seat)."""
        base = dict(self._last_payload or self._sidebar.get_payload())
        base["stub_journal_mm"] = float(mm)
        self.run_calculation(base)

    def run_calculation(self, payload: Optional[dict] = None) -> None:
        if payload is None:
            payload = self._last_payload
        self._last_payload = payload

        results = fetch_design(payload)
        if results.get("error"):
            print(f"[Backend error] {results.get('message')}")
            return

        self._last_results = results
        self._publish_kpis(results)

        # Standards Comparison — eager fetch on every calculate, matching
        # CalcPage.tsx useQuery(enabled:!!R, staleTime:0). One extra call,
        # but the backend computes all three standards in a single request
        # and the 400 ms sidebar debounce limits how often it fires.
        if self._results_panel is not None:
            multi = fetch_calculate_multi(payload)
            if multi.get("error"):
                # Non-fatal: the Standards tab keeps its previous cache.
                self._results_panel.set_data(results)
            else:
                self._results_panel.set_data(results, multi)

        self._status_panel.set_data(results, payload)
        self._equipment.set_data(results, payload)
        if self._stub_panel is not None:
            self._stub_panel.set_data(results, payload)
        if self._drive_panel is not None:
            self._drive_panel.set_data(results, payload)
        if self._bom_panel is not None:
            self._bom_panel.set_data(results, payload)
        if self._review_panel is not None:
            self._review_panel.set_data(results, payload)

        # Detail tabs read the same design result. Stash D so the structural
        # panel can compute the .tsx's recommended-bearing string, which is a
        # function of the input diameter rather than any engine output.
        results["_D_display"] = payload.get("D")
        results["_sallow_display"] = payload.get("sallow", 40)
        if self._checks_panel is not None:
            self._checks_panel.set_data(results)
        if self._wear_panel is not None:
            self._wear_panel.set_data(results)
        if self._structural_panel is not None:
            self._structural_panel.set_data(results)
        if self._materials_panel is not None:
            self._materials_panel.set_data(results)

        # Shaft deflection profile needs the main design result; cheap to
        # feed every calculate whether or not that tab is visible.
        if self._axial_panel is not None:
            self._axial_panel.set_main_result(results)

        if self._current_tab == "design":
            self._update_header("design")

        # New payload invalidates any loaded axial profile. Don't refetch
        # here — that would fire a network call on every debounced
        # keystroke. The next visit to the Axial tab fetches fresh.
        self._axial_loaded_for = None
        self._sensitivity_loaded_for = None

    def _publish_kpis(self, results: dict) -> None:
        if not results:
            return
        self.kpis_changed.emit({
            "Qt":        results.get("cap", {}).get("Qt"),
            "cap_ok":    results.get("cap", {}).get("ok"),
            "Pt":        results.get("pwr", {}).get("Pt"),
            "eff_score": results.get("eff", {}).get("score"),
        })
        self.fail_count_changed.emit(
            len(results.get("warns", {}).get("crit", []))
        )

    # ── axial profile (lazy) ──────────────────────────────────────────────

    def _maybe_fetch_axial(self) -> None:
        if str(self._last_payload) == self._axial_loaded_for:
            return
        self._fetch_axial(
            self._axial_panel.segments_value() if self._axial_panel else 60
        )

    def _on_axial_refresh(self, segments: int) -> None:
        self._fetch_axial(segments)

    def _fetch_axial(self, segments: int) -> None:
        if self._axial_panel is None:
            return
        self._axial_panel.set_loading()
        response = fetch_axial_profile({
            "inp": self._last_payload,
            "segments": segments,
        })
        if response.get("error"):
            self._axial_panel.set_error(response.get("message", "Unknown error"))
            return
        self._axial_panel.set_data(response)
        self._axial_loaded_for = str(self._last_payload)

    # ── sensitivity sweeps (lazy) ──────────────────────────────────────────

    def _maybe_fetch_sensitivity(self) -> None:
        if self._sensitivity_panel is None:
            return
        if str(self._last_payload) == self._sensitivity_loaded_for:
            return
        self._sensitivity_panel.set_loading()
        response = fetch_sensitivity(self._last_payload)
        if response.get("error"):
            self._sensitivity_panel.set_error(
                response.get("message", "Unknown error"))
            return
        self._sensitivity_panel.set_data(response)
        self._sensitivity_loaded_for = str(self._last_payload)

    # ── col3 header ───────────────────────────────────────────────────────

    def _update_header(self, tab_id: Optional[str]) -> None:
        if tab_id is None:
            return
        label = _CALC_TAB_LABELS.get(tab_id, "Results")
        action = None
        if tab_id == "design":
            warns = (self._last_results or {}).get("warns", {})
            action = fail_warn_badges(
                len(warns.get("crit", [])), len(warns.get("adv", [])),
            )
        new_header = ColHeader(label, action=action)
        self._c3l.replaceWidget(self._col3_header, new_header)
        self._col3_header.deleteLater()
        self._col3_header = new_header

    # ── equipment tree ────────────────────────────────────────────────────

    def _on_copy_design(self) -> None:
        """Put a full design snapshot (inputs + results) on the clipboard."""
        from PySide6.QtWidgets import QApplication
        from .design_export import to_json
        payload = self._sidebar.get_payload()
        text = to_json(payload, self._last_results or {})
        clip = QApplication.clipboard()
        if clip is not None:
            clip.setText(text)

    # ── cross-module exchange ─────────────────────────────────────────────

    def export_payload(self) -> dict:
        """Current sidebar inputs, for a peer module to read.

        Reads the sidebar live rather than returning _last_payload, so a
        peer sees what is on screen now, not what was last calculated.
        """
        return self._sidebar.get_payload()

    def receive_payload(self, payload: dict) -> None:
        """Load a design handed over by another module and recalculate.

        set_payload is a partial update — only keys present are touched —
        so the Family Designer sending D/N/P/L/mat/ang/surge leaves every
        other conveyor input (bearing, gearbox, wear allowance) intact.
        Matches applyDesign() in FamilyPage.tsx, which spreads into the
        shared store rather than replacing it.
        """
        self._sidebar.set_payload(payload)
        self.run_calculation(self._sidebar.get_payload())

    def reset_inputs(self) -> None:
        """Reset the sidebar to the default payload (used by New Project)."""
        self._sidebar.set_payload(dict(DEFAULT_PAYLOAD))
        self.run_calculation(self._sidebar.get_payload())

    # ── accessors used by the shell ───────────────────────────────────────

    def current_payload(self) -> dict:
        return self._last_payload

    def current_results(self) -> dict:
        return self._last_results

    def report_context(self) -> Optional[dict]:
        """Inputs + results for the PDF report. None until a calc has run."""
        if not self._last_results:
            return None
        return {"payload": self._sidebar.get_payload(),
                "results": self._last_results}

    def _generate_report(self, scope: str) -> None:
        """Build the internal or external PDF report for the current design.

        Internal pulls in the sensitivity sweeps and the design-review record;
        external is the IP-safe deliverable (spec + compliance only).
        """
        from PySide6.QtWidgets import QFileDialog
        from core.message import info, error
        if not self._last_results:
            info(self, "Report",
                 "Run a calculation first — there's no design to report yet.")
            return
        payload = self._sidebar.get_payload()
        results = self._last_results
        review = (self._review_panel.get_review()
                  if (scope == "internal" and self._review_panel is not None) else None)
        sensitivity = None
        if scope == "internal":
            resp = fetch_sensitivity(payload)
            if not resp.get("error"):
                sensitivity = resp

        # Default filename: model number + scope.
        default_name = f"ScrewConveyor_{scope}.pdf"
        try:
            from .model_number import generate_model_number
            mn = generate_model_number(results).full_string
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
            from .report import build_report
            build_report(payload, results, path, scope=scope,
                         review=review, sensitivity=sensitivity)
        except Exception as exc:  # pragma: no cover
            error(self, "Report", "Could not generate the report.", str(exc))
            return
        self._open_report(path)

    @staticmethod
    def _open_report(path: str) -> None:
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