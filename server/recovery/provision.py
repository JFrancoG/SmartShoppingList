"""Rebuild two isolated, synthetic Docker hosts. No external targets, credentials or backups."""
import argparse
import base64
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import tempfile
import time
from uuid import uuid4

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

from archive import Archives, Blocked, keygen, require
from integrated import MIGRATIONS
from reconcile import refused

COMPOSE = Path(__file__).with_name("provision.yml").resolve()
MODES = {"production": "Production", "sandbox": "Sandbox"}
LEDGER = [f"SmartShoppingListServer.{name}|1" for name in MIGRATIONS]
INVENTORY = r"""
SELECT format('SELECT %L, count(*), jsonb_agg(to_jsonb(t) ORDER BY to_jsonb(t)) FROM public.%I t',
              tablename, tablename)
FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename
\gexec
"""


def digest(data):
    return hashlib.sha256(data).hexdigest()


def signing_key():
    return ec.generate_private_key(ec.SECP256R1()).private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ).decode()


def credentials():
    return {"LAB_SIGNING_KEY": signing_key(), "LAB_STORE_KEY": signing_key(),
            "LAB_VAULT": json.dumps({"v1": base64.b64encode(secrets.token_bytes(32)).decode()})}


def docker(*args, env=None, data=b"", timeout=90, action=None):
    # No inherited DOCKER_HOST, Compose settings, Apple keys, deployment variables or .env.
    clean = {key: os.environ[key] for key in ("HOME", "PATH")}
    result = subprocess.run(["docker", *args], input=data, capture_output=True,
                            env={**clean, **(env or {})}, timeout=timeout)
    # Keep command output private. It can contain configuration, database rows or a backup.
    action = action or args[1]
    require(result.returncode == 0, f"Docker {args[0]} {action} failed ({result.returncode})")
    return result.stdout


def image_id(image):
    require(re.fullmatch(r"smartshoppinglistserver:[a-z0-9][a-z0-9._-]{0,100}", image), "unexpected image")
    endpoint = docker("context", "inspect", "--format", "{{.Endpoints.docker.Host}}").decode().strip()
    require(endpoint.startswith("unix:///"), "local Docker socket required")
    identifier = docker("image", "inspect", "--format", "{{.Id}}", image).decode().strip()
    require(re.fullmatch(r"sha256:[0-9a-f]{64}", identifier), "unresolved release image")
    return identifier


def validate(plan, project, mode, image):
    services = plan["services"]
    require(set(services) == {"db", "app"} and set(plan["networks"]) == {"default"}
            and plan["networks"]["default"].get("internal") is True
            and plan["networks"]["default"]["name"] == project + "_default"
            and not plan["networks"]["default"].get("external"), "network isolation")
    for service in services.values():
        require(not service.get("ports") and not service.get("network_mode")
                and set(service["networks"]) == {"default"} and not service.get("privileged")
                and service["restart"] == "unless-stopped" and service["pull_policy"] == "never",
                "unsafe service")
    app, db = services["app"], services["db"]
    require(app["image"] == image and re.fullmatch(r"postgres:18\.6-alpine3\.24@sha256:[a-f0-9]{64}", db["image"]),
            "unlocked image")
    require(set(plan["volumes"]) == {"data"} and plan["volumes"]["data"]["name"] == project + "_data"
            and not plan["volumes"]["data"].get("external") and not plan["volumes"]["data"].get("driver_opts")
            and not app.get("volumes") and len(db["volumes"]) == 1
            and db["volumes"][0]["type"] == "volume" and db["volumes"][0]["source"] == "data"
            and db["volumes"][0]["target"] == "/var/lib/postgresql", "unexpected storage")
    config = app["environment"]
    require(mode in MODES and app["command"] == ["serve", "--env", mode, "--hostname", "0.0.0.0", "--port", "8080"]
            and config["APP_STORE_ENVIRONMENT"] == MODES[mode] and config["DATABASE_HOST"] == "db"
            and config["DATABASE_NAME"] == "shopping_" + mode and config["DATABASE_USERNAME"] == "shopping"
            and config["INVITATION_ORIGIN"] == f"https://{mode}.test", "environment mismatch")
    require(all(config.get(k) for k in ("DATABASE_PASSWORD", "APPLE_PRIVATE_KEY_PEM", "APPLE_REFRESH_KEYS_JSON",
                                         "APP_STORE_PRIVATE_KEY_PEM")) and
            config["DATABASE_PASSWORD"] != db["environment"]["POSTGRES_PASSWORD"], "missing or shared credentials")


