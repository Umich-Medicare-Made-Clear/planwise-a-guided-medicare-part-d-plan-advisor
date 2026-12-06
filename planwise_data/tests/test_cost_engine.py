import sys,json,unittest
from pathlib import Path
from decimal import Decimal as D
from copy import deepcopy
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from cost_engine import payment, simulate, compare_plans, scheduled_dates, ROOT, money

def rule(kind='1', amount='10', minimum='0', maximum='0'):
    return dict(type=kind,amount=amount,minimum=minimum,maximum=maximum)
def drug(ndc='A',gross='10',applies=True,r=None):
    return dict(ndc=ndc,medication_name=ndc,gross_per_fill=D(gross),deductible_applies=applies,rule=r or rule())

class Arithmetic(unittest.TestCase):
    def test_calendar(self):
        dates=scheduled_dates();self.assertEqual(len(dates),13)
        self.assertEqual(str(dates[-1]),'2026-12-27')
    def test_longer_schedules(self):
        self.assertEqual(len(scheduled_dates(60)),7)
        self.assertEqual(len(scheduled_dates(90)),5)
        with self.assertRaises(ValueError):scheduled_dates(45)
    def test_mixed_schedule(self):
        a=drug('A');a['days_supply']=30
        b=drug('B');b['days_supply']=90
        x=simulate(dict(premium=0,deductible=615),[a,b])
        self.assertEqual(len(x['fill_ledger']),18)
        self.assertEqual(x['annual_medication_cost'],180)
        self.assertEqual([r['date'] for r in x['fill_ledger']],sorted(r['date'] for r in x['fill_ledger']))
    def test_copay_capped_at_price(self): self.assertEqual(payment(D('3'),rule()),D('3.00'))
    def test_coinsurance_bounds(self):
        self.assertEqual(payment(D('100'),rule('2','.25','30','40')),D('30.00'))
        self.assertEqual(payment(D('200'),rule('2','.25','30','40')),D('40.00'))
    def test_invalid_rates(self):
        for r in [rule('0'),rule('2','25'),rule('2','.2','50','30')]:
            with self.assertRaises(ValueError):payment(D('100'),r)
    def test_missing_not_zero(self):
        with self.assertRaises(ValueError):payment(D('100'),rule(amount=None))
    def test_rounding(self):self.assertEqual(money('1.005'),D('1.01'))
    def test_shared_deductible(self):
        # 26 claims of $10, one shared $15 deductible, then 25% of $245.
        x=simulate(dict(premium=10,deductible=15),[drug('A',r=rule('2','.25')),drug('B',r=rule('2','.25'))])
        self.assertEqual(x['deductible_paid'],D('15'))
        self.assertEqual(x['annual_medication_cost'],D('76.25'))
        self.assertEqual(x['annual_total'],D('196.25'))
    def test_exempt_tier(self):
        x=simulate(dict(premium=0,deductible=615),[drug(applies=False,r=rule(amount='2'))])
        self.assertEqual(x['deductible_paid'],0);self.assertEqual(x['annual_medication_cost'],26)
    def test_boundary_copay(self):
        x=simulate(dict(premium=0,deductible=7),[drug(r=rule(amount='5'))])
        self.assertEqual(x['fill_ledger'][0]['member_payment'],10)
        self.assertEqual(x['annual_medication_cost'],70)
    def test_separate_premiums(self):
        x=simulate(dict(premium=200,deductible=615),[])
        self.assertEqual(x['annual_total'],2400)
    def test_threshold_blocks_unsupported(self):
        # member pays $170 x 13 = $2,210 themselves
        with self.assertRaisesRegex(ValueError,'annual_limit_rules_unresolved'):
            simulate(dict(premium=0,deductible=0),[drug(gross='170',r=rule(amount='170'))])
    def test_threshold_counts_standard_share(self):
        # member only pays $10 copays, but $615 + 25% of the rest counts in an enhanced plan
        with self.assertRaisesRegex(ValueError,'annual_limit_rules_unresolved'):
            simulate(dict(premium=0,deductible=0),[drug(gross='600')])
    def test_cap_basic_plan(self):
        # member pays $170 x 12 = $2,040, then only $60 of the 13th fill, cap on 12/27
        x=simulate(dict(premium=0,deductible=0,drug_benefit_category='Basic'),[drug(gross='170',r=rule(amount='170'))])
        self.assertEqual(x['annual_medication_cost'],2100)
        self.assertEqual(x['cap_reached_on'],'2026-12-27')
        self.assertEqual([r['member_payment'] for r in x['fill_ledger']][-1],60)
    def test_cap_enhanced_plan_lowers_cost(self):
        # $10 copays on $600 fills, but the standard share counts ($600, $161.25, then $150 each)
        # cap is reached on the 11th fill, member pays 92.5% of it, then $0
        x=simulate(dict(premium=0,deductible=0,drug_benefit_category='Enhanced'),[drug(gross='600')])
        self.assertEqual(x['annual_medication_cost'],D('109.25'))
        self.assertEqual(x['cap_reached_on'],x['fill_ledger'][10]['date'])
        same_basic=simulate(dict(premium=0,deductible=0,drug_benefit_category='Basic'),[drug(gross='600')])
        self.assertEqual(same_basic['annual_medication_cost'],130)
        self.assertIsNone(same_basic['cap_reached_on'])
    def test_cap_enhanced_plan_no_extra_help(self):
        # $50 copay on a $100 fill is more than the 25% standard share, so only what the member pays counts
        args=[drug(gross='100',r=rule(amount='50'))]
        enhanced=simulate(dict(premium=0,deductible=615,drug_benefit_category='Enhanced'),args)
        basic=simulate(dict(premium=0,deductible=615,drug_benefit_category='Basic'),args)
        self.assertEqual(enhanced['annual_medication_cost'],basic['annual_medication_cost'])
        self.assertEqual(enhanced['counted_toward_cap'],enhanced['annual_medication_cost'])
    def test_high_gross_below_threshold(self):
        # $2,600 gross used to be blocked, counts at most $615 + 25% of $1,985
        x=simulate(dict(premium=0,deductible=615),[drug(gross='200')])
        self.assertEqual(x['annual_gross_drug_cost'],2600)
        self.assertEqual(x['annual_medication_cost'],715)
    def test_uncovered_drug_skips_deductible_and_cap(self):
        # 300 full price drug the plan doesn't cover, next to a covered one that hits the cap
        plan=dict(premium=0,deductible=0,drug_benefit_category='Basic')
        covered=drug('A',gross='1000',applies=False,r=rule('2','.5'))
        uncovered={**drug('B',gross='300'),'covered':False}
        x=simulate(plan,[covered,uncovered])
        self.assertEqual(x['not_covered_cost'],D('3900'))
        self.assertEqual(x['counted_toward_cap'],D('2100'))
        self.assertEqual(x['annual_medication_cost'],D('6000'))
        plan['deductible']=100
        self.assertEqual(simulate(plan,[uncovered])['deductible_paid'],0)
    def test_monthly_and_ledger_reconcile(self):
        x=simulate(dict(premium=5,deductible=15),[drug()])
        self.assertEqual(sum(r['total'] for r in x['monthly_costs']),x['annual_total'])
        self.assertEqual(sum(r['member_payment'] for r in x['fill_ledger']),x['annual_medication_cost'])

