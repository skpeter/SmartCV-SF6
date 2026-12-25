"""Add characters announced as released in Steam's official news to sf6.py.

Prints what it found. With --write it also edits sf6.py and writes the pull
request text; in GitHub Actions it sets the `branch` and `title` outputs.
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CHARACTERS_FILE = ROOT / "sf6.py"
BRANCH_PREFIX = "new-character/"
FEED = "steam_community_announcements"  # Capcom's own posts, not press coverage
NEWS_URL = (
    "https://api.steampowered.com/ISteamNews/GetNewsForApp/v2/"
    f"?appid=1364780&count=500&maxlength=0&feeds={FEED}"
)

# Names end up in source code that can merge without review, so only letters
# and the punctuation real names use are accepted ("A.K.I.", "Chun-Li").
NAME = r"(?P<name>(?![^!]*'s )[^\W\d_][^\W\d_.' -]*(?:[.' -]+[^\W\d_]+){0,3}\.?)"
# "Arjun is out now!", "Ed is now available!", "Rashid Arrives!"
TITLE = re.compile(
    rf"^{NAME} (?:is (?:now available|available now|out now|now out)|arrives)\s*[!.]", re.I)
# "Arjun, the second Year 4 character, joins the fight!"
# "Ed, the third character of Year 1 is now available!"
INTRO = re.compile(
    rf"^{NAME}, the \w+ (?:Year \d+ character|character (?:of|from|for) Year \d+),? "
    r"(?:joins the fight|is (?:now available|available now|out now|now out))", re.I)
YEAR_CHARACTER = re.compile(r"\bcharacter\b.{0,20}\bYear \d+|\bYear \d+ character\b(?! pass)", re.I)


def key(name):
    """Compare names the way core.matching does: "C. Viper" == "C.Viper"."""
    return "".join(c for c in name.lower() if c.isalnum())


def plain_text(contents):
    text = re.sub(r"\[/?[a-zA-Z*][^\]]*\]", " ", contents)
    return re.sub(r"\s+", " ", text).strip()


def released_character(title, contents):
    """Name of the character this post releases, or None."""
    title = re.sub(r"\s+", " ", title).strip()
    text = plain_text(contents)
    intro = INTRO.match(text)
    if intro:
        return intro["name"]
    # Other games and Fighting Passes use the same titles, so the post must also
    # open by introducing that name as one of a Year's characters.
    match = TITLE.match(title)
    opening = text[:200]
    if match and match["name"].lower() in opening.lower() and YEAR_CHARACTER.search(opening):
        return match["name"]
    return None


def find_releases(posts):
    """Release posts, oldest first, one per character."""
    releases = {}
    for post in sorted(posts, key=lambda p: p["date"]):
        if post["feedname"] != FEED:
            continue
        name = released_character(post["title"], post["contents"])
        if name:
            releases.setdefault(key(name), (name, post))
    return releases


def read_characters(source):
    scope = {}
    exec(compile(source, "sf6.py", "exec"), scope)
    return scope["characters"]


def add_characters(source, names):
    newline = "\r\n" if "\r\n" in source else "\n"
    added = "".join(f",{newline}  {json.dumps(name, ensure_ascii=False)}" for name in names)
    updated, count = re.subn(r",?\s*\]\s*$", lambda _: f"{added}{newline}]{newline}", source)
    if count != 1 or read_characters(updated) != read_characters(source) + names:
        raise SystemExit("sf6.py no longer ends with the characters list; update this script")
    return updated


def fetch_posts():
    for attempt in range(3):
        try:
            with urllib.request.urlopen(NEWS_URL, timeout=30) as response:
                posts = json.load(response)["appnews"]["newsitems"]
            break
        except (OSError, ValueError):
            if attempt == 2:
                raise
            time.sleep(10)
    if not posts:
        raise SystemExit("Steam returned no news posts")
    return posts


def pull_request_body(found):
    lines = ["Steam's official news announced these releases:", ""]
    for name, post in found:
        date = datetime.datetime.fromtimestamp(post["date"], datetime.timezone.utc).date()
        lines.append(f"- **{name}**: [{post['title']}]({post['url']}) ({date})")
    lines += [
        "",
        "Check that each name is spelled the way the versus screen shows it.",
        "",
        "**This merges by itself at the first daily check after it has been open for 2 days**, "
        "if the tests pass. That publishes a new release.",
        "- To hold it, convert it to a draft or request changes.",
        "- To reject it, close it. These characters won't be proposed again.",
        "- To correct a name, push to this branch.",
    ]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", metavar="BODY_FILE", type=Path,
                        help="edit sf6.py and write the pull request text here")
    parser.add_argument("--proposed", default="",
                        help="branches of earlier pull requests, separated by whitespace")
    args = parser.parse_args()

    source = CHARACTERS_FILE.read_bytes().decode("utf-8")
    known = {key(name) for name in read_characters(source)}
    for branch in args.proposed.split():
        known.update(branch.removeprefix(BRANCH_PREFIX).split("_"))

    releases = find_releases(fetch_posts())
    print(f"{len(releases)} release posts: {', '.join(name for name, _ in releases.values())}")
    found = [release for slug, release in releases.items() if slug not in known]
    if not found:
        print("No new characters")
        return
    names = [name for name, _ in found]
    print(f"New: {', '.join(names)}")
    if not args.write:
        return

    CHARACTERS_FILE.write_bytes(add_characters(source, names).encode("utf-8"))
    args.write.write_text(pull_request_body(found), encoding="utf-8")
    if "GITHUB_OUTPUT" in os.environ:
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
            output.write(f"branch={BRANCH_PREFIX}{'_'.join(key(name) for name in names)}\n")
            output.write(f"title=Add {' and '.join(names)}\n")


if __name__ == "__main__":
    main()
