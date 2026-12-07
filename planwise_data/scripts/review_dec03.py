"""Read-only backend review of saved Nov 28 profiles; writes separate evidence only."""
import hashlib, json
from datetime import datetime, timezone
from pathlib import Path
import duckdb
from cost_engine import compare_profiles, json_default, ROOT

OUT=ROOT/'evidence/dec03_validation'
REF=ROOT/'data/reference/weekend'
TARGETS={12,13,15,18,28,29}

def save(name, data):
    (OUT/name).write_text(json.dumps(data,indent=2,default=json_default)+'\n')

def main():
    OUT.mkdir(exist_ok=True)
    original=json.loads((REF/'profiles.json').read_text())['payload']
    connected=json.loads((ROOT/'evidence/all_profile_pharmacies/connected_profiles.json').read_text())
    assert len(original)==len(connected)==30
    originals={p['profile_id']:p for p in original}
    assert set(originals)=={p['profile_id'] for p in connected}
    for p in connected:
        assert p['tier1']['medications']==originals[p['profile_id']]['tier1']['medications']
    audit=[]
    with duckdb.connect(str(ROOT/'data/planwise.duckdb'),read_only=True) as c:
        for p in original:
            if int(p['profile_id'][-3:]) not in TARGETS: continue
            ph=p['tier1']['pharmacy_location']; records={}
            names=['zip_'+ph['zip_code'], 'npi_'+ph['location_id'][2:]]
            names += {12:['cvs7385'],13:['am'],15:['central'],18:[],28:['anderson'],29:['bellaire']}[int(p['profile_id'][-3:])]
            for name in names:
                path=REF/'all_pharmacies'/(name+'.json')
                if not path.exists(): continue
                w=json.loads(path.read_text())
                for x in w['payload'].get('results',[]):
                    if x.get('enumeration_type')!='NPI-2': continue
                    npi=str(x['number']); pid='10'+npi
                    locations=[a for a in x['addresses'] if a['address_purpose']=='LOCATION']
                    rows=c.execute('SELECT contract_id,plan_id,segment_id,pharmacy_zipcode,pharmacy_retail,in_area_flag FROM clean.pharmacy_network WHERE pharmacy_number=? ORDER BY ALL',[pid]).fetchall()
                    records[npi]={'npi':npi,'cms_pharmacy_number':pid,'organization':x['basic'].get('organization_name'),'aliases':x.get('other_names',[]),'registry_status':x['basic'].get('status'),'locations':locations,'taxonomies':x.get('taxonomies',[]),'network_rows':rows,'network_plan_count':len({tuple(r[:3]) for r in rows}),'source_url':w['source_url'],'retrieved_utc':w['retrieved_utc']}
            audit.append({'profile_id':p['profile_id'],'original_pharmacy':ph,'registry_records_for_review_only':list(records.values()),'applied':True,'applied_change_evidence':'../all_profile_pharmacies/pharmacy_audit.json'})
        quality={}
        for table,keys in [('plans','contract_id,plan_id,segment_id'),('pharmacy_network','contract_id,plan_id,segment_id,pharmacy_number'),('insulin_cost','contract_id,plan_id,segment_id,tier,days_supply'),('excluded_drugs','contract_id,plan_id,rxcui'),('indications','contract_id,plan_id,rxcui,disease')]:
            quality[table+'_duplicate_keys']=c.execute(f'SELECT count(*) FROM (SELECT {keys},count(*) n FROM clean.{table} GROUP BY ALL HAVING count(*)>1)').fetchone()[0]
        quality['plans']=c.execute('SELECT count(*) FROM clean.plans').fetchone()[0]
        quality['join_row_multiplication']=c.execute('SELECT (SELECT count(*) FROM clean.plan_drug_cost_inputs)-(SELECT count(*) FROM clean.plan_drug_prices)').fetchone()[0]
        quality['thirty_day_missing_cost_sharing']=c.execute("SELECT count(*) FROM clean.plan_drug_cost_inputs WHERE input_status='missing_cost_sharing' AND days_supply=30").fetchone()[0]
        assert quality['plans']==12 and all(v==0 for k,v in quality.items() if k!='plans')
    save('pharmacy_review.json',audit)
    save('database_checks.json',quality)
    results=compare_profiles({p['profile_id']:p for p in connected})
    save('profile_results.json',results)
    rows=[]
    for pid,r in results['results'].items():
        for p in r['plans']:
            rows.append({'profile_id':pid,**{k:p[k] for k in ('contract_id','plan_id','segment_id','plan_name','status','annual_total','annual_premium','annual_medication_cost','issue_codes','unavailable_reasons')}})
    save('plan_estimates_for_alex.json',{'purpose':'Provisional internal development output; not Plan Finder validation. Missing totals are unavailable, never zero. Input-blocked profiles have no plan rows; see profile_summary.json.','rows':rows})
    save('profile_summary.json',results['summary'])
    paths=[ROOT/'data/planwise.duckdb', REF/'profiles.json',ROOT/'evidence/all_profile_pharmacies/connected_profiles.json',*sorted((ROOT/'scripts').glob('*.py')),*sorted((ROOT/'tests').glob('*.py'))]
    save('manifest.json',{'run_utc':datetime.now(timezone.utc).isoformat(),'profile_source_date':'2026-11-28','remote_head_verified':False,'sha256':{str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}})
    print(json.dumps(results['summary'],indent=2))

if __name__=='__main__':main()
