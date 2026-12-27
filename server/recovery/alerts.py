"""Private, local alert delivery. Check and watchdog run in separate processes."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3

from archive import Blocked, LIFETIME, private, publish, require

ESCALATE = 15 * 60
SILENCE = 10 * 60


def deliver(root, number, at, event, code):
    # A retry after a crash must not duplicate a receipt. Each inbox is independent.
    destination = "secondary" if event in ("escalated", "closed") else "primary"
    directory = private(root / destination, directory=True)
    path = directory / f"{number}.json"
    message = json.dumps(dict(at=at, event=event, code=code), sort_keys=True).encode()
    if not path.exists():
        publish(path, message)
    require(private(path).read_bytes() == message, "receipt mismatch")


def tick(root: Path, now: int, observations=None, *, heartbeat=True, escalate_now=(), silence=SILENCE):
    """None runs only the watchdog. A missing measurement never clears a prior incident."""
    directory = private(root / "supervisor", directory=True)
    with closing(sqlite3.connect(directory / "events.sqlite", timeout=3)) as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS pulse (id INTEGER PRIMARY KEY, at INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS active (code TEXT PRIMARY KEY, opened INTEGER, escalated INTEGER);
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT, at INTEGER, event TEXT, code TEXT, sent INTEGER DEFAULT 0
            );
        """)
        db.execute("BEGIN IMMEDIATE")
        if observations is None:
            pulse = db.execute("SELECT at FROM pulse WHERE id=1").fetchone()
            observations = {"monitor_silent": not pulse or not 0 <= now - pulse[0] < silence}
        elif heartbeat:
            db.execute("INSERT OR REPLACE INTO pulse VALUES (1,?)", (now,))
        current = {row[0] for row in db.execute("SELECT code FROM active")}
        for code, failing in observations.items():
            if failing and code not in current:
                db.execute("INSERT INTO active VALUES (?,?,0)", (code, now))
                db.execute("INSERT INTO events(at,event,code) VALUES (?,'open',?)", (now, code))
            elif not failing and code in current:
                db.execute("""
                    INSERT INTO events(at,event,code)
                    SELECT ?, 'closed', code FROM active WHERE code=? AND escalated=1
                """, (now, code))
                db.execute("DELETE FROM active WHERE code=?", (code,))
                db.execute("INSERT INTO events(at,event,code) VALUES (?,'resolved',?)", (now, code))
        for code in escalate_now:
            db.execute("""
                INSERT INTO events(at,event,code)
                SELECT ?, 'escalated', code FROM active WHERE escalated=0 AND code=?
            """, (now, code))
            db.execute("UPDATE active SET escalated=1 WHERE code=?", (code,))
        db.execute("""
            INSERT INTO events(at,event,code)
            SELECT ?, 'escalated', code FROM active WHERE escalated=0 AND opened <= ?
        """, (now, now - ESCALATE))
        db.execute("UPDATE active SET escalated=1 WHERE opened <= ?", (now - ESCALATE,))
        # Commit before delivery so a missing inbox does not lose transitions.
        db.commit()
        db.execute("BEGIN IMMEDIATE")
        pending = db.execute("SELECT id,at,event,code FROM events WHERE sent=0 ORDER BY id").fetchall()
        for number, at, event, code in pending:
            try:
                deliver(root, number, at, event, code)
            except (OSError, ValueError, Blocked):
                continue
            db.execute("UPDATE events SET sent=1 WHERE id=?", (number,))
        for number, event in db.execute("SELECT id,event FROM events WHERE at <= ?", (now - LIFETIME,)):
            inbox = "secondary" if event in ("escalated", "closed") else "primary"
            (private(root / inbox, directory=True) / f"{number}.json").unlink(missing_ok=True)
        db.execute("DELETE FROM events WHERE at <= ?", (now - LIFETIME,))
        issues = [row[0] for row in db.execute("SELECT code FROM active ORDER BY code")]
        if db.execute("SELECT 1 FROM events WHERE sent=0 LIMIT 1").fetchone():
            issues.append("delivery_failed")
        db.commit()
        return issues
