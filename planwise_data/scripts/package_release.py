"""Build source and prepared-runtime packages after the notebook passes."""
from pathlib import Path
import shutil,zipfile,json,hashlib
import nbformat
base=Path(__file__).resolve().parents[2];r=base/'planwise_data';out=base/'github_dec05_upload';out.mkdir(exist_ok=True)
dest=out/'planwise_data';dest.mkdir(exist_ok=True)
for name in ['scripts','tests','docs','evidence','handoff']:
 shutil.copytree(r/name,dest/name,dirs_exist_ok=True,ignore=shutil.ignore_patterns('__pycache__','*.pyc','alex_pdp_zero_preliminary.json'))
for name in ['PlanWise_Dec05_Backend_Validation.ipynb','PlanWise_Dec05_Backend_Validation.html','README.md','requirements.txt']:
 shutil.copy2(r/name,dest/name)
(out/'.gitignore').write_text('*.duckdb\n*.duckdb.wal\nplanwise_data/data/\n__pycache__/\n.ipynb_checkpoints/\n.venv/\n.DS_Store\n')
(out/'DEC05_HANDOFF.md').write_text((r/'docs/BACKEND_VALIDATION_STATUS.md').read_text())

obsolete=dest/'evidence/dec03_validation/alex_pdp_zero_preliminary.json'
if obsolete.exists(): obsolete.unlink()
nb=nbformat.read(dest/'PlanWise_Dec05_Backend_Validation.ipynb',as_version=4)
texts='\n'.join(o.get('text','') for c in nb.cells if c.cell_type=='code' for o in c.outputs)
assert 'Ran 69 tests' in texts and 'OK' in texts
assert 'Profiles attempted: 30' in texts
assert all(c.execution_count for c in nb.cells if c.cell_type=='code')
for archive,include_data in [('PlanWise_Dec05_GitHub_Files.zip',False),('PlanWise_Dec05_Runtime.zip',True)]:
 with zipfile.ZipFile(base/archive,'w',zipfile.ZIP_DEFLATED) as z:
  for p in out.rglob('*'):
   if p.is_file():z.write(p,p.relative_to(out))
  if include_data:
   z.write(r/'data/planwise.duckdb','planwise_data/data/planwise.duckdb')
   for p in (r/'data/reference').rglob('*'):
    if p.is_file():z.write(p,'planwise_data/data/reference/'+str(p.relative_to(r/'data/reference')))
 with zipfile.ZipFile(base/archive) as z:assert z.testzip() is None
 print(archive,round((base/archive).stat().st_size/1024/1024,2),'MB')
assert not list(out.rglob('*.duckdb'))
print('Verified: all code cells executed, 69 tests passed, 30 profiles run; both ZIPs pass integrity checks; GitHub folder excludes database.')
