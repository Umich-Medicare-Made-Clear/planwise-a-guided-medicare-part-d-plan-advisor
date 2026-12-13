"""Main entry point for PlanWise. Sets up, tests and runs everything.

    python run.py                  install packages, get data, run tests, start the app
    python run.py setup            install packages and get data
    python run.py data             get data only, use --zip PATH if you downloaded it yourself
    python run.py data --update    download the data again, after we publish a new release
    python run.py test             run the cost engine and ranking tests
    python run.py app              start the app
    python run.py references       rebuild the reference tables in the database
    python run.py rebuild --yes    rebuild the whole database from CMS/NLM/NPPES (2.5 GB download)

If no virtual environment is active, it makes .venv/ the first time and runs everything inside it, so
nothing gets installed into (or uninstalled from) your system Python.

Before testing or starting the app it checks the database has every table. Missing reference tables
get built, anything else missing means you need python run.py data --update.
"""
import argparse
import hashlib
import importlib
import subprocess
import sys
import tempfile
import urllib.request
import venv
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "planwise_data"
DATABASE = DATA_DIR / "data" / "planwise.duckdb"
RELEASE_FILE = DATA_DIR / "data" / "release.txt"  # which release the data came from, written after unzipping
REQUIREMENTS = [ROOT / "requirements.txt", DATA_DIR / "requirements.txt"]
APP = ROOT / "app" / "app.py"
VENV_DIR = ROOT / ".venv"
INSTALLED_MARKER = "planwise-requirements.sha256"  # in the environment, so a new .venv reinstalls

# update these 3 when we publish a new data release
RELEASE_TAG = "data-v4"
RELEASE_ASSET = "planwise_data_v4.zip"
RELEASE_SHA256 = "e97086708ab38b03313b68d8114b2e70753a05ef35f36b55295aab6749d2f828"
RELEASE_URL = (
    "https://github.com/Umich-Medicare-Made-Clear/planwise-a-guided-medicare-part-d-plan-advisor"
    f"/releases/download/{RELEASE_TAG}/{RELEASE_ASSET}"
)

MIN_PYTHON = (3, 11)

# scripts in planwise_data/scripts, in the order they run
REFERENCE_SCRIPTS = ["download_rxterms.py", "download_brand_names.py", "download_pharmacies.py",
                     "download_zip_locations.py", "download_landscape.py", "build_reference_tables.py"]
REBUILD_SCRIPTS = [  # same order as planwise_data/README.md
    "download_full.py", "download_drug_catalog.py", "build_database.py", "enrich_and_validate.py",
    "final_checks.py", "test_lookups.py", *REFERENCE_SCRIPTS,
]
# every table the app and engine need. app/tests/test_run.py checks this matches the database,
# so update it when a table is added or removed
CMS_TABLES = ["plans", "formulary", "pricing", "cost_sharing", "insulin_cost", "pharmacy_network",
              "excluded_drugs", "indications", "geography"]
DATA_TABLES = ([f"raw.{t}" for t in CMS_TABLES] + [f"clean.{t}" for t in CMS_TABLES] +
               ["clean.drug_catalog", "clean.cost_sharing_days", "clean.plan_drug_prices", "clean.pharmacies",
                "clean.named_plan_drugs", "clean.plan_drug_cost_inputs"])
REFERENCE_TABLES = ["rxterms", "brand_names", "pharmacies", "zip_locations", "plan_landscape", "pharmacy_verified",
                    "dispensing_fee_classifications", "sources"]


def step(message):
    print(f"\n== {message}", flush=True)


def fail(message):
    print(f"\nERROR: {message}", file=sys.stderr)
    sys.exit(1)


def run(command, cwd=ROOT):
    print("   $ " + " ".join(str(part) for part in command), flush=True)
    return subprocess.call([str(part) for part in command], cwd=cwd)


def check_python():
    if sys.version_info < MIN_PYTHON:
        fail(f"Needs Python {MIN_PYTHON[0]}.{MIN_PYTHON[1]} or newer (3.12 works best), "
             f"you have {sys.version.split()[0]}.")


