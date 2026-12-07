# December 6 backend handoff

[Executed notebook](PlanWise_Dec05_Backend_Validation.ipynb) · [HTML export](PlanWise_Dec05_Backend_Validation.html) · [Download runnable package](PlanWise_Dec05_Runtime.zip?raw=true)

The runtime ZIP contains the complete backend source, tests, schemas, validation evidence, prepared database and cached official references. Extract it and follow `planwise_data/README.md`.

# Final backend acceptance — December 6, 2026

Technical handoff is limited to the supported prototype. It does not claim external accuracy or complete application integration.

| Acceptance item | Result | Evidence |
|---|---|---|
| Scope separated from defects | 25 expected exclusions, 2 source catalog gaps, 3 completed comparisons | `evidence/dec03_validation/final_scope_review.json` |
| In-scope unavailable results investigated | All 28 traced to source rows, restrictions or explicit rule exclusions; no raw-to-clean loss in reviewed rows | Same source review |
| Pharmacy correction integrity | All 30 connected; original personas preserved; Puremed has 3 matches | Pharmacy audit and regression tests |
| Complete mapping-to-engine boundary | Original intake and audit retained; failed mapping rejects the entire comparison | Mapping and boundary tests |
| Contracts | Engine input/output and mapped-envelope schemas; success and rejection examples validated | `handoff/` and contract tests |
| Internal calculations | 69 automated tests plus separately derived source-based and hypothetical arithmetic checks | Notebook and `handoff/calculation_checks.json` |
| Profile outputs | All 30 serialized results schema-validated; all 8 available estimates reconcile | `backend_release_checks.json` |
| Runtime reproduction | Isolated extraction and fresh Python 3.12 environment; dependency check, tests and reruns match | `runtime_reproduction.json` |
| Documentation | Current README, methodology, contract and executed notebook agree on scope and classifications | Current files; earlier text retained in `docs/history/` |
| Publication | Notebook and prepared runtime published in the team repository | Application integration remains separate |

## Disposition of all 30 profiles

Expected exclusions include Extra Help other than confirmed No, non-year-round use, and medication forms other than conventional oral tablets. These are deliberately outside scope; they are not requests to change persona answers or implement additional benefit models.

002 and 021 otherwise meet the profile-level scope but contain verified products absent from the loaded CMS formularies. Exact-product source data are unavailable. Their branded concepts cannot be replaced automatically by generics.

007, 008 and 026 reach comparison. 008 produces eight estimates; the other two produce none. The 28 unavailable plan results reflect source-price gaps, coverage restrictions, unresolved dispensing-fee classification or excluded selected-drug rules. No unexplained in-scope input rejection was found. The existing engine status remains unchanged for compatibility; the separate scope review supplies the more precise classification.

## Limits that remain intentional

No subsidy calculation, non-year-round schedule, unsupported medication-form pricing, selected-drug special-rule calculation, or high-spending benefit model is enabled. Prices remain frozen source proxies, not pharmacy-specific quotes. External benchmarking and live application testing remain unvalidated.

No medication selections, benefit answers or duration assumptions were changed to make profiles pass. Current source traces, references, schemas, tests and reproducibility evidence support the technical handoff within this scope.

Verified NDC identity mapping is implemented. Fourteen saved official NLM responses pass offline verification. Six additional real NDCs across two RxCUIs were verified directly with NLM and replayed through the complete engine. Estimates remain CMS-based; actual package-specific prices are unavailable.
