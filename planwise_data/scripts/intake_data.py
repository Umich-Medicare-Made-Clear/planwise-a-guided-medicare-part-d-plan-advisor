"""Connect Taylor's tiered intake to the prepared CMS database."""
from pathlib import Path
import json,math,datetime,re,functools
from decimal import Decimal
import duckdb
R=Path(__file__).resolve().parents[1];DB=R/'data/planwise.duckdb'

def records(sql,params=None):
    """Read only lookups. Each query is run once per process and remembered, opening the database
    every time was most of the time compare_plans() took. Callers get copies, so changing a row is safe.
    If a script writes to the database and then reads it back here, call _cached_records.cache_clear() in between."""
    return [dict(r) for r in _cached_records(sql,tuple(params or ()))]

@functools.lru_cache(maxsize=4096)
def _cached_records(sql,params):
    with duckdb.connect(str(DB),read_only=True) as con:
        cur=con.execute(sql,list(params))
        return tuple(dict(zip([x[0] for x in cur.description],row)) for row in cur.fetchall())

def load_catalogs():
    meds=records("SELECT rxcui,name AS display_name,tty FROM clean.drug_catalog WHERE name_status='mapped' ORDER BY name")
    # all michigan network pharmacies from download_pharmacies.py, dba names count as aliases
    pharmacies=records("SELECT pharmacy_number AS location_id,pharmacy_number,npi,organization_name,address,city,state,zip_code,network_zip AS source_network_zip,other_names AS verified_aliases FROM reference.pharmacies WHERE found AND nppes_status='A' ORDER BY organization_name,address")
    for p in pharmacies:p['location_name']=f"{p['organization_name']} — {p['address']}, {p['city']}, {p['state']} {p['zip_code']}"
    # verified pharmacies replace directory rows with the same id
    by_id={p['location_id']:p for p in pharmacies}
    for p in records("SELECT location_id,pharmacy_number,npi,organization_name,address,city,state,zip_code,source_network_zip,location_name,verified_aliases,source_url,retrieved_utc::VARCHAR AS retrieved_utc FROM reference.pharmacy_verified"):by_id[p['location_id']]=p
    pharmacies=list(by_id.values())
    return meds,pharmacies

def medication_details(rxcui,allow_network=False):
    """Reads saved RxTerms details from reference.rxterms. allow_network isn't used anymore, kept for old callers."""
    if not records('SELECT rxcui FROM clean.drug_catalog WHERE rxcui=?',[str(rxcui)]):raise ValueError('RXCUI is not in the Michigan formulary catalog.')
    saved=records('SELECT payload FROM reference.rxterms WHERE rxcui=?',[str(rxcui)])
    if not saved:raise ValueError('Structured strength/form not cached. Run scripts/download_rxterms.py; do not guess from the name.')
    data=json.loads(saved[0]['payload']).get('rxtermsProperties') or {}
    if str(data.get('rxcui'))!=str(rxcui) or not data.get('strength') or not data.get('rxnormDoseForm'):
        raise ValueError('Structured strength/form is unavailable; clarify the medication rather than inventing values.')
    if data.get('suppress') not in ('',None,'N'):raise ValueError('RxTerms product is suppressed; review before selection.')
    return data

def ndc_choices(rxcui):
    return [r['ndc'] for r in records('SELECT DISTINCT ndc FROM clean.formulary WHERE rxcui=? ORDER BY ndc',[str(rxcui)])]

def valid_quantity_and_days(quantity,days_supply):
    try:
        if isinstance(quantity,bool) or isinstance(days_supply,bool):return False
        q=float(quantity);d=float(days_supply)
        return math.isfinite(q) and math.isfinite(d) and q>0 and d>0 and d.is_integer()
    except (TypeError,ValueError,OverflowError):return False

def select_medication(rxcui,quantity_per_fill,days_supply,ndc=None,assume_year_round_use=True,allow_network=False):
    if not valid_quantity_and_days(quantity_per_fill,days_supply):raise ValueError('Quantity must be finite and positive; days supply must be a positive whole number.')
    if int(days_supply) not in (30,60,90):raise ValueError('This prototype currently maps 30, 60 or 90 days only.')
    if not isinstance(assume_year_round_use,bool):raise ValueError('Year-round-use assumption must be True or False.')
    drug=records('SELECT rxcui,name,tty FROM clean.drug_catalog WHERE rxcui=?',[str(rxcui)])
    if len(drug)!=1:raise ValueError('Select a specific RXCUI from the catalog.')
    options=ndc_choices(rxcui)
    if not options:raise ValueError('No CMS proxy NDC is available for this RXCUI in the loaded formulary.')
    if ndc is None:
        if len(options)!=1:raise ValueError('Multiple NDCs require explicit product selection: '+', '.join(options))
        ndc=options[0]
    if ndc not in options:raise ValueError('NDC does not belong to the selected CMS medication.')
    info=medication_details(rxcui,allow_network)
    return {'medication_name':drug[0]['name'],'rxcui':str(rxcui),'ndc':ndc,'strength':info['strength'],'dosage_form':info['rxnormDoseForm'],'quantity_per_fill':float(quantity_per_fill),'days_supply':int(days_supply),'assume_year_round_use':assume_year_round_use}

def normalized_text(value):
    return re.sub(r'[^a-z0-9]', '', str(value).lower())


def strength_value(value):
    match=re.fullmatch(r'\s*(\d+(?:\.\d+)?|\.\d+)\s*(mg|ug|mcg|µg)(?:/1)?\s*',str(value),re.I)
    if not match:raise ValueError('Strength requires an unambiguous single mg or microgram amount per tablet.')
    value=Decimal(match[1])
    return value if match[2].lower()=='mg' else value/1000


