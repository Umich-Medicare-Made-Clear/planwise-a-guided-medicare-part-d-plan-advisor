"""Runs the plain-language report on a few test profiles and shows what the checks found.
Not part of the unit tests since it needs the llm (Ollama by default). About 10 to 30 seconds a profile.

From app/:
    python tests/eval_report.py            all profiles, with the llm
    python tests/eval_report.py --draft    only the drafts our code writes, no llm
    python tests/eval_report.py --show     also print each report
    python tests/eval_report.py --only farxiga   profiles with "farxiga" in the name
"""
import argparse
import json
import sys
import time
from copy import deepcopy
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))
import utils.estimate  # noqa: E402,F401  puts the cost engine on the path
from cost_engine import compare_plans  # noqa: E402
from utils import llm_api, report  # noqa: E402
from utils.ranking import rank_plans  # noqa: E402

EVIDENCE = APP.parent / "planwise_data" / "evidence"


def profiles():
    two_drugs = json.load(open(EVIDENCE / "integrated_intake_example.json"))
    farxiga = json.load(open(EVIDENCE / "selected_profiles" / "MI_SYN_026_connected.json"))
    extra_help = deepcopy(two_drugs)
    extra_help["tier1"]["extra_help_status"] = "Yes"
    no_drugs = deepcopy(two_drugs)
    no_drugs["tier1"]["medications"] = []
    return {
        "two drugs, why costs vary": (two_drugs, False, "Why costs may vary during the year"),
        "farxiga not covered on some plans": (farxiga, False, "Estimated annual total"),
        "extra help": (extra_help, True, "Balanced overview"),
        "no drugs": (no_drugs, False, "Monthly premium and prescription payments"),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--draft", action="store_true")
    parser.add_argument("--show", action="store_true")
    parser.add_argument("--only", default="")
    args = parser.parse_args()
    rows = []
    for name, (profile, extra_help, focus) in profiles().items():
        if args.only not in name:
            continue
        result = compare_plans(profile)
        ranking = rank_plans(result, extra_help=extra_help)
        not_included = result.get("not_included", [])
        draft, values = report.build(ranking, {}, not_included)
        own = report.check(draft, draft, values)  # the draft has to pass its own checks
        if args.draft:
            rows.append((name, "draft", "; ".join(own) or "ok", "", report.reading(draft)))
            if args.show:
                print(f"\n===== {name}\n{report.fill(draft, values)}")
            continue
        start = time.time()
        out = report.write(ranking, {}, not_included, focus)
        seconds = time.time() - start
        tries = " | ".join(f"{h['source']}: " + ("ok" if not h["problems"] else "; ".join(h["problems"])) for h in out["problems"])
        rows.append((name, out["source"], tries, f"{seconds:.0f}s", report.reading(out["text"])))
        if args.show:
            print(f"\n===== {name} ({out['source']})\n{out['text']}")

    print(f"\nmodel: {llm_api.provider()} {llm_api.model()}" if not args.draft else "\ndrafts only")
    for name, source, tries, seconds, (per_sentence, grade) in rows:
        print(f"- {name}: {source} {seconds}, {per_sentence} words a sentence, grade {grade}\n    {tries}")


if __name__ == "__main__":
    main()
