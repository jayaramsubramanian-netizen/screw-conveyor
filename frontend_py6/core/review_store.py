"""
core/review_store.py — design-review record persistence
═══════════════════════════════════════════════════════════════════════════
Design-review records (designer / checker / approver sign-offs, status, notes
and the acknowledged check items) are stored locally, keyed by model number,
so a review survives app restarts and flows into the internal report.

Stored at ~/.vectrix/reviews.json. No backend needed — this is workflow state
the engineer owns.
"""

from __future__ import annotations

import json
import os
from typing import Optional

_PATH = os.path.join(os.path.expanduser("~"), ".vectrix", "reviews.json")

STATUSES = ["Draft", "In Review", "Approved", "Released"]


def blank_review() -> dict:
    return {
        "status": "Draft",
        "rev": "0",
        "designer": {"name": "", "date": ""},
        "checker": {"name": "", "date": ""},
        "approver": {"name": "", "date": ""},
        "notes": "",
        "acks": {},          # checklist item -> bool (reviewer acknowledged)
    }


def _load_all() -> dict:
    try:
        with open(_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def load_review(key: str) -> Optional[dict]:
    """Return the stored review for this model key, or None."""
    if not key:
        return None
    return _load_all().get(key)


def save_review(key: str, data: dict) -> bool:
    """Persist the review record under the model key. Returns success."""
    if not key:
        return False
    try:
        allr = _load_all()
        allr[key] = data
        os.makedirs(os.path.dirname(_PATH), exist_ok=True)
        with open(_PATH, "w", encoding="utf-8") as f:
            json.dump(allr, f, indent=2)
        return True
    except Exception:
        return False
