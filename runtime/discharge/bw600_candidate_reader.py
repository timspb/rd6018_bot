"""D19/D20/D26 BW600 read-only protocol candidate and D18 sample bridge.

The DK V2.0.5 wire format is a **candidate**, not an admitted FX decoder.
This module cannot connect, poll, set MODE, RUN, STOP, CDC or turn output on.
Only an *externally accepted* A1-A5 physical witness can allow conversion of
an observed wire value into a D18 QualifiedLoadSample. No packet/ACK,
cached DP, host counter or software GPIO state grants safety evidence.

A candidate from this adapter does NOT qualify any release/hardware feature.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum
from math import isfinite
from typing import Any, Mapping

from runtime.discharge.bw600_candidate_codec import (
    Observation, Settings, usb_live, usb_settings,
    wifi_live, wifi_settings, magnitude_from_wifi,
)
from runtime.discharge.bw600_native_frames import NativeReportPair
from runtime.discharge.program import ReviewedProgram, DischargeRegulation
from runtime.discharge.samples import QualifiedLoadSample


class CandidateTransport(str, Enum):
    USB = "USB"
    WIFI = "WIFI"


@dataclass(frozen=True)
class ProtocolCandidate:
    observation: Observation
    settings: Settings | None
    transport: CandidateTransport
    device_reference: str
    native_frame_references: tuple[str, ...] = ()

    def describe(self) -> dict[str, Any]:
        o = self.observation
        return {
            "transport": self.transport.value,
            "device_reference": self.device_reference,
            "status": "UNQUALIFIED_FX_CANDIDATE",
            "native_frame_references": self.native_frame_references,
            "raw_voltage_v": o.voltage_v,
            "raw_signed_current_a": o.signed_current_a,
            "raw_current_direction_known_by_wire": o.direction_known,
            "raw_software_run": o.running,
            "physical_load_on_proven": False,
            "physical_load_off_proven": False,
            "xh_nonconduction_proven": False,
            "actual_adc_conversion_proven": False,
            "actuator_authority": False,
        }


class BW600CandidateReader:
    """Inert optional adapter. No transport instance, queue, task or writer."""

    def __init__(self, transport: CandidateTransport, device_reference: str) -> None:
        if not isinstance(transport, CandidateTransport):
            raise ValueError("candidate_transport_required")
        if not isinstance(device_reference, str) or not device_reference.strip():
            raise ValueError("candidate_device_reference_required")
        self.transport = transport
        self.device_reference = device_reference

    def parse(self, live: bytes | Mapping | NativeReportPair,
              settings: bytes | Mapping | None = None) -> ProtocolCandidate:
        if isinstance(live, NativeReportPair):
            if self.transport is not CandidateTransport.WIFI or settings is not None:
                raise ValueError("native_pair_transport_mismatch")
            # Mode/target from live, cutoff/limits from separate settings report.
            # An MCU frame cannot prove signed current or physical OFF.
            live_map = live.live.codec_mapping()
            settings_map = live.settings.codec_mapping()
            mode_target = wifi_settings(live_map)
            decoded_settings = replace(wifi_settings(settings_map),
                mode=mode_target.mode, target=mode_target.target)
            return ProtocolCandidate(wifi_live(live_map), decoded_settings,
                self.transport, self.device_reference,
                (live.live.reference, live.settings.reference))
        if self.transport is CandidateTransport.USB:
            live_observation = usb_live(live)
            settings_observation = usb_settings(settings) if settings is not None else None
        else:
            if not isinstance(live, Mapping) or (
                settings is not None and not isinstance(settings, Mapping)
            ):
                raise ValueError("wifi_mapping_required")
            # A SINGLE event mapping: absent DPs stay absent.
            # Never merge old DP values or infer current sign from a run flag.
            live_observation = wifi_live(live)
            settings_observation = wifi_settings(settings) if settings is not None else None
        return ProtocolCandidate(
            live_observation, settings_observation,
            self.transport, self.device_reference,
        )


@dataclass(frozen=True)
class ExternalWitness:
    """Facts admitted by a *separate* physical and metrology owner.

    All flags default false. A real producer is NOT implemented. Tests may
    construct synthetic positive proofs to check software composition only.
    USB/WiFi observations NEVER populate this object.
    """
    monotonic_s: float
    epoch: str
    sequence: int
    actual_adc_conversion_reference: str
    verified_device_reference: str
    independent_kelvin_v: float
    independent_load_current_a: float
    battery_temperature_c: float
    load_temperature_c: float
    voltage_agreement_limit_v: float
    current_agreement_limit_a: float
    setpoint_agreement_limit: float
    cutoff_agreement_limit_v: float
    physical_fx_revision_accepted: bool = False
    device_identity_proven: bool = False
    fresh_adc_conversion_proven: bool = False
    correlated_to_frame_proven: bool = False
    settings_fresh_and_complete_proven: bool = False
    hardware_limits_proven: bool = False
    independent_signed_direction_proven: bool = False
    independent_kelvin_proven: bool = False
    independent_current_proven: bool = False
    battery_thermometry_proven: bool = False
    load_thermometry_proven: bool = False
    physical_bw_on_proven: bool = False
    physical_rd_off_proven: bool = False
    xh_charge_path_nonconducting_proven: bool = False
    no_backfeed_proven: bool = False
    interlock_proven: bool = False
    cutoff_readback_proven: bool = False
    autonomous_local_cutoff_tested: bool = False
    setpoint_readback_proven: bool = False
    contacts_safe_proven: bool = False
    no_setpoint_clipping_proven: bool = False
    no_sustained_current_mismatch_proven: bool = False


_EXTERNAL_REQUIRED = (
    "physical_fx_revision_accepted", "device_identity_proven",
    "fresh_adc_conversion_proven", "correlated_to_frame_proven",
    "settings_fresh_and_complete_proven", "hardware_limits_proven",
    "independent_signed_direction_proven", "independent_kelvin_proven",
    "independent_current_proven", "battery_thermometry_proven",
    "load_thermometry_proven", "physical_bw_on_proven",
    "physical_rd_off_proven", "xh_charge_path_nonconducting_proven",
    "no_backfeed_proven", "interlock_proven", "cutoff_readback_proven",
    "autonomous_local_cutoff_tested", "setpoint_readback_proven",
    "contacts_safe_proven", "no_setpoint_clipping_proven",
    "no_sustained_current_mismatch_proven",
)


def _positive(x: Any) -> bool:
    return type(x) in (float, int) and isfinite(x) and x > 0


def admit_discharge_sample(
    candidate: ProtocolCandidate,
    witness: ExternalWitness | None,
    program: ReviewedProgram,
    *, previous_witness: ExternalWitness | None,
) -> QualifiedLoadSample | None:
    """Strict bridge to the immutable D18 reducer; None => DATA_INVALID STOP.

    Requires *two* independently qualified sources: wire values for protocol
    consistency and an external physical measurement/protection witness.
    No statement is made that the actual FX can provide the necessary proof.
    """
    if (not isinstance(candidate, ProtocolCandidate)
            or not isinstance(witness, ExternalWitness)
            or not isinstance(program, ReviewedProgram)
            or candidate.settings is None
            or not all(getattr(witness, field) is True for field in _EXTERNAL_REQUIRED)):
        return None
    obs, settings = candidate.observation, candidate.settings
    if (obs.running is not True
            or settings.mode is None
            or settings.mode.value != program.regulation.value
            or not candidate.device_reference.strip()
            or witness.verified_device_reference != candidate.device_reference):
        return None
    if (not isinstance(witness.epoch, str) or not witness.epoch.strip()
            or type(witness.sequence) is not int or witness.sequence < 0
            or not isinstance(witness.actual_adc_conversion_reference, str)
            or not witness.actual_adc_conversion_reference.strip()):
        return None
    if previous_witness is not None:
        if (not isinstance(previous_witness, ExternalWitness)
                or witness.epoch != previous_witness.epoch
                or witness.sequence <= previous_witness.sequence
                or witness.monotonic_s <= previous_witness.monotonic_s
                or witness.actual_adc_conversion_reference
                == previous_witness.actual_adc_conversion_reference):
            return None
    scalars = (
        witness.monotonic_s, witness.independent_kelvin_v,
        witness.independent_load_current_a, witness.battery_temperature_c,
        witness.load_temperature_c, witness.voltage_agreement_limit_v,
        witness.current_agreement_limit_a, witness.setpoint_agreement_limit,
        witness.cutoff_agreement_limit_v,
    )
    if (not all(type(x) in (int, float) and isfinite(x) for x in scalars)
            or witness.monotonic_s < 0
            or not all(_positive(x) for x in scalars[1:3])
            or not all(x >= 0 for x in scalars[5:])
            or obs.voltage_v is None or obs.voltage_v <= 0
            or settings.target is None or settings.cutoff_v is None
            or settings.time_s is None or not _positive(settings.time_s)):
        return None
    raw_current = (
        abs(obs.signed_current_a)
        if candidate.transport is CandidateTransport.USB
        and obs.signed_current_a is not None
        else magnitude_from_wifi(obs)
        if candidate.transport is CandidateTransport.WIFI
        else None
    )
    if raw_current is None or raw_current <= 0:
        return None
    # Even a positive, independently reviewed metrology tolerance must not
    # weaken the battery cutoff or raise the requested load exposure.
    # An inexact float32 readback is rejected rather than rounded in a less
    # protective direction. CP higher setpoint or CR lower resistance is
    # likewise never admitted by a nominal "agreement" window.
    if settings.cutoff_v < program.cutoff_v:
        return None
    if (program.regulation is DischargeRegulation.CC
            and (witness.independent_load_current_a > program.target_setpoint
                 or witness.independent_load_current_a > settings.target)):
        return None
    if program.regulation in (DischargeRegulation.CC, DischargeRegulation.CP):
        if settings.target > program.target_setpoint:
            return None
    elif program.regulation is DischargeRegulation.CR:
        if settings.target < program.target_setpoint:
            return None
    if (abs(obs.voltage_v - witness.independent_kelvin_v)
            > witness.voltage_agreement_limit_v
            or abs(raw_current - witness.independent_load_current_a)
            > witness.current_agreement_limit_a
            or abs(settings.target - program.target_setpoint)
            > witness.setpoint_agreement_limit
            or abs(settings.cutoff_v - program.cutoff_v)
            > witness.cutoff_agreement_limit_v):
        return None
    return QualifiedLoadSample(
        monotonic_s=witness.monotonic_s,
        voltage_v=witness.independent_kelvin_v,
        current_a=witness.independent_load_current_a,
        battery_temperature_c=witness.battery_temperature_c,
        load_temperature_c=witness.load_temperature_c,
        epoch=witness.epoch,
        sequence=witness.sequence,
        # Switching from USB to Wi-Fi changes protocol provenance; the D18
        # continuous-segment evaluator must then fail closed rather than
        # silently bridging two different transport qualifications.
        source_reference=f"{candidate.transport.value}:{candidate.device_reference}",
        regulation=program.regulation,
        fresh_proven=True, measurement_qualified=True,
        load_on_proven=True, rd_off_proven=True,
        charge_path_isolated_proven=True, no_backfeed_proven=True,
        battery_kelvin_proven=True, local_cutoff_readback_ok=True,
        local_cutoff_enforced_proven=True, setpoint_readback_ok=True,
        interlock_proven=True, contact_safe=True,
    )
