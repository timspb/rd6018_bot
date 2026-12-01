"""D18/D13 source-only discharge STOP and qualified integration acceptance.

All values are invented fake fixtures, not settings for a real battery, BW600,
XH-CDC-MK or ESP. No device I/O or runtime composition is invoked.
"""
from dataclasses import replace
from itertools import product
from math import isclose
import unittest

from runtime.discharge.stop_policy import (
    Limits, Exposure, Facts, Decision, Reason, Result,
    decide, finalize, may_enable_next,
)
from runtime.discharge.program import DischargeProgram, DischargeRegulation, ReviewedProgram
from runtime.discharge.samples import QualifiedLoadSample
from runtime.discharge.offline_monitor import (
    DischargeAttempt, observe_discharge, finalize_observed_discharge,
)


def limits(**changes):
    return replace(Limits(
        wall_s=100., active_s=95., ah=2., wh=28.,
        i_upper=6., p_upper=80., stop_latency_s=3.,
    ), **changes)


def program(mode=DischargeProgram.CAPACITY, **changes):
    opts = dict(
        battery_id="synthetic:70Ah", program_reference="offline:reviewed",
        method_reference="method:fake", mode=mode,
        regulation=DischargeRegulation.CC, target_setpoint=3., cutoff_v=10.8,
        upper_v=15., max_sample_gap_s=12.,
        battery_temperature_upper_c=45.,
        load_temperature_upper_c=80., limits=limits(),
        cc_current_tolerance_a=.1,  # Only the synthetic reviewed CC method
        max_preparation_age_s=300.,  # Synthetic test protocol ONLY
    )
    if mode is DischargeProgram.PARTIAL:
        opts["target_observed_ah"] = .012
    if mode is DischargeProgram.LOAD_TEST:
        opts["target_active_s"] = 15.
    opts.update(changes)
    if opts["regulation"] is not DischargeRegulation.CC:
        opts["cc_current_tolerance_a"] = None
    return ReviewedProgram(**opts)


def sample(t=0., v=12.6, i=3., *, seq=None, **changes):
    return replace(QualifiedLoadSample(
        monotonic_s=t, voltage_v=v, current_a=i,
        battery_temperature_c=25., load_temperature_c=40.,
        epoch="device:epoch1",
        sequence=int(t) if seq is None else seq,
        source_reference="four_wire:qualified",
        regulation=DischargeRegulation.CC,
        fresh_proven=True, measurement_qualified=True,
        load_on_proven=True, rd_off_proven=True,
        charge_path_isolated_proven=True, no_backfeed_proven=True,
        battery_kelvin_proven=True,
        local_cutoff_readback_ok=True,
        local_cutoff_enforced_proven=True, setpoint_readback_ok=True,
        interlock_proven=True,
        contact_safe=True,
    ), **changes)


def begin(prog=None):
    return DischargeAttempt("offline:attempt1", prog or program(), 0.)


def advance(attempt, *samples):
    last = None
    for obs in samples:
        last = observe_discharge(attempt, obs)
        attempt = last.attempt
    return last


