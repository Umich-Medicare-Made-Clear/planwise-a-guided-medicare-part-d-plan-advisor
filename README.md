# PlanWise: a guided Medicare Part D plan advisor

PlanWise helps people on Medicare pick a stand-alone prescription drug (Part D) plan without knowing insurance terms. You enter your medications and pharmacy; it estimates each plan's yearly cost and explains the results in plain language.

The prototype covers the 12 stand-alone Part D plans in Michigan, using CMS data from 2026 Q3. All test profiles are synthetic.

## How to run

You need Python 3.11 or newer (we used 3.12) and an internet connection the first time. On Debian/Ubuntu, also `sudo apt install python3-venv`.

```sh
git clone https://github.com/Umich-Medicare-Made-Clear/planwise-a-guided-medicare-part-d-plan-advisor.git
cd planwise-a-guided-medicare-part-d-plan-advisor
python run.py        # python3 on mac/linux if python isn't found
```

There's no need to create or activate a virtual environment. The first run:

1. makes `.venv/` and installs all packages there, including the ones the notebooks need (your system Python is never changed),
2. downloads our data (about 15 MB) from the [data-v4 release](https://github.com/Umich-Medicare-Made-Clear/planwise-a-guided-medicare-part-d-plan-advisor/releases/tag/data-v4),
3. runs the tests,
4. starts the app at http://localhost:8501 (Ctrl+C to stop).

Later runs reuse `.venv/` and the data, and reinstall only when a requirements file changes. If a virtual environment is already active, `run.py` uses it instead of `.venv/`.

| Command | What it does |
|---|---|
| `python run.py setup` | Install packages and get the data, without starting the app |
| `python run.py data` | Get the data only. Add `--update` to replace data from an older release, or `--zip path/to/planwise_data_v4.zip` to use a zip you downloaded from the release page if the download fails |
| `python run.py test` | Run the cost engine and ranking tests |
| `python run.py app` | Start the app |
| `python run.py shell` | Open a terminal with `.venv/` active (`exit` to leave) |
| `python run.py references` | Rebuild the reference tables in the database |
| `python run.py rebuild --yes` | Rebuild the whole database from the original sources (see [Data](#data)) |

### Running the notebooks

The notebooks in `evaluation/` have their outputs saved, so you can read them on GitHub. To rerun them, first run `python run.py setup` (or `python run.py`) once, then either:

- **VS Code** (with the Python and Jupyter extensions): open a notebook, pick the `.venv` kernel, and click Run All.
- **Command line:** run `python run.py shell`, then `jupyter nbconvert --to notebook --execute --inplace evaluation/<notebook>.ipynb`.

To activate `.venv/` yourself instead of using `run.py shell`, run `.venv\Scripts\Activate.ps1` (PowerShell), `.venv\Scripts\activate.bat` (cmd) or `source .venv/bin/activate` (mac/linux).

### The LLM (optional)

An LLM rewords the plain-language summary on the results page and answers questions in the helper chat (called the Co-Pilot in our figures). It doesn't pick plans or work out costs: our code does, and checks the LLM's wording. With no LLM the app still works. It shows the summary our code wrote, and the helper shows only each page's tip.

To turn it on, copy `.env.example` to `.env` (gitignored) and set a Gemini key from Google AI Studio:

```
GEMINI_API_KEY=your key
```

To use [Ollama](https://ollama.com) instead, run `ollama pull <model>`, then set `PLANWISE_LLM=ollama` and `OLLAMA_MODEL=<model>` in `.env`. We tested with `qwen3.5:9b`, the default. Smaller models fail our report checks more often, and the app then falls back to our own summary. `.env.example` lists every setting with its default, including `PLANWISE_LLM=off` (keep the LLM off even with a key) and `PLANWISE_DEBUG=1` (show testing sections in the app).

## What's in the repo

| Folder | What's in it |
|---|---|
| `app/` | The Streamlit app. See its [README](app/README.md). |
| `planwise_data/` | CMS data pipeline, cost engine, tests and docs. See its [README](planwise_data/README.md). The database goes in `planwise_data/data/` (not in git; `run.py` downloads it). |
| `evaluation/` | `verification.ipynb`: how we checked the results (data checks, hand-worked cost cases, the 30 test profiles, ranking, tests).<br>`evaluation.ipynb`: what PlanWise adds over Medicare Plan Finder and how the plain-language report does, using one saved LLM run (`evaluation_llm_run.json`).<br>`data_overview.ipynb`: every table in the database.<br>`human_review_plot.ipynb`: the human review figures (see below).<br>`human_review/`: the final report for each test profile, the rating guide and the raters' workbooks. |
| `test_data/` | 30 synthetic intake profiles |
| `archive/` | The repo before we reorganized it. [REORGANIZATION_MAP.md](REORGANIZATION_MAP.md) shows where everything moved. |

## Human review

All 4 of us rated PlanWise's final report (the "Download this report" pdf) for the same 5 test profiles, chosen to cover different situations. We used only **PEMAT-P**, AHRQ's standard checklist for how understandable and actionable patient materials are. We dropped our own draft items (like "shows the yearly cost"), since those check what we built the app to do, so we'd mostly be grading ourselves. PEMAT-P has 24 items, each rated Agree, Disagree or N/A where allowed. Each score is the % of items rated Agree: one for understandability, one for actionability.

PEMAT doesn't cover a chat, so we rated the helper's answers to 5 questions per profile on our own 1 to 5 items: correct, plain words, answers the question, stays in its lane. The rating guide is `evaluation/human_review/rubric.md`, the workbooks are in `evaluation/human_review/raters/`, and section 5 of `evaluation/evaluation.ipynb` has the full numbers.

`evaluation/human_review_plot.ipynb` reads the workbooks and saves two figures in `evaluation/figures/`, each as a 300 dpi png and a vector pdf:

- `human_review_pemat`: each rater's PEMAT-P understandability and actionability scores, plus all raters together.
- `human_review_copilot`: for each helper item, the % of the 100 answer ratings at each score.

Rerun it after a workbook changes (see [Running the notebooks](#running-the-notebooks)).

PEMAT-P: Shoemaker SJ, Wolf MS, Brach C. *Patient Education Materials Assessment Tool for Printable Materials (PEMAT-P)*. Rockville, MD: Agency for Healthcare Research and Quality; October 2013. AHRQ Publication No. 14-0002-EF. [ahrq.gov/health-literacy/patient-education/pemat-p.html](https://www.ahrq.gov/health-literacy/patient-education/pemat-p.html)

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

Our data release combines these sources into one DuckDB database, so you can reproduce our results without the raw files. The `reference.sources` table lists each source's URL, version and download date. The CMS files cover every Part D plan in the country; we keep only the rows for our 12 plans.

`python run.py rebuild --yes` builds the database yourself from the original sources. It downloads about 2.5 GB and needs around 4 GB of free disk. It reuses the saved registry lookups from our release and overwrites `planwise_data/evidence/`. The result may differ from our release, since CMS may take down the Q3 files and RxNav and NPPES return current data.

### Where each table comes from

Scripts are in `planwise_data/scripts/`.

| Table | Pulled from | Downloaded by |
|---|---|---|
| `clean.plans`, `clean.formulary`, `clean.pricing`, `clean.cost_sharing`, `clean.insulin_cost`, `clean.pharmacy_network` (about 2.3 GB), `clean.excluded_drugs`, `clean.indications`, `clean.geography` | CMS quarterly Part D files (plan information, basic drugs formulary, pricing, beneficiary cost, insulin beneficiary cost, pharmacy networks, excluded drugs, indication based coverage, geographic locator) | `download_full.py` |
| `clean.drug_catalog` | NLM RxNav, all RxNorm drug products | `download_drug_catalog.py` |
| `reference.plan_landscape` | CMS CY 2026 landscape file | `download_landscape.py` |
| `reference.pharmacies` | NPPES, every Michigan pharmacy in our plans' networks | `download_pharmacies.py` |
| `reference.pharmacy_verified` | NPPES, the test profiles' pharmacies checked by hand | `connect_selected_profiles.py`, `connect_all_profile_pharmacies.py` |
| `reference.rxterms` | NLM RxNav, RxTerms | `download_rxterms.py` |
| `reference.brand_names` | NLM RxNav, RxNorm brand versions of each drug | `download_brand_names.py` |
| `reference.zip_locations` | Census ZCTA Gazetteer | `download_zip_locations.py` |
| `reference.dispensing_fee_classifications` | Our own review of drugs where CMS doesn't say whether the brand or generic fee applies | Saved in `data/reference/` |

The `raw` schema holds the same CMS rows as text, exactly as in the files. The other `clean` views (`cost_sharing_days`, `plan_drug_prices`, `pharmacies`, `named_plan_drugs`, `plan_drug_cost_inputs`) are joins of the tables above.

## About the code

Our team wrote the code with help from Claude Sonnet and Claude Opus (Anthropic). The prompts for the data and cost engine work are in [planwise_data/PROMPT_LOG.md](planwise_data/PROMPT_LOG.md).

### Publishing a new data release

After updating `planwise_data/data/`, from the repo root:

```sh
tar -a -cf planwise_data_v5.zip -C planwise_data data      # windows
# mac/linux: (cd planwise_data && zip -r ../planwise_data_v5.zip data)
gh release create data-v5 planwise_data_v5.zip --title "Data v5" --notes "what changed"
```

Then update `RELEASE_TAG`, `RELEASE_ASSET` and `RELEASE_SHA256` at the top of `run.py` and the release link above. Get the checksum with `sha256sum` (or `Get-FileHash` on windows). Don't commit the zip.
