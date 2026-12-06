"""Read-only access to planwise.duckdb. Run python run.py data first if it's missing."""
from pathlib import Path

import duckdb

DB = Path(__file__).resolve().parents[2] / "planwise_data" / "data" / "planwise.duckdb"


def records(sql, params=None):
    with duckdb.connect(str(DB), read_only=True) as con:
        cursor = con.execute(sql, params or [])
        names = [column[0] for column in cursor.description]
        return [dict(zip(names, row)) for row in cursor.fetchall()]
