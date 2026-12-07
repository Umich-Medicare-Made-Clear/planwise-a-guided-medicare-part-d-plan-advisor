# planwise_data

The CMS data pipeline, the cost engine and their tests. Rechelle built most of it (Nov 7 to Dec 6). Her handoff notes are in `docs/handoffs/` at the repo root, and her original files, notebooks and handoff zips are in `archive/`. What we changed since is in the root `CHANGES.md`.

## Getting the data

You don't need to rebuild anything to run the app. From the repo root, `python run.py data` downloads the finished database into `planwise_data/data/` (not in git). `python run.py rebuild --yes` rebuilds it from the original sources (about 2.5 GB). The root README lists every table, where it comes from and the script that downloads it.

## What's here

| Folder | What's in it |
|---|---|
| `scripts/` | The pipeline, the cost engine and the test profile scripts (below) |
| `tests/` | Cost engine and test profile tests |
| `evidence/` | What the pipeline scripts write: download manifest, load and quality checks, test profiles |
| `docs/` | `COST_ENGINE.md`, `DATA_DICTIONARY.md`, `INTAKE_AND_MATCHING.md`, `CALCULATION_REVIEW.md` |
| `data/` | `planwise.duckdb` and saved lookups in `data/reference/`. Not in git |

### Scripts

| Script | What it does |
|---|---|
| `download_full.py`, `download_drug_catalog.py` | Download the CMS quarterly files and the RxNorm drug list |
| `build_database.py` | Loads the CMS files into `raw` and `clean`, keeping only our 12 plans |
| `enrich_and_validate.py`, `final_checks.py`, `test_lookups.py` | Drug names, joined views and data checks |
| `download_rxterms.py`, `download_brand_names.py`, `download_pharmacies.py`, `download_zip_locations.py`, `download_landscape.py`, `build_reference_tables.py` | The `reference` tables |
| `cost_engine.py` | The cost engine, see `docs/COST_ENGINE.md` |
| `intake_data.py`, `product_support.py`, `lookup.py` | Check and match drugs and pharmacies for the engine |
| `connect_selected_profiles.py`, `connect_all_profile_pharmacies.py`, `development_profiles.py` | Build the test profiles in `evidence/` |

`run.py` runs the first four rows in that order for a rebuild.

## Tests

```sh
python -m unittest discover -s tests
```

From `planwise_data/`, or `python run.py test` from the repo root for these and the app tests.

## About the data

- 12 Michigan stand-alone plans from the CMS 2026 Q3 files (14 files, about 2.5 GB zipped).
- 35,441 formulary rows, 100,111 price rows and 667,631 plan pharmacy network rows. The network rows include pharmacies outside Michigan. 2,169 of the pharmacies are in Michigan.
- All 4,261 drugs on the plans' formularies have NLM names.
- No duplicate or conflicting keys, missing core keys or negative prices in the checked tables.

Things in the source data to know about:

- 22,850 60 and 90 day price rows have no matching cost sharing row. The engine uses the 30-day rule for each 30 days and flags it (`rule_from_30_day`).
- The three negotiated drug dispensing fee columns are `.` (missing) in 286,417 network rows. They're NULL in `clean`, not zero.
- Prices are CMS plan averages, not what a specific pharmacy charges, and they stay at Q3 2026.
- RxNorm and NPPES are current lookups, so names can be newer than the CMS snapshot. Network membership comes from CMS.

The CMS Agreement for Use applies to the source files. Don't commit the database or raw files. `.gitignore` leaves out `data/`.

## Looking up a drug

```python
import sys
sys.path.insert(0, 'scripts')
from lookup import match_medication
match_medication('atorvastatin')          # needs_clarification, with strength and form choices
match_medication('60505257908', kind='ndc')     # matched
```

See `docs/INTAKE_AND_MATCHING.md` for what it returns. It's exact and substring matching, not a free-text parser.
