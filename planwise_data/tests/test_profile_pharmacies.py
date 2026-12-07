"""All-profile handoff checks, independent of medication calculation support."""
import json,sys,unittest
from pathlib import Path
import duckdb
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from intake_data import normalize_pharmacy
class ProfilePharmacies(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out=ROOT/'evidence/all_profile_pharmacies'
        cls.original=json.loads((cls.out/'original_profiles.json').read_text())
        cls.connected=json.loads((cls.out/'connected_profiles.json').read_text())
    def test_all_profiles_accounted_for_without_medication_changes(self):
        self.assertEqual(len(self.connected),30)
        self.assertEqual({p['profile_id'] for p in self.original},{p['profile_id'] for p in self.connected})
        source={p['profile_id']:p for p in self.original}
        for p in self.connected:
            self.assertEqual(p['tier1']['medications'],source[p['profile_id']]['tier1']['medications'])
    def test_confirmed_locations_pass_engine_validation_and_are_in_database(self):
        with duckdb.connect(str(ROOT/'data/planwise.duckdb'),read_only=True) as c:
            for p in self.connected:
                if p['pharmacy_connection']['status']!='connected':continue
                ph=p['tier1']['pharmacy_location'];normalized=normalize_pharmacy(ph)
                self.assertEqual(normalized['pharmacy_number'],ph['pharmacy_number'])
                self.assertEqual(c.execute('select count(*) from reference.pharmacies where pharmacy_number=?',[ph['pharmacy_number']]).fetchone()[0],1)
    def test_unresolved_cannot_silently_price_wrong_pharmacy(self):
        unresolved=[p for p in self.connected if p['pharmacy_connection']['status']!='connected']
        self.assertEqual({p['profile_id'] for p in unresolved},set())
        with self.assertRaises(ValueError):normalize_pharmacy(None)
        for p in unresolved:
            self.assertTrue(p['pharmacy_connection']['reason'])
            with self.assertRaises(ValueError):normalize_pharmacy(p['tier1']['pharmacy_location'])
    def test_puremed_has_only_three_verified_network_matches(self):
        with duckdb.connect(str(ROOT/'data/planwise.duckdb'),read_only=True) as c:
            rows=c.execute("select contract_id,plan_id,pharmacy_zipcode,pharmacy_retail,in_area_flag from clean.pharmacy_network where pharmacy_number='101578414355' order by plan_id").fetchall()
        self.assertEqual(rows,[('S5884','136','48202','Y',1),('S5884','159','48202','Y',1),('S5884','192','48202','Y',1)])

    def test_authorized_replacements_preserve_nonpharmacy_inputs(self):
        expected={'MI_SYN_013':('101578414355','8282 WOODWARD AVE'),
                  'MI_SYN_012':('101225138662','1037 WOODWARD AVE'),
                  'MI_SYN_015':('101902284540','4248 RICHFIELD RD'),
                  'MI_SYN_018':('101083401400','245 E WARWICK DR STE B'),
                  'MI_SYN_028':('101710067244','1108 MARQUETTE ST'),
                  'MI_SYN_029':('101669572996','211 SOUTH DIVISION')}
        source={p['profile_id']:p for p in self.original}
        for p in self.connected:
            if p['profile_id'] not in expected:continue
            old=source[p['profile_id']]
            self.assertEqual({k:v for k,v in p['tier1'].items() if k!='pharmacy_location'},
                             {k:v for k,v in old['tier1'].items() if k!='pharmacy_location'})
            for tier in ('tier2','tier3'):self.assertEqual(p.get(tier),old.get(tier))
            ph=p['tier1']['pharmacy_location']
            self.assertEqual((ph['pharmacy_number'],ph['address']),expected[p['profile_id']])
            self.assertEqual(ph['zip_code'],old['tier1']['pharmacy_location']['zip_code'])

if __name__=='__main__':unittest.main()
