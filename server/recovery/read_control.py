"""Independently check the read and checkout clocks against known application blockers."""
from concurrent.futures import ThreadPoolExecutor
import json
from threading import Event
from time import monotonic, sleep

from read_wait import ReadAttempt, activity, checkout
from service_objectives import ORDER, unique_fields

PREFIX = "READ_CONTROL "


def blocked(db, locker, expected, size=2):
    # The observer is in autocommit. Require fresh evidence of this specific blocker.
    deadline = monotonic() + 2
    while monotonic() < deadline:
        n, = db.execute("""
            SELECT count(*) FROM pg_stat_activity
            WHERE datname = current_database() AND backend_type = 'client backend'
              AND application_name = 'deletion_lab' AND wait_event_type = 'Lock'
              AND %s = ANY(pg_blocking_pids(pid))
        """, (locker,)).fetchone()
        if n == expected and (expected < size or activity(db, size).count("lock") == expected):
            return
        sleep(0.01)
    raise RuntimeError("expected blocked shopping readers")


def read(home):
    attempt = ReadAttempt(monotonic())
    attempt.begin()
    if home.call(timing=attempt) != 1:
        raise RuntimeError("incorrect store count after release")
    return attempt.read["page"]


def measure_pool(pair, registry, homes):
    from joint_handoff import promoted

    path = pair.http.path
    size = len(homes)
    if size not in (2, 4):
        raise RuntimeError("unexpected checkout control size")
    with promoted(pair.root) as observer, ThreadPoolExecutor(size + 1) as clients:
        observer.execute("SET default_transaction_read_only = on")
        locker = pair.db.info.backend_pid
        with pair.db.transaction(force_rollback=True):
            for home in homes:
                if pair.db.execute("SELECT id FROM groups WHERE id = %s FOR UPDATE", (home.group,)).rowcount != 1:
                    raise RuntimeError("missing synthetic group")
            # Force lazy pools to open the last session before measuring any window.
            readers = [clients.submit(read, home) for home in homes[:-1]]
            blocked(observer, locker, size - 1, size)
            free = checkout(path)
            if activity(observer, size).count("lock") != size - 1:
                raise RuntimeError("missing spare connection")
            readers.append(clients.submit(read, homes[-1]))
            blocked(observer, locker, size, size)
            sent = Event()
            waiting = clients.submit(checkout, path, sent)
            if not sent.wait(1):
                raise RuntimeError("checkout not dispatched")
            sleep(0.25)
            blocked(observer, locker, size, size)
            if any(f.done() for f in (waiting, *readers)):
                raise RuntimeError("unexpected progress with all connections held")
        data = dict(registry=registry, size=size, spare_ms=free, full_ms=waiting.result(),
                    page_min_ms=min(reader.result() for reader in readers), released_ms=checkout(path))
    for home in homes:
        home.verify(pair.db, [])
        home.retire(pair.db, 1)
    return data


def control(pair, registry, homes):
    data = measure_pool(pair, registry, homes)
    if data.pop("size") != 2:
        raise RuntimeError("short control requires two connections")
    data.update(one_ms=data.pop("spare_ms"), two_ms=data.pop("full_ms"))
    print(PREFIX + json.dumps(data, sort_keys=True), flush=True)


def controls(output):
    lines = [line for line in output.splitlines() if line.startswith(PREFIX)]
    if len(lines) != len(ORDER):
        raise RuntimeError("missing or duplicate read control")
    times = ("one_ms", "two_ms", "page_min_ms", "released_ms")
    for line, registry in zip(lines, ORDER):
        data = json.loads(line[len(PREFIX):], object_pairs_hook=unique_fields)
        if (not isinstance(data, dict) or set(data) != {"registry", *times} or data["registry"] != registry
                or not all(type(data[k]) in (int, float) and 0 < data[k] < 5000 for k in times)
                or min(data["page_min_ms"], data["two_ms"]) < 200
                or max(data["one_ms"], data["released_ms"]) >= 200):
            raise RuntimeError("inconsistent read control")
    return lines
