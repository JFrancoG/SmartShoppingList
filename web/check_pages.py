"""Check an isolated Pages rehearsal against the local Wrangler server."""
from http.client import HTTPConnection
from pathlib import Path
import sys

site = Path(sys.argv[1])
routes = ["/", "/en/"] + ["/smart-list/" + suffix for suffix in (
    "", "soporte/", "terminos/", "privacidad/",
    "en/", "en/support/", "en/terms/", "en/privacy/",
)]
expected = {route[1:] + "index.html" for route in routes}
expected.update({"_headers", "style.css", "bag.png", "404.html"})
assert {p.relative_to(site).as_posix() for p in site.rglob("*") if p.is_file()} == expected


def get(path, status):
    connection = HTTPConnection("127.0.0.1", 8795, timeout=5)
    try:
        connection.request("GET", path)
        response = connection.getresponse()
        data = response.read()
        assert response.status == status, (path, response.status)
        assert "noindex" in response.headers["X-Robots-Tag"]
        assert "default-src 'none'" in response.headers["Content-Security-Policy"]
        return data
    finally:
        connection.close()


for route in routes:
    html = get(route, 200)
    assert html == (site / route[1:] / "index.html").read_bytes()
    assert b"index.html" not in html and b"<script" not in html
for asset in ("bag.png", "style.css"):
    assert get("/" + asset, 200) == (site / asset).read_bytes()
for missing in ("/missing/", "/smart-list/missing/", "/smart-list/en/missing/"):
    assert get(missing, 404) == (site / "404.html").read_bytes()
print("OK: 14 files, 10 pages, 2 assets, 3 missing routes and headers")
