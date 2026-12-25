from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location(
    "find_new_characters", ROOT / ".github" / "scripts" / "find_new_characters.py")
finder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(finder)

# Titles and opening words of real posts.
RELEASES = [
    ("Rashid", "Rashid Arrives!",
     "Rashid of the Turbulent Wind makes his Street Fighter 6 debut as the first additional character for Year 1!"),
    ("A.K.I.", "A.K.I. arrives! Outfit 2 also available",
     "A.K.I. joins the fight as the second additional character for Year 1 of Street Fighter 6!"),
    ("Ed", "Ed is now available!", "Ed, the third character of Year 1 is now available! Take note"),
    ("M. Bison", "M. Bison is now available!", "M. Bison, the first character of Year 2, is now available!"),
    ("C. Viper", "C. Viper is now available!", "C. Viper, the second Year 3 character joins the fight today!"),
    ("Arjun", "Arjun is out now!",
     "[p][b]Arjun, the second Year 4 character, joins the fight![/b][/p][previewyoutube=\"x;full\"][/previewyoutube]"),
    # Either the title or the opening line may change without losing the release.
    ("Bosch", "Bosch is out now!", "Bosch crashes in as the final Year 4 character!"),
    ("Bosch", "A new fighter is here!", "Bosch, the final Year 4 character, joins the fight!"),
]
NOT_RELEASES = [
    ("The third Year 4 character, Tifa, arrives on January 26, 2027!",
     "From the FINAL FANTASY VII Remake Series, Premium Heart, Tifa brings her fighting spirit"),
    ("Rashid arrives on July 24!", "Rashid of the Turbulent Wind makes his Street Fighter 6 debut on July 24."),
    ("Check out gameplay for the second Year 4 character, Arjun!", "Arjun, the second Year 4 character, is coming"),
    ("New Fighting Pass: Alex Arrives!", "The \u201cAlex Arrives!\u201d Fighting Pass is now available"),
    ("A.K.I. Arrives! Get rewards with the Fighting Pass!", "Get the most out of Street Fighter 6 with the Fighting Pass! A.K.I. Arrives!"),
    ("Year 3 Character Pass and Ultimate Pass available now!", "Year 3 Character and Ultimate Pass are now on sale"),
    ("Street Fighter 6 Years 1-2 Fighters Edition Out Now!", "Street Fighter 6 Year 1-2 Fighters Edition is out now!"),
    ("Capcom Fighting Collection 2 Out Now!", "The fight continues in Capcom Fighting Collection 2"),
    ("Street Fighter 6 is available now!", "Fighting is an art. This is our masterpiece."),
    ("Sagat's Swimsuit is out now!", "Sagat's Swimsuit dresses up the first Year 3 character"),
    ('Eve"]; import os; [" is out now!', 'Eve"]; import os; [", the third Year 4 character, joins the fight!'),
]


def post(title, contents, date=0, feedname=finder.FEED):
    return {"title": title, "contents": contents, "date": date, "feedname": feedname, "url": "https://example.com"}


class FindNewCharactersTests(unittest.TestCase):
    def test_releases_are_recognised(self):
        for name, title, contents in RELEASES:
            with self.subTest(title=title):
                self.assertEqual(finder.released_character(title, contents), name)

    def test_other_posts_are_ignored(self):
        for title, contents in NOT_RELEASES:
            with self.subTest(title=title):
                self.assertIsNone(finder.released_character(title, contents))

    def test_press_coverage_is_ignored(self):
        _, title, contents = RELEASES[-3]
        self.assertEqual(finder.find_releases([post(title, contents, feedname="PCGamesN")]), {})

    def test_releases_are_ordered_oldest_first(self):
        posts = [post(title, contents, date) for date, (_, title, contents) in enumerate(RELEASES[:6])]
        names = [name for name, _ in finder.find_releases(reversed(posts)).values()]
        self.assertEqual(names, [name for name, _, _ in RELEASES[:6]])

    def test_punctuation_does_not_make_a_known_character_new(self):
        self.assertEqual(finder.key("C. Viper"), finder.key("C.Viper"))

    def test_characters_are_appended(self):
        for source in ('characters = [\n  "Ryu",\n  "Ken"\n]', 'characters = [\r\n  "Ryu",\r\n  "Ken",\r\n]\r\n'):
            with self.subTest(source=source):
                updated = finder.add_characters(source, ["Yasmine", "Arjun"])
                self.assertEqual(finder.read_characters(updated), ["Ryu", "Ken", "Yasmine", "Arjun"])

    def test_the_real_file_can_be_extended(self):
        source = finder.CHARACTERS_FILE.read_bytes().decode("utf-8")
        finder.add_characters(source, ["Somebody New"])


if __name__ == "__main__":
    unittest.main()
