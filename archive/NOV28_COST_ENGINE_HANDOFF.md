# November 28 cost-engine and pharmacy handoff

Download and extract `Planwise_Nov28_Handoff.zip` into a new folder. It is a self-contained runtime snapshot, including the updated database, scripts, references, profiles, schemas, tests and reviews. Use its `planwise_data` folder rather than mixing files from older milestone ZIPs. Earlier ZIPs are historical snapshots.

From that folder, install `requirements.txt` in a Python 3.12 environment, then run:

```sh
python -m unittest discover -s tests -p 'test*.py'
python scripts/connect_selected_profiles.py
```

37 internal tests passed before upload. The selected-profile script reproduces the two cost runs from cached data. No independent Plan Finder validation is claimed.

## Files for the team

- `evidence/all_profile_pharmacies/connected_profiles.json`: all 30 profiles, 24 verified pharmacy connections and 6 blocked with reasons. Medication lists unchanged. Null pharmacy selections must be resolved before calculation.
- `evidence/all_profile_pharmacies/ready_profiles.json`: 24 pharmacy-connected profiles. This does not mean all medications or cost estimates are supported.
- `evidence/all_profile_pharmacies/pharmacy_audit.json`: original versus verified locations; 19 identifier corrections. Written name/address treated as intended location, pending Taylor's confirmation.
- `data/planwise.duckdb`: directory expanded to 46 locations. Use this database with the included scripts.
- `handoff/`: input/output JSON schemas and examples.
- `evidence/selected_profiles/`: profile 008 has 8/12 plan estimates; profile 026 has none due to Farxiga pricing/rule gaps.
- `Cost_Engine_Handoff_Review.ipynb` and `.html`: explanation and remaining issues.

Medication eligibility now uses supported-type and data checks instead of a two-product list. Cached references, unambiguous fees, supported payment rules and spending limits still apply. All 30/60/90-day fills remain supported subject to those checks. Unavailable estimates stay null, never zero. Ranking is separate.

Taylor: confirm/correct intended pharmacies for 012, 013, 015, 028 and 029. Profile 018 has a verified pharmacy but no matching network record in this snapshot; retain as unavailable or agree on a replacement test location. Rechelle handles identifier/data and calculation fixes. Alex and Rechelle can compare the same plan/profile inputs against Plan Finder next.
