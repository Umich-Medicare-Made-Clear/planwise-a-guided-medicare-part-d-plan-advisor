# Planwise: CMS Data Integration

Rechelle Transeth — November 7, 2026

## Start here

Open **CMS_Data_Integration_Review.html** for a readable report with scrollable tables and saved results. Open **CMS_Data_Integration_Review.ipynb** in VS Code to inspect and rerun the queries. This is a new integration artifact; the earlier `rechelle_week1` files remain intact.

## Checklist status

| Assigned work | Status | Evidence |
|---|---|---|
| Finalize required 2026 CMS datasets | Complete for Q3 Michigan PDP scope | All 14 full component ZIPs downloaded, including pricing and all six pharmacy parts. Manifest records filenames, sources, year, sizes, checksums and retrieval dates. |
| Confirm Michigan coverage | Complete at table/plan level | All 12 plans have formulary, price, network and cost-sharing records. Detailed record-level gaps are reported separately. |
| Identify key fields and missing/inconsistent data | Complete | Data dictionary, schema/null/type audit, restrictions, pharmacy flags, missing selected-drug fees, days-supply mapping. |
| Clean and load data into DuckDB | Complete | Nine raw and clean source tables; normalized columns, preserved IDs, typed numeric values, checks for exact duplicates and conflicting keys. |
| Connect plans, formulary and pricing | Complete | Saved joined views; three medication products tested across all 12 plans. Cost-sharing matching and row-multiplication checks included. |
| Map fields to intake/recommendation requirements | Complete | `docs/INTAKE_AND_MATCHING.md` maps each input to fields, use and limitations. |
| Define medication standardization and matching | Complete with tested lookup implementation | All 4,261 Michigan RXCUIs matched to NLM names. Exact/ambiguous/unmatched cases tested. Brand, strength and form remain distinct; multiple NDCs require selection. |
| Post two standup comments | Pending | Relevant posts/channel context not supplied. Draft progress updates are provided; nothing has been posted. |
| Read team questions/feedback | Pending | No connected Slack/Drive access or supplied recent feedback. |

Taylor's supplied intake v2 is now connected in `PlanWise_Intake_CMS_Connected.ipynb`. Its original question tiers are retained. The example uses two real medications and one verified pharmacy and joins both medications across all 12 plans. Twelve validation checks passed. The untouched original is in `reference/Taylor_Intake_v2_original.ipynb`.

## Verified results

- 14 complete CMS component ZIPs, 2,515,581,660 compressed bytes.
- 362,161,483 source rows scanned across components (different table grains; not a person or plan count).
- 12 Michigan plans; 35,441 distinct formulary rows across the selected formulary IDs.
- 100,111 plan-drug-days-supply pricing rows.
- 667,631 plan-pharmacy network rows, representing 62,371 distinct pharmacy numbers across the selected plans' networks. These include out-of-state network locations; they are not 62,371 Michigan storefronts.
- 330 beneficiary-cost rows; 88 insulin-cost rows; 18 supplemental excluded-drug rows; no indication-based coverage rows for this selected scope.
- No exact duplicates or conflicting logical keys detected in the audited grains. No missing core keys or malformed audited ID widths. No negative unit prices.
- All 4,261 distinct Michigan formulary RXCUIs have current NLM product names.
- 20 current Michigan NPPES directory locations linked by NPI as a bounded intake demonstration, not a complete historical directory.
- Three distinct medication products joined across all 12 plans (36 example rows) with initial-coverage 30-day cost sharing. All 30-day priced combinations have matching initial cost-sharing rows.

## Material data limitations

**Longer supplies:** 22,850 priced plan-drug-days-supply combinations have no matching initial-coverage cost-sharing row, all for 60/90 days. The view flags these `missing_cost_sharing`. Do not infer coverage or reuse a 30-day cost-sharing rate. A missing row may reflect an unsupported supply/tier combination; further benefit interpretation is needed.

**Missing fees:** For each of the three selected-drug dispensing-fee columns, 286,417 scoped network rows contain `.`. Raw values remain intact; clean values are NULL. These are recorded as missing markers, not zeros. There are no other numeric parse failures after accounting for those markers.

**Cost engine boundary:** Joining costs and tiers does not complete annual benefit-phase simulation, insulin/selected-drug rules, deductible progression, out-of-pocket accumulation, Extra Help or monthly-budget modeling. Annual cost estimates are not produced or claimed validated here. Retail unit costs are averages, not exact quotes for each pharmacy. No mail-order pricing equivalence is assumed.

**Source timing:** CMS is a frozen Q3 2026 snapshot. RxNorm and NPPES are current lookups retrieved for this work; version/timestamps are saved. Current directory labels do not independently prove historical participation. CMS network records establish the snapshot membership.

## Reproduce

On this Mac, from `planwise_data`, the existing environment is `../rechelle_week1/.venv/bin/python`. For another machine, create a Python 3.12 virtual environment and install `requirements.txt`.

To validate the provided prepared database offline:

```sh
python scripts/test_lookups.py
python scripts/final_checks.py
```

Or open the notebook, select that Python environment and click Run All. Its queries are read-only. The automated validation commands save updated evidence and the final status view.

To rebuild from source:

```sh
python scripts/download_full.py
python scripts/download_drug_catalog.py
python scripts/build_database.py
python scripts/enrich_and_validate.py
python scripts/pharmacy_directory.py
python scripts/final_checks.py
python scripts/test_lookups.py
```

The first two download commands and pharmacy-directory lookup require internet. Full extraction uses one temporary text file at a time, about 4 GB maximum. Cached downloads are retained. `download_full.py` reads the copied selected-release metadata in this folder (and reuses previous Week 1 ZIPs if available).

