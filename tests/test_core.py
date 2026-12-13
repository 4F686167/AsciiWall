"""Headless regression tests for the engine and desktop helpers."""
import hashlib
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import asciiwall as engine
import asciiwall_autostart as autostart
import asciiwall_gaming as gaming


class EngineTests(unittest.TestCase):
    def test_colors(self):
        self.assertEqual(engine.parse_color('#f00'), (1, 0, 0))
        self.assertEqual(engine.parse_color('00FF00'), (0, 1, 0))
        for value in ('', '#abcd', 'zzzzzz'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                engine.parse_color(value)

    def test_tokens(self):
        self.assertEqual(engine.pairs_to_tokens([('font_size', '12'), ('trail', 'off')]), ['--font-size', '12', '--no-trail'])
        for pair in [('trail', 'maybe'), ('unknown-option', '1')]:
            with self.subTest(pair=pair), self.assertRaises(ValueError):
                engine.pairs_to_tokens([pair])

    def test_noise(self):
        data = engine.blue_noise_r8()
        self.assertEqual(len(data), 16384)
        self.assertEqual(hashlib.sha256(data).hexdigest(), '71a127e3587f1acb3982961254fea08e7867d8f57a49d05873a69ab261aef4e7')
        self.assertIs(data, engine.blue_noise_r8())

    def test_invalid_noise(self):
        engine.blue_noise_r8.cache_clear()
        self.addCleanup(engine.blue_noise_r8.cache_clear)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'assets').mkdir()
            (root / 'assets/blue-noise-r8.bin').write_bytes(b'bad')
            with patch.object(engine, '__file__', str(root / 'asciiwall.py')), self.assertRaises(ValueError):
                engine.blue_noise_r8()

    def test_live_read(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {'XDG_CONFIG_HOME': tmp}):
            path = Path(engine.live_conf_path())
            self.assertEqual(engine.read_live_pairs(), [])
            path.parent.mkdir()
            path.write_text('# comment\neffect=zine\ninvalid\nfont-size=12\nword=a=b\n')
            self.assertEqual(engine.read_live_pairs(), [('effect', 'topographic'), ('font-size', '12'), ('word', 'a=b')])
            engine.live_set(['reset'])
            self.assertFalse(path.exists())

    def test_instance_lock(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {'XDG_CONFIG_HOME': tmp}):
            with engine.instance_lock():
                with self.assertRaisesRegex(SystemExit, 'already running'):
                    with engine.instance_lock():
                        self.fail('Duplicate lock acquired')
            with engine.instance_lock():
                pass


class AutostartTests(unittest.TestCase):
    def test_lifecycle(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {'XDG_CONFIG_HOME': tmp}), patch.object(autostart.os, 'getuid', return_value=1000):
            self.assertFalse(autostart.enabled())
            autostart.configure(True, ['--effect', 'rain'])
            self.assertTrue(autostart.enabled())
            self.assertIn('"--effect" "rain"', autostart.read_entry())
            autostart.configure(False)
            self.assertFalse(autostart.entry_path().exists())

    def test_foreign_entry(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {'XDG_CONFIG_HOME': tmp}), patch.object(autostart.os, 'getuid', return_value=1000):
            path = autostart.entry_path()
            path.parent.mkdir()
            path.write_text('Name=Other application\n')
            for active in (True, False):
                with self.assertRaises(ValueError):
                    autostart.configure(active)
            self.assertEqual(path.read_text(), 'Name=Other application\n')

    def test_quote(self):
        self.assertEqual(autostart.quote('a%b'), '"a%%b"')
        for value in ('a\nb', 'a\x00b'):
            with self.assertRaises(ValueError):
                autostart.quote(value)


class GamingTests(unittest.TestCase):
    def test_overlap(self):
        geo = SimpleNamespace(x=0, y=0, width=1920, height=1080)
        self.assertTrue(gaming.overlaps(geo, [1900, 0, 100, 100]))
        self.assertFalse(gaming.overlaps(geo, [1920, 0, 100, 100]))
        self.assertFalse(gaming.overlaps(geo, [-100, 0, 100, 100]))

    def test_failure_restores_rendering(self):
        wall = SimpleNamespace(geo=SimpleNamespace(x=0, y=0, width=100, height=100), gaming_paused=False, gaming_limited=False)
        def set_gaming(paused, limited):
            wall.gaming_paused, wall.gaming_limited = paused, limited
        wall.set_gaming = set_gaming
        args = SimpleNamespace(gaming_mode='off', gaming_resume_delay=0)
        bridge = gaming.Gaming(args, [wall], SimpleNamespace())
        bridge.mode = 'all'
        bridge.ready = True
        bridge.rects = [[0, 0, 100, 100]]
        bridge.apply()
        self.assertTrue(wall.gaming_paused)
        with patch.object(gaming.time, 'monotonic', return_value=100):
            bridge.fail('Simulated failure')
        self.assertFalse(wall.gaming_paused)
        self.assertFalse(bridge.ready)
        self.assertEqual(bridge.retry_at, 130)
