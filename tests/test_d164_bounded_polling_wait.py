import unittest
from tools.d144_owner_binding import await_candidate_polling

class Clock:
    def __init__(self): self.now=0
    def clock(self): return self.now
    def sleep(self,s): self.now+=s

class Service:
    def __init__(self,clock,ready_at=60,fail_at=None,fail_kind=None):
        self.clock=clock; self.ready_at=ready_at
        self.fail_at=fail_at; self.fail_kind=fail_kind
        self.calls=0
    def active(self):
        return not (self.fail_kind=="stopped" and self.clock.now>=self.fail_at)
    def main_pid(self):
        return 12 if not (self.fail_kind=="pid" and self.clock.now>=self.fail_at) else 13
    def _run(self,*args):
        return "1" if (self.fail_kind=="restart" and self.clock.now>=self.fail_at) else "0"
    def _stable_process(self,sha):
        self.calls+=1
        return self.clock.now>=self.ready_at

class D164BoundedPollingWait(unittest.TestCase):
    def check(self,service,clock,timeout=150,poll=3):
        return await_candidate_polling(service,"a"*40,timeout_s=timeout,poll_s=poll,
                                       clock=clock.clock,sleep=clock.sleep)
    def test_delayed_telegram_polling_accepted(self):
        c=Clock();s=Service(c,ready_at=69)
        self.assertTrue(self.check(s,c));self.assertEqual(c.now,69)
        self.assertGreater(s.calls,1)
    def test_missing_polling_times_out(self):
        c=Clock();s=Service(c,ready_at=999)
        self.assertFalse(self.check(s,c,timeout=12));self.assertEqual(c.now,12)
    def test_immediately_ready_never_sleeps(self):
        c=Clock();s=Service(c,ready_at=0)
        self.assertTrue(self.check(s,c));self.assertEqual(c.now,0)
    def test_pid_change_fails_without_false_success(self):
        c=Clock();s=Service(c,ready_at=69,fail_at=9,fail_kind="pid")
        self.assertFalse(self.check(s,c));self.assertEqual(c.now,9)
    def test_restart_fails_without_false_success(self):
        c=Clock();s=Service(c,ready_at=69,fail_at=6,fail_kind="restart")
        self.assertFalse(self.check(s,c));self.assertEqual(c.now,6)
    def test_service_stop_fails(self):
        c=Clock();s=Service(c,ready_at=69,fail_at=6,fail_kind="stopped")
        self.assertFalse(self.check(s,c));self.assertEqual(c.now,6)
    def test_invalid_wait_options_refuse(self):
        c=Clock();s=Service(c)
        self.assertFalse(self.check(s,c,timeout=-1))
        self.assertFalse(self.check(s,c,poll=0))