def venv_python():
    if sys.platform == "win32":
        return VENV_DIR / "Scripts" / "python.exe"
    return VENV_DIR / "bin" / "python"


def ensure_venv():
    """Runs this script again inside .venv, making it the first time, so packages never go into the
    system Python. Does nothing if a virtual environment is already active."""
    if sys.prefix != sys.base_prefix:
        return
    python = venv_python()
    if not python.exists():
        if VENV_DIR.exists():
            fail(f"{VENV_DIR.name}/ exists but has no Python in it. Delete it and run python run.py again.")
        step(f"Creating a virtual environment in {VENV_DIR.name}/ (first run only)")
        try:
            venv.create(VENV_DIR, with_pip=True)
        except Exception as error:
            fail(f"Couldn't create {VENV_DIR.name}/ ({error}). On Debian/Ubuntu install python3-venv first.")
    print(f"   Using {python.relative_to(ROOT)}", flush=True)
    process = subprocess.Popen([str(python), str(Path(__file__).resolve()), *sys.argv[1:]])
    while True:
        try:
            sys.exit(process.wait())
        except KeyboardInterrupt:
            pass  # the child gets Ctrl+C too, wait for it to finish


def requirements_hash():
    digest = hashlib.sha256()
    for requirements in REQUIREMENTS:
        digest.update(requirements.read_bytes())
    return digest.hexdigest()


def install_packages():
    step("Installing Python packages")
    marker = Path(sys.prefix) / INSTALLED_MARKER
    current = requirements_hash()
    if marker.exists() and marker.read_text(encoding="utf-8").strip() == current:
        print("   Already installed, requirements haven't changed")
        return
    args = [sys.executable, "-m", "pip", "install"]
    for requirements in REQUIREMENTS:
        args += ["-r", requirements]
    if run(args) != 0:
        fail("pip install failed, check the output above.")
    marker.write_text(current + "\n", encoding="utf-8")


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def download(url, destination):
    def progress(blocks, block_size, total):
        if total > 0:
            done = min(blocks * block_size, total)
            print(f"\r   {done / 1e6:5.1f} / {total / 1e6:.1f} MB", end="", flush=True)

    urllib.request.urlretrieve(url, destination, reporthook=progress)
    print()


def extract(zip_path):
    actual = sha256(zip_path)
    if actual != RELEASE_SHA256:
        fail(f"{zip_path.name} doesn't match the expected checksum.\n"
             f"  expected {RELEASE_SHA256}\n  got      {actual}\n"
             "It might be incomplete or from a different release, try downloading it again.")
    with zipfile.ZipFile(zip_path) as archive:
        names = archive.namelist()
        if not all(name.startswith("data/") and ".." not in name for name in names):
            fail(f"{zip_path.name} should only contain a data/ folder.")
        archive.extractall(DATA_DIR)
    RELEASE_FILE.write_text(RELEASE_TAG + "\n", encoding="utf-8")
    print(f"   Checksum matches, unzipped {len(names)} files into {DATA_DIR.name}/data/")


def check_release():
    """Warns if the data is from an older release. Doesn't download or delete anything, since the
    database might have reference tables built on this computer."""
    have = RELEASE_FILE.read_text(encoding="utf-8").strip() if RELEASE_FILE.exists() else None
    if have == RELEASE_TAG:
        return
    print(f"   Your data is from {have or 'an older release'}, this version of PlanWise expects {RELEASE_TAG}.\n"
          "   Close the app and run python run.py data --update to get the new data.")


def get_data(zip_path=None, update=False):
    step("Getting data")
    if DATABASE.exists() and zip_path is None and not update:
        print(f"   Already have {DATABASE.relative_to(ROOT)}")
        check_release()
        return
    if zip_path is not None:
        zip_path = Path(zip_path).resolve()
        if not zip_path.is_file():
            fail(f"Can't find {zip_path}")
        extract(zip_path)
        return
    with tempfile.TemporaryDirectory() as temp:
        destination = Path(temp) / RELEASE_ASSET
        print(f"   Downloading {RELEASE_URL}")
        try:
            download(RELEASE_URL, destination)
        except Exception as error:
            fail(f"Download failed: {error}\n"
                 f"You can download {RELEASE_ASSET} yourself from the {RELEASE_TAG} release on GitHub, then run\n"
                 f"  python run.py data --zip path/to/{RELEASE_ASSET}")
        extract(destination)


