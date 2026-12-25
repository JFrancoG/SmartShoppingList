"""Private, versioned copies and separate key custody for the disposable lab."""
import os
import time

from cryptography.hazmat.primitives.keywrap import aes_key_wrap, aes_key_unwrap

from archive import DAY, LIFETIME, SNAPSHOT, private, publish, require

VAULTS = ("vault_a", "vault_b")


def seal(root):
    active = private(root / "keys" / "recovery.key").read_bytes()
    wrapping = os.urandom(32)
    publish(private(root / "custodian", directory=True) / "wrapping.key", wrapping)
    publish(private(root / "escrow", directory=True) / "sealed.key", aes_key_wrap(wrapping, active))


def unseal(root):
    wrapping = private(root / "custodian" / "wrapping.key").read_bytes()
    sealed = private(root / "escrow" / "sealed.key").read_bytes()
    publish(root / "keys" / "recovery.key", aes_key_unwrap(wrapping, sealed))


def version(root, vault, name):
    require(vault in VAULTS and SNAPSHOT.fullmatch(name), "invalid version")
    return private(root / vault, directory=True) / name


def replicate(root, store, name):
    header, _ = store.snapshot(name)
    store.coverage(header, f'{header["source"]}:{header["last"]}')
    for vault in VAULTS:
        directory = version(root, vault, name)
        directory.mkdir(mode=0o700)
        for artifact in (store.backups / name, store.journal):
            destination = directory / artifact.name
            publish(destination, private(artifact).read_bytes())
            require(store.read(destination) == store.read(artifact), "copy verification failed")
    # Only advance the independent receipt after both read-backs.
    publish(root / "control" / "snapshot", name.encode(), replace=True)


def latest(root):
    name = private(root / "control" / "snapshot").read_text()
    require(SNAPSHOT.fullmatch(name), "invalid receipt")
    return name


def alert(root, store):
    """External polling simulation. An unsuccessful job cannot refresh the receipt."""
    try:
        name = latest(root)
        for vault in VAULTS:
            directory = private(version(root, vault, name), directory=True)
            snapshot, _ = store.read(directory / name)
            journal, _ = store.read(directory / "history.enc")
            require(snapshot["source"] == journal["source"] and snapshot["last"] == journal["last"],
                    "inconsistent version")
            if not 0 <= time.time() - snapshot["time"] < DAY + 3600:
                return "ALERT missing daily run"
    except Exception:
        return "ALERT invalid or missing copy"
    return None


def expire(root, store):
    for vault in VAULTS:
        for directory in private(root / vault, directory=True).iterdir():
            if not SNAPSHOT.fullmatch(directory.name):
                continue
            snapshot = private(directory, directory=True) / directory.name
            header, _ = store.read(snapshot)
            if time.time() - header["time"] >= LIFETIME:
                (directory / "history.enc").unlink(missing_ok=True)
                snapshot.unlink()
                directory.rmdir()
