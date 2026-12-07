"""Verify Taylor's 30 pharmacy inputs against saved official records and CMS.
No medication changes or cost estimates. Explicit reviewed identifier mapping;
ambiguous named locations remain blocked. Run after the saved lookup evidence
has been supplied. Updates the directory transactionally and saves provenance.
"""
import json,re
from copy import deepcopy
from pathlib import Path
import duckdb
from intake_data import normalize_pharmacy
ROOT=Path(__file__).resolve().parents[1]
REF=ROOT/'data/reference/weekend'
OUT=ROOT/'evidence/all_profile_pharmacies'
# Reviewed matches require equivalent street address and supporting organization
# or trading name, not merely a matching ZIP. Cases with changed identity remain
# excluded. For multiple providers at one address, the named CMS-network member
# is used (005,014,019); other candidates have no rows in the frozen network.
MATCHES={1:'1003301045',2:'1629373667',3:'1497014757',4:'1013429711',5:'1902275928',6:'1821517004',7:'1861796112',8:'1649723263',9:'1922118546',10:'1386992204',11:'1154840346',14:'1407241029',16:'1982012001',17:'1710135710',19:'1114972270',20:'1194019182',21:'1285716076',22:'1669865838',23:'1568562833',24:'1134746787',25:'1114037736',26:'1639576135',27:'1164871448',30:'1538180542'}
# Taylor's response, supplied by the user on December 3, authorizes these
# replacements and confirms the two address corrections. Original personas stay
# preserved; changes apply only to the derived working profiles.
APPROVED_CHANGES={
    13:('1578414355','8282 WOODWARD AVE','name_replacement','User authorized Puremed at the intended Detroit address on December 5; not an asserted A and M alias or ownership continuation.'),
    12:('1225138662','1037 WOODWARD AVE','replacement','Taylor approved replacement of closed CVS; preserve CVS chain and original ZIP.'),
    15:('1902284540','4248 RICHFIELD RD','address_correction','Taylor confirmed current address; original address was previous location.'),
    18:('1083401400','245 E WARWICK DR STE B','replacement','Taylor approved verified replacement; same city and ZIP, in-area retail in all 12 scoped plans.'),
    28:('1710067244','1108 MARQUETTE ST','address_correction','Taylor accepted either street suffix; use registry ST spelling.'),
    29:('1669572996','211 SOUTH DIVISION','replacement','Taylor approved verified replacement; same city and ZIP, in-area retail in all 12 scoped plans.'),
}
MATCHES.update({k:v[0] for k,v in APPROVED_CHANGES.items()})
UNRESOLVED={}

def norm(s):
    s=s.upper().replace('MARTIN LUTHER KING JR','MLK')
    for a,b in [('SUITE','STE'),('NORTH','N'),('SOUTH','S'),('EAST','E'),('WEST','W'),('STREET','ST'),('DRIVE','DR'),('ROAD','RD'),('AVENUE','AVE'),('PLAZA','PLZ'),('THIRD','3RD')]:s=re.sub(r'\b'+a+r'\b',b,s)
    return re.sub('[^A-Z0-9]','',s)
def save(name,v):
    (OUT/name).write_text(json.dumps(v,indent=2)+'\n')
