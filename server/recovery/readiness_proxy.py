"""One fixed Unix upstream. Only the coordinator can arm the deletion route."""
from contextlib import closing, contextmanager
from http.client import HTTPException
from http.server import BaseHTTPRequestHandler
import json
from socketserver import ThreadingUnixStreamServer
from threading import Lock, Thread
from time import monotonic
from uuid import UUID, uuid4

from admission_diagnostics import OPERATIONS, PROBES
from archive import require
from availability import LocalHTTP
from http_deletions import SocketHTTP
from service_objectives import PHASES


def probe(path):
    with closing(LocalHTTP(path)) as client:
        client.timeout = 0.5
        client.request("GET", "/ready")
        with client.getresponse() as result:
            if result.status != 204 or result.read():
                reason = result.getheader("X-Lab-Reason") if result.status == 503 else None
                return None, reason if reason in PROBES else "unknown"
            value = result.getheader("X-Lab-Epoch")
            if value and str(UUID(value)).upper() == value:
                return value, None
    return None, "unknown"


class Route:
    """Two fresh observations of the same upstream epoch, with withdrawal on the first failure."""

    def __init__(self, path):
        self.path = path
        self.lock = Lock()
        self.epoch = None
        self.until = 0
        self.open = False
        self.forwarded = 0
        self.lost_reply = False
        self.rearm = None
        self.probe_reason = None

    def observe(self, epoch, start, now):
        if not epoch or not 0 <= now - start < 0.5:
            self.open = False
            self.epoch = None
            self.until = 0
        else:
            self.open = self.epoch == epoch and now < self.until
            self.epoch = epoch
            self.until = start + 1
        return self.open

    def sample(self):
        try:
            epoch, self.probe_reason = probe(self.path)
            return epoch
        except ValueError:
            self.probe_reason = "unknown"
        except (OSError, HTTPException):
            self.probe_reason = "transport"
        return None

    def admit(self, operation, *, phase=None):
        return self.poll(request=True)

    @contextmanager
    def slot(self, operation, *, phase=None):
        yield self.admit(operation, phase=phase)

    def poll(self, *, request=False):
        # Serialize probes only. Never keep the lock across a forwarded request.
        if not self.lock.acquire(blocking=False):
            return False
        try:
            start = monotonic()
            if request and (not self.open or start >= self.until):
                self.open = False
                return False
            epoch = self.sample()
            ready = self.observe(epoch, start, monotonic())
            if ready and request:
                self.forwarded += 1
            return ready
        finally:
            self.lock.release()

    def server_failure(self, status, retry, content, body, busy_epoch, *, operation=None, reason=None, phase=None):
        self.withdraw()

    def withdraw(self):
        with self.lock:
            self.observe(None, 0, 0)


class DeletionProxy(BaseHTTPRequestHandler):
    timeout = 5

    def log_message(self, *args):
        pass

    def do_POST(self):
        route = self.server.route
        require(self.path in OPERATIONS, "unexpected deletion path")
        operation = OPERATIONS[self.path]
        length = int(self.headers["Content-Length"])
        require(0 < length <= 131072, "unexpected deletion body")
        data = self.rfile.read(length)
        result = None
        # Only the private load generator tags scheduled arrivals. No phase is forwarded to Vapor.
        labels = self.headers.get_all("X-Lab-Phase", [])
        phase = labels[0] if len(labels) == 1 and labels[0] in PHASES else None
        with route.slot(operation, phase=phase) as admitted:
            if admitted:
                started = monotonic()
                try:
                    result = self.forward(route.path, data)
                except (HTTPException, OSError):
                    # The upstream may already have accepted the operation. Never resend it.
                    route.lost_reply = True
                    route.withdraw()
            if result is None:
                status, retry, content = 503, "1", "application/json"
                body = json.dumps(dict(code="service_unavailable", requestId=str(uuid4()),
                                       message="El servicio no está disponible temporalmente.")).encode()
            else:
                status, retry, content, body, busy_epoch, reason = result
                if route.rearm is not None and operation in ("cancel", "submit"):
                    with route.lock:
                        route.rearm.response(started, monotonic(), status)
                if status >= 500:
                    route.server_failure(status, retry, content, body, busy_epoch,
                                         operation=operation, reason=reason, phase=phase)
        self.send_response(status)
        if retry:
            self.send_header("Retry-After", retry)
        self.send_header("Content-Type", content)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def forward(self, path, data):
        headers = {key: self.headers[key] for key in ("Content-Type", "Authorization", "X-SmartList-Contract")
                   if key in self.headers}
        with closing(LocalHTTP(path)) as client:
            client.timeout = 4
            client.request("POST", self.path, data, headers)
            with client.getresponse() as response:
                return (response.status, response.getheader("Retry-After"),
                        response.getheader("Content-Type"), response.read(),
                        response.getheader("X-Lab-Busy-Epoch"), response.getheader("X-Lab-Reason"))


@contextmanager
def router(http, route=None):
    path = http.control / "edge.sock"
    with ThreadingUnixStreamServer(str(path), DeletionProxy) as server:
        server.route = route if route is not None else Route(http.path)
        worker = Thread(target=server.serve_forever, args=(0.05,), daemon=True)
        worker.start()
        try:
            yield SocketHTTP(path), server.route
        finally:
            server.shutdown()
            worker.join()
            path.unlink(missing_ok=True)
