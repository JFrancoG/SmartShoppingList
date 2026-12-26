"""Measure synthetic Release + PostgreSQL profiles in disposable local Compose projects."""
import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import secrets
import tempfile
import time
from uuid import uuid4

from archive import require
from capacity import latency, positive
from provision import (Host, backup, credentials, digest, docker, fresh, image_id, restore,
                       temporary_archive)

DRIVER = "python:3.12-alpine@sha256:3ed2b2d6f92e4b4fce1ae0ea0e6759f05799626387ec288962e947565ab7d3dc"
CLIENT = Path(__file__).with_name("hosting_client.py")
PROFILES = ((1, 1), (2, 2), (2, 4), (4, 8))
VOLUMES = (10, 100, 500, 1000)
MIB = 1024 ** 2


class SizedHost(Host):
    def inventory(self):
        # Bound DB memory on large tables. Hash the sorted multiset of row hashes per table.
        self.ledger()
        return digest(self.sql(r"""
            SELECT format('SELECT %L; SELECT sha256(convert_to(to_jsonb(t)::text,''UTF8'')) FROM public.%I t ORDER BY 1',
                          tablename, tablename)
            FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename
            \gexec
        """).encode())


def quotas(cpu, gib):
    require((cpu, gib) in PROFILES, "unexpected profile")
    return {name: {"cpus": cpu / 2, "mem_limit": gib * mib * MIB, "memswap_limit": gib * mib * MIB}
            for name, mib in (("app", 256), ("db", 512))}


@contextmanager
def machine(image, keys, limits):
    with tempfile.TemporaryDirectory(prefix="sl54x-") as directory:
        override = Path(directory) / "limits.json"
        override.write_text(json.dumps({"services": limits}))

        def factory(*args):
            host = SizedHost(*args)
            host.files = (*host.files, override)
            return host

        with fresh("production", image, keys, factory=factory) as host:
            yield host


def stats(host, limits):
    result = {}
    for service, config in limits.items():
        container = getattr(host, service)
        require(docker("inspect", "--format", "{{.RestartCount}} {{.State.Running}}", container).strip()
                == b"0 true", "unexpected restart or exit")
        output = docker("exec", container, "sh", "-ec",
                        "cd /sys/fs/cgroup; cat cpu.max memory.max memory.peak cpu.stat memory.events")
        cpu, memory, peak, *lines = output.decode().splitlines()
        quota, period = map(int, cpu.split())
        values = dict(line.split() for line in lines)
        require(quota == config["cpus"] * period and int(memory) == config["mem_limit"]
                and int(peak) > 0 and int(values["oom"]) == 0, "missing limit or memory exhaustion")
        result[service] = (int(values["usage_usec"]), int(peak))
    return result


def seed(host, count):
    # A new cohort at each step. Five stores retain room for the next 80 writes.
    users = [{"user": str(uuid4()), "group": str(uuid4()), "token": secrets.token_urlsafe(32)} for _ in range(5)]
    values = ",".join(f"('{u['user']}','{u['group']}','{digest(u['token'].encode())}')" for u in users)
    host.sql(f"""
        BEGIN;
        CREATE TEMP TABLE homes(uid uuid, gid uuid, token text, grant_id uuid DEFAULT gen_random_uuid()) ON COMMIT DROP;
        INSERT INTO homes(uid,gid,token) VALUES {values};
        INSERT INTO homes(uid,gid) SELECT gen_random_uuid(), gen_random_uuid() FROM generate_series(1,{count-5});
        INSERT INTO users(id,apple_subject) SELECT uid,uid::text FROM homes;
        INSERT INTO groups(id,name,creator_user_id,administrator_user_id) SELECT gid,'Casa',uid,uid FROM homes;
        INSERT INTO group_memberships(group_id,user_id) SELECT gid,uid FROM homes;
        UPDATE users SET group_id=gid FROM homes WHERE users.id=uid;
        INSERT INTO apple_grants(id,user_id,encrypted_refresh_token,key_version,last_validated_at)
            SELECT grant_id,uid,''::bytea,'v1',now() FROM homes;
        INSERT INTO app_sessions(id,user_id,apple_grant_id,token_hash,expires_at)
            SELECT gen_random_uuid(),uid,grant_id,coalesce(token,encode(sha256(uuid_send(uid)),'hex')),
                   now()+interval '1 day' FROM homes;
        INSERT INTO stores(id,group_id,name,normalized_key,created_by)
            SELECT gen_random_uuid(),gid,label,lower(label),uid FROM homes CROSS JOIN
            unnest(ARRAY['Mercado','Barrio','Centro']) label;
        INSERT INTO items(id,group_id,store_id,name,status,version,created_by)
            SELECT gen_random_uuid(),gid,s.id,'Producto '||n,'pending',1,uid
            FROM homes JOIN stores s ON s.group_id=gid CROSS JOIN generate_series(1,50) n
            WHERE token IS NULL OR s.name <> 'Mercado' OR n <= 10;
        COMMIT;
        ANALYZE;
    """)
    return users