def main():
    OUT.mkdir(exist_ok=True)
    profiles=json.loads((REF/'profiles.json').read_text())['payload']
    assert len(profiles)==30 and len({p['profile_id'] for p in profiles})==30
    verified=[];audit=[];connected=[];plan_checks=[]
    with duckdb.connect(str(ROOT/'data/planwise.duckdb'),read_only=True) as c:
        for p in profiles:
            number=int(p['profile_id'].rsplit('_',1)[1]);ph=p['tier1']['pharmacy_location'];new=deepcopy(p)
            entry={'profile_id':p['profile_id'],'original_pharmacy':ph}
            if number in UNRESOLVED:
                entry.update(status='needs_clarification',reason=UNRESOLVED[number])
                new['tier1']['pharmacy_location']=None
            else:
                wrapper=json.loads((REF/'all_pharmacies'/('zip_'+ph['zip_code']+'.json')).read_text())
                matches=[x for x in wrapper['payload']['results'] if str(x['number'])==MATCHES[number]]
                assert len(matches)==1
                v=matches[0];assert v['basic']['status']=='A' and any(t['code'].startswith('3336') for t in v['taxonomies'])
                loc=[a for a in v['addresses'] if a['address_purpose']=='LOCATION' and a['state']=='MI'];assert len(loc)==1
                a=loc[0];address=(a['address_1']+' '+a.get('address_2','')).strip()
                # Profile 023 omits the street suffix; named pharmacy and number agree.
                expected_address=APPROVED_CHANGES[number][1] if number in APPROVED_CHANGES else ph['address']
                assert norm(address)==norm(expected_address) or (number==23 and norm(address)==norm(expected_address+' ST'))
                assert a['postal_code'][:5]==ph['zip_code']
                npi=str(v['number']);pid='10'+npi
                rows=c.execute('SELECT contract_id,plan_id,segment_id,pharmacy_zipcode,pharmacy_retail,preferred_status_retail,in_area_flag FROM clean.pharmacy_network WHERE pharmacy_number=? ORDER BY contract_id,plan_id,segment_id',[pid]).fetchall()
                assert rows and all(x[3]==ph['zip_code'] for x in rows), (number,pid,rows)
                org=v['basic']['organization_name'];aliases=[x['organization_name'] for x in v.get('other_names',[]) if 'organization_name' in x]
                record=dict(location_id=pid,pharmacy_number=pid,npi=npi,organization_name=org,address=address,city=a['city'],state='MI',zip_code=a['postal_code'][:5],source_network_zip=ph['zip_code'],location_name=f'{org} — {address}, {a["city"]}, MI {ph["zip_code"]}',verified_aliases=aliases,source_url=wrapper['source_url'],retrieved_utc=wrapper['retrieved_utc'])
                verified.append(record);new['tier1']['pharmacy_location']=record
                entry.update(status='connected',verified_pharmacy=record,identifier_corrected=ph['location_id']!=pid,network_plan_count=len({x[:3] for x in rows}),reason='Named street location verified against official provider record and frozen CMS network. Registry spelling/current organization label retained.')
                if number in APPROVED_CHANGES:
                    assert all(x[4]=='Y' and x[6]==1 for x in rows)
                    entry.update(change_type=APPROVED_CHANGES[number][2], authorization=('User explicitly authorized Puremed replacement on December 5, 2026' if number==13 else 'Taylor response supplied by user; user instructed application on December 3, 2026'), reason=APPROVED_CHANGES[number][3]+' Identity from saved November 28 registry; network from frozen CMS Q3 snapshot.')
                for x in rows:plan_checks.append(dict(profile_id=p['profile_id'],pharmacy_number=pid,**dict(zip(['contract_id','plan_id','segment_id','pharmacy_zipcode','pharmacy_retail','preferred_status_retail','in_area_flag'],x))))
            new['pharmacy_connection']={k:entry[k] for k in ('status','reason')}
            new.pop('pharmacy_network_status',None);new.pop('scope_checks',None)
            audit.append(entry);connected.append(new)
    cache=ROOT/'data/reference/pharmacy_verified.json'
    merged={x['location_id']:x for x in json.loads(cache.read_text())} if cache.exists() else {}
    merged.update({x['location_id']:x for x in verified})
    # Persist to DuckDB as well so apps using the directory table directly see
    # the same confirmed locations as load_catalogs(). Existing entries remain.
    with duckdb.connect(str(ROOT/'data/planwise.duckdb')) as c:
        c.execute('BEGIN TRANSACTION')
        try:
            for v in merged.values():
                c.execute('DELETE FROM clean.pharmacy_directory WHERE pharmacy_number=?',[v['pharmacy_number']])
                c.execute('INSERT INTO clean.pharmacy_directory VALUES (?,?,?,?,?,?,?,?,?,?,?)',[v['pharmacy_number'],v['npi'],v['source_network_zip'],v['organization_name'],v['address'],v['city'],v['state'],v['zip_code'],'A',v['source_url'],v['retrieved_utc']])
            c.execute('COMMIT')
        except Exception:
            c.execute('ROLLBACK');raise
        directory_count=c.execute('SELECT count(*) FROM clean.pharmacy_directory').fetchone()[0]
    cache.write_text(json.dumps(list(merged.values()),indent=2)+'\n')
    for p in connected:
        if p['pharmacy_connection']['status']=='connected':normalize_pharmacy(p['tier1']['pharmacy_location'])
    summary=dict(profiles_reviewed=len(profiles),connected=len(verified),needs_clarification=len(profiles)-len(verified),identifiers_corrected=sum(x.get('identifier_corrected',False) for x in audit),directory_locations=directory_count,costs_calculated=False)
    save('original_profiles.json',profiles);save('connected_profiles.json',connected)
    save('ready_profiles.json',[p for p in connected if p['pharmacy_connection']['status']=='connected'])
    save('pharmacy_audit.json',audit);save('plan_network_checks.json',plan_checks);save('summary.json',summary)
    print(json.dumps(summary,indent=2))
if __name__=='__main__':main()
