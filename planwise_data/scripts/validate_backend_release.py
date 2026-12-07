"""Offline release checks of serialized profiles and ledger reconciliation."""
import json,hashlib
from decimal import Decimal
from pathlib import Path
import jsonschema
R=Path(__file__).resolve().parents[1]

def main():
    out=R/'evidence/dec03_validation'
    results=json.loads((out/'profile_results.json').read_text())['results']
    schema=json.loads((R/'handoff/cost_output.schema.json').read_text())
    estimated=unavailable=0
    for result in results.values():
        jsonschema.validate(result,schema)
        for plan in result['plans']:
            if plan['annual_total'] is None:
                unavailable+=1
                assert plan['unavailable_reasons'] and plan['issue_codes']
                assert 'fill_ledger' not in plan
                continue
            estimated+=1
            dec=lambda x:Decimal(str(x))
            assert dec(plan['annual_total'])==dec(plan['annual_premium'])+dec(plan['annual_medication_cost'])
            assert sum(dec(m['total']) for m in plan['monthly_costs'])==dec(plan['annual_total'])
            assert sum(dec(f['member_payment']) for f in plan['fill_ledger'])==dec(plan['annual_medication_cost'])
            for fill in plan['fill_ledger']:
                assert dec(fill['member_payment'])==dec(fill['deductible_paid'])+dec(fill['post_deductible_payment'])
                assert dec(fill['member_payment'])<=dec(fill['gross_cost'])
    evidence={'profiles_schema_validated':len(results),'estimated_plans_reconciled':estimated,
              'unavailable_plans_with_reasons':unavailable,
              'input_rejected':sum(r['status']=='invalid_or_unsupported_input' for r in results.values()),
              'reference_sha256':{str(p.relative_to(R)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted((R/'data/reference/rxterms').glob('*.json'))},
              'validation_scope':'Internal contract and arithmetic checks; not external benchmarking'}
    (out/'backend_release_checks.json').write_text(json.dumps(evidence,indent=2))
    print(json.dumps({k:v for k,v in evidence.items() if k!='reference_sha256'},indent=2))
if __name__=='__main__':main()
