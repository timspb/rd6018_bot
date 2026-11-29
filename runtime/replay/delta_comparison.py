"""Side-by-side offline *evidence* comparison; no stage transition or OFF authority.

The source must supply explicit CC/CV mode; it is never derived from V/I alone.
"""
from __future__ import annotations

from dataclasses import asdict
from typing import Iterable, Mapping
import math

from runtime.replay.hybrid_delta_trial import HybridDeltaTrial, HybridDeltaTrialRecipe
from signal_analyzer import SignalAnalyzer, SignalSample, SignalEvent


def compare_delta(samples: Iterable[Mapping], *, recipe: HybridDeltaTrialRecipe | None = None) -> dict:
    legacy = SignalAnalyzer()
    hybrid = HybridDeltaTrial(recipe)
    previous_mode = None
    previous_time = None
    events = []
    invalid_count = 0
    for row in samples:
        try:
            mode = str(row['mode']).lower()
            if mode not in ('cc','cv'):
                raise ValueError('explicit regulation mode required')
            t, v, i, temp = (float(row[key]) for key in ('at_s','voltage_v','current_a','temperature_c'))
            if not all(math.isfinite(x) for x in (t,v,i,temp)) or t < 0 or previous_time is not None and t <= previous_time:
                raise ValueError('invalid ordered telemetry')
            if not (0 < v <= 30 and 0 <= i <= 100):
                raise ValueError('out-of-envelope sample')
        except (KeyError, TypeError, ValueError, OverflowError):
            invalid_count += 1
            legacy.reset_stage('replay_invalid')
            hybrid.reset()
            previous_mode = None
            previous_time = None
            continue
        if previous_mode != mode or (previous_time is not None and t-previous_time > hybrid.recipe.max_gap_seconds):
            legacy.reset_stage('replay_'+mode)
        previous_mode, previous_time = mode, t
        original = legacy.observe(SignalSample(t,v,i,temp,is_cc=mode=='cc',is_cv=mode=='cv'))
        candidate = hybrid.observe(t,mode,v,i,temp)
        events.append({
            'at_s': t, 'mode': mode,
            'old_evidence': SignalEvent.END_OF_CHARGE_LIKELY in original.events,
            'd175_status': candidate.status,
            'd175_candidate': candidate.status == 'candidate',
            'd175_eligible_to_stop': candidate.eligible_to_stop,
        })
    return {
        'schema_version': 1, 'synthetic_or_historical_input': True,
        'comparison_only': True, 'physical_actuation': False,
        'valid_samples': len(events), 'invalid_samples': invalid_count,
        'first_old_evidence_at_s': next((e['at_s'] for e in events if e['old_evidence']),None),
        'first_d175_candidate_at_s': next((e['at_s'] for e in events if e['d175_candidate']),None),
        'events': events,
    }