Example intake lookup:

```python
import sys
sys.path.insert(0, 'scripts')
from lookup import match_medication
result = match_medication('atorvastatin')
# needs_clarification: offer exact strength/form selections
```

For a selected NDC, call `match_medication(ndc, kind='ndc')`. See `docs/INTAKE_AND_MATCHING.md` for the returned structure. Search is deterministic exact/substring matching, not a free-text medication parser or clinical substitution system.

## Sharing

The review HTML and executed notebook contain results for discussion. The handoff ZIP includes the prepared database, cached lookups, scripts, evidence, and documentation; it excludes the 2.5 GB original ZIP downloads and the Python environment. Originals remain locally available and can be downloaded again from the manifest. Do not upload the database or raw datasets to Git by default; `.gitignore` excludes `data/`. The CMS Agreement for Use still applies to source material.

## Connected intake notebook

Open `PlanWise_Intake_CMS_Connected.html` for the saved intake demonstration or `PlanWise_Intake_CMS_Connected.ipynb` to Run All. It uses `scripts/intake_data.py` as an adapter between Taylor's original field names and the database.

The full name-search list contains 4,261 medication concepts. Structured strength/form details for the two demo products are cached from NLM RxTerms. Other selections may need an explicit call to `medication_details(rxcui, allow_network=True)` before `select_medication`. This is not a claim that every possible product has been tested. The original directory contains 20 locations; verified supplemental entries in data/reference/pharmacy_verified.json extend intake selection. It is not a complete Michigan directory.

The integration strengthens positive-number checks to reject infinity, booleans and fractional days, checks drug/RXCUI/NDC/strength/form consistency, checks pharmacy identity, and preserves all tiered preferences. The synthetic example uses Michigan ZIP 48001. A five-digit ZIP-format check by itself still does not verify Michigan residency; no ZIP-to-state crosswalk has been added. Annual costs and recommendations are not calculated.

## Initial cost calculator — November 14

`Planwise_Cost_Engine.ipynb` and its HTML export demonstrate the initial calculator using the connected synthetic profile. Run `python scripts/cost_engine.py` to save structured results, and `python -m unittest discover -s tests -v` for the calculation tests.

Read `docs/COST_ENGINE.md` before using the results. This version supports only two reviewed medication products and blocks higher-spending profiles requiring unresolved annual-limit rules. It is not the completed or independently validated cost engine. The earlier integration notebooks and the November 7 handoff ZIP remain a separate milestone.

## November 28 profile connection

The cost engine now applies medication-type and data-completeness checks rather than a two-product eligibility list. Profiles 008 and 026 have source-verified pharmacy corrections and saved runs. Profile 008 has 8 available estimates; profile 026 has none because Farxiga pricing/rules remain unresolved. See [the existing cost-engine guide](docs/COST_ENGINE.md) and `evidence/selected_profiles/summary.json`. These are prototype results, not externally validated costs.

## Pharmacy connection across all 30 profiles — November 28, 2026

All 30 of Taylor's pharmacy selections were checked against saved official provider-registry responses and the frozen CMS network. **24 profiles now have verified connections; 6 remain blocked.** Nineteen of the 24 connected profiles needed a corrected identifier. The shared DuckDB directory now contains **46 locations**, including the original entries, and `load_catalogs()` reads the same supplemented directory. This is not a complete Michigan directory.

Use `evidence/all_profile_pharmacies/connected_profiles.json` for all 30 working profiles. Unresolved profiles have `pharmacy_location: null` and a `pharmacy_connection` reason, requiring clarification before calculation. `ready_profiles.json` contains only the 24 profiles with connected pharmacies; “ready” refers to pharmacy validation, not medication support or cost validity. Original profiles are preserved in `original_profiles.json`. Medication lists and quantities were not changed.

The connection does not imply every pharmacy is in every plan's network. `plan_network_checks.json` records actual plan membership, retail, preferred status and in-area flags. The cost engine still checks these per plan. `pharmacy_audit.json` records each original selection, verified record and correction reason. Lookup evidence is in `data/reference/weekend/all_pharmacies/`. Registry names are current to retrieval; participation comes from the frozen CMS snapshot.

### Locations still requiring clarification or data

| Profile | Reason |
|---|---|
| MI_SYN_012 | No official pharmacy match found for CVS #07385 at 200 Renaissance Center. Original identifier identifies a different pharmacy. |
| MI_SYN_013 | The address has Puremed Pharmacy, but the profile names A and M Pharmacy. An ownership/name change was not verified; confirm intended pharmacy. |
| MI_SYN_015 | Central Pharmacy-East appears at 4248 Richfield Rd, not the stated 3097 N Genesee Rd. Confirm intended location. |
| MI_SYN_018 | Alma Family Pharmacy at the written address is verified as provider 1356713259, but that identifier has no rows in the loaded CMS network snapshot. Do not substitute the original unrelated identifier. |
| MI_SYN_028 | Anderson Pharmacy is listed at 1108 Marquette ST, while the profile says AVE. Confirm the street before replacing the identifier. |
| MI_SYN_029 | No official match found for Bellaire Pharmacy at 120 North Bridge Street. Original identifier belongs to Bellaire Family Health Center at another address. |

Reproduce these directory and profile updates with `python scripts/connect_all_profile_pharmacies.py` from the project folder using the saved lookup responses. No cost estimates were run for the other 28 profiles as part of this pharmacy-only pass. The earlier 008/026 cost results remain the selected medication demonstrations. Broader medication support and independent cost validation remain separate work.
