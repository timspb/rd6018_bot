import unittest
from datetime import datetime, timedelta, timezone
from runtime.charge.ha_recorder_replay import import_recorder_history, compare_recorder_history

BASE=datetime(2026,11,4,10,0,tzinfo=timezone.utc)
def stamp(s):return (BASE+timedelta(seconds=s)).isoformat()
def history():
    return {
        'regulation_code':[[stamp(0),1.0]],
        'output_state_code_v2':[[stamp(0),1.0],[stamp(180),0.0]],
        'battery_voltage':[[stamp(t),16.6-0.01*t/30] for t in range(0,211,30)],
        'current':[[stamp(t),3.0] for t in range(0,211,30)],
        'temp_ext_v2':[[stamp(t),30.0] for t in range(0,211,30)],
    }
class RecorderReplayTests(unittest.TestCase):
    def test_strict_rejects_stale_mode_as_non_fresh(self):
        data=import_recorder_history(history(),start_iso=stamp(0),end_iso=stamp(210),step_s=30)
        self.assertEqual(data['freshness_policy'],'strict_state_change_age')
        self.assertEqual(len(data['samples']),1)
        self.assertGreater(data['rejected_per_field']['regulation_code'],0)
        self.assertEqual(data['samples'][0]['mode'],'cc')
        self.assertTrue(data['samples'][0]['freshness_admissible'])

    def test_exploratory_retains_provenance_and_marks_staleness(self):
        data=import_recorder_history(history(),start_iso=stamp(0),end_iso=stamp(210),step_s=30,exploratory=True)
        self.assertEqual(data['sample_count'],6)
        self.assertEqual(sum(x['freshness_admissible'] for x in data['samples']),1)
        self.assertTrue(all(x['provenance']=='ha_recorder_state_change_carry_forward' for x in data['samples']))
        report=compare_recorder_history(history(),start_iso=stamp(0),end_iso=stamp(210),exploratory=True)
        self.assertTrue(report['comparison_exploratory_only'])
        self.assertFalse(report['physical_actuation'])
        self.assertEqual(report['comparison']['valid_samples'],6)

    def test_unknown_breaks_samples_no_previous_state_forward_fill(self):
        data=history()
        data['current']=[[stamp(0),3.0],[stamp(60),'unavailable'],[stamp(120),2.0]]
        replay=import_recorder_history(data,start_iso=stamp(0),end_iso=stamp(150),step_s=30,exploratory=True)
        self.assertTrue(all(s['at_s'] not in (60,90) for s in replay['samples']))

    def test_full_updates_allow_contiguous_on_prefix_and_reject_gap(self):
        dataset=history()
        updates={key:[[row[0],row[0],row[1]] for row in values] for key,values in dataset.items()}
        # Full Recorder emits repeated heartbeats for unchanged source registers.
        for key in ('regulation_code','output_state_code_v2'):
            first=updates[key][0]
            updates[key]=[[stamp(t),stamp(t),first[2]] for t in range(0,180,10)]
            if key=='output_state_code_v2':
                updates[key].append([stamp(180),stamp(180),0.0])
        strict=compare_recorder_history(updates,start_iso=stamp(0),end_iso=stamp(210),
                                        detail='full_updates')
        self.assertEqual(strict['sample_count'],6)
        self.assertEqual(strict['freshness_admissible_samples'],6)
        self.assertTrue(strict['comparison_is_HA_recorded_update_evidence'])
        self.assertIsNotNone(strict['comparison'])
        self.assertFalse(strict['hardware_freshness_independently_verified'])
        updates['regulation_code']=updates['regulation_code'][:2]
        gaps=compare_recorder_history(updates,start_iso=stamp(0),end_iso=stamp(210),
                                      detail='full_updates')
        self.assertIsNone(gaps['comparison'])
        self.assertFalse(gaps['comparison_is_HA_recorded_update_evidence'])

    def test_validation_bounded_and_timezone_aware(self):
        with self.assertRaises(ValueError):
            import_recorder_history(history(),start_iso='2026-11-04T10:00:00',end_iso=stamp(60))
        with self.assertRaises(ValueError):
            import_recorder_history(history(),start_iso=stamp(0),end_iso=stamp(60),step_s=0)
        with self.assertRaises(ValueError):
            import_recorder_history(history(),start_iso=stamp(0),end_iso=stamp(60),max_age_s={'secret':30})
        with self.assertRaises(ValueError):
            import_recorder_history(history(),start_iso=stamp(0),end_iso=stamp(60),max_age_s={'regulation_code':float('nan')})
        wrong=history();wrong['current']=[[stamp(30),2.0],[stamp(0),1.0]]
        with self.assertRaises(ValueError):
            import_recorder_history(wrong,start_iso=stamp(0),end_iso=stamp(60))

if __name__=='__main__':unittest.main()
