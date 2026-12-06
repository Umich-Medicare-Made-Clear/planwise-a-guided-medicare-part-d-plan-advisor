"""Main entry point for PlanWise. Sets up, tests and runs everything.

    python run.py                  install packages, get data, run tests, start the app
    python run.py setup            install packages and get data
    python run.py data             get data only, use --zip PATH if you downloaded it yourself
    python run.py test             run the cost engine tests
    python run.py app              start the app
    python run.py references       rebuild the reference tables in the database
    python run.py rebuild --yes    rebuild the whole database from CMS/NLM/NPPES (2.5 GB download)

If the reference tables are missing, they get built the first time you run anything.
"""
import argparse
import hashlib
import importlib
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "planwise_data"
DATABASE = DATA_DIR / "data" / "planwise.duckdb"
REQUIREMENTS = [ROOT / "requirements.txt", DATA_DIR / "requirements.txt"]
APP = ROOT / "app" / "app.py"

# update these 3 when we publish a new data release
RELEASE_TAG = "data-v1"
RELEASE_ASSET = "planwise_data_v1.zip"
RELEASE_SHA256 = "a85a22ce2aeef8893c1d4900b118d6909edd7ce7194b9dd878a426b959fd9216"
RELEASE_URL = (
    "https://github.com/Umich-Medicare-Made-Clear/planwise-a-guided-medicare-part-d-plan-advisor"
    f"/releases/download/{RELEASE_TAG}/{RELEASE_ASSET}"
)

MIN_PYTHON = (3, 11)

# scripts in planwise_data/scripts, in the order they run
REFERENCE_SCRIPTS = ["download_rxterms.py", "download_brand_names.py", "download_pharmacies.py",
                     "download_zip_locations.py", "build_reference_tables.py"]
REBUILD_SCRIPTS = [  # same order as planwise_data/README.md
    "download_full.py", "download_drug_catalog.py", "build_database.py", "enrich_and_validate.py",
    "pharmacy_directory.py", "final_checks.py", "test_lookups.py", *REFERENCE_SCRIPTS,
]
REFERENCE_TABLES = ["rxterms", "brand_names", "pharmacies", "zip_locations", "pharmacy_verified",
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
    if sys.prefix == sys.base_prefix:
        print("No virtual environment active, packages will go into this Python. "
              "The README shows how to make one.")


def install_packages():
    step("Installing Python packages")
    args = [sys.executable, "-m", "pip", "install"]
    for requirements in REQUIREMENTS:
        args += ["-r", requirements]
    if run(args) != 0:
        fail("pip install failed, check the output above.")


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
    print(f"   Checksum matches, unzipped {len(names)} files into {DATA_DIR.name}/data/")


def get_data(zip_path=None):
    step("Getting data")
    if DATABASE.exists() and zip_path is None:
        print(f"   Already have {DATABASE.relative_to(ROOT)}, delete it if you want to download again")
        return
    if zip_path is not None:
        extract(Path(zip_path).resolve())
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


def missing_reference_tables():
    importlib.invalidate_caches()  # in case setup just installed duckdb
    try:
        import duckdb
    except ImportError:
        fail("Packages aren't installed yet, run python run.py setup")
    with duckdb.connect(str(DATABASE), read_only=True) as con:
        present = {row[0] for row in con.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'reference'").fetchall()}
    return [table for table in REFERENCE_TABLES if table not in present]


def build_references():
    step("Building reference tables (close the app first)")
    if not DATABASE.exists():
        fail("No data yet, run python run.py data")
    run_scripts(REFERENCE_SCRIPTS)


def ensure_references():
    if not DATABASE.exists():
        fail("No data yet, run python run.py data")
    missing = missing_reference_tables()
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
    step("Running cost engine tests")
    if not DATABASE.exists():
        fail("No data yet, run python run.py data")
    code = run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-p", "test*.py"], cwd=DATA_DIR)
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
    args = parser.parse_args()

    check_python()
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
        get_data(args.zip)
    if args.command in ("all", "setup", "test", "app"):
        ensure_references()
    if args.command in ("all", "test"):
        run_tests()
    if args.command in ("all", "app"):
        launch_app()


if __name__ == "__main__":
    main()
