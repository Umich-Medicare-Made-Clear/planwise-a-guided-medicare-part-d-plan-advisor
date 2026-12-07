"""Fetch missing official RxTerms metadata for existing, in-catalog profile concepts."""
import json
from concurrent.futures import ThreadPoolExecutor
from intake_data import R, medication_details, records

def main():
    profiles=json.loads((R/'evidence/all_profile_pharmacies/connected_profiles.json').read_text())
    ids=sorted({m['rxcui'] for p in profiles for m in p['tier1']['medications']})
    catalog={r['rxcui'] for r in records('SELECT rxcui FROM clean.drug_catalog')}
    def fetch(ident):
        path=R/'data/reference/rxterms'/f'{ident}.json'
        if ident not in catalog:return {'rxcui':ident,'status':'outside_loaded_catalog'}
        existed=path.exists()
        try:
            medication_details(ident,allow_network=True)
            return {'rxcui':ident,'status':'already_cached' if existed else 'fetched'}
        except Exception as exc:
            return {'rxcui':ident,'status':'unresolved','reason':str(exc)}
    with ThreadPoolExecutor(max_workers=4) as pool: rows=list(pool.map(fetch,ids))
    out={'scope':'Existing profile concepts only; medication selections unchanged','rows':rows}
    (R/'evidence/dec03_validation/reference_cache_review.json').write_text(json.dumps(out,indent=2))
    from collections import Counter
    print(dict(Counter(r['status'] for r in rows)))
if __name__=='__main__':main()
