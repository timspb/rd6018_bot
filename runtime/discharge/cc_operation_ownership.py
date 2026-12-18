"""BW600 control ownership boundaries preserving autonomous front-panel operation.

Read-only Native observations NEVER acquire control. The original D18/port
owner must supply an accepted managed-operation binding before any program
STOP or setpoint. Manual RUN is a foreign operation: observe passively; no
automatic STOP, SET, DP122 write, guard reset, firmware update or re-START.
The binding is a *software routing guard*, not physical safety evidence.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class LoadAuthority(str, Enum):
    PASSIVE = "PASSIVE"
    MANUAL = "MANUAL"
    MANAGED = "MANAGED"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class ManagedLoadBinding:
    """Receipt from the existing execution owner, not a local inference."""
    session_id: str
    device_reference: str
    execution_port_reference: str
    accepted_start_reference: str
    native_generation: str

    def __post_init__(self):
        if any(not isinstance(x, str) or not x.strip() for x in (
            self.session_id, self.device_reference,
            self.execution_port_reference, self.accepted_start_reference,
            self.native_generation,
        )):
            raise ValueError("complete_existing_owner_start_binding_required")


@dataclass(frozen=True)
class LoadOwnership:
    """Current operator/managed authority; no hardware observation in itself."""
    authority: LoadAuthority
    binding: ManagedLoadBinding | None = None

    def __post_init__(self):
        if not isinstance(self.authority, LoadAuthority):
            raise ValueError("known_load_authority_required")
        if (self.authority is LoadAuthority.MANAGED) != (self.binding is not None):
            raise ValueError("managed_binding_only_for_existing_owner")

    @classmethod
    def passive(cls) -> "LoadOwnership":
        return cls(LoadAuthority.PASSIVE)

    @classmethod
    def manual(cls) -> "LoadOwnership":
        return cls(LoadAuthority.MANUAL)

    @classmethod
    def unknown(cls) -> "LoadOwnership":
        return cls(LoadAuthority.UNKNOWN)

    @classmethod
    def managed(cls, binding: ManagedLoadBinding) -> "LoadOwnership":
        return cls(LoadAuthority.MANAGED, binding)

    def permits_managed_stop(self, *, session_id: str,
                             device_reference: str,
                             native_generation: str) -> bool:
        """A narrow identity guard; original owner still verifies physical OFF."""
        b = self.binding
        return bool(
            self.authority is LoadAuthority.MANAGED
            and b is not None
            and b.session_id == session_id
            and b.device_reference == device_reference
            and b.native_generation == native_generation
        )

    def permits_managed_configuration(self, *, session_id: str,
                                      device_reference: str,
                                      native_generation: str) -> bool:
        return self.permits_managed_stop(
            session_id=session_id, device_reference=device_reference,
            native_generation=native_generation,
        )


def observed_owner_state(*, software_run: bool | None,
                         ownership: LoadOwnership) -> LoadAuthority:
    """Reporting only: an unowned RUN must never auto-attach to D18."""
    if not isinstance(ownership, LoadOwnership):
        raise TypeError("explicit_load_ownership_required")
    if type(software_run) is not bool:
        return LoadAuthority.UNKNOWN
    if ownership.authority is LoadAuthority.MANAGED:
        return LoadAuthority.MANAGED
    if software_run is True:
        return LoadAuthority.MANUAL
    return LoadAuthority.PASSIVE
