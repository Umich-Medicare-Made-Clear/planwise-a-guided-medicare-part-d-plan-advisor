# PlanWise app

The Streamlit app. Start it from the repo root with `python run.py` (see the [main README](../README.md)), or with `streamlit run app/app.py` once the data is downloaded.

| File | What it does |
|---|---|
| `app.py` | Page list, layout, progress bar and the helper chat on the right |
| `pages/1_About_You.py` to `pages/4_Plan_Preferences.py` | The intake questions |
| `pages/5_Recommendations.py` | Results page: best match, charts, side by side table, plain-language summary, pdf download |
| `utils/estimate.py` | Turns the answers into input for the cost engine and runs it |
| `utils/ranking.py` | Ranks the plans from the cost engine output |
| `utils/results.py` | What the results page, the pdf and the helper show (tables, notes, glossary) |
| `utils/report.py` | Writes the plain-language summary and checks the LLM's rewording |
| `utils/copilot.py` | The helper chat |
| `utils/llm_api.py` | Calls Ollama or Gemini |
| `utils/pdf_report.py` | The pdf download |
| `utils/drug_search.py`, `utils/pharmacy_directory.py`, `utils/db.py` | Drug and pharmacy lookups from the database |
| `utils/intake_data.py` | Builds the intake record from the answers |
| `utils/settings.py` | All the settings (llm and debug), from `.env` at the repo root. `.env.example` lists them |

Tests, from `app/`:

```sh
python -m unittest discover -s tests
```

`tests/eval_report.py` isn't a unit test. It runs the LLM on a few profiles to see how the summary comes out (`--show` prints them).
