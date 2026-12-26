"""Bounded measurements for the isolated 3 -> 12 drill. All times use the same host clock."""
import json
import time

from archive import private, publish, require

PROFILES = {"small": 10, "standard": 100}
EVENTS = ("snapshot", "backed_up", "cut", "stop", "restore", "restored", "migrated",
          "replayed", "rollback", "reconciled", "repeated", "first", "verified")
OPERATIONS = ("write", "replay", "read")


def seed(db, groups):
    require(groups in PROFILES.values(), "unexpected volume")
    with db.transaction():
        db.execute("""
            CREATE TEMP TABLE households ON COMMIT DROP AS
            SELECT gen_random_uuid() AS uid, gen_random_uuid() AS gid, gen_random_uuid() AS grant_id
            FROM generate_series(1, %s::int)
        """, (groups,))
        db.execute("""
            INSERT INTO users(id, apple_subject) SELECT uid, uid::text FROM households;
            INSERT INTO groups(id, name, creator_user_id) SELECT gid, 'Casa', uid FROM households;
            UPDATE users SET group_id = gid FROM households WHERE users.id = uid;
            INSERT INTO apple_grants(id, user_id, encrypted_refresh_token, key_version, last_validated_at)
            SELECT grant_id, uid, ''::bytea, 'test', now() FROM households;
            INSERT INTO app_sessions(id, user_id, apple_grant_id, token_hash, created_at, expires_at)
            SELECT gen_random_uuid(), uid, grant_id, encode(sha256(uuid_send(uid)), 'hex'),
                   now(), now() + interval '1 day' FROM households;
            INSERT INTO stores(id, group_id, name, normalized_key)
            SELECT gen_random_uuid(), gid, 'Tienda ' || n, 'tienda ' || n
            FROM households CROSS JOIN generate_series(1, 3) n;
            INSERT INTO items(id, group_id, store_id, name, status, version, created_by)
            SELECT gen_random_uuid(), gid, s.id, 'Producto ' || n, 'pending', 1, uid
            FROM households JOIN stores s ON s.group_id = gid CROSS JOIN generate_series(1, 50) n
        """)
        require(db.execute("""
            SELECT count(DISTINCT gid), count(DISTINCT store_id), count(*)
            FROM households JOIN items ON group_id = gid AND created_by = uid
        """).fetchone() == (groups, groups * 3, groups * 150), "incomplete fixture")


def database_bytes(db):
    return db.execute("SELECT pg_database_size(current_database())").fetchone()[0]


def mark(root, event, **sizes):
    # The Swift driver invokes one Python process per phase, sequentially.
    stamp = time.monotonic_ns()
    path = root / "capacity.json"
    trace = json.loads(private(path).read_bytes()) if path.exists() else {"events": [], "bytes": {}}
    if event == "verified" and trace["events"][-1][0] == "repeated":
        event = "first"
    trace["events"].append([event, stamp])
    trace["bytes"].update(sizes)
    publish(path, json.dumps(trace).encode(), replace=True)


def positive(value):
    return type(value) is int and value > 0


def latency(values):
    ordered = sorted(values)
    count = len(ordered)
    return {f"p{p}": round(ordered[(count * p - 1) // 100] / 1e6, 3) for p in (50, 95, 100)}


def workload(rounds):
    require(len(rounds) == 2, "missing load round")
    result = []
    for count, run in zip((1, 4), rounds):
        elapsed, clients = run["elapsed"], run["clients"]
        require(positive(elapsed) and len(clients) == count, "invalid concurrency")
        require(positive(run["cpuMicroseconds"]) and positive(run["peakRSSBytes"]), "invalid resource usage")
        for client in clients:
            require(set(client) == set(OPERATIONS) and all(
                len(samples) == 25 and all(map(positive, samples)) for samples in client.values()
            ), "invalid samples")
            require(sum(sum(samples) for samples in client.values()) <= elapsed, "invalid elapsed time")
        requests = count * 75
        result.append(dict(clients=count, requests=requests, requests_per_second=round(requests * 1e9 / elapsed, 2),
                           swift_cpu_ms=run["cpuMicroseconds"] / 1000, swift_peak_rss_bytes=run["peakRSSBytes"],
                           latency_ms={op: latency([t for client in clients for t in client[op]])
                                       for op in OPERATIONS}))
    return result


def summarize(profile, trace, rounds):
    require(profile in PROFILES, "invalid profile")
    sizes = trace["bytes"]
    require(set(sizes) == {"legacy", "encrypted", "restored", "load_wal"} and all(map(positive, sizes.values())),
            "missing sizes")
    events = trace["events"]
    require(tuple(name for name, _ in events) == EVENTS, "incomplete timeline")
    times = [stamp for _, stamp in events]
    require(all(map(positive, times)) and all(a < b for a, b in zip(times, times[1:])), "invalid timeline")
    clock = dict(events)

    def ms(start, end):
        return round((clock[end] - clock[start]) / 1e6, 3)

    timings = dict(backup=ms("snapshot", "backed_up"), snapshot_age_at_stop=ms("snapshot", "stop"),
                   cutoff=ms("cut", "stop"), stop_and_failed_attempt=ms("stop", "restore"),
                   restore=ms("restore", "restored"), migration_boot=ms("restored", "migrated"),
                   replay=ms("migrated", "replayed"), negative_control=ms("replayed", "rollback"),
                   reconcile=ms("rollback", "reconciled"), repeat=ms("reconciled", "repeated"),
                   client_checks=ms("repeated", "verified"), clean_to_verified=ms("restore", "verified"),
                   stop_to_first=ms("stop", "first"), stop_to_verified=ms("stop", "verified"))
    return dict(profile=profile, extra_groups=PROFILES[profile], bytes=sizes, times_ms=timings,
                load=workload(rounds))


def finish(root, restored, wal):
    path = root / "capacity.json"
    trace = json.loads(private(path).read_bytes())
    trace["bytes"].update(restored=restored, load_wal=wal)
    publish(path, json.dumps(trace).encode(), replace=True)


def report(root, profile):
    result = summarize(profile, json.loads(private(root / "capacity.json").read_bytes()),
                       json.loads(private(root / "requests.json").read_bytes()))
    print("CAPACITY", json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    import os
    from pathlib import Path

    report(Path(os.environ["SL_LAB"]), os.environ["SL_CAPACITY"])
