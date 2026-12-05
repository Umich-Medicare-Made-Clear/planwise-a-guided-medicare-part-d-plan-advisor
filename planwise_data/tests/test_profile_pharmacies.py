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
                self.assertEqual(c.execute('select count(*) from clean.pharmacy_directory where pharmacy_number=?',[ph['pharmacy_number']]).fetchone()[0],1)
    def test_unresolved_cannot_silently_price_wrong_pharmacy(self):
        unresolved=[p for p in self.connected if p['pharmacy_connection']['status']!='connected']
        self.assertEqual({p['profile_id'] for p in unresolved},{'MI_SYN_'+i for i in ['012','013','015','018','028','029']})
        for p in unresolved:
            self.assertTrue(p['pharmacy_connection']['reason'])
            with self.assertRaises(ValueError):normalize_pharmacy(p['tier1']['pharmacy_location'])
if __name__=='__main__':unittest.main()
