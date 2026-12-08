# Reorganization map

Reorganized 2026-12-05. **No code was changed.** Every file in the new layout is a byte-for-byte copy of an original, checked with `diff`/`cmp`. The originals were moved with `git mv` into `archive/`, so their git history follows them.

## New layout

```
.
├── app/                         Streamlit UI (the "Plan Finder" replica + future LLM report)
├── planwise_data/               CMS data pipeline + cost engine (unpacked latest handoff ZIP)
├── evaluation/                  notebooks (verification, evaluation, data overview) and the human review of the report
├── test_data/                   Synthetic intake profiles
├── archive/                     Exact snapshot of the repo before reorganizing (untouched)
├── requirements.txt             App dependencies (stays at root: the devcontainer installs from here)
├── .devcontainer/  .gitignore   Unchanged copies (still needed at root to work)
└── REORGANIZATION_MAP.md        This file
```

## Original → new location

| Original (now in `archive/`) | New location | Notes |
|---|---|---|
| `streamlitapp/` (whole folder) | `app/` | Folder renamed only. File names inside are **unchanged** (see "Not renamed" below). |
| `streamlitapp/app.py` | `app/app.py` | Entry point / welcome page + page registry |
| `streamlitapp/pages/1_About_You.py` … `5_Recommendations.py` | `app/pages/` (same names) | The five intake/result steps |
| `streamlitapp/utils/*.py` | `app/utils/` (same names) | Drug search, intake packaging, LLM stubs |
| `streamlitapp/.streamlit/secrets.toml` | `app/.streamlit/secrets.toml` | Holds only a comment, no key yet |
| `streamlitapp/README.md` | `app/README.md` | |
| `streamlitapp/pharmacy_directory.csv` | `app/pharmacy_directory.csv` | Added by Taylor on 12/5, pharmacy dropdown list |
| `streamlitapp/utils/pharmacy_directory.py` | `app/utils/pharmacy_directory.py` | Added by Taylor on 12/5, loads the csv |
| `Planwise_Nov28_Handoff.zip` | `planwise_data/` (**unpacked**) | Latest self-contained snapshot. It includes every script from the older ZIPs, so this is the one to use. |
| `Planwise_Cost_Engine_Handoff.zip` (Nov 15) | stays zipped in `archive/` | Older snapshot; everything in it is in Nov28 in a newer version |
| `Cost_Engine_Integration_Review_Update.zip` (Nov 22) | stays zipped in `archive/` | Older snapshot; everything in it is in Nov28 in a newer version |
| `Planwise_Data_Integration_Handoff.zip` (Nov 14) | stays zipped in `archive/` | Its unique files were pulled out (next 3 rows); the rest is in Nov28 in a newer version |
| `CMS_Data_Integration_Review.ipynb` | `notebooks/earlier_milestones/2026-11-14_cms-data-integration-review.ipynb` | Plus its `.html` render, taken from the Nov 14 ZIP |
| `PlanWise_Intake_CMS_Connected.ipynb` | `notebooks/earlier_milestones/2026-11-14_intake-cms-connected.ipynb` | Plus its `.html` render, taken from the Nov 14 ZIP |
| *(inside Nov 14 ZIP)* `reference/Taylor_Intake_v2_original.ipynb` | `notebooks/earlier_milestones/taylor-intake-v2-original.ipynb` | Taylor's original intake question design |
| `Planwise_Cost_Engine.ipynb` / `.html` | `planwise_data/Planwise_Cost_Engine.ipynb` / `.html` | The root copy was identical to the Nov28 ZIP copy (ignoring line endings) |
| `Cost_Engine_Handoff_Review.ipynb` / `.html` | `planwise_data/Cost_Engine_Handoff_Review.ipynb` / `.html` | The root copy was identical to the Nov28 ZIP copy (ignoring line endings) |
| `README.md` (root) | `docs/handoffs/2026-11-14_data-integration-readme.md` | Describes the Nov 14 notebooks and ZIP |
| `COST_ENGINE_HANDOFF.md` | `docs/handoffs/2026-11-15_cost-engine-handoff.md` | |
| `COST_ENGINE_INTEGRATION_GUIDE.md` | `docs/handoffs/2026-11-22_cost-engine-integration-guide.md` | **Most useful doc for wiring the app to the engine** (input/output fields) |
| `NOV28_COST_ENGINE_HANDOFF.md` | `docs/handoffs/2026-11-28_cost-engine-and-pharmacy-handoff.md` | Also in `planwise_data/` under its original name |
| `PlanWise_30_Synthetic_Intake_Profiles.json` | `test_data/synthetic-intake-profiles-30.json` | Taylor's 30 test personas |
| `requirements.txt`, `.gitignore`, `.devcontainer/` | same paths at root | Copied back unchanged |

## Updates after the reorg

**12/5:** merged Taylor's 6 commits from main (pharmacy dropdown, profile 13 pharmacy fix). Her changes went into `app/` and `test_data/`, and `archive/` was updated to match main as of `d2ffd08` so it still has the latest teammate code. She also deleted `drug_cache_clean.py` and `drug_database_clean.py` since nothing used them, so they're gone from both `app/utils/` and `archive/`.

**12/5:** the app reads everything from `planwise.duckdb` now, so some files in the table above aren't in `app/` anymore. The originals are still in `archive/streamlitapp/`.

- `app/utils/drug_cache.py` and `app/utils/drug_database.py` (rxnorm api calls and a temp sqlite file) were replaced by `app/utils/drug_search.py`, which reads `reference.rxterms`, `reference.brand_names` and `clean.formulary`
- `app/pharmacy_directory.csv` was deleted. `app/utils/pharmacy_directory.py` reads `reference.pharmacies` instead and also finds the closest pharmacies by ZIP
- `app/utils/db.py` is new, it opens the database read only

**12/6:** merged Rechelle's Dec 6 commit from main. Her 5 new files (`DEC06_BACKEND_HANDOFF.md`, `PlanWise_Dec05_Backend_Validation.ipynb` / `.html`, `PlanWise_Dec05_Runtime.zip`, `PlanWise_Final_Release_Manifest.json`) went into `archive/` and her README change into `archive/README.md`, so `archive/` matches main as of `02933de`. Her pharmacy corrections went into `planwise_data/`.

**12/6:** removed working copies that were only for the old engine or were duplicates. Every one of them is still in `archive/`, as a file or inside one of the handoff zips:

- `notebooks/earlier_milestones/` (all 5 notebooks and html exports, same as the archive copies)
- `planwise_data/Planwise_Cost_Engine.ipynb` / `.html`, `planwise_data/Cost_Engine_Handoff_Review.ipynb` / `.html` and `planwise_data/NOV28_COST_ENGINE_HANDOFF.md`
- `planwise_data/handoff/` (old engine input and output schemas and examples)
- `planwise_data/docs/STANDUP_DRAFTS.md` and `planwise_data/docs/COST_ENGINE_HANDOFF.md`
- scripts nothing ran anymore: `build_cost_notebook.py`, `build_review_notebook.py`, `integrate_taylor_notebook.py`, `prepare_cost_handoff.py`, `pharmacy_directory.py`
- old outputs in `planwise_data/evidence/` that nothing reads (old engine results and examples, the 20-pharmacy directory sample)
- `app/utils/schemas.py` and `app/.streamlit/secrets.toml` (unused)

**12/6:** removed `docs/handoffs/`. The four notes were renamed copies of `COST_ENGINE_HANDOFF.md`, `COST_ENGINE_INTEGRATION_GUIDE.md`, `NOV28_COST_ENGINE_HANDOFF.md` and the old root `README.md`, which are all in `archive/` under their original names.
