# legacy/ — pre-refactor archive

These files are from the original single-directory version of VECTRIX, before
the split into `backend/` (FastAPI engine) and `frontend_py6/` (PySide6 app).
**Nothing in the live application imports them.** They are kept only for
reference and are excluded from Pylance analysis (see `pyrightconfig.json`) and
from packaging.

| File | Superseded by |
|------|---------------|
| `main.py` | `frontend_py6/modules/process/` + `backend/core/engine.py` |
| `process_modules.py`, `din.py`, `kws.py` | `backend/core/engine.py` and the process modules in `frontend_py6/modules/process/` |
| `db.py`, `databases.py` | `backend/db/database.py` + `backend/models/` |
| `family_designer.py` | `frontend_py6/modules/family/` + the `/family` API route |
| `utils.py` | helpers folded into `backend/` and `frontend_py6/core/` |
| `__init__ (1).py` | stray duplicate download — not used |

`din.py` in particular is unsalvageable in place: it imports `core.db`, which
no longer exists, and calls legacy functions (`get_material_dict`, …) that were
removed in the refactor.

Safe to delete entirely; git history preserves them either way.
