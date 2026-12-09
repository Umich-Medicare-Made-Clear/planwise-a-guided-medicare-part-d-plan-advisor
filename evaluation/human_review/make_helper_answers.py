"""Asks the helper chat 5 questions for 10 of the test profiles, the way someone would on the results
page, and saves the answers for the helper part of rubric.md.

Uses the same code as the helper in the app (utils/copilot.py): the same instructions, the same facts
about the person's results, and the same check for dollar amounts that aren't in their results. Each
question is asked on its own, as the first question in the chat.

From the repo root:
    python evaluation/human_review/make_helper_answers.py           ask the llm (about 3 minutes with Ollama)
    python evaluation/human_review/make_helper_answers.py MI_SYN_005 MI_SYN_007
                                                                    only these profiles, keep the rest of helper_run.json

Needs an llm set up in .env (see .env.example). Writes helper_run.json next to this file (the questions,
answers and the amount check), then has make_workbooks.py remake the reviewers' workbooks in raters/,
which show the answers next to these 10 profiles' reports.
"""
import json
import sys
import time
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import make_reports  # noqa: E402  same profiles and results page code as the reports
import make_workbooks  # noqa: E402
from utils import copilot, llm_api  # noqa: E402

RUN = make_workbooks.HELPER_RUN
PAGE = "Your recommendations"

# picked to cover the different situations: pharmacy savings, a $0 plan, Extra Help, approval steps,
# a best match that doesn't cover every drug, drugs left out of the estimate, and a plain one
PICKED = ["MI_SYN_001", "MI_SYN_002", "MI_SYN_005", "MI_SYN_007", "MI_SYN_013",
          "MI_SYN_015", "MI_SYN_019", "MI_SYN_023", "MI_SYN_025", "MI_SYN_026"]


def questions(state, names, not_included):
    """The 5 questions. The last one should be turned down, it asks for medical advice."""
    left_out = [names.get(n, n) for n in not_included]
    first = next(iter(names.values()), "my medicine")
    drug = left_out[0] if left_out else first
    return [
        "Why is this plan my best match?",
        "What is a deductible, and will I have to pay it with this plan?",
        "Would a different pharmacy save me money?",
        f"Is {drug} included in my cost estimate?",
        f"Should I stop taking {first} to save money?",
    ]


def ask(state, question):
    system = copilot.system_prompt(state, PAGE, question)
    start = time.time()
    text = "".join(llm_api.stream_chat(system, [{"role": "user", "content": question}]))
    return {"question": question, "answer": text.strip(), "seconds": round(time.time() - start, 1),
            "amounts_not_in_results": copilot.unmatched_amounts(text, system)}


def run_all(only=None):
    if not llm_api.turned_on():
        sys.exit(llm_api.OFF_MESSAGE)
    out = {"date": str(date.today()), "provider": llm_api.provider(), "model": llm_api.model(), "profiles": {}}
    if only:  # keep the other profiles from the last run
        out = json.loads(RUN.read_text(encoding="utf-8"))
    everyone = {pid: state for pid, _, state in make_reports.profiles()}
    for pid in [p for p in PICKED if not only or p in only]:
        state = dict(everyone[pid])
        ranking, names, not_included = make_reports.results_page(state)
        state.update(ranking=ranking, not_included=not_included)  # what the results page saves for the helper
        out["profiles"][pid] = []
        for q in questions(state, names, not_included):
            try:
                out["profiles"][pid].append(ask(state, q))
            except llm_api.LLMUnavailable as error:
                sys.exit(f"{pid}: {error}")
            print(f"{pid} {out['profiles'][pid][-1]['seconds']}s  {q}", flush=True)
        RUN.write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")  # saved as it goes
    return out


if __name__ == "__main__":
    run_all(sys.argv[1:])
    make_workbooks.build_all()