def summarize(run):
    clients, elapsed = run["clients"], run["elapsed"]
    require(len(clients) == 4 and positive(elapsed), "invalid load")
    result = {}
    for kind in ("write", "replay", "read"):
        samples = [client[kind] for client in clients]
        require(all(len(s) == 10 and all(map(positive, s)) for s in samples), "invalid samples")
        result[kind] = latency(sum(samples, []))["p95"]
    require(all(sum(sum(c[k]) for k in result) <= elapsed for c in clients), "impossible duration")
    return {"p95_ms": result, "requests_s": round(120e9 / elapsed, 1)}


def measure(host, limits, accounts):
    before = stats(host, limits)
    start = time.monotonic()
    raw = docker("run", "--rm", "-i", "--network", host.project + "_default", "--pull=never",
                 "--read-only", "--cap-drop=ALL", DRIVER, "python", "-B", "-c", CLIENT.read_text(),
                 data=json.dumps(accounts).encode())
    elapsed = time.monotonic() - start
    after = stats(host, limits)
    cpu = sum(after[k][0] - before[k][0] for k in limits)
    require(cpu > 0, "missing CPU measurements")
    return {**summarize(json.loads(raw)), "cpu_ms": round(cpu / 1000, 1),
            "window_s": round(elapsed, 3),
            "peak_mib": {k: round(after[k][1] / MIB, 1) for k in limits}}


def profile(image, archive, cpu, gib, volumes):
    keys = credentials()
    limits = quotas(cpu, gib)
    rows = []
    with machine(image, keys, limits) as source:
        source.up("app")
        source.ledger()
        previous = 0
        for step, homes in enumerate(volumes, 1):
            users = seed(source, homes - previous)
            previous = homes
            cutoff = source.sql("SELECT pg_current_wal_insert_lsn()")
            separate = measure(source, limits, users[:4])
            shared = measure(source, limits, [users[4]] * 4)
            wal = int(source.sql(f"SELECT pg_wal_lsn_diff(pg_current_wal_insert_lsn(), '{cutoff}')"))
            require(wal > 0, "missing WAL measurement")
            items = 150 * homes - 120 * step
            require(source.sql("SELECT (SELECT count(*) FROM groups),(SELECT count(*) FROM items),"
                               "(SELECT count(*) FROM mutation_receipts WHERE operation_type='addItems')")
                    == f"{homes}|{items}|{80*step}", "missing or duplicated data")
            size = int(source.sql("SELECT pg_database_size(current_database())"))
            rows.append(dict(homes=homes, items=items, wal_bytes=wal, db_bytes=size, separate=separate, shared=shared))
            print(f"PASS hosting, {cpu}/{gib} {homes} homes, 240 requests and 80 receipts", flush=True)
        start = time.monotonic()
        name, expected = backup(source, archive)
        backup_s = time.monotonic() - start
        snapshot_bytes = (archive.backups / name).stat().st_size
    start = time.monotonic()
    with machine(image, keys, limits) as target:
        restore(target, archive, name, expected)
        target.up("app")
        target.ledger()
        for user in users:
            account = json.loads(target.request("me", user["token"]))
            require(account["id"].lower() == user["user"] and account["group"]["id"].lower() == user["group"],
                    "incorrect recovered account")
        require(target.inventory() == expected["inventory"], "data changed during startup")
        path = f"groups/{users[0]['group']}/item-batches"
        operation = {"operationId": str(uuid4()), "items": [
            {"name": "Arroz", "quantity": None, "store": {"newName": "Mercado"}}]}
        receipt = target.request(path, users[0]["token"], 201, operation)
        require(target.request(path, users[0]["token"], 201, operation) == receipt and
                target.sql("SELECT count(*) FROM items") == str(items + 1), "failed recovery write")
        peaks = {k: round(v[1] / MIB, 1) for k, v in stats(target, limits).items()}
        rebuild_s = time.monotonic() - start
    return dict(vcpu=cpu, gib=gib, rounds=rows, snapshot_bytes=snapshot_bytes,
                backup_s=round(backup_s, 2), rebuild_s=round(rebuild_s, 2), rebuild_peak_mib=peaks)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image")
    parser.add_argument("--quick", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    image = image_id(args.image)
    docker("image", "inspect", DRIVER)
    profiles = PROFILES[:1] if args.quick else PROFILES
    with temporary_archive() as archive:
        for cpu, gib in profiles:
            result = profile(image, archive, cpu, gib, VOLUMES[:1] if args.quick else VOLUMES)
            print("HOSTING", json.dumps(result), flush=True)
    print("PASS hosting, rebuilt, authenticated and removed disposable hosts")


if __name__ == "__main__":
    main()
