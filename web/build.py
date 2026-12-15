"""Generate a local, unpublished Smart List review site with Python 3."""
from html import escape
from pathlib import Path
from os.path import relpath
from shutil import copyfile

from content import ES, EN

HERE = Path(__file__).resolve().parent
OUT = HERE / "preview"
MAIL = "soporte@jesusfranco.dev"
ICON = HERE.parent / "design/app-icon/smartshoppinglist-icon-check-transparent-v1.png"


def route(copy, index):
    if index is None:
        return Path("index.html" if copy is ES else "en/index.html")
    root = Path("smart-list" if copy is ES else "smart-list/en")
    if index:
        root /= copy["pages"][index - 1][0]
    return root / "index.html"


def paragraph(text):
    return "<p>" + escape(text).replace(MAIL, f'<a href="mailto:{MAIL}">{MAIL}</a>') + "</p>"


def render(copy, other, index, *, hosted=False):
    directory = route(copy, index).parent

    def link(path):
        if hosted and isinstance(path, Path):
            return "/" if path.parent == Path(".") else "/" + path.parent.as_posix() + "/"
        return Path(relpath(path, directory)).as_posix()

    home = link(route(copy, 0))
    alt = link(route(other, index))
    lang = copy["lang"]
    nav = ""
    for n in range(1, len(copy["pages"]) + 1):
        label = copy["nav"][n - 1]
        current = ' aria-current="page"' if n == index else ""
        nav += f'<a href="{link(route(copy, n))}"{current}>{label}</a>'
    contact = f'<a class="contact" href="mailto:{MAIL}">{copy["help"]} ↗</a>'
    personal = link(route(copy, None))
    brand = f'<a class="brand" href="{home}"><span aria-hidden="true">✓</span> Smart List</a>'
    footer = f'{contact}<a href="{personal}">Jesús Franco</a><nav>{nav}</nav>'
    if index is None:
        title = "Jesús Franco"
        brand = '<span class="brand">jesusfranco.dev</span>'
        nav = ""
        footer = f'<a href="{link(route(copy, 1))}">Smart List · {copy["pages"][0][1]}</a>'
        main = f"""
        <section class="profile">
          <h1>{title}</h1><p>{copy["personal"]}</p>
          <div class="project">
            <img src="{link('bag.png')}" alt="">
            <div><h2>Smart List</h2><p>{copy["project"]}</p>
            <a class="cta" href="{home}">{copy["discover"]} →</a></div>
          </div>
        </section>"""
    elif index == 0:
        title = copy["title"]
        items = "".join(
            f"<dt>{escape(store)}</dt>" + "".join(
                f"<dd>{escape(item)}</dd>" for item in products
            )
            for store, products in copy["example"]
        )
        main = f"""
        <section class="hero">
          <div><h1>{title}</h1>
          <p class="quote">{copy["quote"]}</p><p>{copy["intro"]}</p>
          <a class="cta" href="#demo">{copy["cta"]} ↓</a></div>
          <figure><img src="{link('bag.png')}" alt="">
          <figcaption><dl>{items}</dl></figcaption></figure>
        </section>
        <article id="demo">
          <h2>{copy["detail"]}</h2>
          <p>{copy["story"]}</p><p>{copy["story_end"]}</p>
          <p><small>{copy["note"]}</small></p>
          <a href="{link(route(copy, 1))}">{copy["pages"][0][1]} →</a>
        </article>"""
    else:
        _, title, intro, sections = copy["pages"][index - 1]
        toc = ""
        article = ""
        for num, (heading, paragraphs) in enumerate(sections, 1):
            toc += f'<li><a href="#s{num}">{heading}</a></li>'
            article += f'<section id="s{num}"><h2>{heading}</h2>'
            article += "".join(map(paragraph, paragraphs)) + "</section>"
        main = f"""
        <article><a href="{home}">← {copy["home"]}</a>
        <h1>{title}</h1><p>{intro}</p>
        <ol>{toc}</ol>{article}<a href="#top">{copy["back"]} ↑</a></article>"""

    return f"""<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex,nofollow">
<meta name="referrer" content="no-referrer">
<title>{title} · {"jesusfranco.dev" if index is None else "Smart List"}</title>
<link rel="alternate" hreflang="{other['lang']}" href="{alt}">
<link rel="stylesheet" href="{link('style.css')}">
</head>
<body id="top">
<div class="notice">{copy["draft"]}</div>
<a class="skip" href="#content">{copy["skip"]}</a>
<header>{brand}
<nav>{nav}</nav><a class="lang" lang="{other['lang']}" hreflang="{other['lang']}" href="{alt}">{copy["switch"]}</a></header>
<main id="content">{main}</main>
<footer>{footer}</footer>
</body></html>
"""


def build(output=OUT, *, hosted=False):
    output.mkdir(exist_ok=True)
    copyfile(ICON, output / "bag.png")
    copyfile(HERE / "style.css", output / "style.css")
    for copy, other in [(ES, EN), (EN, ES)]:
        for index in (None, *range(len(copy["pages"]) + 1)):
            target = output / route(copy, index)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(render(copy, other, index, hosted=hosted), encoding="utf-8")
    print(output / route(ES, 0))


if __name__ == "__main__":
    build()
