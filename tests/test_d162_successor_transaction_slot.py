"""Successor release reuses the existing transition engine without replaying D144."""
import json
import tempfile
import unittest
from pathlib import Path

from tools.node104_d090_transaction import digest, inventory
from tools.d144_state_preserving_transition import OwnerTransition, TransitionError


class FakeService:
    def __init__(self): self.running=True; self.stops=0
    def active(self): return self.running
    def main_pid(self): return 101 if self.running else 0
    def stop(self): self.running=False; self.stops+=1
    def start(self): self.running=True
    def stable(self): return self.running


class D162SlotTests(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root=Path(d.name)
        for x in ("app","venv","state","candidate/app","candidate/venv"):
            (self.root/x).mkdir(parents=True)
        for x,value in (("app/v","old"),("venv/v","old"),
                        ("candidate/app/v","release-one"),("candidate/venv/v","release-one"),
                        ("state/charge.json","RETIRED"),
                        ("D090_TRANSACTION.json",'{"phase":"STARTED"}')):
            (self.root/x).write_text(value)
        self.service=FakeService()

    def transaction(self,slot,candidate,src):
        return OwnerTransition(
            self.root,self.service,candidate=candidate,evidence=lambda **kw: None,
            expected_before={x:inventory(self.root/x) for x in ("app","venv")},
            expected_candidate={x:inventory(candidate/x) for x in ("app","venv")},
            legacy_journal_sha256=digest(self.root/"D090_TRANSACTION.json"),
            candidate_stable=self.service.stable,restored_stable=self.service.stable,
            release_identity={"schema":"D144_RELEASE_IDENTITY_V1",
                              "source_sha":src,"candidate_identity_sha256":"a"*64},
            transaction_slot=slot)

    def installed_first(self):
        old=self.transaction("d144",self.root/"candidate","1"*40)
        self.assertEqual(old.run()["phase"],"COMMITTED")
        return {x:(self.root/x).read_bytes() for x in (
            "D090_TRANSACTION.json","D144_TRANSACTION.json","D144_INSTALLED_RELEASE.json")}

    def new_candidate(self):
        target=self.root/"second"
        for x in ("app","venv"):
            (target/x).mkdir(parents=True)
            (target/x/"v").write_text("release-two")
        return target

    def test_successor_keeps_legacy_and_committed_d144_unchanged(self):
        earlier=self.installed_first()
        successor=self.transaction("d162",self.new_candidate(),"2"*40)
        self.assertEqual(successor.run()["phase"],"COMMITTED")
        self.assertEqual((self.root/"app/v").read_text(),"release-two")
        self.assertEqual((self.root/"state/charge.json").read_text(),"RETIRED")
        self.assertTrue((self.root/"d144-backup").is_dir())
        self.assertTrue((self.root/"d162-backup").is_dir())
        self.assertTrue((self.root/"d144-old-app").is_dir())
        self.assertTrue((self.root/"d162-old-app").is_dir())
        self.assertEqual(json.loads((self.root/"D162_TRANSACTION.json").read_text())["phase"],"COMMITTED")
        for name,content in earlier.items():
            self.assertEqual((self.root/name).read_bytes(),content)

    def test_multiple_successors_keep_historical_d090_and_committed_owners(self):
        """D166 -> next slot uses the same owner; older ledgers are immutable."""
        self.installed_first()
        preserved = {"D090_TRANSACTION.json": (self.root / "D090_TRANSACTION.json").read_bytes()}
        previous = self.root / "candidate"
        for slot, source in (("d162", "2" * 40), ("d166", "3" * 40), ("d187", "4" * 40)):
            new = self.root / ("release-" + slot)
            for name in ("app", "venv"):
                (new / name).mkdir(parents=True)
                (new / name / "v").write_text(slot, encoding="utf-8")
            result = self.transaction(slot, new, source).run()
            self.assertEqual(result["phase"], "COMMITTED")
            self.assertEqual((self.root / "app/v").read_text(), slot)
            self.assertEqual((self.root / "state/charge.json").read_text(), "RETIRED")
            for filename, original in preserved.items():
                self.assertEqual((self.root / filename).read_bytes(), original)
            preserved[slot.upper() + "_TRANSACTION.json"] = (
                self.root / (slot.upper() + "_TRANSACTION.json")
            ).read_bytes()
            preserved[slot.upper() + "_INSTALLED_RELEASE.json"] = (
                self.root / (slot.upper() + "_INSTALLED_RELEASE.json")
            ).read_bytes()
        self.assertEqual(self.service.stops, 4)
    def test_replaying_committed_slot_refuses_before_stop(self):
        self.installed_first()
        candidate=self.new_candidate()
        successor=self.transaction("d162",candidate,"2"*40)
        successor.run()
        stops=self.service.stops
        next_candidate=self.root/"third"
        for x in ("app","venv"):
            (next_candidate/x).mkdir(parents=True)
            (next_candidate/x/"v").write_text("third")
        with self.assertRaises(TransitionError):
            self.transaction("d162",next_candidate,"3"*40).run()
        self.assertEqual(self.service.stops,stops)

    def test_successor_failure_recovers_only_successor_state(self):
        old=self.installed_first()
        successor=self.transaction("d162",self.new_candidate(),"2"*40)
        successor.failpoint=lambda phase: (_ for _ in ()).throw(RuntimeError("crash")) if phase=="STARTED" else None
        with self.assertRaisesRegex(RuntimeError,"crash"):
            successor.run()
        # Recovery must use original recorded preimage, not current live state.
        successor.failpoint=lambda _: None
        self.assertEqual(successor.recover()["phase"],"RESTORED")
        self.assertEqual((self.root/"app/v").read_text(),"release-one")
        self.assertEqual((self.root/"state/charge.json").read_text(),"RETIRED")
        for name,content in old.items():
            self.assertEqual((self.root/name).read_bytes(),content)

    def test_invalid_slot_rejected_without_service_change(self):
        candidate=self.root/"candidate"
        for bad in ("../d162","d144/backup","d1","d162-extra","D162"):
            with self.subTest(bad=bad):
                with self.assertRaises(TransitionError):
                    self.transaction(bad,candidate,"2"*40)
        self.assertEqual(self.service.stops,0)
