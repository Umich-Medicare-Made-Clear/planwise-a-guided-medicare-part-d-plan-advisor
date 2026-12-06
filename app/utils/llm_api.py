"""Writes the plain-language report from the ranking.

The model only rewords what the cost engine and ranking already worked out. Every number it may
use is in the facts we send, and check_amounts() compares the dollar amounts in its answer
against them.

Settings, from environment variables or a .env file at the repo root (.env is gitignored):
    PLANWISE_LLM     ollama (default), gemini or off
    OLLAMA_MODEL     default qwen3.5:9b
    OLLAMA_URL       default http://localhost:11434
    GEMINI_API_KEY   needed for gemini, from Google AI Studio
    GEMINI_MODEL     default gemini-3.8-flash
"""
import json
import os
import re
from decimal import Decimal
from pathlib import Path

import requests
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:streamGenerateContent?alt=sse"

# page 4 explanation answers
FOCUS = {
    "Estimated annual total": "Start with the estimated total for the year and how the plans compare on it.",
    "Monthly premium and prescription payments": "Start with the monthly premium and what they'd pay for their drugs.",
    "Why costs may vary during the year": "Spend more time on why some months cost more than others (deductible, refills, the $2,100 yearly limit).",
}
BALANCED = "Give a balanced overview of cost, coverage and anything they need to check."

# flags the person should ask the plan about, same as on the results page
CHECK = ("prior_authorization", "step_therapy", "over_quantity_limit", "indication_coverage")

# amounts that come from Medicare rules, not from a plan
RULE_AMOUNTS = ["2100", "5.10", "12.65", "60", "300"]

INSTRUCTIONS = """You explain Medicare drug plan results to an older adult who may not know insurance terms.

Rules:
- Use only the facts in the JSON. Don't add plans, prices, drug information or medical advice.
- Copy dollar amounts exactly as written in the facts. Don't add, subtract or round them yourself.
- Short sentences and everyday words, about a 6th grade reading level.
- The first time you use one of these terms, explain it with the meaning below. Don't explain it
  any other way. Leave out terms that don't matter for their plans.
  premium: what you pay the plan every month, even if you don't fill any prescriptions.
  deductible: the amount you pay for your drugs before the plan starts paying its share. You only
    pay up to what your drugs cost, so with cheap drugs you might never pay all of it.
  $2,100 yearly limit: once you've paid $2,100 for covered drugs in a year, you pay $0 for them
    the rest of the year. Drugs the plan doesn't cover don't count toward it.
  prior authorization: the plan has to approve the drug before it pays.
  step therapy: the plan may want you to try a different drug first.
  quantity limit: the plan only pays for a certain amount at a time.
  star rating: Medicare's quality score for the plan, from 1 to 5 stars.
- Only ask about prior authorization, step therapy or quantity limits if they're in things_to_check.
- These are estimates, not price quotes. Don't tell them which plan to enroll in. Call the top
  plan their best match (not their best choice) based on what they told us, and say why.
- Use the "how_we_ranked" list to explain why the plans are in this order.
- If they get Extra Help, say the drug costs aren't estimated with Extra Help yet, and plans are
  compared by premium.
- If some drugs weren't included, say so and tell them to ask the plan.

Format (markdown, 200 to 300 words, no bold):
### Your best match
### Other plans to consider
Only the other top_plans. Then one sentence saying the other plans are in the table below.
### Questions to ask before you enroll
2 to 4 short bulleted questions they can ask the plan or 1-800-MEDICARE, based on the things to check.
"""


class LLMUnavailable(Exception):
    pass


def provider():
    return os.getenv("PLANWISE_LLM", "ollama").strip().lower()


def money(x, cents=False):
    if x is None:
        return None
    return f"${x:,.2f}" if cents else f"${x:,.0f}"


