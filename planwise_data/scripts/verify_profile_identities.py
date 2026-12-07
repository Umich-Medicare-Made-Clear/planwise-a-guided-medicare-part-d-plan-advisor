"""Explicit online verification of existing out-of-catalog profile identifiers. No input edits."""
import json,sys,datetime
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import requests
sys.path.insert(0,str(Path(__file__).resolve().parent))
from intake_data import records
r=Path(__file__).resolve().parents[1]; profiles=json.loads((r/'evidence/all_profile_pharmacies/connected_profiles.json').read_text())
meds={m['rxcui']:m for p in profiles for m in p['tier1']['medications']}
missing={i:m for i,m in meds.items() if not records('select rxcui from clean.drug_catalog where rxcui=?',[i])}
out=r/'data/reference/profile_identity_review';out.mkdir(exist_ok=True)
def fetch(item):
 i,m=item;result={'rxcui':i,'supplied':m,'retrieved_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'responses':{}}
 for name,url in [('history',f'https://rxnav.nlm.nih.gov/REST/rxcui/{i}/historystatus.json'),('rxterms',f'https://rxnav.nlm.nih.gov/REST/RxTerms/rxcui/{i}/allinfo.json'),('ndc_status',f'https://rxnav.nlm.nih.gov/REST/ndcstatus.json?ndc={m["ndc"]}')]:
  try:
   response=requests.get(url,timeout=25);response.raise_for_status();result['responses'][name]={'url':url,'payload':response.json()}
  except Exception as e:result['responses'][name]={'url':url,'error':str(e)}
 (out/(i+'.json')).write_text(json.dumps(result,indent=2))
 return i,result['responses'].get('history',{}).get('payload',{}),result['responses'].get('ndc_status',{}).get('payload',{})
with ThreadPoolExecutor(max_workers=4) as pool:
 for i,h,n in pool.map(fetch,missing.items()):print(i,json.dumps(h),json.dumps(n),flush=True)
