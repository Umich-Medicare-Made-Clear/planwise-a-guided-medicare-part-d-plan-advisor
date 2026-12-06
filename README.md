# PlanWise: a guided Medicare Part D plan advisor

PlanWise helps people on Medicare compare stand-alone prescription drug (Part D) plans, even if they don't know insurance terms. It asks simple questions about their medications and pharmacy, estimates yearly costs from CMS plan data, and explains the results in plain language.

Scope for this prototype is 12 Michigan stand-alone Part D plans using CMS 2026 Q3 data. All test profiles are synthetic.

## How to run

You need Python 3.11 or newer (we used 3.12) and internet for the first run.

```sh
git clone https://github.com/Umich-Medicare-Made-Clear/planwise-a-guided-medicare-part-d-plan-advisor.git
cd planwise-a-guided-medicare-part-d-plan-advisor

python -m venv .venv
# mac/linux: source .venv/bin/activate
# windows:   .venv\Scripts\activate

python run.py
```

`python run.py` will:

1. Install the packages in `requirements.txt` and `planwise_data/requirements.txt`
2. Download our prepared data (about 22 MB) from the [data-v1 release](https://github.com/Umich-Medicare-Made-Clear/planwise-a-guided-medicare-part-d-plan-advisor/releases/tag/data-v1), check the checksum and unzip it into `planwise_data/data/`. It skips this if the data is already there.
3. Run the cost engine tests
4. Start the app at http://localhost:8501

You can also run each step on its own with `python run.py setup`, `data`, `test` or `app`.

Two more commands for working on the data. You don't need these to run the app.

- `python run.py references` rebuilds the reference tables in the database (drug details, brand names, network pharmacies, ZIP locations, verified pharmacies, fee classifications and sources). This also runs on its own the first time if the tables are missing.
- `python run.py rebuild --yes` rebuilds the whole database from the original sources. More on this below.

If the download doesn't work, download `planwise_data_v1.zip` from the release page yourself and run:

```sh
python run.py data --zip path/to/planwise_data_v1.zip
```

## What's in the repo

| Folder | What's in it |
|---|---|
| `app/` | Streamlit app with the intake questions and results page |
| `planwise_data/` | CMS data pipeline, cost engine (`scripts/cost_engine.py`), tests, review notebooks and docs. It has its own [README](planwise_data/README.md). |
| `planwise_data/data/` | Database and saved lookups. Not in git, `run.py` downloads it. |
| `notebooks/earlier_milestones/` | Earlier review notebooks for the data integration and intake work |
| `docs/handoffs/` | Team handoff notes by date |
| `test_data/` | 30 synthetic intake profiles |
| `archive/` | The repo before we reorganized it. [REORGANIZATION_MAP.md](REORGANIZATION_MAP.md) shows where everything moved. |

## About the data

`planwise.duckdb` is built from the CMS Prescription Drug Plan Formulary, Pharmacy Network and Pricing files (2026 Q3), plus saved lookups from NLM RxNorm/RxTerms for drug details and the NPPES registry for pharmacies. The data release has the finished database, so you can reproduce our results without the raw files. The table `reference.sources` lists every source with its URL, version and download date.

To rebuild from the original sources, run `python run.py rebuild --yes`. It's about a 2.5 GB download and needs around 4 GB of free disk. It runs the steps from "To rebuild from source" in the [planwise_data README](planwise_data/README.md), then builds the reference tables and runs the tests. It overwrites the files in `planwise_data/evidence/` and still needs the saved registry lookups in `planwise_data/data/reference/` from the data release. Downloads are checked against `planwise_data/evidence/download_manifest.json`.

A rebuild might not match our release exactly. CMS may take down the Q3 2026 files once newer quarters come out, and the RxNorm and NPPES lookups return current data.

## Publishing a new data release

From the repo root, after updating `planwise_data/data/`:

```sh
tar -a -cf planwise_data_v2.zip -C planwise_data data      # windows
# mac/linux: (cd planwise_data && zip -r ../planwise_data_v2.zip data)
gh release create data-v2 planwise_data_v2.zip --title "Data v2" --notes "what changed"
```

Then update `RELEASE_TAG`, `RELEASE_ASSET` and `RELEASE_SHA256` at the top of `run.py` and the release link in this README. You can get the checksum with `sha256sum planwise_data_v2.zip` (or `Get-FileHash planwise_data_v2.zip` on windows). Don't commit the zip.