def run_scripts(names):
    for name in names:
        if run([sys.executable, Path("scripts") / name], cwd=DATA_DIR) != 0:
            fail(f"{name} failed, check the output above.")


def database_tables():
    """schema.table for every table and view in the database."""
    importlib.invalidate_caches()  # in case setup just installed duckdb
    try:
        import duckdb
    except ImportError:
        fail("Packages aren't installed yet, run python run.py setup")
    try:
        with duckdb.connect(str(DATABASE), read_only=True) as con:
            return {f"{schema}.{name}" for schema, name in con.execute(
                "SELECT table_schema, table_name FROM information_schema.tables").fetchall()}
    except duckdb.Error as error:
        fail(f"Can't open {DATABASE.relative_to(ROOT)} ({error}). It may not have downloaded all the way. "
             "Close the app if it's running, then run python run.py data --update")


def build_references():
    step("Building reference tables (close the app first)")
    if not DATABASE.exists():
        fail("No data yet, run python run.py data")
    run_scripts(REFERENCE_SCRIPTS)


def check_tables():
    """Stops if a CMS table is missing (that needs the release, not a rebuild here), and builds
    any missing reference tables, which only take a small download."""
    if not DATABASE.exists():
        fail("No data yet, run python run.py data")
    present = database_tables()
    missing = [t for t in DATA_TABLES if t not in present]
    if missing:
        fail(f"Your database is missing {', '.join(missing)}. Run python run.py data --update "
             "to get the current release.")
    missing = [t for t in REFERENCE_TABLES if f"reference.{t}" not in present]
    if missing:
        print(f"\n   Missing reference tables: {', '.join(missing)}. Building them now.")
        build_references()


def rebuild(confirmed):
    step("Rebuilding the database from the original sources")
    if not confirmed:
        fail("This downloads about 2.5 GB, needs about 4 GB free and overwrites the files in "
             "planwise_data/evidence/. If that's ok, run python run.py rebuild --yes")
    run_scripts(REBUILD_SCRIPTS)


def run_tests():
    step("Running cost engine and ranking tests")
    if not DATABASE.exists():
        fail("No data yet, run python run.py data")
    code = run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-p", "test*.py"], cwd=DATA_DIR)
    code = code or run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-p", "test*.py"], cwd=ROOT / "app")
    if code != 0:
        fail("Tests failed, check the output above.")


def launch_app():
    step("Starting the app (Ctrl+C to stop)")
    try:
        run([sys.executable, "-m", "streamlit", "run", APP])
    except KeyboardInterrupt:
        pass


def main():
    parser = argparse.ArgumentParser(description="Set up, test and run PlanWise.")
    parser.add_argument("command", nargs="?", default="all",
                        choices=["all", "setup", "data", "test", "app", "references", "rebuild"])
    parser.add_argument("--zip", help="use a release zip you already downloaded")
    parser.add_argument("--yes", action="store_true", help="confirm the big download for rebuild")
    parser.add_argument("--update", action="store_true", help="download the data again even if you have it")
    args = parser.parse_args()

    check_python()
    ensure_venv()
    if args.command == "references":
        build_references()
        return
    if args.command == "rebuild":
        rebuild(args.yes)
        run_tests()
        return
    if args.command in ("all", "setup"):
        install_packages()
    if args.command in ("all", "setup", "data"):
        get_data(args.zip, args.update)
    if args.command in ("all", "setup", "test", "app"):
        check_tables()
    if args.command in ("all", "test"):
        run_tests()
    if args.command in ("all", "app"):
        launch_app()


if __name__ == "__main__":
    main()
