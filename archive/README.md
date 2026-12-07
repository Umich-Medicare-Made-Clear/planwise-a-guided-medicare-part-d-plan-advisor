# Planwise

## December 6 backend validation

[Executed review](PlanWise_Dec05_Backend_Validation.ipynb) · [Final technical handoff](DEC06_BACKEND_HANDOFF.md)

All 30 pharmacies are connected; 69 internal tests pass. Six real NDC variants verified with NLM also pass complete engine comparisons. Prices remain CMS-based estimates. The scope review classifies 25 profiles as expected exclusions, two as source catalog gaps and three as completed comparisons. Eight estimates are available; all 28 unavailable plan results were traced to source records or explicit rule exclusions. Download the [prepared runtime](PlanWise_Dec05_Runtime.zip?raw=true) for the full backend source, tests, documentation, database and saved references. Extract it and follow `planwise_data/README.md`. External benchmarking and live application validation are not claimed.

## CMS data review and connected intake

- [CMS Data Integration Review](CMS_Data_Integration_Review.ipynb): source documentation, schemas, quality checks, Michigan plan coverage, and example joins.
- [Connected Intake Notebook](PlanWise_Intake_CMS_Connected.ipynb): Taylor Whipple’s questionnaire and profile structure connected to medication and pharmacy records, with one adapted synthetic example and input-validation checks.

Both notebooks include saved outputs for review without running Python. The integration work covers 12 selected Michigan stand-alone Part D plans in the 2026 third-quarter CMS release. It demonstrates data linkage, not validated annual costs or recommendations. Missing payment-rule matches for some longer fills remain documented in the review.

## Running the notebooks

To rerun the notebooks, download [Planwise_Data_Integration_Handoff.zip](Planwise_Data_Integration_Handoff.zip?raw=true) and extract its `planwise_data` folder, which includes the supporting scripts, evidence, reference data, requirements, and prepared `data/planwise.duckdb` database. Follow that package’s README for environment setup, open the notebooks from the `planwise_data` folder, and select the configured Python environment.

The prepared database is included inside the handoff ZIP. The large original source archives and Python environment are not included. The original intake design is Taylor’s; the connected version preserves that structure and replaces placeholder selections with source-linked medication and pharmacy records.
