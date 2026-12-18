"""Read-only BW600 ESPHome Native original-frame consumer.

Uses existing candidate decoder and existing Native callback owner. Neither
opens a connection nor issues any MCU command. Original-frame freshness is
not proof of physical OFF, current direction or ADC conversion.
"""
from __future__ import annotations

from dataclasses import dataclass

from runtime.discharge.bw600_candidate_reader import (
    BW600CandidateReader, CandidateTransport, ProtocolCandidate,
)
from runtime.discharge.bw600_native_frames import NativeFrameStream
from runtime.discharge.cc_operation_ownership import (
    LoadAuthority, LoadOwnership, observed_owner_state,
)


@dataclass(frozen=True)
class UnqualifiedCCObservation:
    candidate: ProtocolCandidate
    native_live_reference: str
    native_settings_reference: str
    received_monotonic_s: float
    authority: LoadAuthority = LoadAuthority.PASSIVE

    @property
    def measured_discharge_current_a(self) -> None:
        """Unverified sign: cannot credit Ah to a CC session."""
        return None

    @property
    def physical_off_proven(self) -> bool:
        return False

    @property
    def may_start(self) -> bool:
        return False


class BW600NativeCCObserver:
    """One already-owned Native connection generation; no background poller."""

    def __init__(self, device_reference: str, *,
                 ownership: LoadOwnership | None = None):
        self._ownership = ownership or LoadOwnership.passive()
        if not isinstance(self._ownership, LoadOwnership):
            raise TypeError("explicit_load_ownership_required")
        self._stream = NativeFrameStream()
        self._reader = BW600CandidateReader(
            CandidateTransport.WIFI, device_reference,
        )

    def ingest(self, entity: str, raw: str, received_monotonic_s: float
               ) -> UnqualifiedCCObservation | None:
        self._stream.ingest(entity, raw, received_monotonic_s)
        pair = self._stream.take(received_monotonic_s)
        if pair is None:
            return None
        candidate = self._reader.parse(pair)
        return UnqualifiedCCObservation(
            candidate=candidate,
            native_live_reference=pair.live.reference,
            native_settings_reference=pair.settings.reference,
            received_monotonic_s=received_monotonic_s,
            authority=observed_owner_state(
                software_run=pair.live.dps.get(104), ownership=self._ownership,
            ),
        )
