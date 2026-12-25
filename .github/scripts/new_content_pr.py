"""Open, extend and merge the pull requests that add new game content found in Steam news.

    python .github/scripts/new_content_pr.py    merge the open ones that are due

Shared by every SmartCV repo that does this. Keep these files identical in all of them:
.github/new-content-pr.md, .github/scripts/new_content_pr.py, tests/test_new_content_pr.py
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from string import Template

REPO = Path(__file__).resolve().parents[2]
# Read now, because start() may switch to a branch with an older copy of this file.
TEMPLATE = Template((REPO / ".github" / "new-content-pr.md").read_text(encoding="utf-8"))
AUTHOR = ("-c", "user.name=github-actions[bot]",
          "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com")
MARKER = re.compile(r"<!-- new-content: (\[.*?\]) -->")
ITEM = re.compile(r"^- \*\*.+\*\* \(.+\): \[.+\]\(.+\) \([\d-]+\)$", re.MULTILINE)
MERGE_AFTER = timedelta(days=2)
MAINTAINERS = {"OWNER", "MEMBER", "COLLABORATOR"}


def item(name, kind, app_id, post):
    day = datetime.fromtimestamp(post["date"], timezone.utc).date()
    url = f"https://store.steampowered.com/news/app/{app_id}/view/{post['gid']}"
    return f"- **{name}** ({kind}): [{post['title'].strip()}]({url}) ({day})"


def proposed_names(text):
    """Every name recorded in one or more descriptions."""
    return [name for names in MARKER.findall(text) for name in json.loads(names)]


def describe(names, items, previous=""):
    """The description. Pass the current one as `previous` to add to a pull request that is already open."""
    return TEMPLATE.substitute(
        items="\n".join(ITEM.findall(previous.replace("\r\n", "\n")) + items),
        names=json.dumps(proposed_names(previous) + names, ensure_ascii=False))


def run(*args):
    return subprocess.run(args, cwd=REPO, check=True, stdout=subprocess.PIPE, encoding="utf-8").stdout


def git(*args):
    return run("git", *args)


def gh(*args):
    return run("gh", *args)


def list_prs(state):
    """This automation's own pull requests. A fork or another author could copy the description."""
    prs = json.loads(gh("pr", "list", "--state", state, "--base", "main", "--limit", "1000",
                        "--json", "number,title,body,state,headRefName,author,isCrossRepository"))
    return [pr for pr in prs if MARKER.search(pr["body"])
            and pr["author"]["login"] == "app/github-actions" and not pr["isCrossRepository"]]


def start():
    """(open pull request or None, every name proposed so far)

    If one is open, this switches to its branch so that new names are added to it.
    """
    prs = list_prs("all")
    open_pr = next((pr for pr in prs if pr["state"] == "OPEN"), None)
    if open_pr:
        print(f"Pull request {open_pr['number']} is open, anything new is added to it", flush=True)
        git("fetch", "--depth=1", "origin", open_pr["headRefName"])
        git("switch", "-C", open_pr["headRefName"], "FETCH_HEAD")
    return open_pr, [name for pr in prs for name in proposed_names(pr["body"])]


def propose(path, names, items, open_pr):
    """Commit the edited file at `path`, then open a pull request or add to the open one."""
    title = f"Add {', '.join(names)}"
    if open_pr:
        branch = open_pr["headRefName"]
    else:
        branch = "new-content/" + "-".join(re.findall(r"[a-z0-9]+", ", ".join(names).lower()))[:60]
        git("switch", "-c", branch)
    git(*AUTHOR, "commit", "-m", title, "--", str(path))
    if open_pr:
        git("push", "origin", branch)
        gh("pr", "edit", str(open_pr["number"]), "--title", f"{open_pr['title']}, {', '.join(names)}",
           "--body", describe(names, items, open_pr["body"]))
    else:
        # Forced in case an earlier run pushed the branch but couldn't open the pull request.
        git("push", "--force", "origin", branch)
        print(gh("pr", "create", "--base", "main", "--head", branch, "--title", title,
                 "--body", describe(names, items)))
    # Pushes made with GITHUB_TOKEN don't start other workflows, so start the tests here.
    gh("workflow", "run", "tests.yml", "--ref", branch)


def parse_time(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def merge_decision(pr, now):
    """(should_merge, reason)"""
    # A commit can be older than its push, so never count from before the pull request opened.
    changed = max(parse_time(t) for t in [pr["createdAt"], *(c["committedDate"] for c in pr["commits"])])
    verdicts = {}
    # Anyone can review on a public repo, so only maintainers count.
    reviews = [r for r in pr["reviews"] if r["authorAssociation"] in MAINTAINERS
               and r["state"] in ("APPROVED", "CHANGES_REQUESTED", "DISMISSED")]
    for review in sorted(reviews, key=lambda r: r["submittedAt"]):
        verdicts[review["author"]["login"]] = review
    if pr["isDraft"]:
        return False, "it is a draft"
    if any(r["state"] == "CHANGES_REQUESTED" for r in verdicts.values()):
        return False, "changes were requested"
    if any(r["state"] == "APPROVED" and parse_time(r["submittedAt"]) > changed for r in verdicts.values()):
        return True, "it was approved"
    if now - changed >= MERGE_AFTER:
        return True, "it had no new commits for 2 days"
    return False, f"it can still be reviewed for {MERGE_AFTER - (now - changed)}"


def merge_due():
    for number in [str(pr["number"]) for pr in list_prs("open")]:
        pr = json.loads(gh("pr", "view", number, "--json", "createdAt,commits,reviews,isDraft,headRefOid"))
        should_merge, reason = merge_decision(pr, datetime.now(timezone.utc))
        print(f"Pull request {number}: {'merging' if should_merge else 'waiting'}, {reason}", flush=True)
        if not should_merge:
            continue
        sha = pr["headRefOid"]
        tests = json.loads(gh("run", "list", "--workflow", "tests.yml", "--commit", sha, "--limit", "1",
                              "--json", "conclusion"))
        if not tests or tests[0]["conclusion"] != "success":
            sys.exit(f"::error::Pull request {number} is due to merge, but its tests have not passed")
        gh("pr", "merge", number, "--merge", "--delete-branch", "--match-head-commit", sha)
        # Merges made with GITHUB_TOKEN don't start other workflows, so start the release here.
        gh("workflow", "run", "python-app.yml", "--ref", "main")


if __name__ == "__main__":
    merge_due()
