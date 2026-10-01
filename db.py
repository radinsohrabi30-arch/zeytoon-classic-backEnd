import sqlite3
from pathlib import Path

DB_PATH = Path("instance") / "zeytoon.db"

def get_conn():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    # برای enforce شدن ON DELETE CASCADE در sqlite
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn
