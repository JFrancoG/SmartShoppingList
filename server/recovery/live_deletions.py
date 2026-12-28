"""Append accepted deletions during the two removal phases of a live rotation."""
import hashlib
import json
import os

from archive import publish, require
import coordinated_retention as retention
from evidence_retention import events
from interrupted_deletion import confirm_job, wait_signal
from receipt_continuity import check_store, compare, receipts
from reconcile import refused
from wal_rotation import CUT, classify
import witness
from witness_handoff import trusted
from witness_recovery import proof, writer


def commitment(index, rows, last):
    """Bind the dated, contiguous history to the immutable catalog and its original position 2."""
    require(last in (3, 4), "unexpected deletion frontier")
    origin = index["records"][0]["source"]
    digest = proof(origin, rows, last, floor=1)
    require(proof(origin, rows[:1], 2, floor=1).hex() == index["active"], "changed original deletion")
    catalog = json.dumps(index, sort_keys=True).encode()
    return hashlib.sha256(catalog + digest).digest()


def check_history(repo, index, rows, last, *, accepting=False):
    digest = commitment(index, rows, last)
    if last == 4:
        require(repo.read("control", "deletions.3") == commitment(index, rows[:2], 3),
                "changed earlier confirmation")
    if not accepting:
        require(repo.read("control", f"deletions.{last}") == digest, "changed deletion confirmation")
    return digest


def confirmed(repo, index, sub, store, last, *, db=None, accepting=False):
    """A later valid pair must never overwrite or silently shorten an earlier confirmation."""
    root = repo.root
    if db is None:
        require(not accepting, "no live writer")
        trusted(root, sub, False)
        check_store(root, store, enabled=False, failover=os.environ.get("SL_LIVE_PROMOTION") == "1")
        require(compare(root, sub, store, expected_floor=1)[0] == last - 1, "wrong final deletion count")
    else:
        retention.live(root, db, sub, store, 1, count=last - 1)
    rows = events(sub)
    digest = check_history(repo, index, rows, last, accepting=accepting)
    if accepting:
        expected = [(n, user) for n, user, _ in rows[1:]]
        require(db.execute("""
            SELECT position, id FROM rehearsal_future WHERE position <= %s ORDER BY position
        """, (last,)).fetchall() == expected, "different requested deletion")
        repo.save(f"deletions.{last}", digest, ("control",))
        confirm_job(db, last)
    if db is not None:
        require(db.execute("""
            SELECT position, account FROM local_history.confirmed_jobs ORDER BY position
        """).fetchall() == [(n, user) for n, user, _ in rows], "unconfirmed deletion job")
    return rows


def accept(repo, index, position):
    control = repo.root / "control"
    publish(control / f"accept-{position}", b"ready")
    wait_signal(control / f"observed-{position}")
    with writer(repo.root) as db, witness.connect(repo.root) as sub, receipts(repo.root) as store:
        # A visible local commit cannot release the worker without its own independent receipt.
        with store.transaction(force_rollback=True):
            require(store.execute("DELETE FROM local_history.receipts WHERE position = %s",
                                  (position,)).rowcount == 1, "missing receipt fault")
            refused(lambda: confirmed(repo, index, sub, store, position, db=db, accepting=True), "receipt gap")
        require(not repo.path("control", f"deletions.{position}").exists()
                and not db.execute("SELECT FROM local_history.confirmed_jobs WHERE position = %s",
                                   (position,)).fetchall(), "early confirmation")
        confirmed(repo, index, sub, store, position, db=db, accepting=True)


def fault(repo, retry):
    """Other connections must observe the fault. Only repair the disposable subscriber."""
    with receipts(repo.root) as store:
        row, = store.execute("""
            DELETE FROM local_history.receipts WHERE position = 3 RETURNING position, source, fingerprint
        """).fetchall()
        try:
            refused(retry, "receipt gap")
            store.execute("INSERT INTO local_history.receipts VALUES (%s, %s, sha256('wrong'::bytea))", row[:2])
            refused(retry, "divergent receipt")
        finally:
            store.execute("""
                INSERT INTO local_history.receipts VALUES (%s, %s, %s)
                ON CONFLICT (position) DO UPDATE SET fingerprint = EXCLUDED.fingerprint
            """, row)


def exercise(repo):
    from live_rotation import advance, cleanup, finish, preview

    root = repo.root
    receipt = repo.read("control", "receipt")
    index = json.loads(receipt)
    plan = classify(index, CUT)
    preview(repo, receipt)
    advance(repo, 1)

    def during_removal():
        accept(repo, index, 3)
        advance(repo, 2)

    def interrupt():
        raise InterruptedError("stop after vault A")

    try:
        cleanup(repo, 1, during_first=during_removal, after_first=interrupt)
    except InterruptedError as error:
        require(str(error) == "stop after vault A", "wrong cleanup interruption")
    else:
        raise AssertionError("cleanup did not stop")
    require(all(not repo.path("vault_a", name).exists() and repo.path("vault_b", name).exists()
                for name in plan.retire), "wrong cleanup boundary")
    fault(repo, lambda: cleanup(repo, 2, last=3))
    require(all(repo.path("vault_b", name).exists() for name in plan.retire), "unsafe second removal")
    with witness.connect(root) as sub, receipts(root) as store:
        retention.held(repo, sub, store)
    cleanup(repo, 2, last=3)
    print("PASS live deletions, third acceptance during WAL removal survived interrupted cleanup", flush=True)

    def during_release():
        accept(repo, index, 4)

    refused(lambda: cleanup(repo, 2, last=3, release=True, after_receipt=during_release),
            "different independent evidence")
    advance(repo, 3)
    fault(repo, lambda: cleanup(repo, 3, last=4, release=True))
    with witness.connect(root) as sub, receipts(root) as store:
        require(sub.execute("SELECT position FROM local_history.held").fetchall() == [(1,)]
                and not store.execute("SELECT FROM local_history.held").fetchall()
                and repo.path("control", "hold").exists(), "unsafe witness removal")
    print("PASS live deletions, stale release and faulty receipts blocked before witness removal", flush=True)
    for _ in range(2):
        cleanup(repo, 3, last=4, release=True)
    require(not repo.path("control", "hold").exists(), "expired evidence retained")
    print("PASS live deletions, fourth acceptance survived interrupted evidence release and retry", flush=True)
    finish(repo, receipt, plan)


def verify_recovery(repo, index, sub, store):
    with store.transaction(force_rollback=True):
        require(store.execute("DELETE FROM local_history.receipts WHERE position = 4").rowcount == 1,
                "missing recovery fault")
        refused(lambda: confirmed(repo, index, sub, store, 4), "receipt gap")
    rows = confirmed(repo, index, sub, store, 4)
    print("PASS live deletions, missing last receipt blocked recovery after source and vault loss", flush=True)
    return rows
