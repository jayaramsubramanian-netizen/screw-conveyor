"""
theme.py — VECTRIX™ design system (dark / light)
═══════════════════════════════════════════════════════════════════════════
Single source of truth for colour, type and layout tokens.

Colours are served from the ACTIVE palette (dark or light) through the module,
so `from core.theme import BG` and `theme.BG` both return the current value.
Because `from … import BG` binds once at import time, a live theme switch is
applied by persisting the choice and relaunching (see app.shell); on the next
start every widget reads the new palette. Non-colour tokens (type scale, fonts,
layout, page metadata) are ordinary module constants.

Professional palette — clear, legible status colours (no washed-out muted
greys, no saturated 'terminal' text). Inspired by modern engineering tools.
"""

from __future__ import annotations

import json
import os

# ══════════════════════════════════════════════════════════════════════════
# PALETTES
# ══════════════════════════════════════════════════════════════════════════
# Keys are the legacy constant names so every existing `{BG}` / `{ACCENT}`
# usage keeps working — they now resolve against whichever palette is active.

_DARK = {
    "BG":        "#0f141b",   # app background — deep slate (not navy-blue)
    "PANEL":     "#161c25",   # card / surface
    "PANEL2":    "#1d2530",   # raised surface / row stripe
    "BORDER":    "#2a3340",   # hairline
    "TEXT":      "#e6edf3",   # primary text — crisp, high contrast
    "TEXT2":     "#aab6c4",   # secondary text — still fully legible
    "TEXT3":     "#6b7785",   # non-text: hairlines, disabled, gridlines
    "MUTED":     "#6b7785",
    "NONE_C":    "#6b7785",
    "PRIMARY":   "#4c8dff",   # primary action / info — clear blue
    "SUCCESS":   "#2fb24a",   # pass — clean green
    "WARNING":   "#e0a52e",   # advisory — amber
    "DANGER":    "#f0545a",   # fail — clear red (not garish)
    "ACCENT":    "#f0a830",   # brand amber — one accent per container
    "PROCESS_ACCENT": "#d14b63",  # process modules — refined crimson
    "PURPLE":    "#a371f7",
    "TEAL":      "#2dd4bf",
    "BRAND_RED": "#c0392f",
}

_LIGHT = {
    "BG":        "#f4f6f9",
    "PANEL":     "#ffffff",
    "PANEL2":    "#eef1f5",
    "BORDER":    "#d4dbe3",
    "TEXT":      "#1b2430",
    "TEXT2":     "#4a5663",
    "TEXT3":     "#8793a1",
    "MUTED":     "#8793a1",
    "NONE_C":    "#8793a1",
    "PRIMARY":   "#1766d6",
    "SUCCESS":   "#17833f",
    "WARNING":   "#9a6a00",
    "DANGER":    "#d12d33",
    "ACCENT":    "#b5730a",
    "PROCESS_ACCENT": "#b23350",
    "PURPLE":    "#7a3fd6",
    "TEAL":      "#0f7d72",
    "BRAND_RED": "#b5362f",
}

_PALETTES = {"dark": _DARK, "light": _LIGHT}
_COLOR_KEYS = set(_DARK)

# Persisted UI preference — read at import so every `from theme import BG`
# below picks up the saved palette. A live switch saves the choice and relaunches.
_SETTINGS_PATH = os.path.join(os.path.expanduser("~"), ".vectrix", "ui.json")


def _load_mode() -> str:
    try:
        with open(_SETTINGS_PATH, "r", encoding="utf-8") as f:
            m = json.load(f).get("mode", "dark")
            return m if m in _PALETTES else "dark"
    except Exception:
        return "dark"


def save_mode(mode: str) -> None:
    """Persist the preferred mode (used by the toggle before relaunch)."""
    try:
        os.makedirs(os.path.dirname(_SETTINGS_PATH), exist_ok=True)
        with open(_SETTINGS_PATH, "w", encoding="utf-8") as f:
            json.dump({"mode": mode}, f)
    except Exception:
        pass


# Active mode, loaded from the saved preference at import time.
MODE = _load_mode()


def set_mode(mode: str) -> None:
    """Set the active palette ('dark' | 'light') and persist it."""
    global MODE
    MODE = mode if mode in _PALETTES else "dark"
    save_mode(MODE)


def current_mode() -> str:
    return MODE


def palette() -> dict:
    return _PALETTES.get(MODE, _DARK)


def __getattr__(name: str):
    """Serve colour names from the active palette (PEP 562).

    Lets `from core.theme import BG` and `theme.BG` resolve to the current
    palette without a module-level global per colour.
    """
    if name in _COLOR_KEYS:
        return _PALETTES[MODE][name]
    if name == "STATUS_COLOR":
        p = _PALETTES[MODE]
        return {"ok": p["SUCCESS"], "warn": p["WARNING"],
                "fail": p["DANGER"], "none": p["NONE_C"]}
    raise AttributeError(f"module 'theme' has no attribute {name!r}")


