"""Evidence-based disposition of every profile; never changes clinical inputs."""
import json
from pathlib import Path
from collections import Counter
R=Path(__file__).resolve().parents[1]

def main():
    profiles=json.loads((R/'evidence/all_profile_pharmacies/connected_profiles.json').read_text())
    results=json.loads((R/'evidence/dec03_validation/profile_results.json').read_text())['results']
    identities={}
    for path in (R/'data/reference/profile_identity_review').glob('*.json'):
        d=json.loads(path.read_text()); responses=d['responses']
        h=responses.get('history',{}).get('payload',{}).get('rxcuiStatusHistory',{})
        n=responses.get('ndc_status',{}).get('payload',{}).get('ndcStatus',{})
        identities[d['rxcui']]={
            'active_concept':h.get('metaData',{}).get('status')=='Active',
            'ndc_matches_rxcui':n.get('rxcui')==d['rxcui'],
            'supplied_ndc':d['supplied']['ndc'],
            'reference_name':h.get('attributes',{}).get('name'),
            'source_urls':[v['url'] for v in responses.values()],
            'reference_file':str(path.relative_to(R))}
    rows=[]
    for profile in profiles:
        t=profile['tier1']; result=results[profile['profile_id']]
        blockers=[];verified=[]
        if t['extra_help_status']=='Yes':blockers.append('Expected scope exclusion: Extra Help is Yes; subsidy modeling is not part of this release.')
        elif t['extra_help_status']!='No':blockers.append('Expected scope exclusion: Extra Help is not confirmed No; no additional answer is needed for this release.')
        seasonal=[i for i,m in enumerate(t['medications'],1) if m.get('assume_year_round_use') is not True]
        if seasonal:blockers.append('Expected scope exclusion: non-year-round use for medication(s) '+', '.join(map(str,seasonal))+'; non-year-round schedules are not part of this release.')
        for i,m in enumerate(t['medications'],1):
            identity=identities.get(m['rxcui'])
            if identity and identity['active_concept'] and identity['ndc_matches_rxcui'] and identity['supplied_ndc']==m['ndc']:
                verified.append({'medication_index':i,'rxcui':m['rxcui'],'ndc':m['ndc'],**identity})
        if verified:blockers.append('Verified drug(s) absent from the loaded CMS formularies: '+', '.join(x['rxcui'] for x in verified)+'. Exact-product plan/pricing data are required; generic substitution is not an identity correction.')
        errors=result.get('errors',[])
        if any('unsupported_medication_type' in e for e in errors):blockers.append('Expected medication-form exclusion; no liquid/device conversion or new form support is enabled.')
        if any(any(term in e for term in ('medication_name','strength','Strength','dosage_form')) for e in errors):blockers.append('Name/strength/form discrepancies need exact-product reconciliation; combination ingredient order and release characteristics must be preserved.')
        if result['status']=='completed':
            reasons=Counter(code for p in result['plans'] for code in p['issue_codes'])
        else:reasons={}
        rows.append({'profile_id':profile['profile_id'],'engine_status':result['status'],
                     'plans_estimated':result.get('coverage_summary',{}).get('plans_estimated',0),
                     'verified_out_of_catalog_products':verified,'required_resolution':blockers,
                     'engine_input_errors':errors,'plan_issue_counts':dict(reasons)})
    assert len(rows)==30
    assert all(row['required_resolution'] for row in rows if row['engine_status']=='invalid_or_unsupported_input')
    out={'scope':'Diagnostic detail; final_scope_review.json is the authoritative release classification. Exclusions are not unfinished work.',
         'verified_active_out_of_catalog_concepts':sum(v['active_concept'] and v['ndc_matches_rxcui'] for v in identities.values()),
         'unknown_extra_help_profiles':[p['profile_id'] for p in profiles if p['tier1']['extra_help_status'] not in ('Yes','No')],
         'non_year_round_profiles':[p['profile_id'] for p in profiles if any(m.get('assume_year_round_use') is not True for m in p['tier1']['medications'])],
         'rows':rows}
    (R/'evidence/dec03_validation/profile_resolution_review.json').write_text(json.dumps(out,indent=2))
    print('Profiles assessed:',len(rows))
    print('Verified active concepts absent from loaded catalog:',out['verified_active_out_of_catalog_concepts'])
    print('Unknown Extra Help:',', '.join(out['unknown_extra_help_profiles']))
    print('Missing treatment duration:',', '.join(out['non_year_round_profiles']))
    return out
if __name__=='__main__':main()
