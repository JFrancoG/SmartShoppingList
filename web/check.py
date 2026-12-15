"""Check the generated local preview, including bilingual links and assets."""
from html.parser import HTMLParser
from urllib.parse import urlsplit

from build import OUT, MAIL, build


class Page(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.refs = []
        self.ids = set()
        self.headings = 0
        self.switches = []
        self.lang = None
        self.noindex = False
        self.feed(path.read_text(encoding="utf-8"))
        self.close()

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        assert tag not in ("script", "iframe", "form")
        if tag == "html":
            self.lang = values["lang"]
        if tag == "meta" and values.get("name") == "robots":
            self.noindex = "noindex" in values["content"].split(",")
        if tag == "h1":
            self.headings += 1
        if tag == "a" and "hreflang" in values:
            self.switches.append(values["href"])
        if "id" in values:
            assert values["id"] not in self.ids
            self.ids.add(values["id"])
        for attr in ("href", "src"):
            if attr in values:
                self.refs.append(values[attr])


build()
pages = {path: Page(path) for path in OUT.rglob("*.html")}
pairs = [("", "en/"), ("soporte/", "en/support/"),
         ("privacidad/", "en/privacy/"), ("terminos/", "en/terms/")]
pairs = [("smart-list/" + es, "smart-list/" + en) for es, en in pairs] + [("", "en/")]
assert len(pages) == 10
for pair in pairs:
    es, en = [OUT / slug / "index.html" for slug in pair]
    for path, alternate, language in [(es, en, "es"), (en, es, "en")]:
        page = pages[path]
        assert page.lang == language and page.headings == 1 and page.noindex, path
        assert [(path.parent / s).resolve() for s in page.switches] == [alternate]
        if "smart-list" in path.relative_to(OUT).parts:
            assert "mailto:" + MAIL in page.refs
        else:
            assert any("smart-list" in ref for ref in page.refs)
        for ref in page.refs:
            if ref == "mailto:" + MAIL:
                continue
            url = urlsplit(ref)
            assert not url.scheme and not url.netloc, ref
            target = (path.parent / url.path).resolve() if url.path else path
            assert target.is_file() and OUT in target.parents, (path, ref)
            if url.fragment:
                assert url.fragment in pages[target].ids, (path, ref)
print(f"OK: {len(pages)} pages, {sum(len(p.refs) for p in pages.values())} references")
