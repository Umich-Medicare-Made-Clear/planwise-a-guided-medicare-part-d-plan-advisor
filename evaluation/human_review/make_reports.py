"""Runs the 30 test profiles (test_data/synthetic-intake-profiles-30.json) through the app's results
page code and saves each one's final report, for the human review in rubric.md.

For each profile it does what pages/5_Recommendations.py does: build the cost engine profile from the
answers, rank the plans, add the nearby pharmacy savings, write the plain-language report (the llm
version, or our code's draft if the llm doesn't pass the checks, same as the app) and make the
"Download this report (PDF)" file from the results page.

From the repo root:
    python evaluation/human_review/make_reports.py           run the llm and write everything (about 6 minutes with Ollama)
    python evaluation/human_review/make_reports.py --saved   only rewrite the files from run.json, no llm
    python evaluation/human_review/make_reports.py --only MI_SYN_005 MI_SYN_007
                                                             run the llm for these profiles only, keep the rest of run.json

Needs an llm set up in .env (see .env.example) unless --saved, and pip install -r evaluation/requirements.txt
for the workbooks. Writes, next to this file:
    run.json        the report text for each profile and how the llm did
    reports/*.pdf   the final report for each profile, same as the app's pdf download
    raters/*.xlsx   the reviewers' workbooks, from make_workbooks.py

How the profiles' answers map to the app's questions (the profiles are from before the app's questions
were final):
    extra_help_status "I don't know"                 -> no Extra Help
    consider_another_retail_pharmacy "Not sure"      -> No
    explanation_focus (how to explain the results)   -> not a ranking choice, so "Lowest cost for the year" for all
    pharmacies and drug products                     -> from planwise_data/evidence/all_profile_pharmacies/connected_profiles.json,
                                                        the same profiles matched to the pharmacy and drug data
"""
import argparse
import json
import sys
import time
import warnings
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(ROOT / "planwise_data" / "scripts"), str(ROOT / "app")]
warnings.filterwarnings("ignore")

import duckdb  # noqa: E402
import make_workbooks  # noqa: E402
from intake_data import ndc_choices, select_medication  # noqa: E402
from utils import llm_api, report, results  # noqa: E402
from utils.estimate import EXTRA_HELP, drug_names, estimate, generics_listed, is_pill, med_summary, other_forms_listed, pharmacy_savings  # noqa: E402
from utils.pdf_report import build_pdf  # noqa: E402
from utils.ranking import add_savings, rank_plans  # noqa: E402

PROFILES = ROOT / "test_data" / "synthetic-intake-profiles-30.json"
CONNECTED = ROOT / "planwise_data" / "evidence" / "all_profile_pharmacies" / "connected_profiles.json"
RUN = HERE / "run.json"
REPORTS = HERE / "reports"
PRIORITY = "Lowest cost for the year"

con = duckdb.connect(str(ROOT / "planwise_data" / "data" / "planwise.duckdb"), read_only=True)


def one(query, params):
    row = con.execute(query, params).fetchone()
    return row[0] if row else None


def as_entered(med):
    """The drug a person would pick in the app's search, in the shape the medications page saves.
    Same choice as evaluation.ipynb: the product on the formulary, or the generic for a brand no plan covers."""
    rxcui, ndc = one("SELECT any_value(rxcui) FROM clean.formulary WHERE ndc = ? HAVING count(DISTINCT rxcui) = 1", [med["ndc"]]), med["ndc"]
    if rxcui is None:
        rxcui = one("SELECT rxcui FROM reference.brand_names WHERE brand_rxcui = ?", [med["rxcui"]])
        ndc = ndc_choices(rxcui)[0]
    picked = select_medication(rxcui, med["quantity_per_fill"], med["days_supply"], ndc)
    row = con.execute("SELECT display_name, strength, full_name, rxnorm_dose_form FROM reference.rxterms WHERE rxcui = ?",
                      [str(rxcui)]).fetchone()
    name, dosage, full_name = row[:3] if row else (picked["medication_name"], picked["strength"], picked["medication_name"])
    form = row[3] if row else picked["dosage_form"]
    quantity = picked["quantity_per_fill"]
    return {"name": name, "dosage": dosage, "full_name": full_name, "rxcui": picked["rxcui"], "ndc": picked["ndc"],
            "form": form, "quantity": int(quantity) if quantity % 1 == 0 else quantity,
            "quantity_unit": "pills" if is_pill(form) else "units", "days_supply": f"{picked['days_supply']} days"}


