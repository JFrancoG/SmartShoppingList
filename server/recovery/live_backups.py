"""Two new physical bases during one sealed, single-timeline rotation."""
from contextlib import contextmanager
import hashlib
import io
import json
from pathlib import Path
import select
import subprocess
import tarfile
import tempfile
import time

from archive import Blocked, private, publish, require
import coordinated_retention as retention
from live_deletions import accept, confirmed
from local import Cluster
import pitr
from pitr_archive import BACKUP_LIMIT, SIZE, chain, history, tail_proof
from receipt_continuity import receipts
from reconcile import refused
from wal_rotation import CUT, classify, inspect, remove_prefix, rotation_intent
import witness
from witness_recovery import writer


def digest(data):
    return hashlib.sha256(data).hexdigest()


def backup_command(label):
    return ["pg_basebackup", "-D", "-", "--format=tar", "--checkpoint=fast", "--no-password",
            "--wal-method=none", "--manifest-checksums=SHA256", "--label", label]


@contextmanager
def in_flight(root, label):
    """Hold a real PostgreSQL sender on the client pipe while the caller injects a fault."""
    cluster = Cluster()
    require(cluster.socket == private(root / "source", directory=True), "wrong backup source")
    command = backup_command(label)
    query = """
        SELECT p.pid, p.backup_streamed FROM pg_stat_progress_basebackup p JOIN pg_stat_activity a USING (pid)
        WHERE a.application_name = %s AND p.backup_streamed > 0 AND a.wait_event = 'ClientWrite'
    """
    with writer(root) as db, subprocess.Popen(command, env=dict(cluster.env, PGAPPNAME=label),
                                             stdout=subprocess.PIPE, stderr=subprocess.PIPE) as process:
        # Backpressure on stdout gives each observation a stable boundary in PostgreSQL.
        def sender():
            deadline = time.monotonic() + 30
            while not (senders := db.execute(query, (label,)).fetchall()):
                require(process.poll() is None and time.monotonic() < deadline, "backup did not stream")
                time.sleep(0.05)
            require(len(senders) == 1, "ambiguous backup sender")
            return senders[0]

        prefix = bytearray()

        def check_sender():
            require(sender()[0] == pid, "backup sender changed")

        def transfer():
            while len(prefix) < 4 * 1024**2:
                require(select.select([process.stdout], [], [], 10)[0], "backup stalled")
                chunk = process.stdout.read1(65536)
                require(chunk, "short physical backup")
                prefix.extend(chunk)
            current, sent = sender()
            require(current == pid and sent > initial, "backup sender did not advance")

        try:
            pid, initial = sender()
            yield process, prefix, transfer, check_sender
        finally:
            if process.poll() is None:
                process.kill()


def stream(root, slot, remove):
    """Advance the actual backup stream between the first and last unlink."""
    with in_flight(root, f"sl54as-{slot}") as (process, prefix, transfer, check_sender):
        remove(transfer)
        require(prefix, "missing backup progress")
        check_sender()
        payload, _ = process.communicate(timeout=90)
        require(process.returncode == 0, "physical backup failed")
        return bytes(prefix) + payload


def unpack(payload, directory):
    try:
        with tarfile.open(fileobj=io.BytesIO(payload), mode="r:") as backup:
            backup.extractall(directory, filter="data")
    except (tarfile.TarError, EOFError) as error:
        raise Blocked("incomplete physical backup") from error
    require(all((directory / f).is_file() for f in ("backup_manifest", "backup_label")),
            "incomplete physical backup")


