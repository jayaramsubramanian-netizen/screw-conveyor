"""Conservative, idempotent cleanup of auto-generated material names.

The seed generator produced a handful of names with a word repeated back to
back — "Sand dry dry", "Coal crushed crushed", "Limestone powder powder".
This script collapses ONLY consecutive duplicate words (case-insensitive,
keeping the first occurrence's casing):

    "Sand dry dry"            -> "Sand dry"
    "Limestone powder powder" -> "Limestone powder"

What it deliberately does NOT do (these mutate user data referenced by saved
designs, so they stay out of scope):
  * reorder words, fix spelling, or touch non-consecutive repeats
  * merge two materials, or overwrite/rename onto an existing name
    (a rename whose target already exists is SKIPPED and reported)

Safety properties:
  * Dry-run by default — prints the plan and changes nothing. Pass --apply to
    commit inside a single transaction (all-or-nothing).
  * Collision-safe — any cleaned name that already belongs to another material
    is skipped, never merged.
  * Idempotent — a second run is a no-op (collapsing has no consecutive dupes
    left to remove).

Back-compat: get_mat() resolves a stored design's old name by collapsing
consecutive dupes too, so renaming here does not break existing .vxproj files.

Usage:
    python -m backend.db.clean_material_names           # dry run (preview)
    python -m backend.db.clean_material_names --apply    # commit changes
"""
from __future__ import annotations

import argparse

from backend.db.database import SessionLocal, initialize_db
from backend.models.tables import Material


def collapse_dupe_words(name: str) -> str:
    """Drop consecutive duplicate words, case-insensitively, keeping the first
    occurrence's casing. Idempotent."""
    out: list[str] = []
    for w in (name or "").split():
        if out and out[-1].lower() == w.lower():
            continue
        out.append(w)
    return " ".join(out)


def plan_renames(names: list[str]) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    """Return (renames, collisions) given all current material names.

    renames   — (old, new) pairs safe to apply.
    collisions — (old, new) pairs skipped because `new` already exists.
    """
    existing = {n for n in names}
    renames: list[tuple[str, str]] = []
    collisions: list[tuple[str, str]] = []
    for old in names:
        new = collapse_dupe_words(old)
        if new == old:
            continue
        # The cleaned name must not clash with any OTHER material (exact or
        # case-insensitive) — never merge two rows into one name.
        clash = any(e.lower() == new.lower() and e != old for e in existing)
        if clash:
            collisions.append((old, new))
        else:
            renames.append((old, new))
    return renames, collisions


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--apply", action="store_true",
                    help="Commit the renames (default is a dry-run preview).")
    args = ap.parse_args()

    initialize_db()
    db = SessionLocal()
    try:
        mats = db.query(Material).all()
        names = [m.name for m in mats]
        renames, collisions = plan_renames(names)

        if not renames and not collisions:
            print("Nothing to clean — no material has consecutive duplicate words.")
            return

        print(f"{len(renames)} rename(s){' to apply' if args.apply else ' proposed'}:")
        for old, new in renames:
            print(f"    {old!r:40s} -> {new!r}")
        if collisions:
            print(f"\n{len(collisions)} skipped (cleaned name already exists — not merged):")
            for old, new in collisions:
                print(f"    {old!r:40s} -x {new!r}")

        if not args.apply:
            print("\nDry run — nothing changed. Re-run with --apply to commit.")
            return

        by_name = {m.name: m for m in mats}
        for old, new in renames:
            by_name[old].name = new
        db.commit()
        print(f"\nApplied {len(renames)} rename(s).")
    finally:
        db.close()


if __name__ == "__main__":
    main()
