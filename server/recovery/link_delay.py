"""Delay one logical subscription in the disposable, Unix-only promotion lab."""
from collections import deque
from contextlib import contextmanager
import os
from select import select
from socket import AF_UNIX, socket
from socketserver import BaseRequestHandler, ThreadingUnixStreamServer
from threading import Thread
from time import monotonic

from psycopg import sql
from psycopg.conninfo import make_conninfo

from archive import private, require
from host_latency import percentiles, queries
import joint_handoff as handoff
from origin_loss import connect
from registry_load import baseline


def relay(left, right, seconds):
    # Schedule bytes on arrival. Sleeping once per chunk would throttle large
    # messages and block acknowledgements travelling in the opposite direction.
    left.setblocking(False)
    right.setblocking(False)
    peer = {left: right, right: left}
    pending = {left: deque(), right: deque()}
    while True:
        now = monotonic()
        reads = [s for s in peer if len(pending[peer[s]]) < 16]
        writes = [s for s, q in pending.items() if q and q[0][0] <= now]
        wait = min((q[0][0] - now for q in pending.values() if q and q[0][0] > now), default=5)
        incoming, outgoing, _ = select(reads, writes, [], wait)
        for src in incoming:
            try:
                data = src.recv(65536)
            except BlockingIOError:
                continue
            if not data:
                return
            pending[peer[src]].append((monotonic() + seconds, data))
        for dest in outgoing:
            queue = pending[dest]
            due, data = queue[0]
            try:
                sent = dest.send(data)
            except BlockingIOError:
                continue
            if sent == len(data):
                queue.popleft()
            else:
                queue[0] = due, data[sent:]


class Subscriber(BaseRequestHandler):
    def handle(self):
        with socket(AF_UNIX) as upstream:
            upstream.connect(self.server.writer)
            try:
                relay(self.request, upstream, self.server.delay)
            except (BrokenPipeError, ConnectionResetError):
                return


def switch(pair, registry, via):
    subscriber, name, role = {
        "witness": (pair.sub, handoff.WITNESS, "loss_reader"),
        "receipts": (pair.store, handoff.RECEIPTS, "receipt_reader"),
    }[registry]
    pair.disconnect(name)
    info = make_conninfo(handoff.promoted_reader(pair.root, name, role), host=str(via))
    subscriber.execute(sql.SQL("ALTER SUBSCRIPTION {} CONNECTION {}").format(sql.Identifier(name), sql.Literal(info)))
    pair.reconnect(name)
    pair.verify(name, 2)
    pair.probe_lease()


@contextmanager
def delayed_link(pair, registry, rtt_ms):
    require(rtt_ms in (0, 10), "unexpected local latency profile")
    root = private(pair.root, directory=True)
    target = private(root / "target", directory=True)
    via = root / "link"
    via.mkdir(mode=0o700)
    name = f".s.PGSQL.{int(os.environ['SL_PORT'])}"
    with ThreadingUnixStreamServer(str(via / name), Subscriber) as server:
        server.daemon_threads = True
        server.writer = str(target / name)
        server.delay = rtt_ms / 2000
        worker = Thread(target=server.serve_forever, args=(0.05,))
        worker.start()
        try:
            with connect(target) as direct, connect(target, via=via) as delayed:
                control, measured = queries(direct, delayed)
            reference = baseline(pair.db, pair.sub, pair.store, count=100, summarize=percentiles)
            switch(pair, registry, via)
            try:
                paired = baseline(pair.db, pair.sub, pair.store, count=100, summarize=percentiles)
                yield dict(rtt_ms=rtt_ms, direct=control, link=measured, baseline=reference, paired=paired)
            finally:
                switch(pair, registry, target)
        finally:
            server.shutdown()
            worker.join()
    (via / name).unlink()
    via.rmdir()