def package(repo, slot, previous, payload, *, child=None):
    """Verify against the archived WAL, not the writer's local pg_wal."""
    with tempfile.TemporaryDirectory(dir=repo.root) as scratch:
        directory = Path(scratch) / "db"
        wal = Path(scratch) / "wal"
        wal.mkdir()
        unpack(payload, directory)
        manifest = json.loads((directory / "backup_manifest").read_bytes())
        system = private(repo.root / "control/system").read_text()
        require(str(manifest["System-Identifier"]) == system, "foreign physical backup")
        label = (directory / "backup_label").read_text()
        first = label.split("(file ", 1)[1].split(")", 1)[0]
        names = [p.name for p in (repo.root / "vault_b").iterdir()
                 if p.name.startswith(first + ".") and p.name.endswith(".backup")]
        require(len(names) == 1, "missing or ambiguous backup history")
        name, = names
        data = repo.read("vault_b", name)
        if child is None:
            first, end, start, stop = history(name, data, slot, previous)
            segments = chain(first, end)
        else:
            from promotion_archive import replacement_history
            first, end, start, stop = replacement_history(name, data, previous)
            require(first in child and end in child, "replacement outside archived chain")
            segments = child[child.index(first):child.index(end) + 1]
        timeline = 1 if child is None else 2
        require(manifest["WAL-Ranges"] == [{"Timeline": timeline, "Start-LSN": start, "End-LSN": stop}]
                and label.splitlines()[0] == data.decode().splitlines()[0], "different manifest range")
        for segment in segments:
            contents = repo.read("vault_b", segment)
            require(len(contents) == SIZE, "invalid WAL size")
            publish(wal / segment, contents)
        pitr.verify_backup(directory, wal)
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode="w:gz", compresslevel=1) as output:
            output.add(directory, arcname="db")
        base = buffer.getvalue()
        row = dict(first=first, end=end, base="base." + first, history=name, early_lsn=start,
                   time=int(time.time()), major=18, segment_size=SIZE,
                   pins={"base." + first: digest(base), name: digest(data)})
        return row, base


def candidate(repo, receipt, slot, previous):
    raw = repo.read("control", f"candidate.{slot}")
    row = json.loads(raw)
    require(row["catalog"] == digest(receipt) and
            row["confirmed"] == digest(repo.read("control", f"deletions.{slot + 2}")), "different backup cut")
    data = repo.read("vault_b", row["history"])
    require(repo.read("control", f"history.{slot}") == tail_proof(receipt, row["history"], data),
            "different archived history")
    first, end, start, _ = history(row["history"], data, slot, previous)
    require((row["first"], row["end"], row["early_lsn"], row["base"]) == (first, end, start, "base." + first)
            and set(row["pins"]) == {row["base"], row["history"]}
            and row["pins"][row["history"]] == digest(data), "different backup history")
    pitr.validate(row)
    return row, hashlib.sha256(raw).digest()


def additions(repo, receipt, tip, position, *, publishing=False):
    """Check all new dependencies, preserving the original retirement set and logical probe count."""
    from live_rotation import tail

    require(1 <= position <= 4, "unexpected change count")
    cut = json.loads(receipt)["records"][-1]["end"]
    previous = cut
    pins = {}
    bases = []
    for slot in range(1, min(position, 3)):
        row, seal = candidate(repo, receipt, slot, previous)
        if not (publishing and slot == position - 1):
            require(repo.read("control", f"complete.{slot}") == seal, "different published backup")
        pins.update(row["pins"])
        previous = row["end"]
        bases.append(row)
    if position in (2, 3):
        require(tip in (previous, bases[-1]["history"]), "unexpected backup frontier")
        tip = previous
    else:
        require(tip > previous, "missing later commit")
    count = len(chain(cut, tip)) - 1
    require(position <= count <= BACKUP_LIMIT, "invalid live backup span")
    return pins | tail(repo, receipt, tip, count), bases


def capture(repo, receipt, folder, plan, slot):
    from live_rotation import advance, exclusive

    require((slot, folder) in ((1, "vault_a"), (2, "vault_b")), "wrong backup phase")
    index = json.loads(receipt)
    previous = index["records"][-1]["end"]
    if slot == 2:
        previous = candidate(repo, receipt, 1, previous)[0]["end"]
    require(not repo.path("control", f"candidate.{slot}").exists(), "backup already started")

    def remove(transfer):
        def during_removal():
            transfer()
            accept(repo, index, slot + 2)
            advance(repo, slot + 1)

        require(len(plan.retire) > 1 and all(repo.path(folder, name).exists() for name in plan.retire),
                "missing retirement prefix")
        remove_prefix(repo, folder, plan, after_unlink=during_removal)

    label = f"LABEL: sl54as-{slot}".encode()
    repo.save(f"request.{slot}", tail_proof(receipt, previous, label), ("control",))
    payload = stream(repo.root, slot, remove)
    with exclusive(repo.root / "control/system", "archive in flight"):
        row, base = package(repo, slot, previous, payload)
        row.update(catalog=digest(receipt), confirmed=digest(repo.read("control", f"deletions.{slot + 2}")))
        repo.save(f"candidate.{slot}", json.dumps(row, sort_keys=True).encode(), ("control",))
        repo.save(row["base"], base, ("vault_a",))
    raise InterruptedError("stop after first base delivery")


