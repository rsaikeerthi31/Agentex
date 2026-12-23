"""SQLite storage."""
import os
import sqlite3
from contextlib import contextmanager

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY, email TEXT UNIQUE NOT NULL, password TEXT NOT NULL, role TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), expires_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS employees (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT UNIQUE NOT NULL,
    department TEXT NOT NULL, position TEXT NOT NULL);
"""


@contextmanager
def connect():
    db = sqlite3.connect(os.environ.get("DATABASE_PATH", "employees.db"))
    db.row_factory = sqlite3.Row
    try:
        db.executescript(SCHEMA)
        with db:  # commit on success, roll back on error
            yield db
    finally:
        db.close()