class DischargeStopReferenceTests(unittest.TestCase):
    def setUp(self):
        self.l = limits()
        self.e = Exposure(20, 20, .015, .20, True)

    def test_all_stop_causes_and_priority(self):
        self.assertIs(decide(self.l, self.e, Facts()).reason, Reason.CONTINUE)
        for facts, reason in (
            (Facts(unsafe=True), Reason.SAFETY),
            (Facts(unsafe=None), Reason.DATA),
            (Facts(required_valid=False), Reason.DATA),
            (Facts(restored=True), Reason.DATA),
            (Facts(early_protect=True), Reason.EARLY),
            (Facts(mode="UNKNOWN"), Reason.INVALID),
            (Facts(cancel=True), Reason.CANCEL),
            (Facts(mode="CAPACITY", endpoint=True), Reason.ENDPOINT),
            (Facts(mode="PARTIAL", dose_complete=True), Reason.COMPLETE),
            (Facts(mode="LOAD_TEST", dose_complete=True), Reason.COMPLETE),
            (Facts(mode="CAPACITY", dose_complete=True), Reason.CONTINUE),
        ):
            with self.subTest(facts=facts):
                decision = decide(self.l, self.e, facts)
                self.assertEqual(decision.reason, reason)
                self.assertEqual(decision.request_off, reason is not Reason.CONTINUE)
        self.assertEqual(
            decide(self.l, Exposure(20, 20, .2, 5, True),
                   Facts(unsafe=True, required_valid=False)).reason,
            Reason.SAFETY,
        )

    def test_no_full_protocol_from_elapsed_time_or_imin_or_knee(self):
        for f in (Facts(knee_candidate=True), Facts(dose_complete=True),
                  Facts(mode="CAPACITY", endpoint=False)):
            self.assertIs(decide(self.l, self.e, f).reason, Reason.CONTINUE)

    def test_budget_reserve_and_actual_limit_override_capacity_endpoint(self):
        l = limits(wall_s=25, active_s=22, stop_latency_s=5)
        e = Exposure(17, 17, .01, .10, True)
        self.assertIs(decide(l, e, Facts()).reason, Reason.LIMIT)
        boundary = Exposure(22, 22, .012, .2, True)
        self.assertIs(decide(l, boundary, Facts(endpoint=True)).reason, Reason.LIMIT)
        self.assertIs(decide(l, boundary, Facts(
            endpoint=True, endpoint_before_limit=True)).result,
            Result.CANDIDATE)
        self.assertIs(decide(l, Exposure(10, 10, .01, .1, True),
                             Facts(endpoint=True, protocol_valid=False)).reason,
                      Reason.INVALID)

    def test_upper_exposure_uses_possible_on_not_integrated_only(self):
        l = limits(active_s=100, wall_s=100, ah=.02,
                   wh=.25, i_upper=6., p_upper=80., stop_latency_s=3.)
        e = Exposure(12, 12, 0., 0., True)
        self.assertIs(decide(l, e, Facts()).reason, Reason.LIMIT)
        self.assertIs(decide(self.l, Exposure(20, 20, .50, 30, True),
                             Facts()).reason, Reason.DATA)
        self.assertIs(decide(self.l, Exposure(20, 22, 0., 0., True),
                             Facts()).reason, Reason.DATA)

    def test_off_receipt_never_equals_physical_off(self):
        d = decide(self.l, self.e, Facts(endpoint=True))
        self.assertIs(d.result, Result.CANDIDATE)
        for actual, coverage, bounds in product((False, True), repeat=3):
            kind = finalize(d, off_proven=actual, coverage_valid=coverage,
                            post_stop_bounds_proven=bounds)
            expected = (Result.PENDING if not actual
                        else Result.FULL if coverage and bounds else Result.INVALID)
            self.assertIs(kind, expected)
        self.assertIs(finalize(Decision(Reason.CONTINUE, Result.PENDING, False),
                              off_proven=True, coverage_valid=True,
                              post_stop_bounds_proven=True), Result.PENDING)

    def test_stopped_is_monotone_and_no_automatic_next_enable(self):
        latched = decide(self.l, self.e, Facts(cancel=True))
        self.assertIs(decide(self.l, self.e, Facts(), latched=latched), latched)
        self.assertFalse(may_enable_next(
            terminal=True, off_proven=True, rd_off_proven=False,
            bw_off_proven=True, new_admission=True))
        for bits in product((False, True), repeat=5):
            names = ("terminal", "off_proven", "rd_off_proven",
                     "bw_off_proven", "new_admission")
            self.assertEqual(may_enable_next(**dict(zip(names, bits))),
                             all(bits))

    def test_limits_reject_missing_or_nonfinite_or_bool(self):
        for value in (0, -1, float("nan"), float("inf"), True):
            with self.subTest(value=value), self.assertRaises(ValueError):
                limits(stop_latency_s=value)

    def test_priority_matrix_256_combinations(self):
        reasons = set()
        for unsafe, invalid, early, end, dose, protocol, cancel, limit in product(
                (False, True), repeat=8):
            ex = Exposure(99, 99, .05, 1, True) if limit else self.e
            f = Facts("PARTIAL", unsafe, not invalid, early, end,
                      dose, protocol, False, cancel)
            d = decide(self.l, ex, f)
            reasons.add(d.reason)
            if unsafe:
                self.assertIs(d.reason, Reason.SAFETY)
            elif invalid:
                self.assertIs(d.reason, Reason.DATA)
            elif early:
                self.assertIs(d.reason, Reason.EARLY)
            if d.reason is not Reason.CONTINUE:
                self.assertTrue(d.request_off)
        self.assertEqual(reasons, set(Reason))