def complete(repo, receipt, plan, slot):
    from live_rotation import archive_tip, exclusive

    root = repo.root
    index = json.loads(receipt)
    with exclusive(repo.path("control", "receipt"), "other cleaner"), \
            exclusive(root / "control/system", "archive in flight"), writer(root) as db, \
            witness.connect(root) as sub, receipts(root) as store:
        require(repo.read("control", "rotation") == rotation_intent(receipt, plan), "changed rotation")
        confirmed(repo, index, sub, store, slot + 2, db=db)
        retention.held(repo, sub, store)
        pins, rows = additions(repo, receipt, archive_tip(db), slot + 1, publishing=True)
        row = rows[-1]
        data = repo.read("vault_a", row["base"])
        require(digest(data) == row["pins"][row["base"]], "different pending base")
        repo.save(row["base"], data)
        inspect(repo, plan.keep | pins.keys(), plan.retire, pins=index["pins"] | pins)
        raw = repo.read("control", f"candidate.{slot}")
        repo.save(f"complete.{slot}", hashlib.sha256(raw).digest(), ("control",))


def check_fault(repo, folder, name, retry, *, corrupt=False):
    """Disturb only a disposable copy. The sealed data must still protect the original evidence."""
    path = repo.path(folder, name)
    original = private(path).read_bytes()
    if corrupt:
        publish(path, original[:-1] + bytes([original[-1] ^ 1]), replace=True)
    else:
        path.unlink()
    try:
        refused(retry, "archive authentication failed" if corrupt else "incomplete or unknown inventory")
        require(not repo.path("control", "release").exists(), "unsafe evidence release")
        with witness.connect(repo.root) as sub, receipts(repo.root) as store:
            retention.held(repo, sub, store)
    finally:
        publish(path, original, replace=corrupt)


def exercise(repo):
    from live_rotation import advance, cleanup, finish, preview

    receipt = repo.read("control", "receipt")
    plan = classify(json.loads(receipt), CUT)
    preview(repo, receipt)
    advance(repo, 1)
    for slot, folder in enumerate(("vault_a", "vault_b"), 1):
        try:
            cleanup(repo, slot, last=slot + 1, backup_folder=folder)
        except InterruptedError as error:
            require(str(error) == "stop after first base delivery", "unexpected interruption")
        else:
            raise AssertionError("backup delivery did not stop")
        row = json.loads(repo.read("control", f"candidate.{slot}"))
        require(not repo.path("vault_b", row["base"]).exists(), "partial delivery not observed")
        refused(lambda: cleanup(repo, slot + 1, last=slot + 2, release=slot == 2), "missing archive object")
        require(not repo.path("control", "release").exists(), "early evidence release")
        check_fault(repo, "vault_a", row["base"], lambda: complete(repo, receipt, plan, slot), corrupt=True)
        require(not repo.path("control", f"complete.{slot}").exists(), "corrupt backup published")
        complete(repo, receipt, plan, slot)
        complete(repo, receipt, plan, slot)
        print(f"PASS live backups, base {slot} streamed during removal and partial delivery resumed", flush=True)

    def release():
        cleanup(repo, 3, last=4, release=True)

    first = json.loads(repo.read("control", "candidate.1"))
    check_fault(repo, "vault_a", first["history"], release)
    check_fault(repo, "vault_a", row["first"], release)
    check_fault(repo, "vault_b", row["base"], release, corrupt=True)
    require(repo.read("control", "rotation") == rotation_intent(receipt, plan), "retirement changed")
    print("PASS live backups, incomplete history, missing WAL and damaged base blocked release", flush=True)
    release()
    release()
    finish(repo, receipt, plan)