def check_ledger(rows):
    require(rows.splitlines() == LEDGER, "unexpected migration history")


class Host:
    files = (COMPOSE,)

    def __init__(self, mode, image, keys):
        self.mode = mode
        self.image = image
        require(mode in MODES, "unexpected profile")
        self.project = "sl54w-" + mode + "-" + uuid4().hex
        self.env = {**keys, "LAB_MODE": mode, "LAB_STORE": MODES[mode], "LAB_IMAGE": image,
                    "LAB_ADMIN_PASSWORD": secrets.token_hex(24), "LAB_PASSWORD": secrets.token_hex(24)}
        self.database = "shopping_" + mode

    def compose(self, *args):
        files = [arg for path in self.files for arg in ("-f", str(path))]
        return docker("compose", "--env-file", "/dev/null", "-p", self.project,
                      *files, *args, env=self.env, action=args[0])

    def plan(self):
        require(all(self.env.get(name) for name in ("LAB_SIGNING_KEY", "LAB_STORE_KEY", "LAB_VAULT",
                                                    "LAB_PASSWORD", "LAB_ADMIN_PASSWORD")), "incomplete secrets")
        plan = json.loads(self.compose("config", "--format", "json"))
        validate(plan, self.project, self.mode, self.image)
        config = plan["services"]["app"]["environment"]
        require(config["APPLE_PRIVATE_KEY_PEM"] == self.env["LAB_SIGNING_KEY"]
                and config["APP_STORE_PRIVATE_KEY_PEM"] == self.env["LAB_STORE_KEY"]
                and config["APPLE_REFRESH_KEYS_JSON"] == self.env["LAB_VAULT"]
                and config["DATABASE_PASSWORD"] == self.env["LAB_PASSWORD"]
                and plan["services"]["db"]["environment"]["POSTGRES_PASSWORD"] == self.env["LAB_ADMIN_PASSWORD"],
                "unexpected secret source")

    def require_empty(self):
        label = "label=com.docker.compose.project=" + self.project
        for kind in ("container", "volume", "network"):
            require(not docker(kind, "ls", "-q", "--filter", label, *(["-a"] if kind == "container" else [])),
                    "lab resource still present")
        for kind, suffix in (("volume", "_data"), ("network", "_default")):
            names = docker(kind, "ls", "--format", "{{.Name}}").decode().splitlines()
            require(self.project + suffix not in names, "existing resource name")

    def up(self, service):
        self.compose("up", "--detach", "--wait", "--wait-timeout", "65", service)
        identifier = self.compose("ps", "--quiet", service).decode().strip()
        require(re.fullmatch(r"[a-f0-9]{64}", identifier), "expected one running " + service)
        if service == "db":
            self.db = identifier
        else:
            self.app = identifier
            require(docker("inspect", "--format", "{{.Image}}", identifier).decode().strip() == self.image,
                    "release image changed")
            require(docker("exec", identifier, "id", "-un").strip() == b"vapor", "unexpected application user")

    def sql(self, statement, *, admin=False):
        user, database = ("postgres", "postgres") if admin else ("shopping", self.database)
        return docker("exec", "-i", self.db, "psql", "-XqAt", "-v", "ON_ERROR_STOP=1",
                      "-U", user, "-d", database, data=statement.encode()).decode().strip()

    def cluster(self):
        return self.sql("SELECT system_identifier FROM pg_control_system()", admin=True)

    def bootstrap(self):
        self.up("db")
        require(not self.sql("SELECT datname FROM pg_database WHERE NOT datistemplate AND datname <> 'postgres'",
                             admin=True), "expected empty cluster")
        self.sql(f"""
            CREATE ROLE shopping LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD '{self.env["LAB_PASSWORD"]}';
            CREATE DATABASE {self.database} OWNER shopping;
        """, admin=True)
        require(self.sql("SELECT current_database(), current_user, rolsuper, rolcreatedb, rolcreaterole "
                         "FROM pg_roles WHERE rolname = current_user") == self.database + "|shopping|f|f|f",
                "unexpected database privileges")

    def ledger(self):
        require(docker("inspect", "--format", "{{.State.Running}}", self.db).strip() == b"true",
                "database offline")
        check_ledger(self.sql("SELECT name, batch FROM _fluent_migrations ORDER BY batch, created_at, name"))

    def inventory(self):
        self.ledger()
        return digest(self.sql(INVENTORY).encode())

    def request(self, path, token, status=200, payload=None):
        # curl reads the synthetic bearer through stdin, never from argv or a public port.
        args = ["exec", "-i", self.app, "curl", "-sS", "--max-time", "5", "--config", "-",
                "--header", "X-SmartList-Contract: 0.6", "--write-out", "\\n%{http_code}"]
        if payload is not None:
            args.extend(["--header", "Content-Type: application/json", "--data", json.dumps(payload)])
        result = docker(*args, "http://127.0.0.1:8080/v1/" + path,
                        data=f'header = "Authorization: Bearer {token}"\n'.encode())
        body, _, code = result.rpartition(b"\n")
        require(code == str(status).encode(), "unexpected API status")
        return body


