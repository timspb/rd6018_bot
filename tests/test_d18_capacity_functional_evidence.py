"""End-to-end D18 CAPACITY -> independent functional measurement -> comparison.

Synthetic measurements only; no physical FX/ESP source and no C20/SOH claim.
"""
from dataclasses import replace
from unittest import TestCase

from runtime.discharge.capacity_evidence import (
    IndependentCapacityReview, CapacityEvidenceStatus,
    reviewed_discharge_capacity,
)
from runtime.discharge.offline_monitor import observe_discharge
from runtime.discharge.stop_policy import Reason
from runtime.discharge.program import DischargeProgram
from runtime.charge.evidence.functional_comparison import (
    ReviewedFunctionalComparison,FunctionalMetric,assess_functional_comparison,
)
from tests.test_d18_discharge_offline import (
    begin,program,sample,advance,
)


def terminal(capacity_profile=None, *, first_i=3., next_i=3.,
             longer=False):
    attempt=begin(capacity_profile)
    if longer:
        return advance(attempt,sample(0,12.6,first_i),
                       sample(10,12.0,next_i),sample(20,11.6,next_i),
                       sample(30,10.8,next_i))
    return advance(attempt,sample(0,12.6,first_i),
                   sample(10,12.0,next_i),sample(20,10.8,next_i))


def review(tick, *, completed_at_s=1000., observation_reference="fake:verified:q", **changed):
    p=tick.attempt.program
    fields=dict(
        battery_id=p.battery_id,session_id=tick.attempt.session_id,
        program_reference=p.program_reference,
        method_reference=p.method_reference,
        preparation_protocol_reference="synthetic:standard-prep",
        observation_reference=observation_reference,
        completed_at_s=completed_at_s,
        battery_temperature_c=25.,uncertainty_ah=.0001,
        current_and_voltage_metrology_reviewed=True,
        exact_discharge_method_reviewed=True,
        independent_physical_load_off=True,
        exposure_until_physical_off_bounded=True,
        full_protocol_coverage_verified=True,
        full_charge_preparation_reviewed=True,
        post_charge_rest_reviewed=True,
        preparation_completed_at_s=completed_at_s-100.,
        charge_preparation_reference="synthetic:completed-charge:"+observation_reference,
        preparation_rest_reference="synthetic:rest-qualified:"+observation_reference,
    )
    fields.update(changed)
    return IndependentCapacityReview(**fields)