class ResidualUnknownSocTests(unittest.TestCase):
    def test_unknown_soc_diagnostic_ah_is_not_full_capacity(self):
        from runtime.discharge.capacity_evidence import (
            reviewed_discharge_capacity,CapacityEvidenceStatus)
        from tests.test_d18_capacity_functional_evidence import review
        residual=program(DischargeProgram.RESIDUAL_CHARGE)
        tick=advance(begin(residual),sample(0,12.6,3),
                     sample(10,12.0,3),sample(20,10.8,3))
        self.assertIs(tick.decision.reason,Reason.ENDPOINT)
        self.assertIs(tick.decision.result,Result.PARTIAL)
        self.assertIs(finalize_observed_discharge(
            tick,independent_physical_load_off=True,
            total_exposure_until_physical_off_bounded=True,
            full_protocol_coverage_verified=True),Result.PARTIAL)
        q=reviewed_discharge_capacity(tick,review(tick))
        self.assertIs(q.status,CapacityEvidenceStatus.NOT_CAPACITY)
        self.assertIsNone(q.measurement)
        self.assertGreater(tick.attempt.observed_ah,0)

    def test_residual_requires_reviewed_cc_no_dose_target_and_real_cutoff(self):
        p=program(DischargeProgram.RESIDUAL_CHARGE)
        self.assertIs(p.regulation,DischargeRegulation.CC)
        with self.assertRaises(ValueError):
            program(DischargeProgram.RESIDUAL_CHARGE,
                    regulation=DischargeRegulation.CP)
        with self.assertRaises(ValueError):
            program(DischargeProgram.RESIDUAL_CHARGE,
                    target_observed_ah=.3)