def normalize_medication(med):
    if not isinstance(med,dict):raise ValueError('Medication must be a record.')
    if not isinstance(med.get('rxcui'),str) or not isinstance(med.get('ndc'),str):
        raise ValueError('Medication identifiers must be strings.')
    expected=select_medication(med.get('rxcui'),med.get('quantity_per_fill'),med.get('days_supply'),med.get('ndc'),med.get('assume_year_round_use'))
    info=medication_details(med['rxcui'])
    aliases=[expected['medication_name'],info.get('fullName','')]
    if info.get('termType')=='SBD':aliases.append(info.get('brandName',''))
    elif info.get('termType')=='SCD':
        aliases.append(re.split(r'\s+\d',info.get('fullGenericName',''),maxsplit=1)[0])
    if not med.get('medication_name') or normalized_text(med['medication_name']) not in {normalized_text(v) for v in aliases if v}:
        raise ValueError('medication_name does not match the selected catalog record; no brand/generic substitution was made.')
    if med.get('strength')!=expected['strength'] and strength_value(med.get('strength'))!=strength_value(expected['strength']):
        raise ValueError('strength does not match the selected catalog record.')
    forms={normalized_text(expected['dosage_form'])}
    if expected['dosage_form']=='Oral Tablet':forms.update(('tablet','tabletfilmcoated'))
    if normalized_text(med.get('dosage_form')) not in forms:raise ValueError('dosage_form does not match the selected catalog record.')
    return expected


def validate_selected_medications(medications):
    errors=[]
    for i,med in enumerate(medications,1):
        try:normalize_medication(med)
        except (ValueError,TypeError,KeyError) as exc:errors.append(f'Medication {i}: {exc}')
    return errors


def normalize_pharmacy(pharmacy):
    if not isinstance(pharmacy,dict):raise ValueError('Select a pharmacy record.')
    number=pharmacy.get('pharmacy_number') or pharmacy.get('location_id')
    if not isinstance(number,str):raise ValueError('Pharmacy identifier must be a string.')
    if pharmacy.get('location_id') not in (None,number):raise ValueError('Pharmacy identifiers conflict.')
    _,options=load_catalogs();matched=[p for p in options if p['location_id']==number]
    if len(matched)!=1:raise ValueError('pharmacy_reference_missing: fetch and verify this pharmacy identifier before calculating costs.')
    p=matched[0]
    if pharmacy.get('npi') not in (None,p['npi']):raise ValueError('Pharmacy identifiers conflict.')
    names=[p['location_name'],p['organization_name']]+p.get('verified_aliases',[])
    if not pharmacy.get('location_name') or normalized_text(pharmacy['location_name']) not in {normalized_text(x) for x in names}:
        raise ValueError('pharmacy_identity_conflict: name does not match the verified identifier; confirm the intended location.')
    for field in ('address','city','zip_code'):
        if field in pharmacy and normalized_text(pharmacy[field])!=normalized_text(p[field]):
            raise ValueError('pharmacy_identity_conflict: '+field+' does not match the verified identifier; confirm the intended location.')
    if pharmacy.get('zip_code')!=p['zip_code']:raise ValueError('Pharmacy ZIP is required and must match the verified location.')
    if not records('SELECT 1 FROM clean.pharmacy_network WHERE pharmacy_number=? LIMIT 1',[number]):
        raise ValueError('Pharmacy identifier has no records in the CMS network snapshot.')
    return dict(p)


def validate_pharmacy(pharmacy):
    try:normalize_pharmacy(pharmacy);return []
    except (ValueError,TypeError,KeyError) as exc:return [str(exc)]


def plan_input_preview(intake):
    """Plan-by-medication linkage; never ranks plans or calculates annual costs."""
    t=intake['tier1']
    if t['extra_help_status']!='No':return []
    result=[]
    for med in t['medications']:
        rows=records('''SELECT p.contract_id,p.plan_id,p.plan_name,p.premium,p.deductible,
        d.rxcui,d.ndc,d.drug_name,d.tier,d.days_supply,d.unit_cost,d.cost_type_pref,d.cost_amt_pref,d.cost_type_nonpref,d.cost_amt_nonpref,
        d.prior_authorization_yn,d.step_therapy_yn,d.quantity_limit_yn,
        n.pharmacy_number,n.preferred_status_retail,
        CASE WHEN n.pharmacy_number IS NULL THEN 'pharmacy_not_in_network'
             WHEN n.pharmacy_retail<>'Y' THEN 'retail_channel_not_supported'
             WHEN d.ndc IS NULL THEN 'drug_or_supply_not_available'
             ELSE d.input_status END AS data_status
        FROM clean.plans p LEFT JOIN clean.plan_drug_cost_inputs d
          ON p.contract_id=d.contract_id AND p.plan_id=d.plan_id AND p.segment_id=d.segment_id AND d.rxcui=? AND d.ndc=? AND d.days_supply=?
        LEFT JOIN clean.pharmacy_network n
          ON p.contract_id=n.contract_id AND p.plan_id=n.plan_id AND p.segment_id=n.segment_id AND n.pharmacy_number=?
        ORDER BY p.contract_id,p.plan_id''',[med['rxcui'],med['ndc'],med['days_supply'],t['pharmacy_location']['pharmacy_number']])
        for row in rows:
            row['requested_medication']=med['medication_name'];row['quantity_per_fill']=med['quantity_per_fill']
        result.extend(rows)
    return result