def rgba(hex_color: str, alpha: float) -> str:
    """'rgba(r, g, b, a)' from '#rrggbb' + 0..1 alpha.

    Qt stylesheets do NOT reliably parse 8-digit '#rrggbbaa' hex (it misreads
    the bytes), so every translucent fill must use this helper.
    """
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    a = max(0.0, min(1.0, alpha))
    return f"rgba({r}, {g}, {b}, {a:.3f})"


# ══════════════════════════════════════════════════════════════════════════
# TYPOGRAPHY SCALE — 16 px floor (unchanged)
# ══════════════════════════════════════════════════════════════════════════
FONT_FAMILY      = "'Inter', 'Segoe UI', Arial, sans-serif"
FONT_FAMILY_MONO = "'JetBrains Mono', 'Consolas', monospace"

FS_CAPTION = 16
FS_BODY    = 16
FS_LABEL   = 17
FS_VALUE   = 18
FS_SUBHEAD = 18
FS_HEAD    = 20
FS_KPI     = 26
FS_TITLE   = 22

# ══════════════════════════════════════════════════════════════════════════
# Page metadata — icon values are ICON NAMES (see core.icons), not emoji.
# ══════════════════════════════════════════════════════════════════════════
PAGE_META = {
    "calc":      {"icon": "screw",      "label": "Screw Conveyor",  "group": "conveyor"},
    "family":    {"icon": "grid",       "label": "Family Designer", "group": "conveyor"},
    "feeder":    {"icon": "sliders",    "label": "Feeder / Doser",  "group": "conveyor"},
    "mixer":     {"icon": "swirl",      "label": "Screw Mixer",     "group": "process"},
    "dryer":     {"icon": "thermometer","label": "Screw Dryer",     "group": "process"},
    "cooler":    {"icon": "snowflake",  "label": "Screw Cooler",    "group": "process"},
    "separator": {"icon": "split",      "label": "Separator",       "group": "process"},
    "reactor":   {"icon": "flask",      "label": "Screw Reactor",   "group": "process"},
    "compactor": {"icon": "compress",   "label": "Compactor",       "group": "process"},
    "db":        {"icon": "database",   "label": "Material Database","group": "reference"},
    "help":      {"icon": "book",       "label": "User Manual",     "group": "reference"},
}

PAGE_GROUPS = {
    "conveyor":  {"label": "Conveyor",  "pages": ["calc", "family", "feeder"]},
    "process":   {"label": "Process",   "pages": ["mixer", "dryer", "cooler",
                                                   "separator", "reactor", "compactor"]},
    "reference": {"label": "Reference", "pages": ["db", "help"]},
}

# ── Calc page tab definitions ─────────────────────────────────────────────
CALC_TABS = [
    {"id": "design",     "label": "Results"},
    {"id": "optimizer",  "label": "Optimizer",  "badge": "AI"},
    {"id": "checks",     "label": "Checks",     "failBadge": True},
    {"id": "sensitivity","label": "Sensitivity"},
    {"id": "axial",      "label": "Axial Profile"},
    {"id": "wear",       "label": "Wear & Life"},
    {"id": "structural", "label": "Structural"},
    {"id": "stub",       "label": "Stub Shaft"},
    {"id": "drive",      "label": "Drive Train"},
    {"id": "components", "label": "BOM"},
    {"id": "materials",  "label": "Materials"},
    {"id": "review",     "label": "Review"},
]

# ── Default calculation payload sent on startup ───────────────────────────
DEFAULT_PAYLOAD = {
    "mat":        "Cement",
    "D":          0.3,
    "L":          10.0,
    "N":          60,
    "P":          0.3,
    "P_in":       0.15,
    "P_out":      0.3,
    "pct_in":     10,
    "pct_out":    10,
    "ang":        0,
    "cap":        30.0,
    "surge":      1.2,
    "type":       "screw",
    "shaft_mode": "auto",
    "sallow":     40,
    "ft":         0.006,
    "wa":         0.003,
    "bload":      5.0,
    "brg":        "UC210",
    "gbx":        "GB-20k",
    "hangers":    0,
    "temp_c":     20,
}

# ── Pill geometry ─────────────────────────────────────────────────────────
TAB_PILL_HEIGHT    = 34
TAB_PILL_RADIUS    = TAB_PILL_HEIGHT // 2
MODULE_PILL_HEIGHT = 30
MODULE_PILL_RADIUS = MODULE_PILL_HEIGHT // 2
