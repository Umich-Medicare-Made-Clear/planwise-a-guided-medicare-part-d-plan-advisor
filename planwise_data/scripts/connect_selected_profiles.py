"""Reproduce source-verified pharmacy corrections for development profiles 008 and 026.
The tests use the original and connected profiles this writes.
Uses saved official lookup responses; no network requests during calculation.
"""
import json
from pathlib import Path
from copy import deepcopy
import duckdb
from intake_data import normalize_medication,normalize_pharmacy
from cost_engine import json_default,ROOT

REF=ROOT/'data/reference/weekend'
OUT=ROOT/'evidence/selected_profiles';OUT.mkdir(exist_ok=True)
def save(name,value):
    (OUT/name).write_text(json.dumps(value,indent=2,default=json_default)+'\n')

def verified_location(wrapper,expected_npi,expected_address):
    matches=[x for x in wrapper['payload'].get('results',[]) if str(x['number'])==expected_npi]
    if len(matches)!=1:raise ValueError('NPPES identifier missing or ambiguous')
    row=matches[0]
    assert row['basic']['status']=='A' and any(x['code'].startswith('3336') for x in row['taxonomies'])
    addresses=[x for x in row['addresses'] if x['address_purpose']=='LOCATION' and x['state']=='MI' and x['address_1']==expected_address]
    assert len(addresses)==1
    a=addresses[0];number='10'+expected_npi;zipcode=a['postal_code'][:5]
    with duckdb.connect(str(ROOT/'data/planwise.duckdb'),read_only=True) as con:
        networks=con.execute('SELECT DISTINCT pharmacy_zipcode FROM clean.pharmacy_network WHERE pharmacy_number=?',[number]).fetchall()
    assert (zipcode,) in networks,'No matching CMS pharmacy ZIP for verified identifier'
    org=row['basic']['organization_name'];address=a['address_1']
    if a.get('address_2'):address+=' '+a['address_2']
    return dict(location_id=number,pharmacy_number=number,npi=expected_npi,organization_name=org,address=address,city=a['city'],state='MI',zip_code=zipcode,source_network_zip=zipcode,location_name=f'{org} — {address}, {a["city"]}, MI {zipcode}',verified_aliases=[x['organization_name'] for x in row.get('other_names',[])],source_url=wrapper['source_url'],retrieved_utc=wrapper['retrieved_utc'])

if __name__=='__main__':
    all_profiles=json.loads((REF/'profiles.json').read_text())['payload']
    chosen={p['profile_id']:p for p in all_profiles if p['profile_id'] in ('MI_SYN_008','MI_SYN_026')}
    config={'MI_SYN_008':('named_008.json','1649723263','555 MICHIGAN ST NE STE 100'), 'MI_SYN_026':('named_026.json','1639576135','3089 E WALTON BLVD')}
    locations={key:verified_location(json.loads((REF/f).read_text()),npi,address) for key,(f,npi,address) in config.items()}
    cache=ROOT/'data/reference/pharmacy_verified.json'
    old=json.loads(cache.read_text()) if cache.exists() else []
    by_id={p['location_id']:p for p in old}
    by_id.update({p['location_id']:p for p in locations.values()})
    cache.write_text(json.dumps(list(by_id.values()),indent=2)+'\n')
    for pid,p in chosen.items():
        save(pid+'_original.json',p)
        corrected=deepcopy(p);corrected['tier1']['pharmacy_location']=locations[pid]
        corrected['tier1']['medications']=[normalize_medication(m) for m in p['tier1']['medications']]
        normalize_pharmacy(corrected['tier1']['pharmacy_location'])
        corrected.pop('scope_checks',None);corrected.pop('pharmacy_network_status',None)
        corrected['development_note']='Source-verified pharmacy identifier correction; original profile retained. Not held-out evaluation.'
        save(pid+'_connected.json',corrected)
