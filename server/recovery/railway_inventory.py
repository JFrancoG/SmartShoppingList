"""Read-only Railway metadata adapter for the SmartShoppingList backup coverage check."""
from datetime import datetime
import json
import subprocess
import time

from retention import distinct

VOLUMES = """query Volumes($id:String!) {
  environment(id:$id) {
    projectId name volumeInstances {
      pageInfo { hasNextPage hasPreviousPage }
      edges { node { id state isPendingDeletion service { name } } }
    }
  }
}"""
BACKUPS = """query Inventory($id:String!) {
  backups:volumeInstanceBackupList(volumeInstanceId:$id) { id createdAt expiresAt scheduleId }
  schedules:volumeInstanceBackupScheduleList(volumeInstanceId:$id) { id kind retentionSeconds }
}"""
ERRORS = (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError, subprocess.SubprocessError)


def cli(*args):
    raw = subprocess.run(["railway", *args], check=True, timeout=30, stdin=subprocess.DEVNULL,
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout
    return json.loads(raw, object_pairs_hook=distinct)


def identifier(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError
    return value


def query(document, resource):
    response = cli("api", document, "--variables", json.dumps({"id": identifier(resource)}))
    if not isinstance(response, dict) or response.get("errors"):
        raise ValueError
    return response.get("data", response)


def seconds(value):
    instant = datetime.fromisoformat(identifier(value).replace("Z", "+00:00"))
    if instant.tzinfo is None:
        raise ValueError
    return int(instant.timestamp())


def volume(project, name):
    env, = [e["node"] for e in project["environments"]["edges"] if e["node"]["name"] == name]
    if env["canAccess"] is not True:
        raise ValueError
    result = query(VOLUMES, env["id"])["environment"]
    if result["name"] != name or result["projectId"] != identifier(project["id"]):
        raise ValueError
    listing = result["volumeInstances"]
    if any(listing["pageInfo"][k] is not False for k in ("hasNextPage", "hasPreviousPage")):
        raise ValueError
    # Current topology has one volume per environment. Never guess after a topology change.
    edge, = listing["edges"]
    node = edge["node"]
    service = identifier(node["service"]["name"]).lower()
    if not (service == "postgres" or service.startswith("postgres-")):
        raise ValueError
    if node["state"] != "READY" or node["isPendingDeletion"] is not False:
        raise ValueError
    return identifier(node["id"])


def snapshot(resource):
    data = query(BACKUPS, resource)
    schedules, backups = data["schedules"], data["backups"]
    for rows in (schedules, backups):
        if not isinstance(rows, list) or len({identifier(row["id"]) for row in rows}) != len(rows):
            raise ValueError
    daily = {s["id"] for s in schedules if s["kind"] == "DAILY"}
    return dict(observed=int(time.time()),
                schedules=[dict(kind=s["kind"], retention=s["retentionSeconds"]) for s in schedules],
                backups=[dict(created=seconds(b["createdAt"]),
                              expires=None if b["expiresAt"] is None else seconds(b["expiresAt"]),
                              daily=b["scheduleId"] in daily) for b in backups])


def collect(environments):
    """Keep the other environment visible on partial failure, discarding all identifiers."""
    result = dict.fromkeys(environments)
    try:
        project, = [p for p in cli("list", "--json") if p["name"] == "SmartShoppingList"]
        if project["deletedAt"] is not None:
            raise ValueError
    except ERRORS:
        return result
    volumes = {}
    for name in environments:
        try:
            volumes[name] = volume(project, name)
        except ERRORS:
            continue
    if len(set(volumes.values())) != len(volumes):
        return result
    for name, resource in volumes.items():
        try:
            result[name] = snapshot(resource)
        except ERRORS:
            continue
    return result
