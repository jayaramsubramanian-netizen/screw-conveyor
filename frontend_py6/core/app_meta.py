"""
core/app_meta.py — single source of truth for app identity strings.
═══════════════════════════════════════════════════════════════════════════
Used by the About dialog, the project-file writer and anywhere else that
needs the product name or version. Keep this in step with the installer
(electron-builder.json) and the backend version when bumping a release.
"""

from __future__ import annotations

APP_NAME = "VECTRIX™"
APP_TAGLINE = "Screw Conveyor Calculator"
APP_VERSION = "2.5.0"
APP_VENDOR = "Jayveecons Group · AkshayVipra El-Mec"
APP_ENGINE = "VECTOMEC™ Engineering Intelligence"

# File-format identity for saved design/project files (*.vxproj).
PROJECT_FORMAT = "vectrix-project"
PROJECT_SCHEMA = 1
PROJECT_EXT = ".vxproj"
