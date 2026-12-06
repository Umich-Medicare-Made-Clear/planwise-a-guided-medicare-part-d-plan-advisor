"""Conservative product gates. No medication whitelist controls eligibility."""
from pathlib import Path
import json,re
from decimal import Decimal
from intake_data import medication_details, records
ROOT=Path(__file__).resolve().parents[1]

# anything taken as a pill. the CMS price is per pill for these, same as plain tablets.
# inhalers, liquids, injections etc. are priced per gram or mL, and we'd need package sizes for those
PILL_FORMS=('Oral Tablet','Oral Capsule','Extended Release Oral Tablet','Extended Release Oral Capsule',
            'Delayed Release Oral Tablet','Delayed Release Oral Capsule','Chewable Tablet','Disintegrating Oral Tablet',
            'Tablet for Oral Suspension','Sublingual Tablet','Sublingual Film')

def product_support(med):
    info=medication_details(med['rxcui'])
    if info.get('termType') not in ('SCD','SBD') or info.get('rxnormDoseForm') not in PILL_FORMS:
        raise ValueError('unsupported_medication_type: only pills (tablets, capsules, films) with structured RxTerms information are supported')
    if re.search(r'insulin|vaccine|antigen|live attenuated',info.get('fullGenericName',''),re.I):
        raise ValueError('special_medication_rules: product requires separate rules')
    return {'status':'supported_type','dose_form':info['rxnormDoseForm'],'reference':f'reference.rxterms rxcui={med["rxcui"]}'}

def dispensing_fee(network,supply,med):
    """No fee-class inference from a clinical drug name or term type.

Equal fees need no brand/generic classification. Previously reviewed product
fee classifications remain usable; other unequal-fee records stay unavailable.
"""
    brand=network.get(f'brand_dispensing_fee_{supply}')
    generic=network.get(f'generic_dispensing_fee_{supply}')
    reviewed=(records('SELECT rxcui,fee_class FROM reference.dispensing_fee_classifications WHERE ndc=?',[med['ndc']]) or [None])[0]
    if reviewed and reviewed['rxcui']==med['rxcui']:
        value=network.get(f'{reviewed["fee_class"]}_dispensing_fee_{supply}')
        basis='reviewed_'+reviewed['fee_class']
    elif brand is not None and generic is not None and brand==generic:
        value=brand;basis='equal_brand_and_generic_fees'
    else:raise ValueError('dispensing_fee_classification_unresolved: brand and generic fees differ or are missing')
    if value is None or not Decimal(str(value)).is_finite() or value<0:
        raise ValueError('dispensing_fee_missing_or_invalid')
    return value,basis