@contextmanager
def fresh(mode, image, keys, *, factory=Host):
    host = factory(mode, image, keys)
    host.plan()
    host.require_empty()
    try:
        host.bootstrap()
        yield host
    finally:
        host.compose("down", "--volumes", "--timeout", "15")
        host.require_empty()


class Shopping:
    def __init__(self):
        self.user = str(uuid4())
        self.token = secrets.token_urlsafe(32)
        self.operation = {"operationId": str(uuid4()), "items": [
            {"name": "Lentejas", "quantity": None, "store": {"newName": "Mercado"}}
        ]}

    def seed(self, host):
        # Same local synthetic session as the Swift ShoppingFixture, with no request to Apple.
        grant = uuid4()
        host.ledger()
        host.sql(f"""
            BEGIN;
            INSERT INTO users(id, apple_subject) VALUES ('{self.user}', '{self.user}');
            INSERT INTO apple_grants(id, user_id, encrypted_refresh_token, key_version, last_validated_at)
            VALUES ('{grant}', '{self.user}', ''::bytea, 'v1', now());
            INSERT INTO app_sessions(id, user_id, apple_grant_id, token_hash, expires_at)
            VALUES (gen_random_uuid(), '{self.user}', '{grant}', '{digest(self.token.encode())}', now() + interval '1 day');
            COMMIT;
        """)
        group = json.loads(host.request("groups", self.token, 201, {"operationId": str(uuid4()), "name": "Casa"}))
        self.group = group["id"]
        self.path = f"groups/{self.group}/item-batches"
        self.receipt = host.request(self.path, self.token, 201, self.operation)
        self.check(host)

    def ready(self, host):
        host.ledger()
        account = json.loads(host.request("me", self.token))
        require(account["id"] == self.user and account["group"]["id"] == self.group, "unexpected account or group")

    def check(self, host):
        self.ready(host)
        require(host.request(self.path, self.token, 201, self.operation) == self.receipt, "changed item receipt")
        require(host.sql("SELECT name, status FROM items") == "Lentejas|pending" and
                host.sql("SELECT count(*) FROM mutation_receipts WHERE operation_type = 'addItems'") == "1",
                "lost or duplicated shopping data")


def check_outages(host, shopping):
    # A running HTTP process alone must not qualify this deployment for service.
    initial = host.inventory()
    host.compose("stop", "db")
    require(docker("exec", host.app, "curl", "-fsS", "--max-time", "3",
                   "http://127.0.0.1:8080/hello") == b"Hello, world!", "unexpected liveness response")
    refused(lambda: shopping.ready(host), "database offline")
    host.up("db")
    require(host.sql("UPDATE _fluent_migrations SET batch = 2 WHERE name = "
                     "'SmartShoppingListServer.AddSubscriptionRecovery' RETURNING batch") == "2",
            "migration fixture not installed")
    refused(lambda: shopping.ready(host), "unexpected migration history")
    host.sql("UPDATE _fluent_migrations SET batch = 1 WHERE name = 'SmartShoppingListServer.AddSubscriptionRecovery'")
    shopping.check(host)
    require(host.inventory() == initial, "recovery after outage changed data")


def restart(host, shopping):
    initial = host.inventory()
    app, db, cluster = host.app, host.db, host.cluster()
    network = host.project + "_default"
    previous_network = docker("network", "inspect", "--format", "{{.Id}}", network)
    require(docker("inspect", "--format", "{{.RestartCount}}", app).strip() == b"0", "unexpected early restart")
    # Exit through the real server's signal handler. Docker must restart it without another 'up'.
    docker("exec", app, "kill", "-TERM", "1")
    deadline = time.monotonic() + 55
    while time.monotonic() < deadline:
        status = docker("inspect", "--format", "{{.RestartCount}} {{.State.Health.Status}}", app).strip()
        if status == b"1 healthy":
            break
        time.sleep(1)
    else:
        raise Blocked("release did not restart")
    shopping.check(host)

    # Preserve the named data volume, but require genuinely new containers and a new network.
    host.compose("down", "--timeout", "15")
    host.up("db")
    require(host.db != db and host.cluster() == cluster and host.inventory() == initial, "volume not preserved")
    host.up("app")
    require(host.app != app and docker("network", "inspect", "--format", "{{.Id}}", network) != previous_network,
            "application or network not recreated")
    shopping.check(host)
    require(host.inventory() == initial, "restart drift")


