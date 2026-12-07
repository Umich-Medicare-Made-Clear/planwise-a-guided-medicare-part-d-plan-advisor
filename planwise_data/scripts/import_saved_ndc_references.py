"""Reuse previously retrieved official NLM references offline; no network requests."""
import json,hashlib
from pathlib import Path
from ndc_crosswalk import CACHE_DIR,BASE_URL,resolve_ndc
R=Path(__file__).resolve().parents[1]

def main():
    CACHE_DIR.mkdir(parents=True,exist_ok=True);checks=[]
    for path in sorted((R/'data/reference/profile_identity_review').glob('*.json')):
        old=json.loads(path.read_text());source=old['responses'].get('ndc_status',{})
        payload=source.get('payload',{});status=payload.get('ndcStatus',{})
        ndc=status.get('ndc11')
        if not ndc or source.get('url')!=BASE_URL+'?ndc='+ndc:continue
        target=CACHE_DIR/(ndc+'.json')
        # Do not replace newer fetched records with historical cached evidence.
        if not target.exists():
            ref={'requested_ndc':ndc,'source_url':source['url'],'retrieved_utc':old['retrieved_utc'],
                 'payload':payload,'imported_from':str(path.relative_to(R)),
                 'original_reference_sha256':hashlib.sha256(path.read_bytes()).hexdigest()}
            target.write_text(json.dumps(ref,indent=2))
        verified=resolve_ndc(ndc,expected_rxcui=old['rxcui'])
        checks.append(verified)
    result={'verification_mode':'Offline reuse of previously retrieved official NLM responses; no new live request',
            'verified_reference_count':len(checks),'references':checks}
    (R/'evidence/dec03_validation/ndc_crosswalk_recorded_checks.json').write_text(json.dumps(result,indent=2))
    print('Previously retrieved official references verified offline:',len(checks))
if __name__=='__main__':main()
