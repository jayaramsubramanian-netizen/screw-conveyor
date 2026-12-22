"""
app/project_io.py — read/write VECTRIX design-project files (*.vxproj)
═══════════════════════════════════════════════════════════════════════════
A project file is a small, self-contained JSON document that captures one
module's inputs plus human project metadata (job number, client, designer,
revision, notes). It is deliberately a *local file*, not a server record:
this is a standalone desktop app, so a design travels as a file the user can
email, archive or drop in a job folder.

Only the inputs are stored — never the computed results. Results are a pure
function of the inputs and the engine, so they are recomputed on open; this
keeps project files tiny and guarantees they can never show stale numbers
against a newer engine.

Format (schema 1):
    {
      "format": "vectrix-project",
      "schema": 1,
      "app": "VECTRIX™",
      "app_version": "2.5.0",
      "saved_utc": "2026-12-21T19:30:00+00:00",
      "module": "conveyor",
      "module_label": "Screw Conveyor",
      "project": { name, client, job_no, designer, revision, notes },
      "inputs": { ... module payload ... }
    }
"""

from __future__ import annotations

import json
from dataclasses import dataclass, asdict, field
from datetime import datetime, timezone
from typing import Any, Optional

from core.app_meta import (
    APP_NAME, APP_VERSION, PROJECT_FORMAT, PROJECT_SCHEMA,
)


class ProjectError(Exception):
    """Raised when a file is not a readable VECTRIX project."""


@dataclass
class ProjectMeta:
    """Human-facing project information shown in the report header."""
    name: str = ""
    client: str = ""
    job_no: str = ""
    designer: str = ""
    revision: str = "0"
    notes: str = ""

    def is_empty(self) -> bool:
        return not any((self.name, self.client, self.job_no,
                        self.designer, self.notes))

    @classmethod
    def from_dict(cls, d: Optional[dict]) -> "ProjectMeta":
        d = d or {}
        return cls(
            name=str(d.get("name", "")),
            client=str(d.get("client", "")),
            job_no=str(d.get("job_no", "")),
            designer=str(d.get("designer", "")),
            revision=str(d.get("revision", "0")) or "0",
            notes=str(d.get("notes", "")),
        )


@dataclass
class ProjectDoc:
    """A fully parsed project file."""
    module: str
    module_label: str
    inputs: dict
    meta: ProjectMeta = field(default_factory=ProjectMeta)
    app_version: str = ""
    saved_utc: str = ""


def save_project_file(path: str, *, module: str, module_label: str,
                      inputs: dict, meta: ProjectMeta) -> None:
    """Write a project file. Raises OSError on a filesystem failure."""
    doc = {
        "format": PROJECT_FORMAT,
        "schema": PROJECT_SCHEMA,
        "app": APP_NAME,
        "app_version": APP_VERSION,
        "saved_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "module": module,
        "module_label": module_label,
        "project": asdict(meta),
        "inputs": inputs or {},
    }
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=2, ensure_ascii=False)


def load_project_file(path: str) -> ProjectDoc:
    """Parse a project file. Raises ProjectError if it is not one of ours."""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            raw: Any = json.load(fh)
    except (OSError, json.JSONDecodeError) as exc:
        raise ProjectError(f"Could not read the file:\n{exc}") from exc

    if not isinstance(raw, dict) or raw.get("format") != PROJECT_FORMAT:
        raise ProjectError(
            "This is not a VECTRIX project file (unexpected format).")

    schema = raw.get("schema")
    if not isinstance(schema, int) or schema > PROJECT_SCHEMA:
        raise ProjectError(
            f"This project was saved by a newer version of VECTRIX "
            f"(schema {schema}). Update the app to open it.")

    inputs = raw.get("inputs")
    if not isinstance(inputs, dict):
        raise ProjectError("The project file has no readable inputs.")

    return ProjectDoc(
        module=str(raw.get("module", "")),
        module_label=str(raw.get("module_label", "")),
        inputs=inputs,
        meta=ProjectMeta.from_dict(raw.get("project")),
        app_version=str(raw.get("app_version", "")),
        saved_utc=str(raw.get("saved_utc", "")),
    )
