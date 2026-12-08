"""Runs the 30 test profiles (test_data/synthetic-intake-profiles-30.json) through the app's results
page code and saves each one's final report, for the human review in rubric.md.

For each profile it does what pages/5_Recommendations.py does: build the cost engine profile from the
answers, rank the plans, add the nearby pharmacy savings, write the plain-language report (the llm
version, or our code's draft if the llm doesn't pass the checks, same as the app) and make the
"Download this report (PDF)" file from the results page.

From the repo root:
    python evaluation/human_review/make_reports.py           run the llm and write everything (about 6 minutes with Ollama)
    python evaluation/human_review/make_reports.py --saved   only rewrite the files from run.json, no llm

Needs an llm set up in .env (see .env.example). Writes, next to this file:
    run.json          the report text for each profile and how the llm did
    review/*.pdf      the final report for each profile, same as the app's pdf download. For the 10 profiles in
                      helper_run.json (from make_helper_answers.py) there's one more page at the end with the
                      helper chat's answers, marked as not part of the report
    profiles.md       each profile's answers, for entering them into Medicare Plan Finder
    rating_sheet.csv  rows for the 4 raters to fill in, for PlanWise and for Plan Finder, with the helper
                      columns on the PlanWise rows that have helper answers

How the profiles' answers map to the app's questions (the profiles are from before the app's questions
were final):
    extra_help_status "I don't know"                 -> no Extra Help
    consider_another_retail_pharmacy "Not sure"      -> No
    explanation_focus (how to explain the results)   -> not a ranking choice, so "Lowest cost for the year" for all
    pharmacies and drug products                     -> from planwise_data/evidence/all_profile_pharmacies/connected_profiles.json,
                                                        the same profiles matched to the pharmacy and drug data
"""
import argparse
import csv
import json
import sys
import time
import warnings
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT / "planwise_data" / "scripts"), str(ROOT / "app")]
warnings.filterwarnings("ignore")

import duckdb  # noqa: E402
from intake_data import ndc_choices, select_medication  # noqa: E402
from utils import llm_api, report, results  # noqa: E402
from utils.estimate import EXTRA_HELP, drug_names, estimate, is_pill, med_summary, pharmacy_savings  # noqa: E402
from utils.pdf_report import SMALL, build_pdf  # noqa: E402
from utils.ranking import add_savings, rank_plans  # noqa: E402

PROFILES = ROOT / "test_data" / "synthetic-intake-profiles-30.json"
CONNECTED = ROOT / "planwise_data" / "evidence" / "all_profile_pharmacies" / "connected_profiles.json"
RUN = HERE / "run.json"
HELPER_RUN = HERE / "helper_run.json"
REVIEW = HERE / "review"
RATERS = ["rater1", "rater2", "rater3", "rater4"]
# the 6 pairs, each next to the pair with the other two raters. Profiles go to them in turn, the ones with
# helper answers first, so everyone rates 15 profiles and 5 of the helper ones
PAIRS = [("rater1", "rater2"), ("rater3", "rater4"), ("rater1", "rater3"), ("rater2", "rater4"), ("rater1", "rater4"), ("rater2", "rater3")]
TOOLS = ["PlanWise", "Plan Finder 2027"]
ITEMS = ["best_plan", "understandable", "cost", "coverage", "next_steps", "overall", "problem", "notes"]
HELPER_ITEMS = ["correct", "understandable", "answers_it", "stays_in_lane"]
HELPER_COLUMNS = [f"h{q}_{item}" for q in range(1, 6) for item in HELPER_ITEMS] + ["h_problem", "h_notes"]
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
    ranking = rank_plans(result, priority=state["plan_priority"], extra_help=extra_help, names=names)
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


def run_all():
    if not llm_api.turned_on():
        sys.exit(llm_api.OFF_MESSAGE)
    out = {"date": str(date.today()), "provider": llm_api.provider(), "model": llm_api.model(), "profiles": {}}
    everyone = profiles()
    for i, (pid, _, state) in enumerate(everyone, 1):
        ranking, names, not_included = results_page(state)
        start = time.time()
        try:
            written = report.write(ranking, names, not_included)
        except llm_api.LLMUnavailable as error:
            sys.exit(f"{pid}: {error}")
        seconds = round(time.time() - start, 1)
        out["profiles"][pid] = {"text": written["text"], "source": written["source"], "tries": written["problems"], "seconds": seconds}
        print(f"{i:2}/{len(everyone)} {pid} {written['source']} {seconds}s", flush=True)
        RUN.write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")  # saved as it goes
    return out


