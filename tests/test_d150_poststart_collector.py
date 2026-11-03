import hashlib
import tempfile
import unittest
from pathlib import Path
from tools import d150_poststart_collector as mod


class D150Tests(unittest.TestCase):
    def test_source_pin_is_exact_fixed_collector(self):
        source = Path(__file__).resolve().parents[1] / 'tools/node104_d091_physical_proof_collector.py'
        self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(), mod.D138_SHA256)

    def test_install_keeps_previous_artifact_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            old = root/'d147-proof/node104_d091_physical_proof_collector.py'
            old.parent.mkdir(mode=0o700)
            old.write_bytes(b'original')
            old.chmod(0o400)
            src = root/'new-observer.py'
            src.write_bytes((Path(__file__).resolve().parents[1]/'tools/node104_d091_physical_proof_collector.py').read_bytes())
            dest = root/'d147-proof/d150_poststart_d091_collector.py'
            digest = hashlib.sha256(old.read_bytes()).hexdigest()
            original = mod.D147_SHA256
            mod.D147_SHA256 = digest
            try:
                result=mod.install(source=src, dest=dest, old_pin=old, host_check=lambda: None)
                self.assertEqual(result['sha256'], mod.D138_SHA256)
                self.assertEqual(mod.install(source=src, dest=dest, old_pin=old, host_check=lambda: None)['sha256'], mod.D138_SHA256)
                self.assertEqual(old.read_bytes(), b'original')
                self.assertEqual(dest.stat().st_mode & 0o777, 0o400)
            finally:
                mod.D147_SHA256 = original

    def test_reject_unreviewed_source_without_install(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            old=root/'d147-proof/node104_d091_physical_proof_collector.py'
            old.parent.mkdir(mode=0o700)
            old.write_bytes(b'original')
            old.chmod(0o400)
            src=root/'bad.py'; src.write_bytes(b'unreviewed')
            dest=root/'d147-proof/d150_poststart_d091_collector.py'
            original=mod.D147_SHA256
            mod.D147_SHA256=hashlib.sha256(old.read_bytes()).hexdigest()
            try:
                with self.assertRaises(mod.RecoveryCollectorError):
                    mod.install(source=src, dest=dest, old_pin=old, host_check=lambda: None)
                self.assertFalse(dest.exists())
            finally:
                mod.D147_SHA256=original
