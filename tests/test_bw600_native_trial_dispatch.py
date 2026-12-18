"""Original 0.17 trial API is exercised only through accepted D18 authority."""
import asyncio
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from integrations.bw600_cc.native_trial_dispatch import (
    ExistingOwnerNativeTrialDispatch, TrialReadback,
)
from runtime.discharge.cc_operation_ownership import (
    LoadOwnership, ManagedLoadBinding,
)
from runtime.discharge.cdc_interlock import Request


def readback(**updates):
    return replace(TrialReadback(
        source_voltage_v=12.8, current_a=0.0, run_off=True,
        rd_off_proven=True, path_nonconducting_proven=True,
        mode_cc=True, setpoint_centiamps=50,
        cutoff_centivolts=1200, timer_raw=1, mcu_report_age_s=0.4,
        source_reference="synthetic:independent:ADC:1",
    ), **updates)


def trial(*, manual=False, accepted=True):
    port = object()
    owner = SimpleNamespace(port=port, physical_acceptance_proven=accepted)
    client = SimpleNamespace(execute_service=AsyncMock())
    ownership = (LoadOwnership.manual() if manual else LoadOwnership.managed(
        ManagedLoadBinding(
            "D18:session", "BW600:one", "port:one",
            "accepted:D18:start", "epoch:1",
        ),
    ))
    def build():
        return ExistingOwnerNativeTrialDispatch(
            client=client,
            services=[SimpleNamespace(name="start_cc_trial"),
                      SimpleNamespace(name="stop_cc_trial")],
            ownership=ownership, session_id="D18:session",
            device_reference="BW600:one", native_generation="epoch:1",
            accepted_owner=owner, port=port, centiamps=50,
        )
    return build, client


def test_original_accepted_trial_single_start_and_stop():
    make, client = trial()
    adapter = make()
    adapter.supply_original_readback(readback())
    asyncio.run(adapter.dispatch(Request.BW_ON))
    assert client.execute_service.await_count == 1
    assert client.execute_service.call_args.args[0].name == "start_cc_trial"
    assert client.execute_service.call_args.args[1] == {"centiamp": 50}
    with pytest.raises(RuntimeError):
        asyncio.run(adapter.dispatch(Request.BW_ON))
    assert client.execute_service.await_count == 1
    asyncio.run(adapter.dispatch(Request.BW_OFF))
    assert client.execute_service.await_count == 2
    assert client.execute_service.call_args.args[0].name == "stop_cc_trial"
    assert client.execute_service.call_args.args[1] == {}


def test_manual_panel_run_never_claimed():
    make, client = trial(manual=True)
    with pytest.raises(ValueError):
        make()
    client.execute_service.assert_not_awaited()


def test_unaccepted_physical_interlock_never_dispatches_start():
    make, client = trial(accepted=False)
    with pytest.raises(ValueError):
        make()
    client.execute_service.assert_not_awaited()


def test_single_cell_charging_voltage_refused_even_on_synthetic_binding():
    make, client = trial()
    adapter = make()
    adapter.supply_original_readback(readback(source_voltage_v=2.60))
    with pytest.raises(RuntimeError):
        asyncio.run(adapter.dispatch(Request.BW_ON))
    client.execute_service.assert_not_awaited()
    with pytest.raises(RuntimeError):
        asyncio.run(adapter.dispatch(Request.BW_ON))
    client.execute_service.assert_not_awaited()


@pytest.mark.parametrize("changes", [
    {"mcu_report_age_s": 3.0},
    {"run_off": False},
    {"current_a": 0.1},
    {"rd_off_proven": False},
    {"path_nonconducting_proven": False},
    {"mode_cc": False},
    {"setpoint_centiamps": 100},
    {"cutoff_centivolts": 170},
    {"timer_raw": 0},
    {"source_reference": ""},
])
def test_bad_original_readback_blocks_trial_start(changes):
    make, client = trial()
    adapter = make()
    adapter.supply_original_readback(readback(**changes))
    with pytest.raises(RuntimeError):
        asyncio.run(adapter.dispatch(Request.BW_ON))
    client.execute_service.assert_not_awaited()


def test_network_timeout_after_start_attempt_never_replays_start():
    make, client = trial()
    client.execute_service.side_effect = TimeoutError("uncertain")
    adapter = make()
    adapter.supply_original_readback(readback())
    with pytest.raises(TimeoutError):
        asyncio.run(adapter.dispatch(Request.BW_ON))
    with pytest.raises(RuntimeError):
        asyncio.run(adapter.dispatch(Request.BW_ON))
    client.execute_service.assert_awaited_once()


def test_adapter_does_not_send_Rd_or_XH_commands():
    make, client = trial()
    adapter = make()
    for request in (Request.RD_ON, Request.RD_OFF, Request.STOP_ALL,
                    Request.OPEN_PATH, Request.CLOSE_PATH):
        with pytest.raises(ValueError):
            asyncio.run(adapter.dispatch(request))
    client.execute_service.assert_not_awaited()
