
from pathlib import Path
from zipfile import ZipFile
import shutil


# Repository and backend locations
REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_ROOT = REPO_ROOT / "planwise_data"

# ZIP file located outside streamlitapp
BACKEND_ZIP = REPO_ROOT / "PlanWise_Dec05_Runtime.zip"

DATABASE_PATH = BACKEND_ROOT / "data" / "planwise.duckdb"


def ensure_backend_data():
    """
    Extract missing backend runtime data from the ZIP.
    Keeps existing backend scripts untouched.
    """

    if not BACKEND_ZIP.is_file():
        raise FileNotFoundError(
            f"Backend ZIP not found: {BACKEND_ZIP}. "
            "Make sure planwise_data.zip is committed to GitHub."
        )

    with ZipFile(BACKEND_ZIP, "r") as archive:

        names = archive.namelist()

        # Find the database inside the ZIP.
        database_members = [
            name for name in names
            if name.rstrip("/").endswith("data/planwise.duckdb")
        ]

        if not database_members:
            raise FileNotFoundError(
                "The ZIP does not contain data/planwise.duckdb."
            )

        database_member = database_members[0]

        # Determine whether the ZIP contains:
        # data/planwise.duckdb
        # or planwise_data/data/planwise.duckdb
        prefix = database_member[
            :database_member.rfind("data/planwise.duckdb")
        ]

        # Extract only data files, not scripts or documentation.
        for member in names:

            if not member.startswith(prefix + "data/"):
                continue

            relative_path = member[len(prefix):]

            if relative_path.endswith("/"):
                continue

            destination = (BACKEND_ROOT / relative_path).resolve()

            # Prevent paths outside the backend directory.
            if not destination.is_relative_to(BACKEND_ROOT.resolve()):
                raise ValueError(
                    f"Unsafe path found in backend ZIP: {member}"
                )

            # Don't overwrite files that already exist.
            if destination.exists():
                continue

            destination.parent.mkdir(
                parents=True,
                exist_ok=True
            )

            with archive.open(member) as source:
                with open(destination, "wb") as target:
                    shutil.copyfileobj(source, target)

    # Confirm the database is now available.
    if not DATABASE_PATH.is_file():
        raise FileNotFoundError(
            f"Backend database extraction failed: {DATABASE_PATH}"
        )

    return DATABASE_PATH