def plan_facts(p, extra_help, names):
    f = p["facts"]
    out = {"rank": p["rank"], "plan": p["plan_name"], "coverage": p["group_label"]}
    if extra_help:
        out["monthly_premium_with_extra_help"] = money(f["extra_help_monthly_premium"], True)
        out["monthly_premium_without_extra_help"] = money(f["monthly_premium"], True)
    else:
        out["monthly_premium"] = money(f["monthly_premium"], True)
        out["estimated_total_for_the_year"] = money(f["annual_total"])
    if not extra_help:
        out["drug_costs_for_the_year"] = money(f["annual_drug_cost"])
        out["deductible"] = money(f["deductible"])
        out["most_expensive_month"] = money(f["highest_month"], True)
        if f["cap_reached_on"]:
            out["reaches_2100_limit_on"] = str(f["cap_reached_on"])
    out["why_it_is_here"] = [r["text"] for r in p["reasons"]]
    checks = []
    for flag in p["flags"]:
        if flag["code"] in CHECK:
            line = f"{names.get(flag['medication'], flag['medication'])}: {flag['message']}" if flag["medication"] else flag["message"]
            if line not in checks:
                checks.append(line)
    out["things_to_check"] = checks
    return out


def report_facts(ranking, names, focus=None, not_included=()):
    """The facts the model gets: the 3 plans at the top of the page. The rest are only counted, so it
    can't pull prices from them."""
    plans = ranking["plans"]
    covered = [p for p in plans if p["group"] == 1]
    shown = covered[:3] if covered else plans[:1]
    extra_help = ranking["extra_help"]
    return {
        "gets_extra_help": extra_help,
        "drugs_not_included": [names.get(n, n) for n in not_included],
        "plans_that_cover_all_drugs": len(covered),
        "how_we_ranked": ranking["method"],
        "top_plans": [plan_facts(p, extra_help, names) for p in shown],
        "number_of_other_plans": len(plans) - len(shown),  # they're in the table on the page
        "_focus": focus,
    }


def messages(facts):
    facts = dict(facts)
    focus = FOCUS.get(facts.pop("_focus"), BALANCED)
    user = f"{focus}\n\nFacts:\n{json.dumps(facts, indent=1)}"
    return INSTRUCTIONS, user


def stream_ollama(system, user):
    url = os.getenv("OLLAMA_URL", "http://localhost:11434").rstrip("/") + "/api/chat"
    body = {"model": os.getenv("OLLAMA_MODEL", "qwen3.5:9b"), "stream": True, "think": False,
            "options": {"temperature": 0.2},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    try:
        response = requests.post(url, json=body, stream=True, timeout=(5, 300))
    except requests.ConnectionError:
        raise LLMUnavailable("Ollama isn't running. Start it, or set PLANWISE_LLM=gemini.")
    if response.status_code != 200:
        raise LLMUnavailable(f"Ollama answered {response.status_code}: {response.text[:200]}")
    for line in response.iter_lines():
        if line:
            yield json.loads(line).get("message", {}).get("content", "")


def stream_gemini(system, user):
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        raise LLMUnavailable("No GEMINI_API_KEY set.")
    url = GEMINI_URL.format(model=os.getenv("GEMINI_MODEL", "gemini-3.8-flash"))
    body = {"systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {"temperature": 0.2}}
    try:
        response = requests.post(url, json=body, headers={"x-goog-api-key": key}, stream=True, timeout=(5, 120))
    except requests.ConnectionError:
        raise LLMUnavailable("Couldn't reach the Gemini API.")
    if response.status_code != 200:
        raise LLMUnavailable(f"Gemini answered {response.status_code}: {response.text[:200]}")
    for line in response.iter_lines(decode_unicode=True):
        if line and line.startswith("data: "):
            for candidate in json.loads(line[6:]).get("candidates", []):
                for part in candidate.get("content", {}).get("parts", []):
                    yield part.get("text", "")


def stream_report(facts):
    """Yields the report a piece at a time, for st.write_stream."""
    system, user = messages(facts)
    if provider() == "gemini":
        return stream_gemini(system, user)
    if provider() == "ollama":
        return stream_ollama(system, user)
    raise LLMUnavailable("The plain-language summary is turned off (PLANWISE_LLM).")


def amounts(text):
    return {Decimal(m.replace(",", "")) for m in re.findall(r"\$\s?(\d[\d,]*(?:\.\d+)?)", text)}


def check_amounts(report, facts):
    """Dollar amounts in the report that aren't in the facts (within $1, so rounding is ok)."""
    allowed = amounts(json.dumps(facts)) | {Decimal(a) for a in RULE_AMOUNTS}
    return sorted(a for a in amounts(report) if not any(abs(a - b) <= 1 for b in allowed))
