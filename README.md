# PlanWise: a guided Medicare Part D plan advisor

PlanWise helps people on Medicare pick a stand-alone prescription drug (Part D) plan without needing to know insurance terms. You tell it your medications and pharmacy, and it estimates what each plan would cost you for the year and explains the results in plain language.

This prototype covers the 12 stand-alone Part D plans in Michigan, using CMS data from 2026 Q3. All test profiles are synthetic.

## How to run

You need Python 3.11 or newer (we used 3.12) and an internet connection the first time.

```sh
git clone https://github.com/Umich-Medicare-Made-Clear/planwise-a-guided-medicare-part-d-plan-advisor.git
cd planwise-a-guided-medicare-part-d-plan-advisor

python -m venv .venv
# mac/linux: source .venv/bin/activate
# windows:   .venv\Scripts\activate

python run.py
```

`run.py` installs the packages, downloads our data (about 15 MB) from the [data-v4 release](https://github.com/Umich-Medicare-Made-Clear/planwise-a-guided-medicare-part-d-plan-advisor/releases/tag/data-v4), runs the tests and starts the app at http://localhost:8501. If you already have the data, it skips the download.

You can also run one step at a time: `python run.py setup`, `data`, `test` or `app`. If you have data from an older release, `python run.py data --update` gets the new one. If the download fails, get `planwise_data_v4.zip` from the release page and run `python run.py data --zip path/to/planwise_data_v4.zip`.

### The LLM (optional)

An LLM rewords the plain-language summary on the results page and answers questions in the helper chat. It doesn't pick plans or work out costs. Our code does that, and it checks the LLM's wording. If there's no LLM, the app still works and shows the summary our code wrote.

By default it uses [Ollama](https://ollama.com) on your computer:

```sh
ollama pull qwen3.5:9b
```

To use Gemini instead, make a `.env` file at the repo root (it's gitignored):

```
PLANWISE_LLM=gemini
GEMINI_API_KEY=your key from Google AI Studio
```

Other settings: `OLLAMA_MODEL` or `GEMINI_MODEL` to change the model, `PLANWISE_LLM=off` to turn it off, and `PLANWISE_DEBUG=1` to show the testing sections in the app.

## What's in the repo

| Folder | What's in it |
|---|---|
| `app/` | The Streamlit app. See its [README](app/README.md). |
| `planwise_data/` | CMS data pipeline, cost engine, tests and docs. See its [README](planwise_data/README.md). |
| `planwise_data/data/` | The database. Not in git, `run.py` downloads it. |
| `notebooks/` | `verification.ipynb` is how we checked the results (data checks, hand-worked cost cases, the 30 test profiles, the ranking, the tests). `data_overview.ipynb` shows every table in the database |
| `test_data/` | 30 synthetic intake profiles |
| `archive/` | The repo before we reorganized it. [REORGANIZATION_MAP.md](REORGANIZATION_MAP.md) shows where everything moved. |

## Data

We don't own any of the data. All of it is free and public:

| Source | Owner | What we use it for | Terms |
|---|---|---|---|
| [Formulary, Pharmacy Network and Pricing files](https://data.cms.gov/provider-summary-by-type-of-service/medicare-part-d-prescribers/quarterly-prescription-drug-plan-formulary-pharmacy-network-and-pricing-information), 2026 Q3 | CMS | Plans, drug lists, prices, pharmacy networks | Public domain |
| [CY 2026 Landscape file](https://www.cms.gov/files/zip/cy2026-landscape-202609.zip) | CMS | Plan types and Extra Help premiums | Public domain |
| [NPPES NPI Registry](https://npiregistry.cms.hhs.gov/api-page) | CMS | Pharmacy names and addresses | Public domain |
| [RxNav (RxNorm, RxTerms)](https://lhncbc.nlm.nih.gov/RxNav/) | National Library of Medicine | Drug names, strengths, forms and brand names | Free, see the [terms of service](https://lhncbc.nlm.nih.gov/RxNav/TermsofService.html) |
| [Census ZCTA Gazetteer](https://www.census.gov/geographies/reference-files/time-series/geo/gazetteer-files.html), 2025 | U.S. Census Bureau | ZIP code locations, for pharmacy distances | Public domain |

This product uses publicly available data courtesy of the U.S. National Library of Medicine (NLM), National Institutes of Health, Department of Health and Human Services; NLM is not responsible for the product and does not endorse or recommend this or any other product.

Our data release is these sources combined into one DuckDB database, so you can reproduce our results without the raw files. The `reference.sources` table lists each source with its URL, version and download date.

To build it yourself from the original sources, run `python run.py rebuild --yes`. It's about a 2.5 GB download and needs around 4 GB of free disk. It still uses the saved registry lookups from our release, and it overwrites the files in `planwise_data/evidence/`. The result might not match our release exactly, since CMS may take down the Q3 files and RxNav and NPPES return current data. `python run.py references` rebuilds only the reference tables.

### Where each table comes from

Scripts are in `planwise_data/scripts/`. `notebooks/data_overview.ipynb` shows what's in each table.

| Table | Pulled from | Downloaded by |
|---|---|---|
| `clean.plans` | CMS quarterly Part D files, "plan information" | `download_full.py` |
| `clean.formulary` | CMS quarterly Part D files, "basic drugs formulary file" | `download_full.py` |
| `clean.pricing` | CMS quarterly Part D files, "pricing file" | `download_full.py` |
| `clean.cost_sharing` | CMS quarterly Part D files, "beneficiary cost file" | `download_full.py` |
| `clean.insulin_cost` | CMS quarterly Part D files, "insulin beneficiary cost file" | `download_full.py` |
| `clean.pharmacy_network` | CMS quarterly Part D files, "pharmacy networks file" (6 parts, about 2.3 GB) | `download_full.py` |
| `clean.excluded_drugs` | CMS quarterly Part D files, "excluded drugs formulary file" | `download_full.py` |
| `clean.indications` | CMS quarterly Part D files, "indication based coverage formulary file" | `download_full.py` |
| `clean.geography` | CMS quarterly Part D files, "geographic locator file" | `download_full.py` |
| `clean.drug_catalog` | NLM RxNav, list of all RxNorm drug products | `download_drug_catalog.py` |
| `reference.plan_landscape` | CMS CY 2026 landscape file | `download_landscape.py` |
| `reference.pharmacies` | NPPES registry, every Michigan pharmacy in our plans' networks | `download_pharmacies.py` |
| `reference.pharmacy_verified` | NPPES registry, the test profiles' pharmacies checked by hand | `connect_selected_profiles.py`, `connect_all_profile_pharmacies.py` |
| `reference.rxterms` | NLM RxNav, RxTerms | `download_rxterms.py` |
| `reference.brand_names` | NLM RxNav, RxNorm brand versions of each drug | `download_brand_names.py` |
| `reference.zip_locations` | Census ZCTA Gazetteer | `download_zip_locations.py` |
| `reference.dispensing_fee_classifications` | Our own review of drugs where the CMS data doesn't say if the brand or generic fee applies | Nothing, it's saved in `data/reference/` |

The CMS files cover every Part D plan in the country, and we keep only the rows for our 12 plans. The `raw` schema has the same CMS rows as text, the way they are in the files. The other `clean` views (`cost_sharing_days`, `plan_drug_prices`, `pharmacies`, `named_plan_drugs`, `plan_drug_cost_inputs`) are joins of the tables above. `reference.sources` lists every source with its URL and download date.

## About the code

Our team wrote the code, with help from Claude Sonnet and Claude Opus (Anthropic). Code copied or adapted from somewhere else has a link to the source in a comment next to it. The prompts for the data and cost engine work are in [planwise_data/PROMPT_LOG.md](planwise_data/PROMPT_LOG.md).

## Publishing a new data release

After updating `planwise_data/data/`, from the repo root:

```sh
tar -a -cf planwise_data_v5.zip -C planwise_data data      # windows
# mac/linux: (cd planwise_data && zip -r ../planwise_data_v5.zip data)
gh release create data-v5 planwise_data_v5.zip --title "Data v5" --notes "what changed"
```

Then update `RELEASE_TAG`, `RELEASE_ASSET` and `RELEASE_SHA256` at the top of `run.py` and the release link above. Get the checksum with `sha256sum` (or `Get-FileHash` on windows). Don't commit the zip.
