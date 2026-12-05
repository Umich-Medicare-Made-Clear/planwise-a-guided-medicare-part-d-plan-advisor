# Intake requirements and medication matching

Scope: Michigan stand-alone PDPs, 2026 Q3 source snapshot. This document defines the data interface. Taylor's intake v2 is connected through `scripts/intake_data.py` in `PlanWise_Intake_CMS_Connected.ipynb`.

## Intake-to-data mapping

| Input or requirement | Data fields | Use and limitation |
|---|---|---|
| Michigan residence | geography.statename / pdp_region_code; plans.contract_id | Match Michigan region, select S contracts. User ZIP requires a separate geography crosswalk; pharmacy ZIP is not residence. |
| Medication selection | drug_catalog.rxcui / name / tty; formulary.rxcui / ndc | Return stable identifier and complete name containing strength/form. Free-text candidates require explicit selection. |
| Brand vs generic | RxNorm SBD/BPCK vs SCD/GPCK | Preserve requested product. No automatic brand-to-generic or therapeutic substitution. |
| Quantity per fill | User-provided quantity and unit | Needed for unit-cost estimate; cannot infer quantity from drug strength. Tablets, mL, inhaler packages and packs need compatible units. Complex quantities remain unsupported until validated. |
| Days supplied | pricing.days_supply; cost_sharing_days.days_supply_days | Cost-sharing code 1=30, 2=90, 4=60; code 3 means other and remains unmapped rather than being guessed. |
| Planned fills / duration | Explicit profile fill schedule | Annual costs require schedule and benefit phase rules; do not infer full-year treatment without an assumption. |
| Specific pharmacy | pharmacy_network.pharmacy_number, pharmacy_zipcode, preferred_status_retail/mail, pharmacy_retail/mail | Presence in the plan's network and status. NPPES names/addresses are a supplemental current lookup, not proof of historical participation. |
| Alternative pharmacy preference | Profile boolean/unknown | Explanation/selection constraint. Retail unit prices are averages, not exact pharmacy-specific quotes. |
| Premium preference | plans.premium | Explain monthly premium and annual premium (12 × monthly premium for a full year), separately from drug costs. |
| Deductible | plans.deductible; cost_sharing.ded_applies_yn | Annual deductible and tier applicability. A premium/price join is not a complete annual cost engine. |
| Drug restrictions | formulary.prior_authorization_yn / step_therapy_yn / quantity_limit_*; indications.disease | Display restrictions, not approval predictions. Indication-specific coverage and supplemental excluded drugs require separate interpretation. |
| Copay / coinsurance | cost_sharing.coverage_level / tier / cost_type_* / cost_amt_* / min/max | Interpret amount based on type: 1=copay, 2=coinsurance, 0=not offered. Never apply a dollar interpretation to all amounts. |
| Insulin | insulin_cost copay/coinsurance fields | Special rules need integration and validation before member-cost estimates. |
| Extra Help | Not supplied by the ordinary beneficiary-cost table | This table describes an unsubsidized beneficiary. Eligibility and subsidized calculations require additional inputs/rules. Initial numerical scope excludes Extra Help. |
| Predictable monthly costs | No direct field | Requires an explicit fill schedule and phase simulation; do not infer from premium alone. |

## Matching contract

1. Preserve source RXCUI/NDC strings. Keep NDC at 11 digits; never truncate or guess padding for an unknown 10-digit NDC pattern. Leading zeros in plan/segment/formulary identifiers remain intact.
2. Prefer an exact selected RXCUI or NDC, restricted to records in the Michigan formulary union. Exact identifiers establish identity, not coverage under every plan.
3. Offer case-insensitive medication-name search over the cached NLM names. The full normalized name includes strength, form and brand when applicable. Keep separate strengths, release forms and routes distinct.
4. Exact full-name match is accepted only when unique. Partial, misspelled or brand-only names return suggestions and status `needs_clarification`; they are never silently accepted. Empty or unknown entries return `unmatched`.
5. Selection of an RXCUI can correspond to multiple CMS NDCs. Preserve every candidate and return `needs_ndc_selection` if pricing depends on which is chosen. Do not quietly take the cheapest product.
6. If a CMS RXCUI is absent from the current NLM product catalog, retain it with status `name_unresolved`. A current catalog and Q3 snapshot can differ. Historical/remapped identifiers require an explicit reviewed mapping; never silently replace the source code.
7. No LLM is required for this lookup workflow. If free-text parsing is later added, it may propose candidates but cannot invent identifiers or make clinical substitution decisions.

## Interface returned to the intake notebook

A medication result contains `status`, `candidates` (RXCUI, full name, term type), and where applicable `ndc_candidates`. A pharmacy selection should contain the original `pharmacy_number`, NPI when valid, and a verified location label. User inputs supply quantity, unit, days_supply and fill schedule separately.

The connected notebook retains Taylor's tier1/tier2/tier3 record structure, populates medication and pharmacy selections, validates identifiers, and produces plan-linked inputs. It does not yet generate annual costs or a recommendation. Structured RxTerms details are cached for the two demo products, with explicit on-demand retrieval available for others.

## Sources

- CMS layout: https://data.cms.gov/sites/default/files/2025-10/83da019f-fa24-483e-87de-cc089780a6a5/SPUFRecordLayout-2026.pdf
- NLM product catalog: https://lhncbc.nlm.nih.gov/RxNav/APIs/api-RxNorm.getAllConceptsByTTY.html
- NLM historical identifiers: https://lhncbc.nlm.nih.gov/RxNav/APIs/api-RxNorm.getRxcuiHistoryStatus.html
- NPPES directory API: https://npiregistry.cms.hhs.gov/api-page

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
