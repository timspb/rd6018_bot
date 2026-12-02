import unittest
from research_events import ResearchScope,project,transitions
SCOPE=ResearchScope.parse(dict(epoch="test-epoch",start_utc="2026-12-02T00:00:00Z",voltage_min=1.5,voltage_max=3.0,window_s=3600,slope_limit=.03,spread_limit=.03))
def report(row=1,at=100,plateau="TRENDING",trailing=0):
    return dict(epoch=SCOPE.epoch,truncated=False,latest=dict(row_id=row,at=at,voltage_v=2.4,current_a=0.0 if trailing else 1.2),
        summary=dict(samples=100,qin_ah=12,source_win_wh=28,q_coverage_s=3600),
        plateau=dict(status=plateau),trailing_count=trailing)
class ResearchEvents(unittest.TestCase):
    def test_initial_discovery(self):
        state,events=transitions({},project(SCOPE,report(),100))
        self.assertEqual(events,[])
        self.assertEqual(state["state"],"charge_observed")
    def test_plateau_once(self):
        a,_=transitions({},project(SCOPE,report(),100))
        b,events=transitions(a,project(SCOPE,report(2,130,"PERSISTENT_CANDIDATE"),130))
        self.assertEqual([x[0] for x in events],["research.plateau_candidate"])
        c,events=transitions(b,project(SCOPE,report(3,160,"PERSISTENT_CANDIDATE"),160))
        self.assertEqual(events,[])
    def test_cessation_not_off(self):
        a,_=transitions({},project(SCOPE,report(),100))
        b,events=transitions(a,project(SCOPE,report(2,130,trailing=1),130))
        self.assertEqual([x[0] for x in events],["research.charge_signal_ceased"])
        self.assertNotIn("output_state",events[0][2])
    def test_gap_breaks_transition(self):
        a,_=transitions({},project(SCOPE,report(),100))
        b,events=transitions(a,project(SCOPE,report(),300))
        self.assertEqual(b["state"],"unknown")
        self.assertEqual(events,[])
        c,events=transitions(b,project(SCOPE,report(2,330,trailing=1),330))
        self.assertEqual(events,[])
    def test_repeat_poll(self):
        p=project(SCOPE,report(),100)
        a,_=transitions({},p)
        self.assertEqual(transitions(a,p),(a,[]))
    def test_missing_current_is_unknown_not_cessation(self):
        a,_=transitions({},project(SCOPE,report(),100))
        r=report(2,130,trailing=1)
        r["latest"]["current_a"]=None
        b,events=transitions(a,project(SCOPE,r,130))
        self.assertEqual(b["state"],"unknown")
        self.assertEqual(events,[])
    def test_out_of_scope_voltage_is_unknown(self):
        r=report(2,130,trailing=1)
        r["latest"]["voltage_v"]=0.0
        self.assertEqual(project(SCOPE,r,130)["research_state"],"unknown")
    def test_bad_scope(self):
        with self.assertRaises(ValueError):
            ResearchScope.parse(dict(epoch="test-epoch",start_utc="2026-12-02T00:00:00Z",voltage_min=1.5,voltage_max=3.0,window_s=10,slope_limit=.03,spread_limit=.03))
if __name__=="__main__":unittest.main()
