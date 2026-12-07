"""Resolve validated medication identity to a frozen CMS proxy; no app or LLM calls."""
from copy import deepcopy
import re
from intake_data import ndc_choices, normalize_medication
from product_support import product_support
from ndc_crosswalk import resolve_ndc, CrosswalkError
from intake_data import medication_details


class MappingError(ValueError):
    def __init__(self, code, message):
        self.code = code
        super().__init__(f'{code}: {message}')


def map_medication(medication, *, ndc_source, allow_network=False, refresh=False):
    """Return {medication, mapping_audit}; input uses backend medication field names.

    ndc_source: cms_proxy, rxnorm_lookup, none, or actual_product.
    Incoming product and RxNorm-lookup NDCs must resolve to one exact active
    RxCUI through the official crosswalk. Offline by default; explicit network
    retrieval is supported. CMS prices remain proxy-based estimates.
    """
    if not isinstance(medication, dict):
        raise MappingError('invalid_input', 'Medication must be a record.')
    original = deepcopy(medication)
    rxcui = original.get('rxcui')
    if ndc_source not in ('cms_proxy', 'rxnorm_lookup', 'none', 'actual_product'):
        raise MappingError('unknown_ndc_source', 'Identify where the incoming NDC came from.')
    supplied = original.get('ndc')
    verification = None
    if ndc_source in ('actual_product', 'rxnorm_lookup'):
        try:
            verification = resolve_ndc(supplied, expected_rxcui=rxcui,
                                       allow_network=allow_network, refresh=refresh)
        except CrosswalkError as exc:
            raise MappingError(exc.code, str(exc)) from exc
        rxcui = verification['rxcui']
    elif not isinstance(rxcui, str) or not re.fullmatch(r'[0-9]+', rxcui):
        raise MappingError('invalid_rxcui', 'Provide the exact product RxCUI as a string.')
    if ndc_source == 'none' and supplied not in (None, ''):
        raise MappingError('conflicting_ndc_source', 'An NDC was supplied with source none.')
    if ndc_source == 'cms_proxy' and (not isinstance(supplied,str) or not re.fullmatch(r'[0-9]{11}',supplied)):
        raise MappingError('invalid_ndc', 'CMS proxy must be an 11-digit string.')
    choices = ndc_choices(rxcui)
    if not choices:
        raise MappingError('no_cms_match', 'This exact RxCUI is absent from the loaded CMS formulary.')
    if ndc_source == 'cms_proxy':
        if supplied not in choices:
            raise MappingError('cms_pair_conflict', 'The supplied CMS pair does not match the frozen formulary.')
        proxy = supplied
    elif len(choices) == 1:
        proxy = choices[0]
    else:
        raise MappingError('ambiguous_cms_mapping', 'Multiple CMS proxies exist; a reviewed selection rule is required.')
    candidate = deepcopy(original)
    candidate['ndc'] = proxy
    candidate['rxcui'] = rxcui
    try:
        if allow_network:
            medication_details(rxcui, allow_network=True)
        canonical = normalize_medication(candidate)
        product_support(canonical)
        if canonical['assume_year_round_use'] is not True:
            raise ValueError('This cost engine requires explicitly confirmed year-round use.')
    except ValueError as exc:
        raise MappingError('medication_validation_failed', str(exc)) from exc
    return {
        'medication': canonical,
        'mapping_audit': {
            'status': 'mapped', 'original_medication': original,
            'ndc_source': ndc_source, 'rxcui': rxcui,
            'cms_proxy_ndc': proxy, 'cms_source': 'CMS 2026 Q3; loaded Michigan formularies',
            'lookup_ndc_relationship_verified': True if verification else None,
            'ndc_verification': verification,
            'pricing_basis': 'CMS-based estimate using proxy NDC; not a package-specific pharmacy quote',
        },
    }


def compare_mapped_profile(profile, *, ndc_sources, allow_network=False, refresh=False):
    """Backend entry point: resolve every medication, then run the cost engine.

    Accepts tiered backend intake, not raw UI answers. Sources must align with
    the medication list. No partial list is priced if any mapping fails.
    Audit information is returned alongside (not inside) the engine result.
    """
    from cost_engine import compare_plans
    original = deepcopy(profile)
    invalid = lambda errors: {'engine_result': {
        'status': 'invalid_or_unsupported_input', 'errors': errors, 'plans': []},
        'mapping_audit': audits, 'original_intake': original}
    audits = []
    if not isinstance(profile, dict) or not isinstance(profile.get('tier1'), dict):
        return invalid(['Profile must contain a tier1 record.'])
    meds = profile['tier1'].get('medications')
    if not isinstance(meds, list):
        return invalid(['Medication list is required.'])
    if not isinstance(ndc_sources, list) or len(ndc_sources) != len(meds):
        return invalid(['Provide one explicit NDC source for each medication.'])
    resolved, errors = [], []
    for index, (med, source) in enumerate(zip(meds, ndc_sources), 1):
        try:
            result = map_medication(med, ndc_source=source, allow_network=allow_network, refresh=refresh)
            resolved.append(result['medication'])
            audits.append({'medication_index': index, **result['mapping_audit']})
        except MappingError as exc:
            errors.append(f'Medication {index}: {exc}')
            audits.append({'medication_index': index, 'status': 'unresolved',
                           'code': exc.code, 'reason': str(exc),
                           'original_medication': deepcopy(med), 'ndc_source': source})
    if errors:
        return invalid(errors)
    normalized = deepcopy(profile)
    normalized['tier1']['medications'] = resolved
    return {'engine_result': compare_plans(normalized), 'mapping_audit': audits,
            'original_intake': original}