class DischargeSampleMonitorTests(unittest.TestCase):
    def test_capacity_cc_trapezoid_ah_and_exact_linear_power_integral(self):
        # Deliberately broad SYNTHETIC reviewed mathematical tolerance;
        # never a real battery or BW600 metrology specification.
        p = program(cc_current_tolerance_a=1.1)
        t0 = observe_discharge(begin(p), sample(0, 12, 2))
        self.assertIs(t0.decision.reason, Reason.CONTINUE)
        t1 = observe_discharge(t0.attempt, sample(10, 14, 4))
        self.assertAlmostEqual(t1.observed_delta_ah, 30 / 3600)
        self.assertAlmostEqual(t1.observed_delta_wh, 39.3333333333 * 10 / 3600)
        self.assertEqual(t1.attempt.sample_count, 2)
        self.assertIs(t1.decision.reason, Reason.CONTINUE)
        self.assertFalse(t1.metadata()["off_proven"])
        self.assertFalse(t1.metadata()["actuator_authority"])

    def test_measured_cc_setpoint_deviation_stops_before_capacity_integration(self):
        for changed in (
            dict(cc_current_tolerance_a=None),
            dict(cc_current_tolerance_a=0.),
            dict(cc_current_tolerance_a=3.),
        ):
            with self.subTest(changed=changed):
                if changed["cc_current_tolerance_a"] is None:
                    p=program(**changed)
                    stop=observe_discharge(begin(p),sample())
                    self.assertIs(stop.decision.reason,Reason.INVALID)
                else:
                    with self.assertRaises(ValueError):
                        program(**changed)
        # Readback and upstream boolean all claim OK, but actual current
        # disagrees with the reviewed method at load start.
        rejected=observe_discharge(begin(),sample(0,12.6,2.7))
        self.assertIs(rejected.decision.reason,Reason.INVALID)
        self.assertEqual(rejected.attempt.sample_count,0)
        self.assertEqual(rejected.attempt.observed_ah,0.)
        # Transient excursions after a qualified start are also invalid;
        # averaging +/- deviations would hide an incorrect CC regime.
        first=observe_discharge(begin(),sample(0,12.6,3.04))
        self.assertIs(first.decision.reason,Reason.CONTINUE)
        second=observe_discharge(first.attempt,sample(10,12.2,2.94))
        self.assertIs(second.decision.reason,Reason.CONTINUE)
        self.assertGreater(second.attempt.observed_ah,0.)
        excursion=observe_discharge(second.attempt,sample(20,12.,3.2))
        self.assertIs(excursion.decision.reason,Reason.INVALID)
        self.assertEqual(excursion.attempt.observed_ah,second.attempt.observed_ah)
        self.assertFalse(excursion.attempt.qualified_coverage)

    def test_approved_cutoff_is_candidate_and_requires_independent_physical_off(self):
        t = advance(begin(), sample(0), sample(10, 12.2), sample(20, 10.8))
        self.assertIs(t.decision.reason, Reason.ENDPOINT)
        self.assertIs(t.decision.result, Result.CANDIDATE)
        self.assertTrue(t.decision.request_off)
        self.assertIs(finalize_observed_discharge(
            t, independent_physical_load_off=False,
            total_exposure_until_physical_off_bounded=True,
            full_protocol_coverage_verified=True), Result.PENDING)
        self.assertIs(finalize_observed_discharge(
            t, independent_physical_load_off=True,
            total_exposure_until_physical_off_bounded=False,
            full_protocol_coverage_verified=True), Result.INVALID)
        self.assertIs(finalize_observed_discharge(
            t, independent_physical_load_off=True,
            total_exposure_until_physical_off_bounded=True,
            full_protocol_coverage_verified=True), Result.FULL)

    def test_invalid_gap_is_stopped_and_never_interpolated(self):
        t = advance(begin(), sample(0), sample(10))
        bad = observe_discharge(t.attempt, sample(30))
        self.assertIs(bad.decision.reason, Reason.DATA)
        self.assertTrue(bad.decision.request_off)
        self.assertEqual(bad.observed_delta_ah, 0.)
        self.assertEqual(bad.attempt.observed_ah, t.attempt.observed_ah)
        self.assertFalse(bad.attempt.qualified_coverage)
        self.assertIs(finalize_observed_discharge(
            bad, independent_physical_load_off=True,
            total_exposure_until_physical_off_bounded=True,
            full_protocol_coverage_verified=True), Result.INVALID)

    def test_late_first_sample_does_not_allow_unobserved_capacity(self):
        t = observe_discharge(begin(), sample(2, 12.6))
        self.assertIs(t.decision.reason, Reason.DATA)
        self.assertEqual(t.attempt.observed_ah, 0.)
        self.assertTrue(t.decision.request_off)

    def test_invalid_epoch_sequence_source_and_new_mode_all_stop(self):
        start = observe_discharge(begin(), sample(0))
        for changes in (
            {"epoch": "new"},
            {"sequence": 0},
            {"sequence": -1},
            {"source_reference": "another_sensor"},
            {"monotonic_s": 0.},
            {"fresh_proven": False},
            {"measurement_qualified": False},
            {"load_on_proven": False},
            {"local_cutoff_readback_ok": False},
            {"local_cutoff_enforced_proven": False},
            {"setpoint_readback_ok": False},
            {"battery_kelvin_proven": False},
            {"voltage_v": float("nan")},
            {"current_a": -3.},
            {"current_a": 0.},
        ):
            with self.subTest(changes=changes):
                t = observe_discharge(start.attempt, sample(10, **changes))
                self.assertIs(t.decision.reason, Reason.DATA)
                self.assertTrue(t.decision.request_off)
                self.assertEqual(t.observed_delta_ah, 0.)

    def test_rd_on_contact_fault_overcurrent_power_and_thermal_have_priority(self):
        start = observe_discharge(begin(), sample(0))
        for changes in (
            {"rd_off_proven": False},
            {"charge_path_isolated_proven": False},
            {"no_backfeed_proven": False},
            {"interlock_proven": False},
            {"contact_safe": False},
            {"current_a": 7.},
            {"load_temperature_c": 90.},
            {"battery_temperature_c": 50.},
            {"voltage_v": 16.},
        ):
            with self.subTest(changes=changes):
                t = observe_discharge(start.attempt, sample(10, **changes))
                self.assertIs(t.decision.reason, Reason.SAFETY)
                self.assertTrue(t.decision.request_off)
                self.assertEqual(t.observed_delta_ah, 0.)

    def test_missing_sample_is_stop_not_a_zero_current_interval(self):
        t = observe_discharge(begin(), None)
        self.assertIs(t.decision.reason, Reason.DATA)
        self.assertTrue(t.decision.request_off)
        self.assertEqual(t.observed_delta_ah, 0.)

    def test_partial_dose_is_partial_result_not_c20(self):
        t = advance(begin(program(DischargeProgram.PARTIAL)),
                    sample(0), sample(10), sample(20))
        self.assertIs(t.decision.reason, Reason.COMPLETE)
        self.assertIs(t.decision.result, Result.PARTIAL)
        self.assertIs(finalize_observed_discharge(
            t, independent_physical_load_off=True,
            total_exposure_until_physical_off_bounded=True,
            full_protocol_coverage_verified=True), Result.PARTIAL)

    def test_load_test_time_end_is_partial_and_bounds_take_priority(self):
        t = advance(begin(program(DischargeProgram.LOAD_TEST)),
                    sample(0), sample(10), sample(20))
        self.assertIs(t.decision.reason, Reason.COMPLETE)
        self.assertIs(t.decision.result, Result.PARTIAL)
        short = begin(program(DischargeProgram.LOAD_TEST,
                              limits=limits(active_s=20, wall_s=25, stop_latency_s=6)))
        a = advance(short, sample(0), sample(10), sample(20))
        self.assertIs(a.decision.reason, Reason.LIMIT)

    def test_safety_and_early_knee_signals_differ(self):
        start = observe_discharge(begin(), sample(0))
        knee = observe_discharge(start.attempt, sample(10))
        self.assertIs(knee.decision.reason, Reason.CONTINUE)
        early = observe_discharge(start.attempt, sample(10),
                                  early_protect_qualified=True)
        self.assertIs(early.decision.reason, Reason.EARLY)
        unsafe = observe_discharge(start.attempt, sample(10, i=8),
                                   early_protect_qualified=True)
        self.assertIs(unsafe.decision.reason, Reason.SAFETY)

    def test_cancel_latches_and_following_samples_never_auto_resume(self):
        start = observe_discharge(begin(), sample(0))
        cancelled = observe_discharge(start.attempt, sample(10), cancel=True)
        self.assertIs(cancelled.decision.reason, Reason.CANCEL)
        other = observe_discharge(cancelled.attempt, sample(20))
        self.assertEqual(other.decision, cancelled.decision)
        self.assertEqual(other.attempt.sample_count, cancelled.attempt.sample_count)
        self.assertEqual(other.observed_delta_ah, 0.)

    def test_qualified_continuity_does_not_claim_usable_capacity(self):
        t = advance(begin(), sample(0), sample(10), sample(20))
        self.assertIs(t.decision.result, Result.PENDING)
        self.assertNotIn("soc", t.metadata())
        self.assertNotIn("capacity_ah", t.metadata())
        self.assertEqual(t.attempt.observed_ah, 3 * 20 / 3600)