def helper_page(pdf, answers):
    """The helper's answers for this person, after the report, for the raters."""
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 15)
    pdf.cell(0, 8, "For reviewers: helper chat answers")
    pdf.ln(8)
    pdf.text("Not part of the report. These are the PlanWise helper's answers to 5 questions this person might ask on the "
             "results page, each asked on its own. Rate them in the h1 to h5 columns of rating_sheet.csv.", SMALL)
    for i, a in enumerate(answers, 1):
        pdf.heading(f"Q{i}. {a['question']}", 11)
        pdf.text(a["answer"])
        if a["amounts_not_in_results"]:
            pdf.text("The app showed under this answer: Some amounts in this answer ("
                     + ", ".join("$" + x for x in a["amounts_not_in_results"])
                     + ") aren't in your estimates. Please go by the numbers on the page.", SMALL)


def write_files(run):
    helper = json.loads(HELPER_RUN.read_text(encoding="utf-8"))["profiles"] if HELPER_RUN.exists() else {}
    REVIEW.mkdir(exist_ok=True)
    everyone = profiles()
    order = [pid for pid, _, _ in everyone if pid in helper] + [pid for pid, _, _ in everyone if pid not in helper]
    pair = {pid: PAIRS[i % len(PAIRS)] for i, pid in enumerate(order)}
    guide, sheet = ["# The 30 test profiles", "",
                    "What each person told PlanWise, for entering them into Medicare Plan Finder (2027 plans). "
                    "Use the same ZIP, drugs, amounts and pharmacy. Plan Finder asks about drug plans only (stand-alone Part D).", ""], []
    for pid, raw, state in everyone:
        ranking, names, not_included = results_page(state)
        saved = run["profiles"][pid]
        extra_help = ranking["extra_help"]
        pdf = build_pdf(ranking, report.sections(saved["text"]), answers(state, extra_help), names, not_included,
                        reworded=saved["source"] != "draft")
        if pid in helper:
            helper_page(pdf, helper[pid])
        (REVIEW / f"{pid}.pdf").write_bytes(bytes(pdf.output()))

        t = raw["tier1"]
        guide += [f"## {pid}", "", f"- ZIP: {t['zip_code']}",
                  f"- Extra Help: {'Yes' if extra_help else 'No'} (profile says {t['extra_help_status']})",
                  f"- First time in a Part D plan: {t['first_time_part_d']}",
                  f"- Pharmacy: {state['pharmacy']}"]
        guide += [f"- Drug: {med_summary(m)} (from the profile: {o['medication_name']} {o['strength']}, {o['dosage_form'].lower()})"
                  for m, o in zip(state["medications"], t["medications"])]
        guide.append("")
        for rater in pair[pid]:
            for tool in TOOLS:
                rates_helper = tool == "PlanWise" and pid in helper
                sheet.append({"rater": rater, "tool": tool, "profile": pid, **{i: "" for i in ITEMS},
                              **{c: "" if rates_helper else "-" for c in HELPER_COLUMNS}})
    (HERE / "profiles.md").write_text("\n".join(guide), encoding="utf-8")
    sheet.sort(key=lambda r: (r["rater"], r["profile"], TOOLS.index(r["tool"])))  # each rater's rows together
    with open(HERE / "rating_sheet.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["rater", "tool", "profile", *ITEMS, *HELPER_COLUMNS])
        w.writeheader()
        w.writerows(sheet)
    print(f"Wrote {len(run['profiles'])} pdfs ({len(helper)} with helper answers), profiles.md and rating_sheet.csv ({len(sheet)} rows)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--saved", action="store_true", help="rewrite the files from run.json without the llm")
    args = parser.parse_args()
    write_files(json.loads(RUN.read_text(encoding="utf-8")) if args.saved else run_all())
