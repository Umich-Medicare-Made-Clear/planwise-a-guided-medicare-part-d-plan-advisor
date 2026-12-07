"""Audit supplied identifiers against the frozen catalog without changing personas."""
import json
from pathlib import Path
import duckdb
ROOT=Path(__file__).resolve().parents[1]
def main():
    profiles=json.loads((ROOT/'evidence/all_profile_pharmacies/connected_profiles.json').read_text())
    rows=[]
    with duckdb.connect(str(ROOT/'data/planwise.duckdb'),read_only=True) as con:
        for p in profiles:
            for index,m in enumerate(p['tier1']['medications'],1):
                names=con.execute('SELECT name FROM clean.drug_catalog WHERE rxcui=?',[m['rxcui']]).fetchall()
                linked=con.execute('SELECT DISTINCT rxcui FROM clean.formulary WHERE ndc=? ORDER BY rxcui',[m['ndc']]).fetchall()
                pair=m['rxcui'] in [x[0] for x in linked]
                rows.append({'profile_id':p['profile_id'],'medication_index':index,'supplied_name':m['medication_name'],'supplied_strength':m.get('strength'),'supplied_form':m.get('dosage_form'),'rxcui':m['rxcui'],'ndc':m['ndc'],'catalog_name':names[0][0] if names else None,'ndc_catalog_rxcuis':[x[0] for x in linked],'pair_present':pair,'rxterms_cached':(ROOT/'data/reference/rxterms'/f"{m['rxcui']}.json").exists(),'identifier_status':'pair_present' if pair else ('ndc_not_in_scoped_formulary' if not linked else 'ndc_rxcui_mismatch')})
    out={'purpose':'Diagnostic only; no automatic medication substitution or identity correction. Missing from scoped catalog does not establish an invalid identifier nationally. Pair presence alone does not validate name, strength, form, rules or estimate availability.','rows':rows,'summary':{'medication_entries':len(rows),'pairs_present':sum(x['pair_present'] for x in rows),'pairs_not_present':sum(not x['pair_present'] for x in rows),'profiles_with_pair_issue':len({x['profile_id'] for x in rows if not x['pair_present']}),'entries_missing_cached_details':sum(not x['rxterms_cached'] for x in rows)}}
    (ROOT/'evidence/dec03_validation/medication_identifier_audit.json').write_text(json.dumps(out,indent=2)+'\n')
    print(json.dumps(out['summary'],indent=2))
if __name__=='__main__':main()
