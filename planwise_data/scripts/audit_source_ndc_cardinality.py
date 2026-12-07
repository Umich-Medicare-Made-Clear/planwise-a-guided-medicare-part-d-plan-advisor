"""Compare original CMS ZIP relationships to raw/clean tables, without rebuilding."""
import collections,csv,hashlib,io,json,zipfile
from pathlib import Path
import duckdb
ROOT=Path(__file__).resolve().parents[1]
def stats(pairs):
    counts=collections.Counter()
    for rx,ndc in pairs:counts[rx]+=1
    return {'distinct_pairs':len(pairs),'rxcuis':len(counts),'rxcuis_with_multiple_ndcs':sum(n>1 for n in counts.values()),'maximum_ndcs_per_rxcui':max(counts.values(),default=0)}
def main():
    archives=sorted((ROOT/'data/raw').glob('basic drugs*.zip'));assert archives
    with duckdb.connect(str(ROOT/'data/planwise.duckdb'),read_only=True) as con:
        ids={x[0] for x in con.execute('select distinct formulary_id from clean.plans').fetchall()}
        raw_pairs=set(con.execute('select distinct rxcui,ndc from raw.formulary').fetchall())
        clean_pairs=set(con.execute('select distinct rxcui,ndc from clean.formulary').fetchall())
        raw_count=con.execute('select count(*) from raw.formulary').fetchone()[0]
        clean_count=con.execute('select count(*) from clean.formulary').fetchone()[0]
    national=set();scoped=set();national_rows=0;scope_rows=0;members=[]
    for archive in archives:
        with zipfile.ZipFile(archive) as z:
            for name in z.namelist():
                if name.endswith('/'):continue
                members.append(name)
                with z.open(name) as stream:
                    reader=csv.DictReader(io.TextIOWrapper(stream,encoding='utf-8-sig'),delimiter='|')
                    for row in reader:
                        row={k.strip().lower():v.strip() for k,v in row.items()}
                        pair=(row['rxcui'],row['ndc']);national.add(pair);national_rows+=1
                        if row['formulary_id'] in ids:scoped.add(pair);scope_rows+=1
    result={'source_archives':[{'file':p.name,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for p in archives],'members':members,'scope':'Same formulary IDs as the 12 loaded Michigan PDP plans; identifiers preserved as text','nationwide_source':{'rows':national_rows,**stats(national)},'scoped_original_source':{'rows':scope_rows,**stats(scoped)},'raw_table':{'rows':raw_count,**stats(raw_pairs)},'clean_table':{'rows':clean_count,**stats(clean_pairs)},'pairs_lost_source_to_raw':len(scoped-raw_pairs),'pairs_added_source_to_raw':len(raw_pairs-scoped),'pairs_lost_raw_to_clean':len(raw_pairs-clean_pairs),'pairs_added_raw_to_clean':len(clean_pairs-raw_pairs),'multiple_ndc_examples_nationwide':[]}
    byrx=collections.defaultdict(set)
    for rx,ndc in national:byrx[rx].add(ndc)
    result['multiple_ndc_examples_nationwide']=[{'rxcui':rx,'ndcs':sorted(ndcs)} for rx,ndcs in sorted(byrx.items()) if len(ndcs)>1][:10]
    assert scoped==raw_pairs==clean_pairs,'Source-to-table pair mismatch'
    assert scope_rows==raw_count,'Source-to-raw row count mismatch'
    out=ROOT/'evidence/dec03_validation/source_ndc_cardinality.json';out.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))
if __name__=='__main__':main()
