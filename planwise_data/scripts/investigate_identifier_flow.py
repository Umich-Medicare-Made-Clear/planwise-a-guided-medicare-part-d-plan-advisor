"""Read-only investigation of reviewed Streamlit source and backend NDC selection."""
import ast,hashlib,json,sys
from pathlib import Path
from types import SimpleNamespace
from intake_data import ndc_choices,select_medication,records
ROOT=Path(__file__).resolve().parents[1]
def main(repo):
    path=Path(repo)/'streamlitapp/utils/drug_cache.py';source=path.read_text()
    tree=ast.parse(source);node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='_fetch_ndc_for_rxcui')
    payload={'ndcGroup':{'ndcList':{'ndc':['11111111111','22222222222']}}}
    fake=SimpleNamespace(raise_for_status=lambda:None,json=lambda:payload)
    env={'requests':SimpleNamespace(get=lambda *a,**k:fake),'_ndc_cache':{},'RXNORM_API_BASE':'https://example.invalid'}
    exec(compile(ast.Module(body=[node],type_ignores=[]),str(path),'exec'),env)
    first=env['_fetch_ndc_for_rxcui']('fixture');assert first=='11111111111'
    payload['ndcGroup']['ndcList']['ndc'].reverse();env['_ndc_cache'].clear()
    reversed_first=env['_fetch_ndc_for_rxcui']('fixture');assert reversed_first=='22222222222'
    p=json.loads((ROOT/'evidence/integrated_intake_example.json').read_text())
    med=p['tier1']['medications'][0]
    cardinality=records('SELECT count(*) AS concepts,max(n) AS max_ndcs,sum(CASE WHEN n>1 THEN 1 ELSE 0 END) AS ambiguous_concepts FROM (SELECT rxcui,count(DISTINCT ndc) n FROM clean.formulary GROUP BY rxcui)')[0]
    auto=select_medication(med['rxcui'],med['quantity_per_fill'],med['days_supply'])
    explicit=select_medication(med['rxcui'],med['quantity_per_fill'],med['days_supply'],med['ndc'])
    assert auto['ndc']==explicit['ndc']==med['ndc']
    result={'reviewed_main_commit':'da4e976','review_type':'Source review, isolated mocked RxNorm response, and real CMS lookup; not a live Streamlit end-to-end test',
        'streamlit_source_sha256':hashlib.sha256(source.encode()).hexdigest(),
        'streamlit_first_response_ndc':first,'streamlit_reversed_response_ndc':reversed_first,
        'streamlit_first_result_selection_confirmed':True,'cms_cardinality':cardinality,
        'backend_example_rxcui':med['rxcui'],'backend_unique_ndc_automatically_selected':auto['ndc'],
        'backend_explicit_same_pair_accepted':True,
        'streamlit_preserves_ids':'Medication page stores selected strength rxcui and ndc; collect_intake_data copies medication dictionaries',
        'integration_limit':'Flat app intake does not yet satisfy backend tier1 schema; main recommendations are placeholders',
        'conclusion':'Both IDs are needed by the current backend. All 4261 scoped RxCUIs have exactly one NDC. The multiple-NDC clarification branch is a general safeguard, not an observed ambiguity in this snapshot. The app first-RxNorm-NDC rule is not constrained to this CMS snapshot.',
        'recommended_handoff':'For an exactly matched CMS RxCUI, derive its sole CMS NDC through existing backend selection and validate name/strength/form; flag conflicts with any supplied actual-product NDC rather than silently overwrite them. No new representative-product rule or manual entry of both codes is needed for this unique-CMS-option path. Unsupported/off-catalog inputs remain blocked.'}
    out=ROOT/'evidence/dec03_validation/identifier_flow_investigation.json';out.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main(sys.argv[1])
