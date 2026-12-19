#!/usr/bin/env python3
"""Rewrite the 'listening' section of README.md from raw ListenBrainz listens.

Pulls the last 7 days of listens (fed by the Last.fm -> ListenBrainz sync),
counts plays per album and per artist, and shows the top album with its cover
plus the top artists. Computing the totals here avoids depending on
ListenBrainz's batch statistics, which can lag by days. No API key needed.

On any failure it leaves README.md untouched and exits 0 with a warning.
"""
import html
import json
import re
import sys
import time
import urllib.request
from collections import Counter
from pathlib import Path

USER = "l11uke"
DAYS = 7
NUM_ARTISTS = 5
PAGE_SIZE = 1000  # API maximum per request
MAX_PAGES = 5
PROFILE_URL = "https://www.last.fm/user/_luke__"  # data from ListenBrainz, links go to Last.fm
API = f"https://api.listenbrainz.org/1/user/{USER}/listens"
README = Path(__file__).resolve().parent.parent / "README.md"
START = "<!-- LISTENING:START -->"
END = "<!-- LISTENING:END -->"


def warn(msg: str) -> None:
    print(f"::warning::{msg}")
    sys.exit(0)


def get_page(max_ts: int) -> list:
    req = urllib.request.Request(
        f"{API}?count={PAGE_SIZE}&max_ts={max_ts}", headers={"User-Agent": "l11uke-profile-readme"}
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        if resp.status == 204:
            return []
        return json.load(resp).get("payload", {}).get("listens", [])


def fetch_listens(now: int) -> list:
    """Page backwards from now until listens are older than the cutoff."""
    cutoff = now - DAYS * 86400
    listens, max_ts = [], now + 1
    for _ in range(MAX_PAGES):
        page = get_page(max_ts)
        listens.extend(l for l in page if l.get("listened_at", 0) >= cutoff)
        if len(page) < PAGE_SIZE or page[-1]["listened_at"] < cutoff:
            break
        max_ts = page[-1]["listened_at"]
    return listens


def mapping(listen: dict) -> dict:
    tm = listen.get("track_metadata", {})
    return tm.get("mbid_mapping") or listen.get("mbid_mapping") or {}


def summarise(listens: list) -> dict:
    artists, albums, covers = Counter(), Counter(), {}
    for l in listens:
        tm = l.get("track_metadata", {})
        artist, release = tm.get("artist_name"), tm.get("release_name")
        if not artist:
            continue
        artists[artist] += 1
        if release:
            key = (release, artist)
            albums[key] += 1
            m = mapping(l)
            if key not in covers and m.get("caa_id") and m.get("caa_release_mbid"):
                covers[key] = f'https://coverartarchive.org/release/{m["caa_release_mbid"]}/{m["caa_id"]}-250.jpg'
    album = None
    if albums:
        (name, artist), plays = albums.most_common(1)[0]
        album = {"name": name, "artist": artist, "plays": plays, "cover": covers.get((name, artist), "")}
    return {"album": album, "artists": artists.most_common(NUM_ARTISTS)}


def render(data: dict) -> str:
    if not data["album"] and not data["artists"]:
        return f'_Nothing played lately. <a href="{PROFILE_URL}">Last.fm</a>_'
    a = data["album"]
    img = f'<a href="{PROFILE_URL}"><img src="{a["cover"]}" height="60" alt=""></a>' if a and a["cover"] else ""
    lines = []
    if a:
        plays = f'{a["plays"]} play{"" if a["plays"] == 1 else "s"}'
        lines.append(
            f'<a href="{PROFILE_URL}">{html.escape(a["name"])}</a>'
            f'<br><sub>{html.escape(a["artist"])} · {plays}</sub>'
        )
    if data["artists"]:
        names = " · ".join(f"{html.escape(n)} ({p})" for n, p in data["artists"])
        lines.append(f"<sub>Top artists: {names}</sub>")
    return f'<table>\n<tr><td>{img}</td><td>{"<br>".join(lines)}</td></tr>\n</table>'


def main() -> None:
    try:
        if "--fixture" in sys.argv:  # local testing: --fixture listens.json (a list of listen objects)
            listens = json.loads(Path(sys.argv[sys.argv.index("--fixture") + 1]).read_text())
        else:
            listens = fetch_listens(int(time.time()))
        data = summarise(listens)
    except Exception as exc:
        warn(f"ListenBrainz fetch/parse failed, README left unchanged: {exc}")

    readme = README.read_text(encoding="utf-8")
    if START not in readme or END not in readme:
        warn(f"Markers {START} / {END} not found in README.md")

    section = f"{START}\n{render(data)}\n{END}"
    updated = re.sub(re.escape(START) + r".*?" + re.escape(END), lambda _: section, readme, flags=re.S)
    if updated != readme:
        README.write_text(updated, encoding="utf-8")
        print(f"Updated listening section from {len(listens)} listens")
    else:
        print("No change")


if __name__ == "__main__":
    main()
