"""One local sample or one independent watchdog poll. No outbound notification transport."""
from contextlib import closing
import http.client
import json
import os
import shutil
from pathlib import Path
import sys
import time

from psycopg.rows import dict_row

from alerts import tick
from archive import Archives, Blocked, DAY, LIFETIME, SNAPSHOT, private, publish, require
from local import Cluster, HERE, state
from retention import evaluate
import vault
import witness


def http_checks(port):
    require(1024 <= port <= 65535, "unexpected port")
    start = time.monotonic()
    with closing(http.client.HTTPConnection("127.0.0.1", port, timeout=2)) as client:
        client.request("GET", "/hello")
        result = client.getresponse()
        require(result.status == 200 and result.read(32) == b"Hello, world!", "unexpected response")
    return {"http_slow": time.monotonic() - start >= 1}


def readonly(db):
    db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
    db.execute("SET LOCAL statement_timeout = '3s'")


def database_checks(root):
    cluster = Cluster()
    require(cluster.socket == (root / "source").resolve(), "unexpected socket")
    with cluster.connect("sl54a_local_testing") as db, db.transaction():
        readonly(db)
        witness.check_instance(db, root / "source")
        with db.cursor(row_factory=dict_row) as cursor:
            flags = cursor.execute((HERE / "observations.sql").read_text()).fetchone()
        header = state(db)
        return flags, header


def witness_checks(root, source):
    with witness.connect(root) as db, db.transaction():
        readonly(db)
        require(private(root / "control/witness").read_bytes() == witness.identity(db), "untrusted witness")
        origin, last, floor = db.execute("SELECT source,last_id,floor_id FROM local_history.cursor_state").fetchone()
        count, first, final = db.execute("""
            SELECT count(*),min(position),max(position) FROM local_history.acceptances
        """).fetchone()
        gap = count != last - floor or (count > 0 and (first != floor + 1 or final != last))
        result = {"witness_gap": gap}
        if source:
            result["witness_mismatch"] = (str(origin), last, floor) != (
                source["source"], source["last"], source["floor"])
        return result


def archive_checks(root, source, now):
    with Archives() as store:
        journal, _ = store.read(store.journal)
        flags = {"checkpoint_late": not 0 <= now - journal["time"] < 7200}
        if source:
            cutoff = f'{source["source"]}:{source["last"]}'
            flags["coverage_missing"] = cutoff != f'{journal["source"]}:{journal["last"]}'
            if not flags["coverage_missing"]:
                for path in store.snapshots():
                    store.coverage(store.snapshot(path.name)[0], cutoff)
        latest = vault.latest(root)
        flags["daily_late"] = now - store.snapshot(latest)[0]["time"] >= DAY + 3600
        flags["copy_failed"] = vault.alert(root, store) is not None
        expired = False
        versions = []
        for name in vault.VAULTS:
            folders = list(private(root / name, directory=True).iterdir())
            versions.append({folder.name for folder in folders})
            for folder in folders:
                require(SNAPSHOT.fullmatch(folder.name), "unmanaged version")
                directory = private(folder, directory=True)
                header, _ = store.read(directory / folder.name)
                history, _ = store.read(directory / "history.enc")
                require(header["source"] == history["source"] and header["last"] == history["last"],
                        "mismatched version")
                expired |= any(not 0 <= now - item["time"] < LIFETIME for item in (header, history))
        flags["version_missing"] = versions[0] != versions[1]
        flags["version_expired"] = expired
        return flags


JOBS = {"daily": DAY + 3600, "checkpoint": 7200}


def record(root, job, outcome, now):
    require(job in JOBS and outcome in ("ok", "failed"), "invalid result")
    path = private(root / "supervisor", directory=True) / job
    publish(path, json.dumps([now, outcome]).encode(), replace=True)
    if outcome == "failed":
        # A rapid retry must not hide a failure or impersonate a successful monitor run.
        return tick(root, now, {"job_" + job: True}, heartbeat=False)
    return []


def missed(root, job, now):
    try:
        at, outcome = json.loads(private(root / "supervisor" / job).read_bytes())
        return type(at) is not int or not 0 <= now - at < JOBS[job] or outcome != "ok"
    except (Blocked, OSError, TypeError, ValueError, RecursionError):
        return True


def space_checks(root):
    # The disposable clusters and replicas share this filesystem.
    return {"disk_low": shutil.disk_usage(root).free < 1024 ** 3}


def sample(root, now):
    result = {"job_" + job: missed(root, job, now) for job in JOBS}
    source = None
    try:
        flags, source = database_checks(root)
        result.update(flags, database_unavailable=False)
    except Exception:
        result["database_unavailable"] = True
    for code, probe in (
        ("disk_unknown", lambda: space_checks(root)),
        ("http_unavailable", lambda: http_checks(int(os.environ["SL_HTTP_PORT"]))),
        ("witness_unavailable", lambda: witness_checks(root, source)),
        ("archive_unavailable", lambda: archive_checks(root, source, now)),
    ):
        try:
            result.update(probe())
            result[code] = False
        except Exception:
            result[code] = True
    evidence = evaluate(root / "supervisor/retention.json", "lab", now)
    for surface, status in evidence.items():
        result["retention_" + surface] = status != "ok"
    return result


def main():
    os.umask(0o077)
    for name in list(os.environ):
        if name.startswith("PG"):
            del os.environ[name]
    args = sys.argv[1:]
    try:
        root = private(Path(os.environ["SL_LAB"]), directory=True)
        now = int(time.time())
        if len(args) == 3 and args[0] == "record":
            issues = record(root, args[1], args[2], now)
        elif args not in (["check"], ["watch"]):
            sys.exit("usage: monitor.py check|watch|record daily|checkpoint ok|failed")
        else:
            flags = sample(root, now) if args == ["check"] else None
            issues = tick(root, now, flags)
    except Exception:
        sys.exit("ALERT monitor_failed")
    print(json.dumps({"environment": "lab", "alerts": issues}, sort_keys=True))
    return int(bool(issues))


if __name__ == "__main__":
    sys.exit(main())