class Connected(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.profile=json.loads((ROOT/'evidence/integrated_intake_example.json').read_text())
    def test_two_drug_profile(self):
        x=compare_plans(self.profile);self.assertEqual(len(x['plans']),12)
        for p in x['plans']:
            self.assertEqual(p['status'],'estimated_under_documented_assumptions')
            self.assertEqual(len(p['fill_ledger']),26)
            self.assertEqual(p['annual_total'],p['annual_premium']+p['annual_medication_cost'])
            self.assertLessEqual(p['deductible_paid'],p['deductible'])
    def test_single_drug(self):
        p=deepcopy(self.profile);p['tier1']['medications']=p['tier1']['medications'][:1]
        self.assertEqual(len(compare_plans(p)['plans']),12)
    def test_no_drugs(self):
        p=deepcopy(self.profile);p['tier1']['medications']=[]
        for row in compare_plans(p)['plans']:self.assertEqual(row['annual_total'],row['premium']*12)
    def test_unsupported_fill_rejected(self):
        p=deepcopy(self.profile);p['tier1']['medications'][0]['days_supply']=45
        self.assertEqual(compare_plans(p)['status'],'invalid_or_unsupported_input')
    def test_longer_profiles_and_missing_matches(self):
        for supply in (60,90):
            p=deepcopy(self.profile)
            for m in p['tier1']['medications']:
                m['days_supply']=supply;m['quantity_per_fill']=supply
            result=compare_plans(p)
            self.assertEqual(result['status'],'completed')
            good=[r for r in result['plans'] if r['annual_total'] is not None]
            self.assertTrue(good)
            for row in good:
                self.assertEqual(len(row['fill_ledger']),2*len(scheduled_dates(supply)))
                self.assertTrue(all(d['days_supply']==supply for d in row['medication_inputs']))
            if supply==60:
                # no 60-day rule for these plans, the 30-day rule is used and flagged
                fallback=[r for r in result['plans'] if r['contract_id']=='S5921']
                self.assertTrue(all(r['annual_total'] is not None for r in fallback))
                self.assertTrue(all('rule_from_30_day' in [f['code'] for f in r['flags']] for r in fallback))
    def test_extra_help_estimated_without_it(self):
        for answer in ['Yes',"I don't know"]:
            p=deepcopy(self.profile);p['tier1']['extra_help_status']=answer
            plans=compare_plans(p)['plans']
            self.assertEqual(len(plans),12)
            self.assertTrue(all('extra_help_not_applied' in [f['code'] for f in x['flags']] for x in plans))
        p=deepcopy(self.profile);p['tier1']['extra_help_status']=None
        self.assertEqual(compare_plans(p)['plans'],[])
    def test_capsule_priced_inhaler_left_out(self):
        p=deepcopy(self.profile)
        p['tier1']['medications']=[
            dict(medication_name='omeprazole 20 MG Delayed Release Oral Capsule',rxcui='198051',ndc='55111015810',strength='20 mg',
                 dosage_form='Delayed Release Oral Capsule',quantity_per_fill=30.0,days_supply=30,assume_year_round_use=True),
            dict(medication_name='Ventolin inhaler',rxcui='859088',ndc='00173068220',strength='90 mcg/puff',
                 dosage_form='Metered Dose Inhaler',quantity_per_fill=1.0,days_supply=30,assume_year_round_use=True)]
        result=compare_plans(p)
        self.assertEqual(result['not_included'],['Ventolin inhaler'])
        self.assertTrue(result['coverage_summary']['complete_comparison'])
        for x in result['plans']:
            self.assertEqual(len(x['fill_ledger']),13)
            self.assertIn('not_included',[f['code'] for f in x['flags']])
    def test_duplicate_drug(self):
        p=deepcopy(self.profile);p['tier1']['medications']*=2
        self.assertIn('Duplicate medication product requires clarification',compare_plans(p)['errors'])
    def test_unknown_product(self):
        p=deepcopy(self.profile);p['tier1']['medications'][0]['ndc']='00000000000'
        self.assertEqual(compare_plans(p)['plans'],[])
    def test_wrong_pharmacy(self):
        p=deepcopy(self.profile);p['tier1']['pharmacy_location']['location_id']='fake'
        self.assertEqual(compare_plans(p)['plans'],[])
    def test_reversed_input_same_totals(self):
        p=deepcopy(self.profile);p['tier1']['medications'].reverse()
        self.assertEqual([r['annual_total'] for r in compare_plans(p)['plans']], [r['annual_total'] for r in compare_plans(self.profile)['plans']])
    def test_bad_quantity(self):
        for qty in [0,-1,float('nan'),float('inf'),True]:
            p=deepcopy(self.profile);p['tier1']['medications'][0]['quantity_per_fill']=qty
            self.assertEqual(compare_plans(p)['plans'],[])


class Robustness(unittest.TestCase):
    def test_malformed_profiles(self):
        for p in (None, [], {}, {'tier1':None}, {'tier1':[]}):
            self.assertEqual(compare_plans(p)['status'],'invalid_or_unsupported_input')
    def test_invalid_identifier_types(self):
        base=json.loads((ROOT/'evidence/integrated_intake_example.json').read_text())
        for value in ([],{},None,123):
            p=deepcopy(base);p['tier1']['medications'][0]['ndc']=value
            self.assertEqual(compare_plans(p)['status'],'invalid_or_unsupported_input')
    def test_batch_retains_rejected_profiles(self):
        from cost_engine import compare_profiles
        from development_profiles import build_profiles
        result=compare_profiles(build_profiles())
        self.assertEqual(len(result['results']),8)
        self.assertEqual(result['results']['clarification_needed']['plans'],[])
        mixed=result['results']['mixed_30_and_90_days']
        for row in mixed['plans']:
            if row['annual_total'] is not None:
                self.assertEqual(row['fill_count'],18)
                self.assertEqual(row['peak_monthly_total'],max(m['total'] for m in row['monthly_costs']))
    def test_completeness_with_longer_fill_fallback(self):
        from development_profiles import build_profiles
        result=compare_plans(build_profiles()['two_medications_60_days'])
        self.assertTrue(result['coverage_summary']['complete_comparison'])
        self.assertGreater(result['coverage_summary']['plans_estimated_with_flags'],0)
        self.assertEqual(result['coverage_summary']['plans_considered'],12)
        for p in result['plans']:
            if p['annual_total'] is None:
                self.assertTrue(p['issue_codes'])
                self.assertNotIn('fill_ledger',p)

class ExpandedSupport(unittest.TestCase):
    def test_new_product_type(self):
        from product_support import product_support
        self.assertEqual(product_support({'rxcui':'966158'})['status'],'supported_type')
    def test_unknown_fee_not_guessed(self):
        from product_support import dispensing_fee
        with self.assertRaisesRegex(ValueError,'classification_unresolved'):
            dispensing_fee({'brand_dispensing_fee_30':D('2'),'generic_dispensing_fee_30':D('1')},30,{'ndc':'00074434190','rxcui':'966158'})
    def test_30_day_rule_for_longer_fill(self):
        from cost_engine import rule_from
        row=dict(cost_type_pref='1',cost_amt_pref=D('10'),cost_min_amt_pref=D('0'),cost_max_amt_pref=D('0'))
        self.assertEqual(rule_from(row,'pref',D(3))['amount'],30)
        row.update(cost_type_pref='2',cost_amt_pref=D('.25'),cost_max_amt_pref=D('40'))
        self.assertEqual(rule_from(row,'pref',D(3))['amount'],D('.25'))
        self.assertEqual(rule_from(row,'pref',D(3))['maximum'],120)
    def test_fee_estimated_when_unknown(self):
        from cost_engine import fee_for
        n={'brand_dispensing_fee_30':D('2'),'generic_dispensing_fee_30':D('1'),'selected_dispensing_fee_30':None}
        med={'ndc':'00074434190','rxcui':'966158'}
        self.assertEqual(fee_for(n,30,med,'SBD',False),(D('2'),'brand_fee_from_product_type',True))
        self.assertEqual(fee_for(n,30,med,'SCD',False)[0],D('1'))
        self.assertEqual(fee_for(n,30,med,'SBD',True),(D('2'),'brand_fee_for_selected_drug',True))
        n['selected_dispensing_fee_30']=D('.5')
        self.assertEqual(fee_for(n,30,med,'SBD',True),(D('.5'),'selected',False))
    def test_equal_fees_need_no_classification(self):
        from product_support import dispensing_fee
        self.assertEqual(dispensing_fee({'brand_dispensing_fee_30':D('2'),'generic_dispensing_fee_30':D('2')},30,{'ndc':'00074434190','rxcui':'966158'})[0],D('2'))
    def test_original_pharmacy_conflicts_rejected(self):
        from intake_data import normalize_pharmacy
        for ident in ('008','026'):
            p=json.loads((ROOT/f'evidence/selected_profiles/MI_SYN_{ident}_original.json').read_text())
            with self.assertRaises(ValueError):normalize_pharmacy(p['tier1']['pharmacy_location'])
    def test_connected_profiles(self):
        for ident,npi in [('008','1649723263'),('026','1639576135')]:
            p=json.loads((ROOT/f'evidence/selected_profiles/MI_SYN_{ident}_connected.json').read_text())
            self.assertEqual(p['tier1']['pharmacy_location']['npi'],npi)
            result=compare_plans(p)
            self.assertEqual(result['coverage_summary']['plans_considered'],12)
            if ident=='008': self.assertGreater(result['coverage_summary']['plans_estimated'],0)
            else:
                # farxiga is a negotiated drug, plans that cover it get a flagged estimate.
                # plans that don't cover it get full price and a not_covered flag
                self.assertTrue(result['coverage_summary']['complete_comparison'])
                codes={x['plan_name']:[f['code'] for f in x['flags']] for x in result['plans']}
                covered=[x for x in result['plans'] if 'not_covered' not in codes[x['plan_name']]]
                uncovered=[x for x in result['plans'] if 'not_covered' in codes[x['plan_name']]]
                self.assertTrue(covered and uncovered)
                self.assertTrue(all('negotiated_price' in codes[x['plan_name']] for x in covered))
                self.assertTrue(all(x['not_covered_cost']>0 for x in uncovered))
                self.assertGreater(min(x['annual_total'] for x in uncovered),max(x['annual_total'] for x in covered))
    def test_pharmacy_out_of_network(self):
        p=json.loads((ROOT/'evidence/integrated_intake_example.json').read_text())
        # in 11 of the 12 networks
        p['tier1']['pharmacy_location']={'location_id':'101003301045','pharmacy_number':'101003301045','npi':'1003301045',
            'organization_name':'ANN ARBOR PHARMACY LLC','address':'2418 E STADIUM BLVD','city':'ANN ARBOR','state':'MI',
            'zip_code':'48104','source_network_zip':'48104','location_name':'ANN ARBOR PHARMACY LLC'}
        result=compare_plans(p)
        self.assertTrue(result['coverage_summary']['complete_comparison'])
        out=[x for x in result['plans'] if x['pharmacy_status']=='out_of_network']
        self.assertEqual(len(out),1)
        self.assertEqual([f['code'] for f in out[0]['flags']],['pharmacy_out_of_network'])
        self.assertEqual(out[0]['deductible_paid'],0)
        self.assertEqual(out[0]['not_covered_cost'],out[0]['annual_medication_cost'])

if __name__=='__main__':unittest.main()
