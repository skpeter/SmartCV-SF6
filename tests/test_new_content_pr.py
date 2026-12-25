from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".github" / "scripts"))
import new_content_pr as pr_tools  # noqa: E402

NOW = datetime.now(timezone.utc)


def ago(hours):
    return (NOW - timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")


def review(state, hours, association="OWNER"):
    return {"state": state, "authorAssociation": association, "submittedAt": ago(hours),
            "author": {"login": association}}


def pull(opened, commits=(), reviews=(), draft=False):
    return {"createdAt": ago(opened), "commits": [{"committedDate": ago(h)} for h in commits or [opened]],
            "reviews": list(reviews), "isDraft": draft, "headRefOid": "abc"}


def item(name, kind="character"):
    return pr_tools.item(name, kind, 123, {"title": f"{name} [new] is out!", "gid": "9", "date": 0})


class NewContentPrTests(unittest.TestCase):
    def test_description(self):
        body = pr_tools.describe(["Zoë"], [item("Zoë", "stage, Dojo skin")])
        self.assertIn("- **Zoë** (stage, Dojo skin): [Zoë [new] is out!]"
                      "(https://store.steampowered.com/news/app/123/view/9) (1970-01-01)\n", body)
        self.assertEqual(pr_tools.proposed_names(body), ["Zoë"])
        self.assertNotIn("$", body)

    def test_adding_to_an_open_pull_request_gives_the_same_description(self):
        first = pr_tools.describe(["A"], [item("A")])
        for previous in (first, first.replace("\n", "\r\n")):
            self.assertEqual(pr_tools.describe(["B"], [item("B")], previous),
                             pr_tools.describe(["A", "B"], [item("A"), item("B")]))

    def test_merge_decision(self):
        for reason, pr, merges in (
            ("under 2 days", pull(47), False),
            ("2 days", pull(49), True),
            ("a new commit restarts the wait", pull(100, [100, 5]), False),
            ("2 days after the new commit", pull(100, [100, 49]), True),
            ("an old commit in a new pull request", pull(1, [500]), False),
            ("approved", pull(5, reviews=[review("APPROVED", 1)]), True),
            ("approved by a stranger", pull(5, reviews=[review("APPROVED", 1, "NONE")]), False),
            ("changed after the approval", pull(9, [9, 1], [review("APPROVED", 3)]), False),
            ("changes requested", pull(99, reviews=[review("CHANGES_REQUESTED", 60)]), False),
            ("a comment keeps the request",
             pull(99, reviews=[review("CHANGES_REQUESTED", 60), review("COMMENTED", 50)]), False),
            ("changes requested by a stranger", pull(99, reviews=[review("CHANGES_REQUESTED", 9, "NONE")]), True),
            ("approved after requesting changes",
             pull(9, reviews=[review("CHANGES_REQUESTED", 5), review("APPROVED", 1)]), True),
            ("draft", pull(99, reviews=[review("APPROVED", 1)], draft=True), False),
        ):
            with self.subTest(reason):
                self.assertIs(pr_tools.merge_decision(pr, NOW)[0], merges)

    def _propose(self, name, prs):
        """Add `name` to roster.txt as a finder script would, and return the gh calls made."""
        calls = []

        def gh(*args):
            calls.append(args)
            return json.dumps(prs) if args[:2] == ("pr", "list") else ""

        with patch.object(pr_tools, "gh", gh):
            open_pr, proposed = pr_tools.start()
            roster = pr_tools.REPO / "roster.txt"
            roster.write_text(roster.read_text() + name + "\n")
            pr_tools.propose(roster, [name], [item(name)], open_pr)
        return proposed, [c for c in calls if c[:2] != ("pr", "list")]

    def test_new_names_are_added_to_the_open_pull_request(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            origin, clone = Path(folder, "origin.git"), Path(folder, "clone")

            def git(*args, cwd=clone):
                return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
                                      cwd=cwd, check=True, capture_output=True, encoding="utf-8").stdout

            git("init", "-q", "--bare", "-b", "main", str(origin), cwd=folder)
            git("clone", "-q", str(origin), str(clone), cwd=folder)
            git("switch", "-q", "-C", "main")
            (clone / "roster.txt").write_text("Old\n")
            git("add", ".")
            git("commit", "-q", "-m", "Start")
            git("push", "-q", "origin", "main")

            with patch.object(pr_tools, "REPO", clone):
                _, (create, tests) = self._propose("A B", [])
                self.assertEqual(create[:2], ("pr", "create"))
                self.assertEqual(tests, ("workflow", "run", "tests.yml", "--ref", "new-content/a-b"))
                pr = {"number": 7, "title": "Add A B", "body": create[-1], "state": "OPEN",
                      "headRefName": "new-content/a-b", "isCrossRepository": False,
                      "author": {"login": "app/github-actions"}}

                git("switch", "-q", "main")
                proposed, (edit, tests) = self._propose("C", [pr])
                self.assertEqual(proposed, ["A B"])
                self.assertEqual(edit[:5], ("pr", "edit", "7", "--title", "Add A B, C"))
                self.assertEqual(pr_tools.proposed_names(edit[-1]), ["A B", "C"])
                self.assertEqual(tests[-1], "new-content/a-b")
            self.assertEqual(git("show", "new-content/a-b:roster.txt", cwd=origin).split(), ["Old", "A", "B", "C"])
            self.assertEqual(git("show", "main:roster.txt", cwd=origin).split(), ["Old"])

    def _merge(self, conclusion="success", **listed):
        listed = {"number": 7, "body": pr_tools.describe(["A"], [item("A")]), "isCrossRepository": False,
                  "author": {"login": "app/github-actions"}, **listed}
        calls = []

        def gh(*args):
            calls.append(args[:2])
            return {("pr", "list"): json.dumps([listed]), ("pr", "view"): json.dumps(pull(49)),
                    ("run", "list"): json.dumps([{"conclusion": conclusion}])}.get(args[:2], "")

        with patch.object(pr_tools, "gh", gh):
            try:
                pr_tools.merge_due()
            except SystemExit as error:
                self.assertIn("tests have not passed", str(error))
        return calls

    def test_due_pull_request_is_merged_and_released(self):
        self.assertEqual(self._merge()[-2:], [("pr", "merge"), ("workflow", "run")])

    def test_failing_tests_stop_the_merge(self):
        self.assertNotIn(("pr", "merge"), self._merge(conclusion="failure"))

    def test_other_pull_requests_are_left_alone(self):
        for listed in ({"isCrossRepository": True}, {"author": {"login": "someone"}}, {"body": "Fix a bug"}):
            with self.subTest(listed):
                self.assertEqual(self._merge(**listed), [("pr", "list")])


if __name__ == "__main__":
    unittest.main()
