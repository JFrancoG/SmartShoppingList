"""One private HTTPS exchange at a time. No DNS, TCP listener or system trust changes."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import re
import socket
import ssl
import sys
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from archive import Blocked, private, require
from availability import LocalHTTP
from origin_loss import connect
from reconcile import refused

INSTALLED = "links.test"  # Fixed by Vapor's testing environment.
CANDIDATE = "next.test"
ASSOCIATION = "/.well-known/apple-app-site-association"


def certificate(name, key, issuer, signer, *, ca=False):
    now = datetime.now(timezone.utc)
    subject = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, name)])
    builder = (x509.CertificateBuilder().subject_name(subject).issuer_name(issuer or subject)
               .public_key(key.public_key()).serial_number(x509.random_serial_number())
               .not_valid_before(now - timedelta(minutes=1)).not_valid_after(now + timedelta(hours=1))
               .add_extension(x509.BasicConstraints(ca=ca, path_length=None), critical=True)
               .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
               .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(signer.public_key()), critical=False))
    if ca:
        builder = builder.add_extension(x509.KeyUsage(False, False, False, False, False, True, True, None, None),
                                        critical=True)
    else:
        builder = builder.add_extension(x509.SubjectAlternativeName([x509.DNSName(name)]), critical=False)
    return builder.sign(signer, hashes.SHA256())


class Authority:
    def __init__(self):
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.ca = certificate("Local drill", self.key, None, self.key, ca=True)
        self.client = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        self.client.load_verify_locations(cadata=self.ca.public_bytes(serialization.Encoding.PEM).decode())

    def issue(self, root, name):
        key = ec.generate_private_key(ec.SECP256R1())
        leaf = certificate(name, key, self.ca.subject, self.key)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        pem = root / "temporary.pem"
        with pem.open("xb") as file:
            file.write(leaf.public_bytes(serialization.Encoding.PEM))
            file.write(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                         serialization.NoEncryption()))
        try:
            context.load_cert_chain(pem)
        finally:
            pem.unlink()
        return context


class PrivateConnection(HTTPConnection):
    def connect(self):
        raise Blocked("no fallback outside the local TLS socket")


class Edge(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def forward(self):
        origin = self.server.name
        public = self.path == ASSOCIATION or re.fullmatch(r"/invite/[0-9a-f-]{36}", self.path)
        if self.headers.get_all("Host") != [origin] or origin not in (INSTALLED, CANDIDATE):
            self.send_error(421)
            return
        if public:
            if self.command != "GET" or "Authorization" in self.headers:
                self.send_error(400)
                return
        elif origin != INSTALLED or not self.path.startswith("/v1/"):
            self.send_error(403)
            return
        if self.server.node == "green" and self.command != "GET":
            if self.server.read_only:
                self.send_error(503)
                return
            self.server.sealed = True
        length = int(self.headers.get("Content-Length", 0))
        require(0 <= length <= 4096, "unexpected payload size")
        headers = {k: self.headers[k] for k in ("Host", "Authorization", "X-SmartList-Contract", "Content-Type")
                   if k in self.headers}
        self.server.forwarded += 1
        with closing(LocalHTTP(self.server.root / (self.server.node + ".sock"))) as backend:
            backend.request(self.command, self.path, self.rfile.read(length) if length else None, headers)
            with backend.getresponse() as reply:
                body = reply.read()
                self.send_response(reply.status)
                for key in ("Content-Type", "Cache-Control", "Content-Security-Policy", "Referrer-Policy",
                            "Location", "Set-Cookie", "X-Lab-Node"):
                    for value in reply.headers.get_all(key, []):
                        self.send_header(key, value)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

    do_GET = do_POST = do_DELETE = forward


class Entrance:
    def __init__(self, root, authority, name):
        self.root = root
        self.name = name
        self.client = authority.client
        self.context = authority.issue(root, name)
        self.node = "blue"
        self.forwarded = 0
        self.read_only = True
        self.sealed = False
        self.peer = None

    def switch(self, node):
        require(node in ("blue", "green") and not self.sealed, "unsafe route change")
        self.node = node
        self.read_only = True

    def serve(self, raw):
        with self.context.wrap_socket(raw, server_side=True) as tls:
            Edge(tls, ("local", 0), self)

    def request(self, path, status=200, *, token=None, data=None, method="GET", hostname=None, host=None,
                client=None):
        hostname = hostname or self.name
        headers = {"Host": host or hostname}
        if token:
            require(headers["Host"] == hostname == self.name == INSTALLED and path.startswith("/v1/"),
                    "credential origin")
            headers.update({"Authorization": "Bearer " + token, "X-SmartList-Contract": "0.6"})
        if data is not None:
            method = "POST"
            headers["Content-Type"] = "application/json"
        left, right = socket.socketpair()
        with ThreadPoolExecutor(1) as pool, left, right:
            left.settimeout(5)
            right.settimeout(5)
            pending = pool.submit(self.serve, right)
            with (client or self.client).wrap_socket(left, server_hostname=hostname) as tls:
                self.peer = tls.getpeercert(binary_form=True)
                with closing(PrivateConnection(hostname)) as http:
                    http.sock = tls
                    http.request(method, path, json.dumps(data) if data is not None else None, headers)
                    with http.getresponse() as reply:
                        body = reply.read()
                        require(reply.status == status, f"unexpected status {reply.status}, expected {status}")
                        require("Location" not in reply.headers and "Set-Cookie" not in reply.headers,
                                "redirect or cookie")
                        if status not in (400, 403, 421, 503):
                            require(reply.getheader("X-Lab-Node") == self.node, "wrong application instance")
            pending.result()
        return reply.headers, body

    def api(self, path, token, status=200, **options):
        _, body = self.request("/v1/" + path, status, token=token, **options)
        return json.loads(body) if body else None


def check_association(headers, body):
    require(headers.get_content_type() == "application/json" and json.loads(body) == {
        "applinks": {"details": [{"appIDs": ["NWN8JUE438.com.plusprojects.SmartShoppingList"],
                                  "components": [{"/": "/invite/*"}]}]}
    }, "unexpected Universal Links association")


def invitation(link):
    parts = urlsplit(link["url"])
    identifier = str(UUID(link["invitation"]["id"]))
    require(parts.scheme == "https" and parts.netloc == INSTALLED and parts.path == "/invite/" + identifier
            and not parts.query and re.fullmatch(r"token=[A-Za-z0-9_-]{42}[AEIMQUYcgkosw048]", parts.fragment),
            "unexpected invitation URL")
    return identifier, parts.fragment[6:]


def landing(edge, invite):
    identifier, secret = invite
    headers, page = edge.request("/invite/" + identifier)
    require(headers.get_content_type() == "text/html" and headers["Cache-Control"] == "no-store"
            and headers["Referrer-Policy"] == "no-referrer" and "default-src 'none'" in headers["Content-Security-Policy"]
            and page and secret.encode() not in page and b"<script" not in page.lower() and b"Casa" not in page,
            "unsafe invitation landing page")
    return page


def rehearse(root, db, credentials):
    owner, guest = credentials["owner"], credentials["guest"]
    authority = Authority()
    stable = Entrance(root, authority, INSTALLED)
    candidate = Entrance(root, authority, CANDIDATE)
    candidate.switch("green")
    for options in ({"hostname": "sandbox.test"}, {"client": Authority().client}):
        try:
            stable.request(ASSOCIATION, **options)
        except ssl.SSLCertVerificationError:
            continue
        raise Blocked("accepted invalid certificate")
    stable.request(ASSOCIATION, 421, host="sandbox.test")
    candidate.request("/v1/me", 403)
    require(not stable.forwarded and not candidate.forwarded, "unexpected access before preflight")
    for edge in (stable, candidate):
        check_association(*edge.request(ASSOCIATION))
    print("PASS domains, HTTPS trust, hostname and both associations checked", flush=True)

    stable.request("/v1/me", 426)
    operation = {"name": "Casa", "operationId": str(uuid4())}
    group = stable.api("groups", owner, 201, data=operation)
    group_id = str(UUID(group["id"]))
    account = stable.api("me", owner)
    endpoint = f"groups/{group_id}/invitations"
    valid, expired, revoked = [invitation(stable.api(endpoint, owner, 201, data={})) for _ in range(3)]
    stable.api(endpoint + "/" + revoked[0], owner, 204, method="DELETE")
    require(db.execute("""
        UPDATE invitations SET created_at = now() - interval '2 days', expires_at = now() - interval '1 day'
        WHERE id = %s
    """, (expired[0],)).rowcount == 1, "expiry fixture")
    page = landing(stable, valid)
    require(landing(candidate, valid) == page, "different anonymous response")
    print("PASS domains, source session and three pre-cutover invitations prepared", flush=True)

    # Rotate the leaf while keeping the same independent root of trust on the installed client.
    before = stable.peer
    stable.context = authority.issue(root, INSTALLED)
    for node in ("green", "blue", "green"):
        stable.switch(node)
        check_association(*stable.request(ASSOCIATION))
        require(stable.peer and stable.peer != before, "unchanged leaf")
        if node == "green":
            stable.request("/v1/" + endpoint, 503, token=owner, data={})
        require(stable.api("me", owner) == account, "account changed")
        require(landing(stable, valid) == page, "passive page changed")
    require(db.execute("SELECT count(*), count(accepted_by) FROM invitations").fetchone() == (3, 0),
            "invitation changed during trial")
    print("PASS domains, certificate rotation, read-only trial, rollback and cutover", flush=True)

    stable.read_only = False
    require(stable.api("groups", owner, 201, data=operation) == group, "different retry receipt")
    refused(lambda: stable.switch("blue"), "unsafe route change")
    require(db.execute("SELECT count(*) FROM groups").fetchone() == (1,), "duplicated group")
    for (identifier, secret), reason in ((expired, "invitation_expired"), (revoked, "invitation_revoked")):
        error = stable.api(f"invitations/{identifier}/accept", guest, 410, data={"token": secret})
        require(error["code"] == reason, "unexpected invitation rejection")
    require(db.execute("SELECT count(*) FROM group_memberships WHERE user_id = %s",
                       (credentials["guestID"],)).fetchone() == (0,), "guest admitted too early")
    print("PASS domains, operation replayed once and expired and revoked invitations denied", flush=True)

    endpoint = f"invitations/{valid[0]}"
    body = {"token": valid[1]}
    preview = stable.api(endpoint + "/preview", guest, data=body)
    require(preview["group"]["id"] == group_id and preview["alreadyAccepted"] is False, "wrong preview")
    for _ in range(2):
        accepted = stable.api(endpoint + "/accept", guest, data=body)
        require(accepted["id"] == group_id, "wrong group after acceptance")
    require(db.execute("SELECT id, accepted_by FROM invitations WHERE accepted_by IS NOT NULL").fetchall()
            == [(UUID(valid[0]), UUID(credentials["guestID"]))], "unexpected acceptance")
    print("PASS domains, original link accepted on destination with idempotent retry", flush=True)


if __name__ == "__main__":
    root = private(Path(os.environ["SL_LAB"]), directory=True)
    require(os.environ["SL_DOMAINS"] == "1" and re.fullmatch(r"/(?:private/)?tmp/sl54a\.[a-zA-Z0-9]{8}", str(root)),
            "unexpected lab")
    with connect(root / "source") as db:
        rehearse(root, db, json.load(sys.stdin))
