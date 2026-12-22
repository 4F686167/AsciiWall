"""Headless tests for Sandstorm, Spice Storm and Sandworm."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import asciiwall as engine


LIMITS = {
    "sandstorm_scale": (0.5, 3.0),
    "sandstorm_wind": (0.0, 3.0),
    "sandstorm_storm": (0.0, 2.0),
    "sandstorm_density": (0.0, 2.0),
    "sandworm_intensity": (0.0, 2.0),
    "sandworm_dispersion": (0.25, 2.0),
}


class SandstormTests(unittest.TestCase):
    def test_gpu_configuration(self):
        args = engine.build_parser().parse_args([
            "--effect", "sandstorm", "--gradient", "spice-storm",
            "--cursor", "sandworm",
        ])
        self.assertTrue(engine.finalize_args(args))
        cfg = engine.make_gl_cfg(args)
        self.assertEqual(cfg["preset"], "sandstorm")
        self.assertEqual(cfg["cursor"], engine.CURSOR_MODES["sandworm"])
        self.assertEqual(len(cfg["gradient"]), 5)
        self.assertEqual(cfg["bg"], engine.parse_color("#301309"))
        for key in LIMITS:
            self.assertEqual(cfg[key], 1.0)

    def test_sandstorm_requires_gpu(self):
        args = engine.build_parser().parse_args([
            "--effect", "sandstorm", "--renderer", "cpu",
        ])
        with self.assertRaises(SystemExit):
            engine.finalize_args(args)

    def test_numeric_boundaries(self):
        for key, (low, high) in LIMITS.items():
            for value in (low, high):
                with self.subTest(key=key, value=value):
                    args = engine.build_parser().parse_args([])
                    setattr(args, key, value)
                    engine.validate_numeric_args(args)
            for value in (low - 0.01, high + 0.01, float("nan"),
                          float("inf"), -float("inf")):
                with self.subTest(key=key, value=value):
                    args = engine.build_parser().parse_args([])
                    setattr(args, key, value)
                    with self.assertRaises(SystemExit):
                        engine.validate_numeric_args(args)

    def test_live_configuration_roundtrip(self):
        settings = {
            "effect": "sandstorm", "gradient": "spice-storm",
            "cursor": "sandworm", "sandstorm-scale": "0.74",
            "sandstorm-wind": "1.5", "sandstorm-storm": "0.6",
            "sandstorm-density": "1.2", "sandworm-intensity": "1.3",
            "sandworm-dispersion": "0.8",
        }
        with tempfile.TemporaryDirectory() as root, patch.dict(
            os.environ, {"XDG_CONFIG_HOME": root}
        ), patch.object(engine, "ORIG_ARGV", []):
            engine.live_set([f"{k}={v}" for k, v in settings.items()])
            self.assertEqual(dict(engine.read_live_pairs()), settings)
            args = engine.build_parser().parse_args(
                engine.pairs_to_tokens(engine.read_live_pairs())
            )
            self.assertTrue(engine.finalize_args(args))
            cfg = engine.make_gl_cfg(args)
            for key in LIMITS:
                self.assertEqual(cfg[key], float(settings[key.replace("_", "-")]))
            path = Path(engine.live_conf_path())
            before = path.read_bytes()
            with self.assertRaises(SystemExit):
                engine.live_set(["sandworm-dispersion=0"])
            self.assertEqual(path.read_bytes(), before)


class SandwormTests(unittest.TestCase):
    def test_pause_keeps_previous_trail(self):
        history = engine.WakeHistory()
        history.update((0, 0), 0.0, 50, sandworm=True)
        history.update((40, 0), 0.1, 50, sandworm=True)
        history.update((40, 0), 1.1, 50, sandworm=True)
        history.update((80, 0), 1.2, 50, sandworm=True)
        points = history.snapshot(1.2)
        self.assertEqual([p[0] for p in points], [80, 40, 0])
        self.assertEqual([p[3] for p in points], [1.0, 1.0, 2.0])

    def test_expired_trail_is_not_resurrected(self):
        history = engine.WakeHistory()
        history.update((0, 0), 0.0, 50, sandworm=True)
        history.update((50, 0), 0.1, 50, sandworm=True)
        history.update((50, 0), 3.2, 50, sandworm=True)
        self.assertEqual(history.snapshot(3.2), [])
        history.update((80, 0), 3.3, 50, sandworm=True)
        self.assertEqual([p[0] for p in history.snapshot(3.3)], [80, 50])

    def test_discontinuities_do_not_connect(self):
        history = engine.WakeHistory()
        history.update((0, 0), 0.0, 50, sandworm=True)
        history.update((50, 0), 0.1, 50, sandworm=True)
        history.update(None, 0.2, 50, sandworm=True)
        history.update((600, 0), 0.3, 50, sandworm=True)
        history.update((3000, 0), 0.4, 50, sandworm=True)
        self.assertEqual([p[3] for p in history.snapshot(0.4)],
                         [2.0, 2.0, 1.0, 2.0])
        self.assertEqual(history.snapshot(0.4, ox=2900)[0][0], 100)

    def test_faster_motion_creates_longer_bounded_path(self):
        def path(step):
            history = engine.WakeHistory()
            for i in range(40):
                history.update((i * step, 0), i * 0.05, 50, sandworm=True)
            return history.snapshot(2.0)

        slow, fast = path(10), path(40)
        self.assertEqual(len(slow), 24)
        self.assertEqual(len(fast), 24)
        self.assertGreater(fast[0][0] - fast[-1][0],
                           slow[0][0] - slow[-1][0])