def pharmacy_text(p):
    name = p.get("organization_name") or p.get("location_name") or p.get("chain_name")
    return f"{name}, {p['address'].title()}, {p['city'].title()} {p['zip_code']}"


def app_state(raw, connected):
    """The session state the intake pages would have saved for this profile."""
    t, c = raw["tier1"], connected["tier1"]
    return {
        "lives_in_michigan": t["lives_in_michigan"],
        "zip_code": t["zip_code"],
        "medications": [as_entered(m) for m in c["medications"]],
        "pharmacy_location": c["pharmacy_location"],
        "pharmacy": pharmacy_text(c["pharmacy_location"]),
        "assistance": "Extra Help (Low-Income Subsidy)" if t["extra_help_status"] == "Yes" else "I don't receive any of these",
        "part_d_experience": t["first_time_part_d"],
        "switch_pharmacy": "Yes" if raw["tier2"]["consider_another_retail_pharmacy"] == "Yes" else "No",
        "plan_priority": PRIORITY,
    }


def results_page(state):
    """Same steps as pages/5_Recommendations.py."""
    result = estimate(state)
    extra_help = EXTRA_HELP.get(state["assistance"]) == "Yes"
    names = drug_names(state)
    ranking = rank_plans(result, priority=state["plan_priority"], extra_help=extra_help, names=names,
                         generics=generics_listed(state), other_forms=other_forms_listed(state))
    add_savings(ranking, pharmacy_savings(state))
    return ranking, names, result.get("not_included", [])


def answers(state, extra_help):
    """"What you told us" in the pdf. "Your plan now" is left out since the profiles don't name one, same as the app."""
    out = [("ZIP code", state["zip_code"]),
           ("Help with costs", results.help_with_costs(state["assistance"], extra_help)),
           ("Medications", "; ".join(med_summary(m) for m in state["medications"]) or "None"),
           ("Pharmacy", state["pharmacy"]),
           ("What matters most", state["plan_priority"])]
    return out


def profiles():
    raw = json.loads(PROFILES.read_text(encoding="utf-8"))
    connected = {p["profile_id"]: p for p in json.loads(CONNECTED.read_text(encoding="utf-8"))}
    return [(p["profile_id"], p, app_state(p, connected[p["profile_id"]])) for p in raw]


def run_all(only=None):
    if not llm_api.turned_on():
        sys.exit(llm_api.OFF_MESSAGE)
    out = {"date": str(date.today()), "provider": llm_api.provider(), "model": llm_api.model(), "profiles": {}}
    if only:  # keep the other profiles from the last run
        out = json.loads(RUN.read_text(encoding="utf-8"))
    everyone = [x for x in profiles() if not only or x[0] in only]
    for i, (pid, _, state) in enumerate(everyone, 1):
        ranking, names, not_included = results_page(state)
        start = time.time()
        try:
            written = report.write(ranking, names, not_included)
        except llm_api.LLMUnavailable as error:
            sys.exit(f"{pid}: {error}")
        seconds = round(time.time() - start, 1)
        out["profiles"][pid] = {"text": written["text"], "source": written["source"], "tries": written["problems"], "seconds": seconds,
                                "date": str(date.today()), "model": llm_api.model()}
        print(f"{i:2}/{len(everyone)} {pid} {written['source']} {seconds}s", flush=True)
        RUN.write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")  # saved as it goes
    return out


def write_files(run):
    """The pdfs from run.json, then the reviewers' workbooks."""
    REPORTS.mkdir(exist_ok=True)
    for pid, _, state in profiles():
        ranking, names, not_included = results_page(state)
        saved = run["profiles"][pid]
        pdf = build_pdf(ranking, report.sections(saved["text"]), answers(state, ranking["extra_help"]), names,
                        not_included, reworded=saved["source"] != "draft")
        (REPORTS / f"{pid}.pdf").write_bytes(bytes(pdf.output()))
    print(f"Wrote {len(run['profiles'])} pdfs to {REPORTS.name}/")
    make_workbooks.build_all()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--saved", action="store_true", help="rewrite the files from run.json without the llm")
    parser.add_argument("--only", nargs="+", metavar="PROFILE", help="run the llm for these profiles only")
    args = parser.parse_args()
    write_files(json.loads(RUN.read_text(encoding="utf-8")) if args.saved else run_all(args.only))
