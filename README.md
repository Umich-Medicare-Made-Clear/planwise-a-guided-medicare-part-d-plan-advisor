# PlanWise: a guided Medicare Part D plan advisor

PlanWise helps Medicare members compare stand-alone prescription drug (Part D) plans without needing to know insurance terms in advance. It asks plain-language questions about medications and pharmacy, estimates yearly costs from CMS plan data, and explains the results.

Prototype scope: 12 Michigan stand-alone Part D plans, CMS 2026 Q3 data, synthetic test profiles only.

## Run it

Requires Python 3.11 or newer (3.12 recommended) and an internet connection for the first run.

```sh
git clone https://github.com/Umich-Medicare-Made-Clear/planwise-a-guided-medicare-part-d-plan-advisor.git
cd planwise-a-guided-medicare-part-d-plan-advisor

python -m venv .venv
# macOS/Linux:  source .venv/bin/activate
# Windows:      .venv\Scripts\activate

python run.py
```

`python run.py` does everything in order:

1. Installs the Python packages (`requirements.txt` and `planwise_data/requirements.txt`).
2. Downloads the prepared data (about 22 MB) from the [`data-v1` release](https://github.com/Umich-Medicare-Made-Clear/planwise-a-guided-medicare-part-d-plan-advisor/releases/tag/data-v1), checks its checksum, and unzips it to `planwise_data/data/`. Skipped if the data is already there.
3. Runs the cost-engine tests.
4. Opens the app in your browser at http://localhost:8501.

Individual steps: `python run.py setup`, `python run.py data`, `python run.py test`, `python run.py app`.

### If the data download fails

Download `planwise_data_v1.zip` from the release page linked above, then run:

```sh
python run.py data --zip path/to/planwise_data_v1.zip
```

## What's in the repo

| Folder | Contents |
|---|---|
| `app/` | Streamlit app: intake questions and results page |
| `planwise_data/` | CMS data pipeline, cost engine (`scripts/cost_engine.py`), tests, review notebooks and documentation. See its [README](planwise_data/README.md). |
| `planwise_data/data/` | Prepared database and cached lookups. Not in git; downloaded by `run.py`. |
| `notebooks/earlier_milestones/` | Earlier data-integration and intake review notebooks (saved outputs, read-only) |
| `docs/handoffs/` | Dated team handoff notes |
| `test_data/` | 30 synthetic intake profiles |
| `archive/` | Snapshot of the repository before reorganization. See [REORGANIZATION_MAP.md](REORGANIZATION_MAP.md). |

## About the data

`planwise.duckdb` is built from the CMS Prescription Drug Plan Formulary, Pharmacy Network and Pricing files (2026 Q3). It also uses saved lookups from NLM RxNorm (drug names) and the NPPES provider registry (pharmacies). The release contains that prepared database, so results are reproducible without the raw files.

To rebuild the database from the original sources (about 2.5 GB download, about 4 GB free disk, internet required), follow "To rebuild from source" in [planwise_data/README.md](planwise_data/README.md). The downloads are checked against the checksums in `planwise_data/evidence/download_manifest.json`. CMS may stop hosting the Q3 2026 files once newer quarters are released, and live RxNorm/NPPES lookups return current data, so a rebuild may not exactly match the release.

## For maintainers: publishing a new data release

From the repository root, after updating `planwise_data/data/`:

```sh
tar -a -cf planwise_data_v2.zip -C planwise_data data      # Windows (built-in tar)
# macOS/Linux:  (cd planwise_data && zip -r ../planwise_data_v2.zip data)
gh release create data-v2 planwise_data_v2.zip --title "Data v2" --notes "What changed"
```

Then update `RELEASE_TAG`, `RELEASE_ASSET` and `RELEASE_SHA256` at the top of `run.py`. Get the checksum with `sha256sum planwise_data_v2.zip`, or on Windows `Get-FileHash planwise_data_v2.zip`. Also update the release link in this README. Don't commit the zip itself.
