# PlanWise backend — final technical handoff

Updated December 6, 2026. Start with `PlanWise_Dec05_Backend_Validation.ipynb` or its HTML export. The filename retains the original review date; the content reflects this final scope review.

## Supported scope

CMS 2026 Q3, 12 Michigan stand-alone plans; confirmed no Extra Help; year-round use; conventional oral tablets; verified retail pharmacy; explicit quantities and 30/60/90-day supplies. Special-drug rules and high-spending benefit calculations remain excluded. Unknown Extra Help and non-year-round use are expected exclusions, not unfinished input collection.

## Results

| Classification | Profiles | Meaning |
|---|---:|---|
| Expected scope exclusions | 25 | At least one excluded subsidy, duration or medication-form condition |
| Source catalog gaps | 2 | 002 and 021: verified exact products absent from the loaded formularies |
| Plan comparison completed | 3 | 007: no estimates; 008: eight estimates; 026: no estimates |

All 30 pharmacies are connected. Puremed for 013 has three scoped network matches. All 28 unavailable plan results from completed comparisons were traced to source gaps, restrictions or explicit calculation exclusions. No unexplained in-scope input rejection or source-to-clean loss was found in this review. Missing estimates retain reasons.

69 automated tests cover calculation behavior, input validation, mapping, regression cases and JSON contracts. These are internal checks, not independent confirmation of real-world prices or a live application test. Fresh-environment reproduction is recorded in `evidence/dec03_validation/runtime_reproduction.json`.

## Run

Extract the runtime package and install `requirements.txt` in Python 3.12. From `planwise_data`:

```sh
python -m unittest discover -s tests -v
python scripts/test_lookups.py
python scripts/review_dec03.py
python scripts/validate_backend_release.py
python scripts/final_scope_review.py
```

Run `python scripts/build_dec05_review.py` to rebuild and execute the notebook. `python scripts/prepare_cost_handoff.py` regenerates schemas, examples and separate calculation checks. Online reference retrieval is explicit; normal calculation uses cached references.

## Interfaces and evidence

- `scripts/cost_engine.py`: `compare_plans` accepts validated tiered intake.
- `scripts/medication_mapping.py`: `compare_mapped_profile` resolves all medications before comparison and preserves original inputs and the mapping audit. Failed mapping never prices a shortened list.
- `handoff/`: input/output schemas, mapped-response schema, examples and calculation checks.
- `docs/COST_ENGINE.md`: assumptions, calculations and exclusions.
- `docs/MEDICATION_MAPPING.md`: mapping contract and identifier provenance.
- `docs/BACKEND_VALIDATION_STATUS.md`: final acceptance checklist.
- `evidence/dec03_validation/final_scope_review.json`: all 30 classifications and source traces for unavailable results.
- `docs/history/`: superseded documents, retained solely as historical records.

The source package excludes the database. The runtime package includes the prepared database and cached references, including the identity verification records. It does not include the bulk raw CMS archives. `scripts/package_release.py` produces both packages from the working source tree. Original personas remain preserved.

Actual-product and RxNorm lookup NDCs are verified against official NLM responses before exact RxCUI-to-CMS-proxy resolution. Six real variants across two concepts pass complete engine comparison; 14 other saved official associations pass identity verification. Run `python scripts/validate_recorded_ndc_variants.py` to replay the real examples offline. See `docs/MEDICATION_MAPPING.md` for retrieval controls and audit provenance. Prices are CMS-based estimates, not package-specific quotes.