class DischargeProgramValidationTests(unittest.TestCase):
    def test_programs_have_separate_capacity_partial_and_load_modes(self):
        self.assertIsInstance(program(), ReviewedProgram)
        self.assertIsInstance(program(DischargeProgram.PARTIAL), ReviewedProgram)
        self.assertIsInstance(program(DischargeProgram.LOAD_TEST), ReviewedProgram)
        for p in (
            {"cutoff_v": 0.}, {"upper_v": 10.7},
            {"battery_temperature_upper_c": 0.},
            {"max_sample_gap_s": float("nan")},
            {"limits": None},
        ):
            with self.subTest(p=p), self.assertRaises(ValueError):
                program(**p)
        with self.assertRaises(ValueError):
            program(target_active_s=20.)
        with self.assertRaises(ValueError):
            program(DischargeProgram.PARTIAL, target_active_s=None, target_observed_ah=None)

    def test_never_open_a_second_execution_owner_from_discharge_module(self):
        import inspect
        from runtime.discharge import offline_monitor
        source = inspect.getsource(offline_monitor)
        for forbidden in ("import socket", "import requests", "import aiohttp",
                          "import aiosqlite", "def set_output", "def enable_load",
                          "import tinytuya", "async def", "time.sleep("):
            self.assertNotIn(forbidden, source)


