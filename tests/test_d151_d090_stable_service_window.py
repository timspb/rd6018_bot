import unittest
from pathlib import Path
from unittest.mock import patch
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'tools'))
from node104_d090_transaction import SystemdService


class D151ServiceStabilityTests(unittest.TestCase):
    def _run_probe(self, journal, *, started='Tue 2026-11-03 17:29:58 UTC', nrestarts='0'):
        svc = object.__new__(SystemdService)
        svc.pinned = type('Pinned', (), {'source_sha':'new', 'old_source_sha':'old'})()
        seen = []
        def fake_run(*args):
            seen.append(args)
            if args[:2] == ('systemctl','show'):
                if 'NRestarts' in args: return nrestarts
                if 'ActiveEnterTimestamp' in args: return started
                raise AssertionError(args)
            if args[0] == 'journalctl': return journal
            raise AssertionError(args)
        with patch.object(svc, '_run', side_effect=fake_run), \
             patch.object(svc, 'active', return_value=True), \
             patch.object(svc, 'main_pid', return_value=200637), \
             patch('node104_d090_transaction.Path.iterdir', return_value=[Path('/proc/200637')]), \
             patch('node104_d090_transaction.Path.read_bytes', return_value=b'/opt/services/rd6018-bot/app/bot.py\x00'):
            value=svc._stable_process('new')
        return value,seen

    def test_delayed_valid_polling_checked_since_active_start(self):
        value,calls=self._run_probe('[17:30:43] INFO: aiogram.dispatcher - Run polling for bot')
        self.assertTrue(value)
        self.assertTrue(any(x[0]=='journalctl' and x[x.index('--since')+1]=='Tue 2026-11-03 17:29:58 UTC' for x in calls))
        self.assertFalse(any('-30 seconds' in x for x in calls))

    def test_missing_polling_still_rejected(self):
        self.assertFalse(self._run_probe('Managed startup authority ready')[0])

    def test_startup_exception_still_rejected(self):
        self.assertFalse(self._run_probe('Start polling\nTraceback (most recent call last)')[0])

    def test_restart_count_still_rejected(self):
        self.assertFalse(self._run_probe('Start polling',nrestarts='1')[0])

    def test_missing_systemd_invocation_time_rejected(self):
        self.assertFalse(self._run_probe('Start polling',started='n/a')[0])


if __name__ == '__main__':
    unittest.main()
