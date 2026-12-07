"""Verified exact NDC -> RxCUI resolution using cached official NLM responses."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import re
import tempfile
import requests

CACHE_DIR = Path(__file__).resolve().parents[1] / 'data/reference/ndc_crosswalk'
BASE_URL = 'https://rxnav.nlm.nih.gov/REST/ndcstatus.json'

class CrosswalkError(ValueError):
    def __init__(self, code, message):
        self.code = code
        super().__init__(message)


def normalize_ndc(value):
    """Preserve leading zeroes; pad only an explicitly segmented 10-digit NDC."""
    if not isinstance(value, str):
        raise CrosswalkError('invalid_ndc', 'NDC must be a string preserving leading zeroes.')
    value = value.strip()
    if re.fullmatch(r'[0-9]{11}', value):
        return value
    if re.fullmatch(r'[0-9]+-[0-9]+-[0-9]+', value):
        parts = value.split('-')
        if tuple(map(len, parts)) in ((4,4,2), (5,3,2), (5,4,1), (5,4,2)):
            return ''.join(part.zfill(width) for part,width in zip(parts,(5,4,2)))
    raise CrosswalkError('invalid_ndc', 'Use 11 digits or an unambiguous hyphenated NDC; unsegmented 10-digit codes are not guessed.')


def resolve_ndc(ndc, *, expected_rxcui=None, allow_network=False, refresh=False):
    """Verify exact current association as of reference retrieval; no history fallback.

    Offline by default. allow_network=True retrieves uncached references;
    refresh=True explicitly refreshes an existing reference and requires network
    permission. Frozen cache use is auditable, not a claim of live verification.
    """
    normalized = normalize_ndc(ndc)
    if expected_rxcui is not None and (not isinstance(expected_rxcui,str) or not re.fullmatch(r'[0-9]+',expected_rxcui)):
        raise CrosswalkError('invalid_rxcui','Expected RxCUI must be a digit string.')
    path = CACHE_DIR / (normalized + '.json')
    url = BASE_URL + '?ndc=' + normalized + '&altpkg=0'
    if refresh and not allow_network:
        raise CrosswalkError('ndc_verification_unavailable','Refresh requires explicit network access.')
    if refresh or not path.exists():
        if not allow_network:
            raise CrosswalkError('ndc_verification_unavailable','No cached official NDC reference; retrieve it explicitly with allow_network=True.')
        try:
            response = requests.get(url, timeout=25)
            response.raise_for_status()
            payload = response.json()
        except (requests.RequestException, ValueError) as exc:
            raise CrosswalkError('ndc_verification_unavailable','Official NLM verification failed; no mapping was inferred.') from exc
        reference = {'source_url':url,'retrieved_utc':datetime.now(timezone.utc).isoformat(),
                     'requested_ndc':normalized,'payload':payload}
        CACHE_DIR.mkdir(parents=True,exist_ok=True)
        with tempfile.NamedTemporaryFile(mode='w',dir=CACHE_DIR,delete=False,encoding='utf-8') as stream:
            json.dump(reference,stream,indent=2); temporary=stream.name
        os.replace(temporary,path)
    try:
        raw = path.read_bytes()
        reference = json.loads(raw)
        if reference['requested_ndc'] != normalized or reference['source_url'] not in (url, BASE_URL + '?ndc=' + normalized):
            raise ValueError('Reference identity mismatch')
        datetime.fromisoformat(reference['retrieved_utc'])
        status = reference['payload']['ndcStatus']
        if not isinstance(status,dict):raise ValueError('Invalid status record')
    except (OSError,ValueError,KeyError,TypeError) as exc:
        raise CrosswalkError('invalid_ndc_reference','Cached NDC reference is invalid; explicitly refresh before use.') from exc
    if status.get('ndc11') != normalized or status.get('altNdc') != 'N':
        raise CrosswalkError('ndc_reference_mismatch','Response does not identify the exact requested package NDC.')
    if (status.get('status') != 'ACTIVE' or status.get('active') != 'YES'
            or status.get('rxnormNdc') != 'YES' or status.get('conceptStatus') != 'ACTIVE'):
        raise CrosswalkError('ndc_not_active','NDC lacks a current active RxNorm association; obsolete, unknown, alien and remapped references require review.')
    rxcui = status.get('rxcui')
    if not isinstance(rxcui,str) or not re.fullmatch(r'[0-9]+',rxcui):
        raise CrosswalkError('ambiguous_ndc_mapping','Official reference lacks one exact active RxCUI.')
    if expected_rxcui is not None and rxcui != expected_rxcui:
        raise CrosswalkError('ndc_rxcui_conflict','Verified NDC belongs to RxCUI '+rxcui+', not the supplied '+expected_rxcui+'. No substitution was made.')
    return {'normalized_ndc':normalized,'rxcui':rxcui,'concept_name':status.get('conceptName'),
            'verification_status':'verified_at_retrieval','source_url':reference['source_url'],
            'retrieved_utc':reference['retrieved_utc'],'reference_sha256':hashlib.sha256(raw).hexdigest(),
            'reference_file':'data/reference/ndc_crosswalk/'+path.name}
