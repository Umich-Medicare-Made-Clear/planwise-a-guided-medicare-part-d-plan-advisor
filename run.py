"""PlanWise: one command to set up, check and run the MVP.

    python run.py            install packages, get data, run tests, launch the app
    python run.py setup      install packages and get data only
    python run.py data       get data only (add --zip PATH to use a file you downloaded by hand)
    python run.py test       run the cost-engine tests
    python run.py app        launch the Streamlit app

Uses only the Python standard library until packages are installed.
"""
import argparse
import hashlib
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

# Data release. When publishing a new one, update all three values (see README).
RELEASE_TAG = "data-v1"
RELEASE_ASSET = "planwise_data_v1.zip"
RELEASE_SHA256 = "10a101afb499b28abbec05e3ca73794896c0669255c1992e7db288bf250d8b48"
RELEASE_URL = (
    "https://github.com/Umich-Medicare-Made-Clear/planwise-a-guided-medicare-part-d-plan-advisor"
    f"/releases/download/{RELEASE_TAG}/{RELEASE_ASSET}"
)

MIN_PYTHON = (3, 11)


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
        fail(
            f"Python {MIN_PYTHON[0]}.{MIN_PYTHON[1]}+ is required (3.12 recommended); "
            f"this is {sys.version.split()[0]}."
        )
    if sys.prefix == sys.base_prefix:
        print(
            "Note: no virtual environment is active, so packages will install into this "
            "Python. See README for creating one."
        )


def install_packages():
    step("Installing Python packages")
    args = [sys.executable, "-m", "pip", "install"]
    for requirements in REQUIREMENTS:
        args += ["-r", requirements]
    if run(args) != 0:
        fail("Package installation failed (see pip output above).")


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
        fail(
            f"{zip_path.name} does not match the expected checksum.\n"
            f"  expected {RELEASE_SHA256}\n  got      {actual}\n"
            "The file may be incomplete or from a different release. Download it again."
        )
    with zipfile.ZipFile(zip_path) as archive:
        names = archive.namelist()
        if not all(name.startswith("data/") and ".." not in name for name in names):
            fail(f"{zip_path.name} has unexpected contents; expected only a data/ folder.")
        archive.extractall(DATA_DIR)
    print(f"   Checksum OK; extracted {len(names)} entries into {DATA_DIR.relative_to(ROOT)}/data/")


def get_data(zip_path=None):
    step("Getting prepared data")
    if DATABASE.exists() and zip_path is None:
        print(f"   Already present: {DATABASE.relative_to(ROOT)} (delete it to re-download)")
        return
    if zip_path is not None:
        extract(Path(zip_path).resolve())
        return
    with tempfile.TemporaryDirectory() as temp:
        destination = Path(temp) / RELEASE_ASSET
        print(f"   Downloading {RELEASE_URL}")
        try:
            download(RELEASE_URL, destination)
        except Exception as error:  # network problems, 404, etc.
            fail(
                f"Download failed ({error}).\n"
                f"Download {RELEASE_ASSET} by hand from the repository's Releases page "
                f"(tag {RELEASE_TAG}), then run:\n"
                f"  python run.py data --zip path/to/{RELEASE_ASSET}"
            )
        extract(destination)


def run_tests():
    step("Running cost-engine tests")
    if not DATABASE.exists():
        fail("Data is missing. Run: python run.py data")
    code = run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-p", "test*.py"], cwd=DATA_DIR)
    if code != 0:
        fail("Tests failed (see output above).")


def launch_app():
    step("Launching the app (press Ctrl+C to stop)")
    try:
        run([sys.executable, "-m", "streamlit", "run", APP])
    except KeyboardInterrupt:
        pass


def main():
    parser = argparse.ArgumentParser(description="Set up, check and run the PlanWise MVP.")
    parser.add_argument("command", nargs="?", default="all", choices=["all", "setup", "data", "test", "app"])
    parser.add_argument("--zip", help="use a release zip you already downloaded")
    args = parser.parse_args()

    check_python()
    if args.command in ("all", "setup"):
        install_packages()
    if args.command in ("all", "setup", "data"):
        get_data(args.zip)
    if args.command in ("all", "test"):
        run_tests()
    if args.command in ("all", "app"):
        launch_app()


if __name__ == "__main__":
    main()
