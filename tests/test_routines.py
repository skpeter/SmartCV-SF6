from __future__ import annotations

from unittest.mock import patch

from PIL import Image

from game_harness import CommonTests, GameTestCase, frame

CHARACTER_SELECT = frame([((15, 860), (163, 51, 68)), ((1840, 485), (4, 65, 249))])
VERSUS = frame([((62, 859), (86, 13, 143)), ((1834, 859), (159, 67, 15))])
ROUND_START = frame([((195, 80), (130, 1, 46)), ((1725, 80), (18, 54, 140))])
DRIVE = ((888, 126), (95, 207, 40))
P1_WINS_ROUND = frame([DRIVE, ((847, 63), (255, 255, 255))])
P2_WINS_ROUND = frame([DRIVE, ((1074, 63), (255, 255, 255))])


class Sf6Tests(CommonTests, GameTestCase):
    game = "sf6"

    def setUp(self):
        super().setUp()
        self._start(patch.object(self.routines.threading, "Thread"))

    def _start_round(self, number):
        self.routines.round_start_lock = False
        self.poll(ROUND_START)
        self.assertEqual(self.payload["state"], "in_game")
        self.assertEqual(self.payload["round"], number)

    def _start_match(self):
        self.poll(CHARACTER_SELECT)
        self.assertEqual(self.payload["state"], "character_select")
        self.poll(VERSUS)
        self.assertEqual(self.payload["state"], "loading")
        self._start_round(1)

    def test_player_one_wins_the_match(self):
        self._start_match()
        self.poll(P1_WINS_ROUND, times=2)
        self.assertEqual(self.rounds(), [1, 0])
        self._start_round(2)
        self.poll(P1_WINS_ROUND, times=2)
        self.assertEqual(self.rounds(), [2, 0])
        self.assertEqual(self.payload["state"], "game_end")

    def test_player_two_wins_a_round(self):
        self._start_match()
        self.poll(P2_WINS_ROUND, times=2)
        self.assertEqual(self.rounds(), [0, 1])

    def test_scoreboard_reads_each_digit(self):
        for digit in "012":
            with self.subTest(digit=digit), Image.open(f"img/{digit}.png") as template:
                img = frame()
                for x in (637, 1252):
                    img.paste(template.convert("RGB"), (x, 16))
                self.routines.detect_scoreboard(self.payload, img, 1.0, 1.0)
                self.assertEqual([str(p["games"]) for p in self.players], [digit, digit])

    def test_failed_ocr_stops_after_the_retry_limit(self):
        self.payload["state"] = "loading"
        self.routines._versus_is_online = True
        self.poll(frame(), times=20)
        self.assertEqual(self.read_text.call_count, self.routines.CHAR_OCR_MAX_TRIES)
