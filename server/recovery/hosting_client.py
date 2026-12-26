"""Fixed internal HTTP load driver. Only synthetic session data on stdin."""
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
import json
import sys
import threading
import time
from uuid import uuid4


def run(account):
    connection = HTTPConnection("app", 8080, timeout=10)
    headers = {"Authorization": "Bearer " + account["token"], "X-SmartList-Contract": "0.6",
               "Content-Type": "application/json"}
    samples = {"write": [], "replay": [], "read": []}

    def request(kind, body=None):
        start = time.monotonic_ns()
        if body:
            connection.request("POST", "/v1/groups/" + account["group"] + "/item-batches", body, headers)
        else:
            connection.request("GET", "/v1/me", headers=headers)
        response = connection.getresponse()
        data = response.read()
        samples[kind].append(time.monotonic_ns() - start)
        if response.status != (201 if body else 200):
            raise ValueError("unexpected HTTP status")
        return data

    connection.connect()
    barrier.wait(timeout=15)
    for index in range(10):
        body = json.dumps({"operationId": str(uuid4()), "items": [
            {"name": f"Pan {index}", "quantity": None, "store": {"newName": "Mercado"}}]})
        if request("write", body) != request("replay", body):
            raise ValueError("changed receipt")
        user = json.loads(request("read"))
        if user["id"].lower() != account["user"] or user["group"]["id"].lower() != account["group"]:
            raise ValueError("wrong account")
    connection.close()
    return samples


if __name__ == "__main__":
    accounts = json.load(sys.stdin)
    started = []
    barrier = threading.Barrier(5, action=lambda: started.append(time.monotonic_ns()))
    with ThreadPoolExecutor(4) as pool:
        futures = [pool.submit(run, account) for account in accounts]
        barrier.wait(timeout=15)
        clients = [future.result() for future in futures]
        print(json.dumps({"elapsed": time.monotonic_ns() - started[0], "clients": clients}))