class DischargeRegulationAndBoundaryTests(unittest.TestCase):
    def test_paper_envelope_all_three_regulations_without_actuation(self):
        self.assertIs(program(DischargeProgram.CAPACITY).regulation,
                      DischargeRegulation.CC)
        self.assertIs(
            program(DischargeProgram.PARTIAL,
                    regulation=DischargeRegulation.CP,
                    target_setpoint=40.).regulation,
            DischargeRegulation.CP)
        self.assertIs(
            program(DischargeProgram.LOAD_TEST,
                    regulation=DischargeRegulation.CR,
                    target_setpoint=4.).regulation,
            DischargeRegulation.CR)
        for mode, target in (
            (DischargeRegulation.CC, 7.),    # I over 6 A budget
            (DischargeRegulation.CC, 6.),    # P > 80 W near 15 V
            (DischargeRegulation.CP, 100.),  # exceeds reviewed 80 W
            (DischargeRegulation.CP, 70.),   # exceeds 6 A near cutoff
            (DischargeRegulation.CR, 1.),    # exceeds reviewed I/P
        ):
            with self.subTest(regulation=mode, target=target), self.assertRaisesRegex(
                    ValueError, "exceeds_independent_I_P_bounds"):
                program(DischargeProgram.PARTIAL,
                        regulation=mode, target_setpoint=target)
        for regulation in (DischargeRegulation.CP, DischargeRegulation.CR):
            with self.subTest(regulation=regulation), self.assertRaisesRegex(
                    ValueError, "capacity_requires_constant_current"):
                program(DischargeProgram.CAPACITY, regulation=regulation,
                        target_setpoint=40. if regulation is DischargeRegulation.CP else 4.)
        with self.assertRaises(ValueError):
            DischargeRegulation("CV")

    def test_mode_change_clipping_and_proven_sustained_current_mismatch_stop(self):
        start = observe_discharge(begin(), sample(0))
        for changes in (
            {"regulation": DischargeRegulation.CP},
            {"setting_clipped": True},
            {"sustained_current_mismatch": True},
        ):
            with self.subTest(changes=changes):
                t = observe_discharge(start.attempt, sample(10, **changes))
                self.assertEqual(t.decision.reason, Reason.INVALID)
                self.assertTrue(t.decision.request_off)
                self.assertFalse(t.attempt.qualified_coverage)
                self.assertEqual(t.observed_delta_ah, 0.)
                self.assertIs(finalize_observed_discharge(
                    t, independent_physical_load_off=True,
                    total_exposure_until_physical_off_bounded=True,
                    full_protocol_coverage_verified=True), Result.INVALID)

    def test_partial_reviewed_cp_and_load_test_cr_are_not_capacity(self):
        for kind, regulation, target in (
            (DischargeProgram.PARTIAL, DischargeRegulation.CP, 40.),
            (DischargeProgram.LOAD_TEST, DischargeRegulation.CR, 4.),
        ):
            with self.subTest(kind=kind, regulation=regulation):
                p = program(kind, regulation=regulation, target_setpoint=target)
                t = advance(begin(p),
                            sample(0, regulation=regulation),
                            sample(10, regulation=regulation),
                            sample(20, regulation=regulation))
                self.assertIs(t.decision.reason, Reason.COMPLETE)
                self.assertIs(t.decision.result, Result.PARTIAL)

    def test_unknown_physical_isolation_always_blocks_continuation(self):
        start = observe_discharge(begin(), sample(0))
        for field in ("charge_path_isolated_proven", "no_backfeed_proven",
                      "interlock_proven", "rd_off_proven"):
            with self.subTest(field=field):
                t = observe_discharge(start.attempt,
                                      sample(10, **{field: None}))
                self.assertNotEqual(t.decision.reason, Reason.CONTINUE)
                self.assertTrue(t.decision.request_off)
                self.assertEqual(t.observed_delta_ah, 0.)


class DischargeAmbiguousEvidenceTests(unittest.TestCase):
    def test_explicit_unknown_review_or_safety_signal_is_not_safe_continue(self):
        started = observe_discharge(begin(), sample(0))
        for key in ("cancel", "early_protect_qualified",
                    "other_safety_trip", "protocol_valid"):
            with self.subTest(key=key):
                t = observe_discharge(started.attempt, sample(10), **{key: None})
                self.assertIs(t.decision.reason, Reason.DATA)
                self.assertTrue(t.decision.request_off)
                self.assertEqual(t.observed_delta_ah, 0.)
                self.assertFalse(t.attempt.qualified_coverage)

    def test_local_cutoff_setting_ack_is_not_independent_enforcement_proof(self):
        started = observe_discharge(begin(), sample(0))
        # A settings ACK can be true while local autonomous enforcement
        # has never been proven on exact FX firmware.
        t = observe_discharge(started.attempt,
                              sample(10, local_cutoff_readback_ok=True,
                                     local_cutoff_enforced_proven=False))
        self.assertIs(t.decision.reason, Reason.DATA)
        self.assertTrue(t.decision.request_off)

    def test_safety_preempts_unknown_data(self):
        started = observe_discharge(begin(), sample(0))
        t = observe_discharge(started.attempt, sample(10),
                              other_safety_trip=True, protocol_valid=None)
        self.assertIs(t.decision.reason, Reason.SAFETY)
        self.assertTrue(t.decision.request_off)
