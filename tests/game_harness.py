from __future__ import annotations

import configparser
import importlib
import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import cv2  # noqa: F401
import numpy  # noqa: F401
import obsws_python  # noqa: F401
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE_CONFIG = ROOT / "core" / "config.ini.example"


def frame(points=(), boxes=(), background=(0, 0, 0)):
    img = Image.new("RGB", (1920, 1080), background)
    draw = ImageDraw.Draw(img)
    for (x, y), color in points:
        draw.rectangle((x - 2, y - 2, x + 2, y + 2), fill=color)
    for box, color in boxes:
        draw.rectangle(box, fill=color)
    return img


class GameTestCase(unittest.TestCase):
    game = ""

    def setUp(self):
        cwd = os.getcwd()
        os.chdir(ROOT)
        self.addCleanup(os.chdir, cwd)
        self._start(patch.dict(sys.modules))
        for name in list(sys.modules):
            if name in ("core", "routines", self.game) or name.startswith("core."):
                del sys.modules[name]
        sys.modules["paddleocr"] = MagicMock()
        sys.modules["core.paddle_bootstrap"] = MagicMock()
        real_read = configparser.ConfigParser.read
        with patch.object(configparser.ConfigParser, "read",
                          lambda cfg, *a, **k: real_read(cfg, EXAMPLE_CONFIG, encoding="utf-8")):
            self.routines = importlib.import_module("routines")
            self.core = importlib.import_module("core.core")
        self.names = importlib.import_module(self.game)
        self.payload = self.routines.payload
        self.players = self.payload["players"]
        self.clock = 1000.0
        self._start(patch("time.sleep"))
        self.read_text = self._start(patch.object(self.core, "read_text", return_value=None))
        if hasattr(self.routines, "_now"):
            self.routines._now = lambda: self.clock

    def _start(self, patcher):
        started = patcher.start()
        self.addCleanup(patcher.stop)
        return started

    def poll(self, img, times=1):
        for _ in range(times):
            for detector in self.routines.states_to_functions[self.payload["state"]]:
                if detector:
                    detector(self.payload, img, 1.0, 1.0)
            self.clock += 0.5

    def rounds(self):
        return [player["rounds"] for player in self.players]


class CommonTests:
    def test_every_state_handles_a_blank_frame(self):
        for state in list(self.routines.states_to_functions):
            for color in ((0, 0, 0), (255, 255, 255)):
                with self.subTest(state=state, color=color):
                    self.payload["state"] = state
                    self.poll(frame(background=color))
                    self.assertIn(self.payload["state"], self.routines.states_to_functions)
                    json.dumps(self.payload)

    def test_blank_frame_does_not_start_a_match(self):
        self.poll(frame(), times=3)
        self.assertIsNone(self.payload["state"])

    def test_every_character_name_matches_itself(self):
        for name in filter(None, self.names.characters):
            with self.subTest(name=name):
                self.assertEqual(self.routines.findBestMatch(name, self.names.characters)[0], name)
