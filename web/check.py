"""Check the generated local preview, including bilingual links and assets."""
from html.parser import HTMLParser
from urllib.parse import urlsplit

from build import OUT, MAIL, build, paragraph, route
from content import ES, EN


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
        if tag == "details":
            assert "open" not in values and "name" not in values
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
for copy in (ES, EN):
    for index, (_, title, intro, sections) in enumerate(copy["pages"], 1):
        html = (OUT / route(copy, index)).read_text(encoding="utf-8")
        assert "<nav" not in html and "<footer" not in html and "bag.png" in html
        assert html.count("<summary>") == (5 if index == 1 else 1)
        if index == 1:
            assert f'class="support" href="mailto:{MAIL}"' in html and "<ol>" not in html
        else:
            assert paragraph(intro) in html and html.count('href="#s') == len(sections)
        for heading, paragraphs in sections:
            assert all(paragraph(text) in html for text in paragraphs)
print(f"OK: {len(pages)} pages, {sum(len(p.refs) for p in pages.values())} references")
