import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "flow.db"


def pode_aquecer(persona_id: str) -> bool:
    con = sqlite3.connect(str(DB_PATH))
    try:
        row = con.execute(
            "SELECT status FROM persona WHERE id = ?", (persona_id,)
        ).fetchone()
        if row and row[0] == "verificado":
            return True
        return False
    finally:
        con.close()
