"""Ranking rules on made up plans. Run from app/: python -m unittest discover -s tests"""
import sys
import unittest
from decimal import Decimal as D
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from utils.ranking import rank_plans  # noqa: E402


def plan(pid, total, flags=(), peak=100, premium=10, inputs=None):
    return {"contract_id": "S1", "plan_id": pid, "segment_id": "0", "plan_name": f"Plan {pid}", "drug_benefit_category": "Basic",
            "annual_total": None if total is None else D(total), "annual_premium": D(premium) * 12, "premium": D(premium),
            "annual_medication_cost": None if total is None else D(total) - D(premium) * 12, "deductible": D(0),
            "peak_monthly_total": D(peak), "not_covered_cost": D(0), "pharmacy_status": "standard",
            "flags": [{"code": c, "medication": m, "message": ""} for c, m in flags], "unavailable_reasons": [],
            "medication_inputs": inputs or []}


def info(**stars):
    return {("S1", pid, "0"): {"star_rating": D(s), "extra_help_premium": D(0)} for pid, s in stars.items()}


def order(result):
    return [p["plan_id"] for p in result["plans"]]


def codes(result, pid):
    return [r["code"] for p in result["plans"] if p["plan_id"] == pid for r in p["reasons"]]


class Ranking(unittest.TestCase):
    def test_groups_before_cost(self):
        plans = {"plans": [plan("cheap_uncovered", 500, [("not_covered", "drug x")]), plan("covered", 900), plan("unknown", None)]}
        result = rank_plans(plans, info={})
        self.assertEqual(order(result), ["covered", "cheap_uncovered", "unknown"])
        self.assertIn("lowest_cost", codes(result, "covered"))
        self.assertIn("drugs_not_covered", codes(result, "cheap_uncovered"))

    def test_generic_note_keeps_order(self):
        # Plan cheap doesn't cover the brand but lists its generic. It gets a note, and still goes after the plan that covers the brand
        plans = {"plans": [plan("cheap", 500, [("not_covered", "brand x")]), plan("covered", 900)]}
        generics = {("S1", "cheap", "0"): {"brand x": "Generic X 5 mg"}, ("S1", "covered", "0"): {"brand x": "Generic X 5 mg"}}
        result = rank_plans(plans, info={}, names={"brand x": "Brand X 5 mg"}, generics=generics)
        self.assertEqual(order(result), ["covered", "cheap"])
        cheap = next(p for p in result["plans"] if p["plan_id"] == "cheap")
        self.assertEqual(cheap["facts"]["generic_listed"], {"Brand X 5 mg": "Generic X 5 mg"})
        note = next(r["text"] for r in cheap["reasons"] if r["code"] == "generic_listed")
        self.assertIn("Generic X 5 mg", note)
        self.assertIn("doctor or pharmacist", note)
        # a plan that covers the brand doesn't get the note
        self.assertNotIn("generic_listed", codes(result, "covered"))
        self.assertEqual(next(p for p in result["plans"] if p["plan_id"] == "covered")["facts"]["generic_listed"], {})

    def test_fewer_uncovered_drugs_first(self):
        plans = {"plans": [plan("two", 500, [("not_covered", "x"), ("not_covered", "y")]), plan("one", 900, [("not_covered", "x")])]}
        self.assertEqual(order(rank_plans(plans, info={})), ["one", "two"])

    def test_near_tie_goes_to_fewer_steps_then_stars(self):
        plans = {"plans": [plan("a", 1000, [("prior_authorization", "x")]), plan("b", 1050), plan("c", 1040), plan("d", 1200)]}
        result = rank_plans(plans, info=info(a=4, b=4, c=3, d=5))
        # b and c have no steps, b has more stars. a has a step. d is more than $60 away
        self.assertEqual(order(result), ["b", "c", "a", "d"])
        self.assertIn("near_tie", codes(result, "b"))
        self.assertIn("costs_more_than_cheapest", codes(result, "b"))

    def test_priority_only_inside_band(self):
        plans = {"plans": [plan("cheap", 1000, peak=400), plan("steady", 1250, peak=110), plan("steadier_but_pricey", 1400, peak=100)]}
        result = rank_plans(plans, priority="Steady monthly costs, no big bills early in the year", info={})
        self.assertEqual(order(result), ["steady", "cheap", "steadier_but_pricey"])
        self.assertIn("priority_applied", codes(result, "steady"))
        self.assertNotIn("priority_applied", codes(result, "steadier_but_pricey"))

    def test_extra_help_uses_extra_help_premium(self):
        plans = {"plans": [plan("a", 500), plan("b", 900)]}
        lis = {("S1", "a", "0"): {"star_rating": D(3), "extra_help_premium": D(40)},
               ("S1", "b", "0"): {"star_rating": D(3), "extra_help_premium": D(0)}}
        result = rank_plans(plans, extra_help=True, info=lis)
        self.assertEqual(order(result), ["b", "a"])
        self.assertIn("ranked_by_extra_help_premium", codes(result, "a"))

    def test_out_of_network_counts_all_drugs(self):
        inputs = [{"medication_name": "x"}, {"medication_name": "y"}]
        out = plan("out", 400, [("pharmacy_out_of_network", None)], inputs=inputs)
        out["pharmacy_status"] = "out_of_network"
        result = rank_plans({"plans": [out, plan("one", 900, [("not_covered", "x")])]}, info={})
        self.assertEqual(order(result), ["one", "out"])
        self.assertIn("pharmacy_out_of_network", codes(result, "out"))

    def test_no_drugs_is_premium_only(self):
        plans = {"plans": [plan("a", 120, premium=10), plan("b", 0, premium=0)]}
        result = rank_plans(plans, priority="Higher quality rating", info=info(a=5, b=2))
        self.assertEqual(order(result), ["b", "a"])
        self.assertNotIn("covers_all_drugs", codes(result, "b"))
        self.assertNotIn("priority_applied", codes(result, "b"))

    def test_every_plan_explained(self):
        plans = {"plans": [plan("a", 1000), plan("b", 1500, [("not_covered", "x")]), plan("c", None)]}
        result = rank_plans(plans, info={})
        self.assertTrue(result["method"])
        self.assertTrue(all(p["reasons"] for p in result["plans"]))


if __name__ == "__main__":
    unittest.main()
