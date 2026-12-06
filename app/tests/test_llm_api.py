"""Checks on the report facts and the amount check. These don't call the model.
Run from app/: python -m unittest discover -s tests"""
import sys
import unittest
from decimal import Decimal as D
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from utils import llm_api  # noqa: E402
from utils.ranking import rank_plans  # noqa: E402
from test_ranking import info, plan  # noqa: E402


def ranking(n=5, extra_help=False):
    plans = {"plans": [plan(str(i), 1000 + 100 * i, flags=[("prior_authorization", "drug x")] if i == 0 else ()) for i in range(n)]}
    return rank_plans(plans, extra_help=extra_help, info=info(**{str(i): 3 for i in range(n)}))


class ReportFacts(unittest.TestCase):
    def test_only_top_three_plans_sent(self):
        facts = llm_api.report_facts(ranking(), {"drug x": "Drug X 10 mg"})
        self.assertEqual([p["plan"] for p in facts["top_plans"]], ["Plan 0", "Plan 1", "Plan 2"])
        self.assertEqual(facts["number_of_other_plans"], 2)
        self.assertNotIn("$1,400", str(facts))  # plan 4's total
        self.assertIn("Drug X 10 mg", facts["top_plans"][0]["things_to_check"][0])

    def test_amount_check(self):
        facts = llm_api.report_facts(ranking(), {})
        self.assertEqual(llm_api.check_amounts("It costs $1,000 a year, $1,100.40 on another plan, limit $2,100.", facts), [])
        self.assertEqual(llm_api.check_amounts("Other plans cost over $1,400.", facts), [D(1400)])

    def test_extra_help_facts(self):
        facts = llm_api.report_facts(ranking(extra_help=True), {})
        self.assertTrue(facts["gets_extra_help"])
        self.assertIn("monthly_premium_with_extra_help", facts["top_plans"][0])
        self.assertNotIn("deductible", facts["top_plans"][0])


if __name__ == "__main__":
    unittest.main()