def binding(host):
    keys = {name: host.env[name] for name in ("LAB_SIGNING_KEY", "LAB_STORE_KEY", "LAB_VAULT")}
    return {"mode": host.mode, "image": host.image, "keys": digest(json.dumps(keys, sort_keys=True).encode())}


def backup(host, archive):
    # Quiesce before inspecting the cutoff. The snapshot is outside both Compose projects.
    host.compose("stop", "app")
    expected = {"time": time.time(), "source": host.cluster(), "inventory": host.inventory(), **binding(host)}
    dump = docker("exec", host.db, "pg_dump", "-Fc", "-U", "shopping", "-d", host.database)
    name = archive.save_snapshot(expected, dump)
    require(archive.snapshot(name) == (expected, dump), "backup readback failed")
    return name, expected


def restore(host, archive, name, expected):
    metadata, dump = archive.snapshot(name)
    require(metadata == expected and all(metadata[k] == v for k, v in binding(host).items()), "wrong recovery set")
    require(host.cluster() != metadata["source"], "original cluster still in use")
    require(host.sql("SELECT count(*) FROM pg_tables WHERE schemaname = 'public'") == "0", "target not empty")
    docker("exec", "-i", host.db, "pg_restore", "--single-transaction", "--exit-on-error", "--no-owner",
           "--no-acl", "-U", "shopping", "-d", host.database, data=dump)
    require(host.inventory() == metadata["inventory"], "restored data differs")


def rehearse(image, archive):
    keys = credentials()
    invalid = Host("sandbox", image, keys)
    invalid.env["LAB_STORE"] = "Production"
    refused(invalid.plan, "environment mismatch")
    invalid.env["LAB_STORE"] = "Sandbox"
    del invalid.env["LAB_VAULT"]
    refused(invalid.plan, "incomplete secrets")
    invalid.require_empty()
    print("PASS provision, missing key and mixed environments rejected before startup", flush=True)
    prod, sandbox = Shopping(), Shopping()
    with fresh("sandbox", image, credentials()) as test:
        test.up("app")
        sandbox.seed(test)
        baseline = test.inventory()
        with fresh("production", image, keys) as source:
            source.up("app")
            prod.seed(source)
            require(source.cluster() != test.cluster(), "shared database cluster")
            test.request("me", prod.token, 401)
            source.request("me", sandbox.token, 401)
            print("PASS provision, isolated release profiles and authenticated shopping", flush=True)
            check_outages(source, prod)
            print("PASS provision, database outage and migration drift block readiness", flush=True)
            restart(source, prod)
            print("PASS provision, automatic restart and recreation with persistent volume", flush=True)
            name, expected = backup(source, archive)
            refused(lambda: restore(test, archive, name, expected), "wrong recovery set")
        print("PASS provision, encrypted backup verified and source removed", flush=True)
        with fresh("production", image, keys) as target:
            restore(target, archive, name, expected)
            refused(lambda: restore(target, archive, name, expected), "target not empty")
            target.up("app")
            prod.check(target)
            target.request("me", sandbox.token, 401)
            require(target.inventory() == expected["inventory"], "restored release drift")
            sandbox.check(test)
            require(test.inventory() == baseline, "sandbox changed during rebuild")
            print("PASS provision, new cluster, matching data and idempotent retry with Sandbox intact", flush=True)


@contextmanager
def temporary_archive():
    with tempfile.TemporaryDirectory(prefix="sl54w-") as directory:
        for variable in ("SL_KEYS", "SL_BACKUPS", "SL_HISTORY"):
            path = Path(directory) / variable
            path.mkdir()
            os.environ[variable] = str(path)
        keygen()
        with Archives() as archive:
            yield archive


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", help="local smartshoppinglistserver:<tag> built from this checkout")
    args = parser.parse_args()
    os.umask(0o077)
    image = image_id(args.image)
    with temporary_archive() as archive:
        rehearse(image, archive)
    print("PASS provision, disposable projects and temporary recovery material removed")


if __name__ == "__main__":
    main()
