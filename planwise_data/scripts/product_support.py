"""Conservative product gates. No medication whitelist controls eligibility."""
from pathlib import Path
import json,re
from decimal import Decimal
from intake_data import medication_details, records
ROOT=Path(__file__).resolve().parents[1]

def product_support(med):
    info=medication_details(med['rxcui'])
    if info.get('termType') not in ('SCD','SBD') or info.get('route')!='Oral Pill' or info.get('rxnormDoseForm')!='Oral Tablet':
        raise ValueError('unsupported_medication_type: only conventional oral tablets with structured RxTerms information are supported')
    if re.search(r'insulin|vaccine|antigen|live attenuated',info.get('fullGenericName',''),re.I):
        raise ValueError('special_medication_rules: product requires separate rules')
    return {'status':'supported_type','dose_form':info['rxnormDoseForm'],'reference':f'data/reference/rxterms/{med["rxcui"]}.json'}

def dispensing_fee(network,supply,med):
    """No fee-class inference from a clinical drug name or term type.

Equal fees need no brand/generic classification. Previously reviewed product
fee classifications remain usable; other unequal-fee records stay unavailable.
"""
    brand=network.get(f'brand_dispensing_fee_{supply}')
    generic=network.get(f'generic_dispensing_fee_{supply}')
    catalog=json.loads((ROOT/'data/reference/dispensing_fee_classifications.json').read_text())
    reviewed=catalog.get(med['ndc'])
    if reviewed and reviewed['rxcui']==med['rxcui']:
        value=network.get(f'{reviewed["fee_class"]}_dispensing_fee_{supply}')
        basis='reviewed_'+reviewed['fee_class']
    elif brand is not None and generic is not None and brand==generic:
        value=brand;basis='equal_brand_and_generic_fees'
    else:raise ValueError('dispensing_fee_classification_unresolved: brand and generic fees differ or are missing')
    if value is None or not Decimal(str(value)).is_finite() or value<0:
        raise ValueError('dispensing_fee_missing_or_invalid')
    return value,basis
