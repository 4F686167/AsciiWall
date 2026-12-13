"""Offline tests for release checks and update safeguards."""
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import asciiwall_updates as updates


class UpdateTests(unittest.TestCase):
    def test_version_order(self):
        tags = ['v1.0.0-alpha', 'v1.0.0-beta', 'v1.0.0-rc', 'v1.0.0', 'v1.0.1']
        self.assertEqual(sorted(tags, key=updates.key), tags)
        self.assertIsNone(updates.key('main'))

    def test_urls(self):
        updates.validate_api_url(updates.API)
        for url in ('http://api.github.com', 'https://api.github.com.example.org', 'https://api.github.com@evil.example'):
            with self.subTest(url=url), self.assertRaises(RuntimeError):
                updates.validate_api_url(url)

    def check_payload(self, payload, pre=True, url=None):
        response = io.BytesIO(payload)
        response.geturl = lambda: url or updates.API
        opener = MagicMock()
        opener.open.return_value = response
        with patch.object(updates, 'build_opener', return_value=opener), patch.object(updates, 'VERSION', 'v1.0.0'):
            return updates.check(pre)

    def test_release_filter(self):
        releases = [{'tag_name': 'v1.1.0'}, {'tag_name': 'v1.2.0-alpha', 'prerelease': True}, {'tag_name': 'v9.0.0', 'draft': True}]
        payload = json.dumps(releases).encode()
        self.assertEqual(self.check_payload(payload)['tag_name'], 'v1.2.0-alpha')
        self.assertEqual(self.check_payload(payload, False)['tag_name'], 'v1.1.0')
        self.assertIsNone(self.check_payload(b'[]'))

    def test_invalid_response(self):
        for payload, error in [(b'{}', TypeError), (b'bad', ValueError), (b'x' * 4000001, RuntimeError)]:
            with self.subTest(error=error), self.assertRaises(error):
                self.check_payload(payload)
        with self.assertRaises(RuntimeError):
            self.check_payload(b'[]', url='https://evil.example')

    def test_preferences(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(updates, 'CONFIG', Path(tmp) / 'updates.json'):
            self.assertTrue(updates.preferences()['auto'])
            data = {'auto': False, 'pre': False, 'skip': 'v1.0.0', 'last': 'test'}
            updates.save(data)
            self.assertEqual(updates.preferences(), data)
            updates.CONFIG.write_text('invalid')
            self.assertTrue(updates.preferences()['auto'])

    def test_eligibility(self):
        valid = [str(updates.ROOT), 'main', '', updates.REPO]
        with patch.object(updates, 'git', side_effect=valid):
            updates.eligible()
        for index, value in enumerate(['/other', 'development', ' M file', 'https://evil.example']):
            args = valid.copy()
            args[index] = value
            with patch.object(updates, 'git', side_effect=args), self.assertRaises(RuntimeError):
                updates.eligible()

    def test_rollback_on_registration_failure(self):
        old, target = 'a' * 40, 'b' * 40
        tag = 'v9.0.0'
        def git(*args):
            if args == ('rev-parse', 'HEAD'):
                return target if merged[0] else old
            if args == ('rev-parse', 'FETCH_HEAD^{commit}'):
                return target
            if args[0] == 'show':
                return tag if args[1].endswith(':VERSION') else 'pass'
            if args[:2] == ('cat-file', '-s'):
                return '16384'
            if args[0] == 'merge':
                merged[0] = True
            if args[:2] == ('reset', '--keep'):
                merged[0] = False
            return ''
        merged = [False]
        with patch.object(updates, 'eligible'), patch.object(updates, 'git', side_effect=git) as command, patch.object(updates.subprocess, 'run', side_effect=RuntimeError('registration failed')), patch.object(updates, 'register') as register:
            with self.assertRaisesRegex(RuntimeError, 'registration failed'):
                updates.install(tag)
            command.assert_any_call('reset', '--keep', old)
            register.assert_called_once_with()
            self.assertFalse(merged[0])
