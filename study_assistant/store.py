"""Everything that was measured, in one SQLite file."""

import sqlite3
import threading
from dataclasses import dataclass

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, started TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, ended TEXT);
CREATE TABLE IF NOT EXISTS phases (
  session INTEGER NOT NULL REFERENCES sessions(id) ON DELETE CASCADE, kind TEXT NOT NULL CHECK (kind IN ('work', 'break')),
  seconds INTEGER NOT NULL, steps INTEGER NOT NULL DEFAULT 0, ended TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS air (
  session INTEGER NOT NULL REFERENCES sessions(id) ON DELETE CASCADE, co2 INTEGER NOT NULL, tvoc INTEGER NOT NULL,
  measured TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
"""


def minutes(seconds):
    return f"{seconds // 60} min" if seconds >= 60 else f"{seconds} s"


@dataclass
class Report:
    work: int
    rest: int
    breaks: int
    steps: int
    co2: int | None  # average

    def text(self):
        lines = ["Session finished", f"Work: {minutes(self.work)}",
                 f"Breaks: {self.breaks} ({minutes(self.rest)})", f"Steps: {self.steps}"]
        if self.co2 is not None:
            lines.append(f"Air: {self.co2} ppm on average")
        return "\n".join(lines)


class Store:
    def __init__(self, path):
        self.lock = threading.Lock()  # buttons and the clock run in different threads
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.execute("PRAGMA foreign_keys = ON")
        self.db.executescript(SCHEMA)

    def _run(self, sql, *values):
        with self.lock, self.db:
            cursor = self.db.execute(sql, values)
            return cursor.lastrowid, cursor.fetchall()

    def start_session(self, name):
        return self._run("INSERT INTO sessions (name) VALUES (?)", name)[0]

    def end_session(self, session):
        self._run("UPDATE sessions SET ended = CURRENT_TIMESTAMP WHERE id = ?", session)

    def delete_session(self, session):
        self._run("DELETE FROM sessions WHERE id = ?", session)

    def add_phase(self, session, kind, seconds, steps):
        self._run("INSERT INTO phases (session, kind, seconds, steps) VALUES (?, ?, ?, ?)", session, kind, seconds, steps)

    def has_phases(self, session):
        return bool(self._run("SELECT 1 FROM phases WHERE session = ? LIMIT 1", session)[1])

    def add_air(self, session, co2, tvoc):
        self._run("INSERT INTO air (session, co2, tvoc) VALUES (?, ?, ?)", session, co2, tvoc)

    def report(self, session):
        row = self._run("""SELECT COALESCE(SUM(seconds) FILTER (WHERE kind = 'work'), 0), COALESCE(SUM(seconds) FILTER (WHERE kind = 'break'), 0),
                           COUNT(*) FILTER (WHERE kind = 'break'), COALESCE(SUM(steps), 0) FROM phases WHERE session = ?""", session)[1][0]
        co2 = self._run("SELECT AVG(co2) FROM air WHERE session = ?", session)[1][0][0]
        return Report(*row, None if co2 is None else round(co2))

    def close(self):
        self.db.close()
