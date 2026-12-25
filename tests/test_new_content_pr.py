from __future__ import annotations

import json
import sys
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
