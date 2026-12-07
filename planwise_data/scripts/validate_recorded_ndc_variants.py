"""Replay real official NLM examples offline through the complete cost engine."""
from pathlib import Path
from copy import deepcopy
import json
from ndc_crosswalk import resolve_ndc
from medication_mapping import compare_mapped_profile
from development_profiles import build_profiles
from cost_engine import compare_plans
ROOT=Path(__file__).resolve().parents[1]
def validate():
    examples=json.loads((ROOT/'evidence/dec03_validation/ndc_crosswalk_examples.json').read_text())
    base=build_profiles()['two_medications_30_days']; expected=compare_plans(base); results=[]
    for concept in examples['concepts']:
        index=next(i for i,m in enumerate(base['tier1']['medications']) if m['rxcui']==concept['rxcui'])
        for variant in concept['variants']:
            verified=resolve_ndc(variant['normalized_ndc'],expected_rxcui=concept['rxcui'])
            assert verified['reference_sha256']==variant['reference_sha256']
            profile=deepcopy(base);profile['tier1']['medications'][index]['ndc']=variant['normalized_ndc']
            sources=['cms_proxy']*len(profile['tier1']['medications']);sources[index]='actual_product'
            out=compare_mapped_profile(profile,ndc_sources=sources)
            assert out['engine_result']==expected
            assert out['mapping_audit'][index]['cms_proxy_ndc']==concept['cms_proxy_ndc']
            assert out['engine_result']['package_specific_price'] is False
            results.append({'ndc':variant['normalized_ndc'],'rxcui':concept['rxcui'],'cms_proxy_ndc':concept['cms_proxy_ndc'],'complete_engine_result_matches':True})
    assert len(results)>=4
    result={'mode':'Offline replay of saved official NLM responses','pricing_basis':expected['pricing_basis'],'checks':results}
    (ROOT/'evidence/dec03_validation/ndc_crosswalk_engine_checks.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))
    return result
if __name__=='__main__':validate()
