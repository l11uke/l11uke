#!/usr/bin/env python3
"""Rewrite the 'currently reading' section of README.md from the Goodreads widget.

Goodreads has no API or RSS any more. The embeddable custom widget is a JS file
that writes HTML into the page; this script fetches it, decodes the JS string,
extracts each book, and replaces the text between the README markers.

On any failure it leaves README.md untouched and exits 0 with a warning, so the
profile keeps the last good output instead of an empty or broken section.
"""
import html
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

USER_ID = "4971455"
USER_SLUG = "lluke"
SHELF = "currently-reading"
NUM_BOOKS = 5
PROFILE_URL = f"https://www.goodreads.com/user/show/{USER_ID}-{USER_SLUG}"
README = Path(__file__).resolve().parent.parent / "README.md"
START = "<!-- READING:START -->"
END = "<!-- READING:END -->"

WIDGET_URL = (
    f"https://www.goodreads.com/review/custom_widget/{USER_ID}."
    + urllib.parse.quote(f"{USER_SLUG}'s bookshelf: {SHELF}")
    + "?"
    + urllib.parse.urlencode(
        {"num_books": NUM_BOOKS, "shelf": SHELF, "sort": "date_added", "order": "d"}
    )
)


def warn(msg: str) -> None:
    print(f"::warning::{msg}")
    sys.exit(0)


def fetch(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (profile-readme)"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read().decode("utf-8", errors="replace")


def js_unescape(text: str) -> str:
    """Undo JS string escaping so the embedded HTML can be matched with plain regex."""
    text = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), text)
    for esc, char in (('\\"', '"'), ("\\'", "'"), ("\\/", "/"), ("\\n", "\n"), ("\\t", " ")):
        text = text.replace(esc, char)
    return text


def clean(fragment: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", fragment)).strip()


def parse(raw: str) -> list[dict]:
    doc = js_unescape(raw)
    if "gr_custom_container" not in doc:
        raise ValueError("widget markup not found; Goodreads may have changed or blocked the endpoint")
    # Live widgets append a numeric id to each class name, e.g. gr_custom_each_container_1234
    blocks = re.split(r'<div class="gr_custom_each_container_\w*">', doc)[1:]
    books = []
    for block in blocks:
        title = re.search(r'class="gr_custom_title_\w*">\s*<a[^>]*href="([^"]+)"[^>]*>(.*?)</a>', block, re.S)
        author = re.search(r'class="gr_custom_author_\w*">.*?<a[^>]*>(.*?)</a>', block, re.S)
        cover = re.search(r'<img[^>]*src="([^"]+)"', block)
        if not title:
            continue
        books.append(
            {
                "url": html.unescape(title.group(1)).split("?")[0],
                "title": clean(title.group(2)),
                "author": clean(author.group(1)) if author else "",
                "cover": cover.group(1) if cover else "",
            }
        )
    return books


def render(books: list[dict]) -> str:
    if not books:
        return "_Between books._"
    rows = []
    for b in books:
        img = f'<a href="{PROFILE_URL}"><img src="{b["cover"]}" height="60" alt=""></a>' if b["cover"] else ""
        by = f'<br><sub>{html.escape(b["author"])}</sub>' if b["author"] else ""
        rows.append(f'<tr><td>{img}</td><td><a href="{PROFILE_URL}">{html.escape(b["title"])}</a>{by}</td></tr>')
    return "<table>\n" + "\n".join(rows) + "\n</table>"


def main() -> None:
    try:
        books = parse(sys.stdin.read() if "--stdin" in sys.argv else fetch(WIDGET_URL))
    except Exception as exc:  # network error, block page, markup change
        warn(f"Goodreads widget fetch/parse failed, README left unchanged: {exc}")

    readme = README.read_text(encoding="utf-8")
    if START not in readme or END not in readme:
        warn(f"Markers {START} / {END} not found in README.md")

    section = f"{START}\n{render(books)}\n{END}"
    updated = re.sub(re.escape(START) + r".*?" + re.escape(END), lambda _: section, readme, flags=re.S)
    if updated != readme:
        README.write_text(updated, encoding="utf-8")
        print(f"Updated README with {len(books)} book(s)")
    else:
        print("No change")


if __name__ == "__main__":
    main()
