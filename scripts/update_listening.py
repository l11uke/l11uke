#!/usr/bin/env python3
"""Rewrite the 'listening' section of README.md from the ListenBrainz stats API.

Shows the top album (with cover from the Cover Art Archive) and top artists.
Uses this week's stats; early in the week, before ListenBrainz has computed any,
it falls back to last week. No API key needed.

On any failure it leaves README.md untouched and exits 0 with a warning.
"""
import html
import json
import re
import sys
import urllib.request
from pathlib import Path

USER = "l11uke"
NUM_ARTISTS = 5
RANGES = ("this_week", "week")  # first range with data wins
PROFILE_URL = "https://www.last.fm/user/_luke_"  # stats come from ListenBrainz, links go to Last.fm
API = f"https://api.listenbrainz.org/1/stats/user/{USER}"
README = Path(__file__).resolve().parent.parent / "README.md"
START = "<!-- LISTENING:START -->"
END = "<!-- LISTENING:END -->"


def warn(msg: str) -> None:
    print(f"::warning::{msg}")
    sys.exit(0)


def call(endpoint: str, rng: str, count: int):
    req = urllib.request.Request(
        f"{API}/{endpoint}?range={rng}&count={count}", headers={"User-Agent": "l11uke-profile-readme"}
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        if resp.status == 204:  # stats not calculated yet for this range
            return None
        return json.load(resp)


def parse(groups_json, artists_json) -> dict:
    groups = (groups_json or {}).get("payload", {}).get("release_groups", [])
    artists = (artists_json or {}).get("payload", {}).get("artists", [])
    album = None
    if groups:
        g = groups[0]
        cover = ""
        if g.get("caa_id") and g.get("caa_release_mbid"):
            cover = f'https://coverartarchive.org/release/{g["caa_release_mbid"]}/{g["caa_id"]}-250.jpg'
        album = {
            "name": g["release_group_name"],
            "artist": g["artist_name"],
            "plays": int(g["listen_count"]),
            "cover": cover,
        }
    return {"album": album, "artists": [(a["artist_name"], int(a["listen_count"])) for a in artists[:NUM_ARTISTS]]}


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


def fetch_data() -> dict:
    data = {"album": None, "artists": []}
    for rng in RANGES:
        data = parse(call("release-groups", rng, 1), call("artists", rng, NUM_ARTISTS))
        if data["album"] or data["artists"]:
            break
    return data


def main() -> None:
    try:
        if "--fixtures" in sys.argv:  # local testing: --fixtures groups.json artists.json
            i = sys.argv.index("--fixtures")
            load = lambda p: json.loads(Path(p).read_text()) if Path(p).stat().st_size else None
            data = parse(load(sys.argv[i + 1]), load(sys.argv[i + 2]))
        else:
            data = fetch_data()
    except Exception as exc:
        warn(f"ListenBrainz fetch/parse failed, README left unchanged: {exc}")

    readme = README.read_text(encoding="utf-8")
    if START not in readme or END not in readme:
        warn(f"Markers {START} / {END} not found in README.md")

    section = f"{START}\n{render(data)}\n{END}"
    updated = re.sub(re.escape(START) + r".*?" + re.escape(END), lambda _: section, readme, flags=re.S)
    if updated != readme:
        README.write_text(updated, encoding="utf-8")
        print("Updated listening section")
    else:
        print("No change")


if __name__ == "__main__":
    main()
