"""Panel control is never borrowed or stopped by BW600 CC optional module."""
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from application.bw600_cc_owner_route import advance_managed_cc_once
from runtime.discharge.cc_operation_ownership import (
    LoadAuthority, LoadOwnership, ManagedLoadBinding, observed_owner_state,
)
from runtime.discharge.cdc_interlock import (
    ChargePath, InterlockFacts, OutputState, Request,
)


class ExistingGuard:
    def __init__(self):
        self.calls = 0

    async def run(self, fn):
        self.calls += 1
        return await fn()


def binding():
    return ManagedLoadBinding(
        "session:1", "fx:1", "port:one", "accepted-start:1", "generation:1",
    )


def kwargs(*, ownership):
    return dict(
        port=SimpleNamespace(_guard_owner_lock=ExistingGuard()),
        goal="DISCHARGE",
        ownership=ownership,
        session_id="session:1",
        device_reference="fx:1",
        native_generation="generation:1",
        read_facts=AsyncMock(),
        dispatch=AsyncMock(),
        pending_switch=lambda: False,
    )


def test_default_and_foreign_manual_run_have_no_mutating_authority():
    for authority in (
        LoadOwnership.passive(), LoadOwnership.manual(),
        LoadOwnership.unknown(),
    ):
        params = kwargs(ownership=authority)
        for goal in ("DISCHARGE", "REST", "STOP"):
            params["goal"] = goal
            assert asyncio.run(advance_managed_cc_once(**params)) is Request.HOLD
            assert params["port"]._guard_owner_lock.calls == 0
            params["read_facts"].assert_not_awaited()
            params["dispatch"].assert_not_awaited()
    assert observed_owner_state(
        software_run=True, ownership=LoadOwnership.passive(),
    ) is LoadAuthority.MANUAL
    assert observed_owner_state(
        software_run=True, ownership=LoadOwnership.unknown(),
    ) is LoadAuthority.MANUAL


def test_native_reconnect_cannot_reclaim_managed_authority():
    owner = LoadOwnership.managed(binding())
    params = kwargs(ownership=owner)
    params["native_generation"] = "new-generation"
    assert asyncio.run(advance_managed_cc_once(**params)) is Request.HOLD
    params["dispatch"].assert_not_awaited()
    params["read_facts"].assert_not_awaited()


def test_foreign_device_and_different_session_cannot_write():
    owner = LoadOwnership.managed(binding())
    for key, value in (("session_id", "other"), ("device_reference", "other")):
        params = kwargs(ownership=owner)
        params[key] = value
        assert asyncio.run(advance_managed_cc_once(**params)) is Request.HOLD
        params["dispatch"].assert_not_awaited()


def test_admitted_managed_session_uses_original_guard_and_interlock():
    params = kwargs(ownership=LoadOwnership.managed(binding()))
    params["read_facts"].return_value = InterlockFacts(
        rd=OutputState.OFF, bw=OutputState.OFF, path=ChargePath.OPEN,
        fresh=True, safety_ok=True, admitted=True,
        nonconducting=True, independent_switch_control=True,
    )
    requested = asyncio.run(advance_managed_cc_once(**params))
    assert requested is Request.BW_ON
    assert params["port"]._guard_owner_lock.calls == 1
    params["read_facts"].assert_awaited_once()
    params["dispatch"].assert_awaited_once_with(Request.BW_ON)


def test_manually_running_panel_never_auto_stop_even_if_interlock_would_stop_all():
    params = kwargs(ownership=LoadOwnership.passive())
    params["read_facts"].return_value = InterlockFacts(
        rd=OutputState.UNKNOWN, bw=OutputState.ON,
        path=ChargePath.UNKNOWN, fresh=False, safety_ok=False,
    )
    assert asyncio.run(advance_managed_cc_once(**params)) is Request.HOLD
    params["dispatch"].assert_not_awaited()


def test_invalid_goal_cannot_change_charge_authority():
    params = kwargs(ownership=LoadOwnership.managed(binding()))
    params["goal"] = "CHARGE"
    with pytest.raises(ValueError):
        asyncio.run(advance_managed_cc_once(**params))
