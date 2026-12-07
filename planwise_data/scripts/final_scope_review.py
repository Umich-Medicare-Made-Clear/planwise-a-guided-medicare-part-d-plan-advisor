"""Classify scope separately from input errors; trace unavailable plans to source rows."""
import json
from collections import Counter
from pathlib import Path
import duckdb
from cost_engine import json_default
R=Path(__file__).resolve().parents[1]

def details(ident):
    p=R/'data/reference/rxterms'/f'{ident}.json'
    if p.exists():return json.loads(p.read_text())['payload'].get('rxtermsProperties',{})
    p=R/'data/reference/profile_identity_review'/f'{ident}.json'
    if p.exists():return json.loads(p.read_text())['responses']['rxterms'].get('payload',{}).get('rxtermsProperties',{})
    return {}

def classify(profile):
    t=profile['tier1']; exclusions=[];unknown=[]
    if t['extra_help_status']!='No':exclusions.append('extra_help_not_confirmed_no')
    if any(m.get('assume_year_round_use') is not True for m in t['medications']):exclusions.append('non_year_round_use')
    for index,m in enumerate(t['medications'],1):
        info=details(m['rxcui'])
        if not info:unknown.append(index)
        elif info.get('termType') not in ('SCD','SBD') or info.get('route')!='Oral Pill' or info.get('rxnormDoseForm')!='Oral Tablet':
            exclusions.append('unsupported_medication_form')
    return sorted(set(exclusions)),unknown

def main():
    out=R/'evidence/dec03_validation'
    profiles=json.loads((R/'evidence/all_profile_pharmacies/connected_profiles.json').read_text())
    results=json.loads((out/'profile_results.json').read_text())['results']
    rows=[];traces=[]
    with duckdb.connect(str(R/'data/planwise.duckdb'),read_only=True) as con:
        for p in profiles:
            result=results[p['profile_id']];exclusions,unknown=classify(p)
            missing=[m['rxcui'] for m in p['tier1']['medications'] if con.execute('SELECT count(*) FROM clean.formulary WHERE rxcui=?',[m['rxcui']]).fetchone()[0]==0]
            category=('expected_scope_exclusion' if exclusions else 'reference_review_required' if unknown else
                      'source_catalog_gap' if missing else 'comparison_completed' if result['status']=='completed' else 'in_scope_input_review')
            rows.append({'profile_id':p['profile_id'],'category':category,'scope_exclusions':exclusions,
                         'missing_catalog_rxcuis':missing,'unknown_reference_indices':unknown,
                         'engine_status':result['status'],'estimated_plans':result.get('coverage_summary',{}).get('plans_estimated',0)})
            for plan in result['plans']:
                if plan['annual_total'] is not None:continue
                key=[plan[k] for k in ('contract_id','plan_id','segment_id')]
                fid=con.execute('SELECT formulary_id FROM clean.plans WHERE contract_id=? AND plan_id=? AND segment_id=?',key).fetchone()[0]
                medications=[]
                for m in p['tier1']['medications']:
                    args=[fid,m['rxcui'],m['ndc']]
                    f=con.execute('SELECT selected_drug_yn,prior_authorization_yn,step_therapy_yn FROM clean.formulary WHERE formulary_id=? AND rxcui=? AND ndc=?',args).fetchall()
                    raw_f=con.execute('SELECT count(*) FROM raw.formulary WHERE formulary_id=? AND rxcui=? AND ndc=?',args).fetchone()[0]
                    args=key+[m['ndc'],m['days_supply']]
                    price=con.execute('SELECT unit_cost FROM clean.pricing WHERE contract_id=? AND plan_id=? AND segment_id=? AND ndc=? AND days_supply=?',args).fetchall()
                    raw_price=con.execute('SELECT unit_cost FROM raw.pricing WHERE contract_id=? AND plan_id=? AND segment_id=? AND ndc=? AND TRY_CAST(days_supply AS INTEGER)=?',args).fetchall()
                    assert raw_f==len(f) and len(raw_price)==len(price), 'Source-to-clean loss or duplication requires investigation'
                    medications.append({'rxcui':m['rxcui'],'ndc':m['ndc'],'formulary_rows':len(f),'raw_formulary_rows':raw_f,'flags':f,'price_rows':len(price),'raw_price_rows':len(raw_price),'unit_costs':price})
                fees=con.execute('SELECT brand_dispensing_fee_30,generic_dispensing_fee_30 FROM clean.pharmacy_network WHERE contract_id=? AND plan_id=? AND segment_id=? AND pharmacy_number=?',key+[p['tier1']['pharmacy_location']['pharmacy_number']]).fetchone()
                for code in plan['issue_codes']:
                    if code=='missing_or_ambiguous_drug_price':assert any(m['price_rows']!=1 or m['formulary_rows']!=1 for m in medications)
                    elif code=='selected_drug_rules_unresolved':assert any(f[0]!='N' for m in medications for f in m['flags'])
                    elif code=='coverage_restriction':assert any(f[1]!='N' or f[2]!='N' for m in medications for f in m['flags'])
                    elif code=='dispensing_fee_classification_unresolved':assert fees and (None in fees or fees[0]!=fees[1])
                    else:raise AssertionError('Unreviewed plan issue: '+code)
                traces.append({'profile_id':p['profile_id'],'plan':key,'issue_codes':plan['issue_codes'],'source_medication_rows':medications,'brand_generic_fees_30':fees})
    result={'categories':dict(Counter(r['category'] for r in rows)),'profiles':rows,'unavailable_plan_source_checks':traces,
            'scope':'No Extra Help; year-round use; conventional oral tablets. Source gaps and unimplemented special rules remain unavailable.',
            'finding':'No unexplained in-scope profile rejection or source-to-clean loss in the reviewed unavailable plan records.'}
    assert not any(r['category'] in ('in_scope_input_review','reference_review_required') for r in rows)
    (out/'final_scope_review.json').write_text(json.dumps(result,indent=2,default=json_default))
    print(json.dumps(result['categories'],indent=2));print('Unavailable plan results traced to source:',len(traces))
    return result
if __name__=='__main__':main()