class CapacityEvidenceTests(TestCase):
    def test_completed_cc_capacity_yields_observed_q_not_charger_input_ah(self):
        tick=terminal()
        self.assertIs(tick.decision.reason,Reason.ENDPOINT)
        outcome=reviewed_discharge_capacity(tick,review(tick))
        self.assertIs(outcome.status,CapacityEvidenceStatus.QUALIFIED)
        self.assertEqual(outcome.measurement.metric,
                         FunctionalMetric.AVAILABLE_CAPACITY_AH)
        self.assertAlmostEqual(outcome.measurement.value,
                               tick.attempt.observed_ah)
        self.assertEqual(outcome.measurement.method_reference,
                         tick.attempt.program.method_reference)
        self.assertTrue(outcome.measurement.protocol_qualified)
        self.assertFalse(outcome.metadata()["physical_output_authority"])
        self.assertFalse(outcome.metadata()["usable_function_qualified"])
        self.assertIn("NOT_INFERRED_C20",outcome.metadata()["protocol_claim"])
        self.assertNotIn("soc",outcome.metadata())
        self.assertNotIn("soh",outcome.metadata())

    def test_live_prestart_binding_survives_into_capacity_measurement(self):
        tick=terminal()
        matched=review(tick)
        start=matched.preparation_completed_at_s+1.
        bound=replace(tick,attempt=replace(
            tick.attempt,prepared_start_at_s=start,
            preparation_charge_session_reference=matched.charge_preparation_reference,
            preparation_rest_observation_reference=matched.preparation_rest_reference))
        accepted=reviewed_discharge_capacity(bound,matched)
        self.assertIs(accepted.status,CapacityEvidenceStatus.QUALIFIED)
        for changed_review in (
            dict(charge_preparation_reference="synthetic:other-charge"),
            dict(preparation_rest_reference="synthetic:other-rest"),
            dict(preparation_completed_at_s=start+1.),
            dict(completed_at_s=start),
        ):
            with self.subTest(changed_review=changed_review):
                current=review(bound,**changed_review)
                rejected=reviewed_discharge_capacity(bound,current)
                self.assertIsNot(rejected.status,CapacityEvidenceStatus.QUALIFIED)
        unbound=replace(bound,attempt=replace(
            bound.attempt,preparation_charge_session_reference="wrong"))
        self.assertIs(reviewed_discharge_capacity(
            unbound,matched).status,CapacityEvidenceStatus.INCOMPLETE)

    def test_absence_of_any_independent_proof_abstains(self):
        tick=terminal()
        for field in (
            "current_and_voltage_metrology_reviewed",
            "exact_discharge_method_reviewed",
            "independent_physical_load_off",
            "exposure_until_physical_off_bounded",
            "full_protocol_coverage_verified",
        ):
            with self.subTest(field=field):
                changed={field:False}
                decision=reviewed_discharge_capacity(tick,review(tick,**changed))
                self.assertIs(decision.status,CapacityEvidenceStatus.INCOMPLETE)
                self.assertIsNone(decision.measurement)
        missing=reviewed_discharge_capacity(tick,None)
        self.assertIs(missing.status,CapacityEvidenceStatus.EVIDENCE_INVALID)

    def test_unknown_soc_not_qualified_as_full_capacity_without_charge_and_rest(self):
        tick=terminal()
        for changed in (
            dict(full_charge_preparation_reviewed=False),
            dict(post_charge_rest_reviewed=False),
            dict(charge_preparation_reference=None),
            dict(preparation_rest_reference=None),
            dict(preparation_completed_at_s=None),
            dict(preparation_completed_at_s=1000.),
            dict(charge_preparation_reference="synthetic:same",
                 preparation_rest_reference="synthetic:same"),
        ):
            with self.subTest(changed=changed):
                result=reviewed_discharge_capacity(tick,review(tick,**changed))
                self.assertIs(result.status,CapacityEvidenceStatus.INCOMPLETE)
                self.assertIsNone(result.measurement)
                self.assertIn("requires_independent_full_charge_and_rest",result.reason)

    def test_partial_or_load_test_is_not_available_capacity(self):
        for mode in (DischargeProgram.PARTIAL,DischargeProgram.LOAD_TEST):
            with self.subTest(mode=mode):
                tick=terminal(program(mode))
                outcome=reviewed_discharge_capacity(tick,review(tick))
                self.assertIs(outcome.status,CapacityEvidenceStatus.NOT_CAPACITY)
                self.assertIsNone(outcome.measurement)

    def test_invalid_gap_and_not_completed_stops_never_emit_capacity(self):
        incomplete=advance(begin(),sample(0),sample(10))
        self.assertIs(reviewed_discharge_capacity(
            incomplete,review(incomplete)).status,
            CapacityEvidenceStatus.INCOMPLETE)
        gap=advance(begin(),sample(0),sample(30))
        self.assertIs(reviewed_discharge_capacity(gap,review(gap)).status,
                      CapacityEvidenceStatus.INCOMPLETE)
        original=terminal()
        foreign=replace(original,decision=replace(original.decision,
                                                  reason=Reason.LIMIT))
        self.assertIs(reviewed_discharge_capacity(foreign,review(original)).status,
                      CapacityEvidenceStatus.INCOMPLETE)

    def test_exact_battery_method_session_and_provenance_match(self):
        tick=terminal()
        for changed in (
            dict(battery_id="another-battery"),
            dict(session_id="previous-cycle"),
            dict(program_reference="different-program"),
            dict(method_reference="different-method"),
        ):
            with self.subTest(changed=changed):
                result=reviewed_discharge_capacity(tick,review(tick,**changed))
                self.assertIs(result.status,CapacityEvidenceStatus.EVIDENCE_INVALID)
                self.assertIsNone(result.measurement)

    def test_invalid_scientific_metadata_uncertainty_or_timestamp_abstains(self):
        tick=terminal()
        for changed in (
            dict(uncertainty_ah=-1),
            dict(uncertainty_ah=float("nan")),
            dict(uncertainty_ah=999.),
            dict(completed_at_s=0.),
            dict(current_and_voltage_metrology_reviewed=1),
            dict(observation_reference=" "),
            dict(preparation_protocol_reference=""),
        ):
            with self.subTest(changed=changed):
                result=reviewed_discharge_capacity(tick,review(tick,**changed))
                self.assertIs(result.status,CapacityEvidenceStatus.EVIDENCE_INVALID)

    def test_two_full_load_tests_feed_existing_before_after_service_comparator(self):
        before_tick=terminal()
        after_tick=terminal(longer=True)
        first=reviewed_discharge_capacity(
            before_tick,review(before_tick,completed_at_s=1000.,
                               observation_reference="fake:before"))
        second=reviewed_discharge_capacity(
            after_tick,review(after_tick,completed_at_s=2000.,
                              observation_reference="fake:after"))
        self.assertIs(first.status,CapacityEvidenceStatus.QUALIFIED)
        self.assertIs(second.status,CapacityEvidenceStatus.QUALIFIED)
        compared=assess_functional_comparison(ReviewedFunctionalComparison(
            before=first.measurement,after=second.measurement,
            treatment_completed_at_s=1500.,
            treatment_reference="synthetic:complete-treatment",
            review_reference="synthetic:paired-reviewed",
            minimum_meaningful_gain=.001,
            required_usable_value=None,
            max_temperature_difference_c=2.))
        self.assertTrue(compared.comparable)
        self.assertGreater(compared.gain_lower,0.)
        self.assertFalse(compared.effect_is_causal_proof)
        self.assertFalse(compared.metadata()["actuator_authority"])


if __name__=="__main__":
    import unittest
    unittest.main()
