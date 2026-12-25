"""Total-loss fixture. The two vaults, key holders and live witness are local simulations."""
import os
from pathlib import Path

from archive import Archives, Blocked, private, publish, require
from local import Cluster
import vault
import witness

ROOT = Path(os.environ["SL_LAB"])


def prepare(filename):
    vault.seal(ROOT)
    with Archives() as store:
        vault.replicate(ROOT, store, filename)
        require(vault.alert(ROOT, store) is None, "vault verification failed")
    witness.subscribe(ROOT)


def recover(cli):
    filename = vault.latest(ROOT)
    require(not (ROOT / "keys" / "recovery.key").exists(), "active key retained")
    require(not (ROOT / "vault_a").exists(), "first vault retained")
    # Even a complete old archive pair cannot substitute for a trusted live witness.
    pin = ROOT / "control" / "witness"
    trusted = private(pin).read_bytes()
    publish(pin, b"other cluster", replace=True)
    try:
        witness.history(ROOT)
    except Blocked as error:
        require(str(error) == "untrusted witness", "unexpected rejection")
    else:
        raise AssertionError("accepted untrusted witness")
    publish(pin, trusted, replace=True)
    history = witness.history(ROOT)
    # Independent test oracle: Swift requires exactly one acceptance after position zero.
    require(history["last"] == 1, "missing acknowledged deletion")
    cutoff = f'{history["source"]}:{history["last"]}'
    vault.unseal(ROOT)
    with Archives() as store:
        directory = private(vault.version(ROOT, "vault_b", filename), directory=True)
        publish(store.backups / filename, private(directory / filename).read_bytes())
        publish(store.journal, private(directory / "history.enc").read_bytes())
    cli("restore", filename, cutoff, refusal="unconfirmed cutoff")
    with Archives() as store:
        store.write(store.journal, dict(history, rows=[]))
    cli("restore", filename, cutoff, refusal="journal gap")
    with Cluster().connect("postgres") as db:
        require(not db.execute("SELECT FROM pg_database WHERE datname LIKE 'slrestore_%'").fetchone(),
                "invalid input reached restore")
    with Archives() as store:
        store.write(store.journal, history)
    return cli("restore", filename, cutoff)
