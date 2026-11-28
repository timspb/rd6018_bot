import asyncio
import os
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from runtime.config.models import ConnectionConfig, PhysicalTransportConfig, RDConfig
from runtime.physical.transports.esp128 import ESPHomeTransport


class _SensorState:
    def __init__(self, key, state):
        self.key = key
        self.state = state


class SensorState(_SensorState):
    pass


class BinarySensorState(_SensorState):
    pass


class SensorInfo:
    def __init__(self, key, object_id, device_id=1):
        self.key, self.object_id, self.device_id = key, object_id, device_id


class BinarySensorInfo(SensorInfo):
    pass


class _NumberState:
    def __init__(self, key, state):
        self.key = key
        self.state = state


class NumberState(_NumberState):
    pass


class NumberInfo:
    def __init__(self, key, object_id, device_id=1):
        self.key, self.object_id, self.device_id = key, object_id, device_id


class SwitchInfo(SensorInfo):
    pass


class SwitchState(_SensorState):
    pass


class _ButtonInfo:
    def __init__(self, key, object_id, device_id=1):
        self.key = key
        self.object_id = object_id
        self.device_id = device_id


class ButtonInfo(_ButtonInfo):
    pass


class _FakeClient:
    instances = []
    subscribe_calls = 0
    remove_calls = 0
    fail_subscribe = False
    emit_initial = True
    return_remover = True
    connected_state = True

    def __init__(self, *args, **kwargs):
        self.callbacks = set()
        self.connected = False
        self.disconnected = False
        self.closed_callbacks = set()
        self.button_commands = []
        type(self).instances.append(self)

    async def connect(self, login=True):
        self.connected = True

    @property
    def is_connected(self):
        return type(self).connected_state and self.connected and not self.disconnected

    def add_connection_closed_callback(self, callback):
        self.closed_callbacks.add(callback)

        def remove():
            self.closed_callbacks.discard(callback)

        return remove

    async def list_entities_services(self):
        entities = [
            SensorInfo(1, "rd_voltage"),
            SensorInfo(2, "rd_current"),
            SensorInfo(3, "rd_output"),
            NumberInfo(4, "rd_set_voltage"),
            BinarySensorInfo(10, "safety_lease_armed", 0),
            BinarySensorInfo(11, "safety_lease_tripped", 0),
            BinarySensorInfo(12, "safety_boot_quarantine", 0),
            SensorInfo(13, "safety_lease_generation", 0),
            SensorInfo(14, "safety_modbus_age", 0),
            SensorInfo(15, "safety_lease_remaining", 0),
            ButtonInfo(16, "safety_lease_renew", 0),
            ButtonInfo(17, "safety_lease_disarm", 0),
            ButtonInfo(18, "safety_lease_release_to_hands_off", 0),
            ButtonInfo(19, "safety_lease_adopt_live_output", 0),
        ]
        return entities, []

    def subscribe_states(self, callback):
        type(self).subscribe_calls += 1
        if type(self).fail_subscribe:
            raise RuntimeError("subscription failed")
        self.callbacks.add(callback)
        if type(self).emit_initial:
            callback(SensorState(1, 12.7))
            callback(SensorState(2, 0.0))
            callback(SensorState(3, 0.0))
            callback(NumberState(4, 14.7))
            callback(BinarySensorState(10, False))
            callback(BinarySensorState(11, False))
            callback(BinarySensorState(12, False))
            callback(SensorState(13, 2.0))
            callback(SensorState(14, 3.0))
            callback(SensorState(15, 0.0))

        def remove():
            type(self).remove_calls += 1
            self.callbacks.discard(callback)

        return remove if type(self).return_remover else None

    async def disconnect(self):
        self.disconnected = True

    def handler_count(self):
        return len(self.callbacks)

    def button_command(self, key, device_id):
        self.button_commands.append((key, device_id))


def _config():
    return PhysicalTransportConfig(
        name="esp128",
        type="esphome",
        enabled=True,
        priority=1,
        connection=ConnectionConfig("127.0.0.1", 6053, key_env="ESPHOME_API_KEY"),
        entities={
            "voltage": "rd_voltage",
            "current": "rd_current",
            "output_state": "rd_output",
            "configured_voltage": "rd_set_voltage",
        },
        edge_entities={
            "edge_lease_renew": "safety_lease_renew",
            "edge_lease_disarm": "safety_lease_disarm",
            "edge_lease_release_to_hands_off": "safety_lease_release_to_hands_off",
            "edge_lease_adopt_live_output": "safety_lease_adopt_live_output",
            "edge_lease_armed": "safety_lease_armed",
            "edge_lease_tripped": "safety_lease_tripped",
            "edge_boot_quarantine": "safety_boot_quarantine",
            "edge_lease_generation": "safety_lease_generation",
            "edge_modbus_age": "safety_modbus_age",
            "edge_lease_remaining": "safety_lease_remaining",
            "edge_lease_ttl": "safety_lease_ttl",
        },
    )


class ESPHomeTransportSubscriptionTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        _FakeClient.instances.clear()
        _FakeClient.subscribe_calls = 0
        _FakeClient.remove_calls = 0
        _FakeClient.fail_subscribe = False
        _FakeClient.emit_initial = True
        _FakeClient.return_remover = True
        _FakeClient.connected_state = True

    async def asyncSetUp(self):
        async def no_sleep(_seconds):
            return None

        self.sleep_patch = patch("runtime.physical.transports.esp128.asyncio.sleep", new=no_sleep)
        self.sleep_patch.start()
        self.client_patch = patch("runtime.physical.transports.esp128.APIClient", _FakeClient)
        self.client_patch.start()
        self.env_patch = patch.dict(os.environ, {"ESPHOME_API_KEY": "test-key"})
        self.env_patch.start()

    async def asyncTearDown(self):
        self.client_patch.stop()
        self.sleep_patch.stop()
        self.env_patch.stop()

    async def test_first_read_registers_one_subscription_and_reads_cache(self):
        transport = ESPHomeTransport(_config(), RDConfig(60.0, 18.0, 1000.0))
        live = await transport.get_live_values()
        self.assertEqual(_FakeClient.subscribe_calls, 1)
        self.assertEqual(live["voltage"], 12.7)
        self.assertEqual(live["configured_voltage"], 14.7)
        await transport.close()

    async def test_output_heartbeat_is_native_callback_not_cache_fetch_time(self):
        import time
        from runtime.safety.runtime_guard import RuntimeSafetyGuard

        transport = ESPHomeTransport(_config(), RDConfig(60.0, 18.0, 1000.0))
        first = await transport.get_live_values()
        source = first["_meta"]["output_state_code_v2"]
        self.assertEqual(source["status"], "ok")
        self.assertEqual(source["source_key"], "output_state_code_v2")
        self.assertEqual(source["last_reported"], first["_meta"]["switch"]["last_reported"])
        self.assertLess(source["age_s"], 8.0)

        # A cache read alone is NOT a new sensor heartbeat.
        guard = RuntimeSafetyGuard.__new__(RuntimeSafetyGuard)
        before = guard._output_evidence(first)
        command_epoch = time.time()
        repeated = await transport.get_live_values()
        unchanged = guard._output_evidence(repeated)
        self.assertEqual(before.heartbeat_epoch, unchanged.heartbeat_epoch)
        self.assertFalse(guard._is_post_command(unchanged, before, command_epoch))

        # Only the actual native SensorState callback advances the heartbeat.
        # Windows wall-clock resolution can round two genuine callbacks to
        # the same epoch. Advance only the transport callback timestamp so
        # the test checks ordering without weakening the guard's strict rule.
        with patch("runtime.physical.transports.esp128.time.time",
                   return_value=command_epoch + 1.0):
            transport._on_state(SensorState(3, 0.0))
        updated = guard._output_evidence(await transport.get_live_values())
        self.assertGreater(updated.heartbeat_epoch, before.heartbeat_epoch)
        self.assertTrue(guard._is_post_command(updated, before, command_epoch))
        await transport.close()

    async def test_stale_native_output_age_not_advertised_fresh(self):
        transport = ESPHomeTransport(_config(), RDConfig(60.0, 18.0, 1000.0))
        await transport.get_live_values()
        transport._state_updated_at[("SensorInfo", 3)] -= 30.0
        live = await transport.get_live_values()
        self.assertGreaterEqual(live["_meta"]["output_state_code_v2"]["age_s"], 30.0)
        self.assertEqual(live["_meta"]["output_state_code_v2"]["last_reported"],
                         live["_meta"]["switch"]["last_reported"])
        await transport.close()

    async def test_repeated_reads_do_not_accumulate_handlers(self):
        transport = ESPHomeTransport(_config(), RDConfig(60.0, 18.0, 1000.0))
        for _ in range(100):
            await transport.get_live_values()
        self.assertEqual(_FakeClient.subscribe_calls, 1)
        self.assertEqual(_FakeClient.instances[0].handler_count(), 1)
        await transport.close()

    async def test_callback_updates_latest_value_only(self):
        transport = ESPHomeTransport(_config(), RDConfig(60.0, 18.0, 1000.0))
        await transport.get_live_values()
        client = _FakeClient.instances[0]
        client.callbacks.copy().pop()(SensorState(1, 13.1))
        live = await transport.get_live_values()
        self.assertEqual(live["voltage"], 13.1)
        self.assertEqual(len(transport._state_cache[("SensorInfo", 1)]), 1)
        await transport.close()

    async def test_same_object_id_sensor_and_number_keep_independent_typed_cache_for_d106(self):
        config = _config()
        config.entities["configured_voltage"] = "rd_voltage"
        original = _FakeClient.list_entities_services

        async def colliding_inventory(client):
            entities, services = await original(client)
            entities.extend((NumberInfo(20, "rd_voltage"),))
            return entities, services

        def colliding_subscription(self, callback):
            type(self).subscribe_calls += 1
            self.callbacks.add(callback)
            callback(SensorState(1, 0.0))
            callback(NumberState(20, 14.72))
            callback(SensorState(2, 0.0))
            callback(SensorState(3, 0.0))
            for key in (10, 11, 12):
                callback(BinarySensorState(key, False))
            for key in (13, 14, 15):
                callback(SensorState(key, 0.0))
            return lambda: self.callbacks.discard(callback)

        with patch.object(_FakeClient, "list_entities_services", colliding_inventory), \
                patch.object(_FakeClient, "subscribe_states", colliding_subscription):
            transport = ESPHomeTransport(config, RDConfig(60.0, 18.0, 1000.0))
            live = await transport.get_live_values()
            self.assertEqual(live["voltage"], 0.0)
            self.assertEqual(live["configured_voltage"], 14.72)
            self.assertEqual(live["_meta"]["voltage"]["native_type"], "SensorState")
            self.assertEqual(live["_meta"]["configured_voltage"]["native_type"], "NumberState")
            self.assertEqual(live["_meta"]["voltage"]["key"], 1)
            self.assertEqual(live["_meta"]["configured_voltage"]["key"], 20)
            # Pinned D147/D148 readers use the former object_id-keyed cache
            # directly. Its collision projection must remain the measured
            # SensorState even when the NumberState callback arrives later.
            self.assertEqual(transport._state_cache["rd_voltage"], {"SensorState": 0.0})
            self.assertEqual(transport._state_types["rd_voltage"], "SensorState")
            legacy_entity = next(item for item in transport.entities
                                 if item.object_id == "rd_voltage")
            legacy_values = transport._state_cache.get(legacy_entity.object_id)
            legacy_type = transport._state_types.get(legacy_entity.object_id)
            self.assertEqual(type(legacy_entity).__name__, "SensorInfo")
            self.assertEqual(legacy_values[legacy_type], 0.0)
            measured_state, measured_meta = await transport.get_entity_state("sensor.rd_voltage")
            setpoint_state, setpoint_meta = await transport.get_entity_state("number.rd_voltage")
            self.assertEqual((measured_state, measured_meta["key"]), (0.0, 1))
            self.assertEqual((setpoint_state, setpoint_meta["key"]), (14.72, 20))

            # D106's normal native record helper must identify SensorInfo from
            # the colliding inventory by type and key, not reject both entries.
            from tools import node104_d106_live_observer as d106
            measured = d106._native_record("voltage_v", "rd_voltage", transport,
                                           tuple(transport.entities), time.time())
            self.assertEqual(measured["value"], 0.0)
            self.assertEqual(measured["meta"]["entity_type"], "SensorInfo")
            self.assertEqual(measured["meta"]["native_key"], 1)
            # An operator setpoint NumberInfo is not an independent RD
            # readback. If mapped to the measured ID, D106 must reject it.
            with self.assertRaisesRegex(
                d106.ro.ProofError, "readback aliases measured channel",
            ):
                d106._native_record(
                    "set_voltage_v", "rd_voltage", transport,
                    tuple(transport.entities), time.time(),
                )
            await transport.close()

    async def test_concurrent_reads_still_use_one_subscription(self):
        transport = ESPHomeTransport(_config(), RDConfig(60.0, 18.0, 1000.0))
        await asyncio.gather(*(transport.get_live_values() for _ in range(20)))
        self.assertEqual(_FakeClient.subscribe_calls, 1)
        self.assertEqual(_FakeClient.instances[0].handler_count(), 1)
        await transport.close()

    async def test_close_removes_subscription_and_next_connection_recreates_one(self):
        transport = ESPHomeTransport(_config(), RDConfig(60.0, 18.0, 1000.0))
        await transport.get_live_values()
        await transport.close()
        self.assertEqual(_FakeClient.remove_calls, 1)
        self.assertEqual(transport._state_cache, {})
        await transport.get_live_values()
        self.assertEqual(_FakeClient.subscribe_calls, 2)
        self.assertEqual(_FakeClient.remove_calls, 1)
        await transport.close()
        self.assertEqual(_FakeClient.remove_calls, 2)

    async def test_close_reconnect_requires_new_native_baseline_before_output_admission(self):
        transport = ESPHomeTransport(_config(), RDConfig(60.0, 18.0, 1000.0))
        await transport.get_live_values()
        await transport.close()
        self.assertTrue(transport._reconnecting_subscription)

        _FakeClient.emit_initial = False
        with self.assertRaisesRegex(RuntimeError, "baseline is not restored"):
            await transport.command_output(True)
        self.assertEqual(_FakeClient.subscribe_calls, 2)
        self.assertEqual(_FakeClient.instances[-1].handler_count(), 1)
        self.assertTrue(transport._reconnecting_subscription)
        native_output, native_meta = await transport.get_physical_output_report()
        self.assertIsNone(native_output)
        self.assertEqual(native_meta["status"], "unknown")
        partial = await transport.get_live_values()
        self.assertIsNone(partial["output_state_code_v2"])
        self.assertEqual(partial["_meta"]["voltage"]["status"], "unknown")
        await transport.close()

    async def test_late_old_connection_closed_event_cannot_invalidate_new_subscription(self):
        transport = ESPHomeTransport(_config(), RDConfig(60.0, 18.0, 1000.0))
        await transport.get_live_values()
        old_client = _FakeClient.instances[0]
        old_closed_callback = next(iter(old_client.closed_callbacks))
        old_client.disconnected = True
        _FakeClient.emit_initial = False
        await transport.get_live_values()
        new_client = _FakeClient.instances[-1]
        new_callback = next(iter(new_client.callbacks))
        generation = transport._native_connection_generation

        old_closed_callback(RuntimeError("late close notification"))

        self.assertIs(transport.client, new_client)
        self.assertEqual(transport._native_connection_generation, generation)
        self.assertIs(transport._state_subscription_remover is not None, True)
        self.assertEqual(new_client.handler_count(), 1)
        self.assertTrue(transport._reconnecting_subscription)
        new_callback(SensorState(3, 0.0))
        await transport.close()

    async def test_cancellation_during_reconnect_wait_keeps_generation_baseline_blocked(self):
        transport = ESPHomeTransport(_config(), RDConfig(60.0, 18.0, 1000.0))
        await transport.get_live_values()
        old_client = _FakeClient.instances[0]
        old_callback = next(iter(old_client.callbacks))
        old_client.disconnected = True
        _FakeClient.emit_initial = False
        waiting = asyncio.Event()
        release = asyncio.Event()

        async def block_reconnect_wait(seconds):
            if seconds == 0.5:
                return
            if seconds == 0.2:
                waiting.set()
                await release.wait()

        with patch("runtime.physical.transports.esp128.asyncio.sleep",
                   new=block_reconnect_wait):
            task = asyncio.create_task(transport.get_live_values())
            await waiting.wait()
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task

        generation = transport._native_connection_generation
        for key, value, state_type in (
            (1, 14.72, SensorState), (2, 0.25, SensorState),
            (3, 1.0, SensorState), (4, 14.75, NumberState),
        ):
            old_callback(state_type(key, value))
        self.assertTrue(transport._reconnecting_subscription)
        self.assertEqual(transport._native_connection_generation, generation)
        self.assertEqual(transport._state_cache, {})
        with self.assertRaisesRegex(RuntimeError, "baseline is not restored"):
            await transport.command_output(True)
        await transport.close()

    async def test_subscription_failure_does_not_leave_partial_state(self):
        _FakeClient.fail_subscribe = True
        transport = ESPHomeTransport(_config(), RDConfig(60.0, 18.0, 1000.0))
        with self.assertRaisesRegex(RuntimeError, "subscription failed"):
            await transport.get_live_values()
        self.assertIsNone(transport._state_subscription_remover)
        self.assertEqual(transport._state_cache, {})
        await transport.close()

    async def test_api_without_remover_is_bounded_by_connection_lifecycle(self):
        _FakeClient.return_remover = False
        transport = ESPHomeTransport(_config(), RDConfig(60.0, 18.0, 1000.0))
        for _ in range(100):
            await transport.get_live_values()
        self.assertEqual(_FakeClient.subscribe_calls, 1)
        self.assertEqual(_FakeClient.instances[0].handler_count(), 1)
        await transport.close()
        self.assertTrue(_FakeClient.instances[0].disconnected)

    async def test_missing_initial_state_remains_unknown(self):
        _FakeClient.emit_initial = False
        transport = ESPHomeTransport(_config(), RDConfig(60.0, 18.0, 1000.0))
        live = await transport.get_live_values()
        self.assertIsNone(live["voltage"])
        self.assertEqual(live["_meta"]["voltage"]["status"], "unknown")
        self.assertIsNone(live["output_state_code_v2"])
        self.assertEqual(live["switch"], "unknown")
        await transport.close()

    async def test_out_of_range_native_output_code_is_unknown_not_off(self):
        transport = ESPHomeTransport(_config(), RDConfig(60.0, 18.0, 1000.0))
        await transport.get_live_values()
        transport._on_state(SensorState(3, 2.0))
        live = await transport.get_live_values()
        self.assertEqual(live["output_state_code_v2"], 2.0)
        self.assertEqual(live["switch"], "unknown")
        await transport.close()

    async def test_native_edge_readback_returns_all_six_states_with_age_and_type(self):
        transport = ESPHomeTransport(_config(), RDConfig(60.0, 18.0, 1000.0))
        for entity_id in (
            "binary_sensor.rd6018_rd_6018_safety_lease_armed",
            "binary_sensor.rd6018_rd_6018_safety_lease_tripped",
            "binary_sensor.rd6018_rd_6018_safety_boot_quarantine",
            "sensor.rd6018_rd_6018_safety_lease_generation",
            "sensor.rd6018_rd_6018_safety_modbus_age",
            "sensor.rd6018_rd_6018_safety_lease_remaining",
        ):
            value, attrs = await transport.get_entity_state(entity_id)
            self.assertIsNotNone(value)
            self.assertEqual(attrs["source"], "esp_native_api")
            self.assertLessEqual(attrs["age_s"], 20.0)
        await transport.close()

    async def test_native_missing_edge_entity_is_fail_closed(self):
        config = _config()
        config = PhysicalTransportConfig(
            config.name, config.type, config.enabled, config.priority,
            config.connection, config.entities,
            {**config.edge_entities, "edge_lease_armed": "not_present"},
        )
        transport = ESPHomeTransport(config, RDConfig(60.0, 18.0, 1000.0))
        value, attrs = await transport.get_entity_state(
            "binary_sensor.rd6018_rd_6018_safety_lease_armed"
        )
        self.assertIsNone(value)
        self.assertEqual(attrs["status"], "missing")
        await transport.close()

    async def test_physical_output_report_uses_configured_sensor_not_edge_whitelist(self):
        transport = ESPHomeTransport(_config(), RDConfig(60.0, 18.0, 1000.0))
        from hass_api import HassClient
        from runtime.physical.connectors.esp_direct import ESPDirectConnector
        connector = ESPDirectConnector.__new__(ESPDirectConnector)
        connector.transport = transport
        hass = HassClient("", "", backend=connector)
        value, attrs = await hass.get_native_physical_output_report()
        self.assertEqual(value, 0.0)
        self.assertEqual(attrs["native_type"], "SensorState")
        self.assertIsInstance(attrs["subscription_timestamp_monotonic"], float)
        self.assertLessEqual(attrs["age_s"], 8.0)
        edge_value, edge_attrs = await transport.get_entity_state("sensor.arbitrary_native_output")
        self.assertIsNone(edge_value)
        self.assertEqual(edge_attrs["status"], "missing")
        await transport.close()

    async def test_native_read_resolution_is_config_whitelisted_and_button_write_stays_edge_only(self):
        config = _config()
        config.entities.update({
            "autonomous_mode": "safety_autonomous_mode",
            "protection_code": "protection_status_code",
        })
        transport = ESPHomeTransport(config, RDConfig(60.0, 18.0, 1000.0))
        self.assertEqual(transport._read_object_id(
            "binary_sensor.rd6018_safety_autonomous_mode"), "safety_autonomous_mode")
        value, attrs = await transport.get_entity_state("sensor.unconfigured_native_object")
        self.assertIsNone(value)
        self.assertEqual(attrs["status"], "missing")
        # Ordinary configured read mappings must not become write authority.
        self.assertIsNone(transport._edge_object_id("button.safety_autonomous_mode"))
        with self.assertRaisesRegex(RuntimeError, "not available"):
            await transport.press_button("button.safety_autonomous_mode")
        self.assertEqual(_FakeClient.instances[0].button_commands, [])
        await transport.close()

    async def test_physical_reports_preserve_native_generation_and_callback_time(self):
        config = _config()
        config.entities["autonomous_mode"] = "safety_autonomous_mode"
        transport = ESPHomeTransport(config, RDConfig(60.0, 18.0, 1000.0))
        try:
            await transport._ensure_state_subscription()
            mode = BinarySensorInfo(30, "safety_autonomous_mode")
            transport.entities = (*transport.entities, mode)
            transport._entities_by_key[30] = [mode]
            transport._on_state(BinarySensorState(30, True))
            generation = transport._native_connection_generation
            for reader, expected, identity in (
                (transport.get_physical_output_report, 0.0, ("SensorInfo", 3)),
                (transport.get_physical_current_report, 0.0, ("SensorInfo", 2)),
                (transport.get_physical_autonomous_report, True, ("BinarySensorInfo", 30)),
            ):
                value, meta = await reader()
                self.assertEqual(value, expected)
                self.assertEqual(meta["status"], "ok")
                self.assertEqual(meta["connection_generation"], generation)
                self.assertEqual(meta["subscription_timestamp_monotonic"],
                                 transport._state_updated_at[identity])
            live = await transport.get_live_values()
            self.assertEqual(live["_meta"]["output_state_code_v2"]["connection_generation"], generation)
        finally:
            await transport.close()

    async def test_physical_output_report_fails_closed_for_unknown_stale_and_wrong_type(self):
        transport = ESPHomeTransport(_config(), RDConfig(60.0, 18.0, 1000.0))
        _FakeClient.emit_initial = False
        value, attrs = await transport.get_physical_output_report()
        self.assertIsNone(value)
        self.assertEqual(attrs["status"], "unknown")
        await transport.close()

        _FakeClient.emit_initial = True
        transport = ESPHomeTransport(_config(), RDConfig(60.0, 18.0, 1000.0))
        await transport._ensure_state_subscription()
        transport._state_updated_at[("SensorInfo", 3)] -= 9.0
        value, attrs = await transport.get_physical_output_report()
        self.assertIsNone(value)
        self.assertEqual(attrs["status"], "stale")
        self.assertGreater(attrs["age_s"], 8.0)
        await transport.close()

        transport = ESPHomeTransport(_config(), RDConfig(60.0, 18.0, 1000.0))
        await transport._ensure_state_subscription()
        transport._on_state(_NumberState(3, 0.0))
        value, attrs = await transport.get_physical_output_report()
        self.assertEqual(value, 0.0)
        self.assertEqual(attrs["native_type"], "SensorState")
        transport._on_state(SensorState(3, 1.0))
        value, attrs = await transport.get_physical_output_report()
        self.assertEqual(value, 1.0)
        self.assertEqual(attrs["native_type"], "SensorState")
        await transport.close()

    async def test_physical_output_report_rejects_non_binary_sensor_values(self):
        transport = ESPHomeTransport(_config(), RDConfig(60.0, 18.0, 1000.0))
        await transport._ensure_state_subscription()
        transport._on_state(SensorState(3, 2.0))
        value, attrs = await transport.get_physical_output_report()
        self.assertIsNone(value)
        self.assertEqual(attrs["status"], "invalid_value")
        await transport.close()

    async def test_native_button_path_does_not_use_home_assistant(self):
        transport = ESPHomeTransport(_config(), RDConfig(60.0, 18.0, 1000.0))
        await transport.discover()
        self.assertTrue(await transport.press_button(
            "button.rd6018_rd_6018_safety_lease_renew"
        ))
        self.assertEqual(_FakeClient.instances[0].button_commands, [(16, 0)])
        await transport.close()

    async def test_button_inventory_is_read_only_and_restricted_to_configured_button(self):
        transport = ESPHomeTransport(_config(), RDConfig(60.0, 18.0, 1000.0))
        info = await transport.get_button_info(
            "button.rd6018_rd_6018_safety_lease_release_to_hands_off"
        )
        self.assertEqual(info["status"], "ok")
        self.assertEqual(info["native_type"], "ButtonInfo")
        self.assertEqual(info["key"], 18)
        self.assertEqual(_FakeClient.instances[0].button_commands, [])
        missing = await transport.get_button_info("button.arbitrary_button")
        self.assertEqual(missing["status"], "missing")
        await transport.close()

    async def test_native_autonomous_buttons_use_explicit_recipe_and_buttoninfo(self):
        from pathlib import Path
        import yaml
        recipe = yaml.safe_load(Path("config/physical/esp128.yaml").read_text(encoding="utf-8"))
        self.assertEqual(recipe["edge_entities"]["edge_autonomous_enter"], "safety_enter_autonomous")
        self.assertEqual(recipe["edge_entities"]["edge_autonomous_exit"], "safety_exit_autonomous")
        config = _config()
        config.edge_entities.update({
            "edge_autonomous_enter": "safety_enter_autonomous",
            "edge_autonomous_exit": "safety_exit_autonomous",
        })
        original = _FakeClient.list_entities_services

        async def with_autonomous(client):
            entities, services = await original(client)
            entities.extend([ButtonInfo(20, "safety_enter_autonomous", 0),
                             ButtonInfo(21, "safety_exit_autonomous", 0)])
            return entities, services

        with patch.object(_FakeClient, "list_entities_services", with_autonomous):
            transport = ESPHomeTransport(config, RDConfig(60.0, 18.0, 1000.0))
            enter = "button.rd6018_rd_6018_safety_enter_autonomous"
            exit_ = "button.rd6018_rd_6018_safety_exit_autonomous"
            self.assertEqual((await transport.get_button_info(enter))["native_type"], "ButtonInfo")
            self.assertEqual((await transport.get_button_info(exit_))["native_type"], "ButtonInfo")
            self.assertTrue(await transport.press_button(enter))
            self.assertTrue(await transport.press_button(exit_))
            self.assertEqual(_FakeClient.instances[0].button_commands, [(20, 0), (21, 0)])
            await transport.close()

    async def test_autonomous_button_without_recipe_mapping_fails_closed(self):
        original = _FakeClient.list_entities_services

        async def with_autonomous(client):
            entities, services = await original(client)
            entities.append(ButtonInfo(20, "safety_enter_autonomous", 0))
            return entities, services

        with patch.object(_FakeClient, "list_entities_services", with_autonomous):
            transport = ESPHomeTransport(_config(), RDConfig(60.0, 18.0, 1000.0))
            button = "button.rd6018_rd_6018_safety_enter_autonomous"
            self.assertEqual((await transport.get_button_info(button))["status"], "missing")
            with self.assertRaisesRegex(RuntimeError, "not available"):
                await transport.press_button(button)
            self.assertEqual(_FakeClient.instances[0].button_commands, [])
            await transport.close()

    async def test_live_adoption_button_requires_explicit_mapping_and_uses_native_inventory(self):
        transport = ESPHomeTransport(_config(), RDConfig(60.0, 18.0, 1000.0))
        entity_id = "button.rd6018_rd_6018_safety_lease_adopt_live_output"
        info = await transport.get_button_info(entity_id)
        self.assertEqual(info["status"], "ok")
        self.assertEqual(info["native_type"], "ButtonInfo")
        self.assertEqual(info["object_id"], "safety_lease_adopt_live_output")
        self.assertEqual(info["key"], 19)
        self.assertEqual(_FakeClient.instances[0].button_commands, [])
        self.assertTrue(await transport.press_button(entity_id))
        self.assertEqual(_FakeClient.instances[0].button_commands, [(19, 0)])
        await transport.close()

    async def test_live_adoption_button_missing_mapping_or_wrong_native_type_fails_closed(self):
        config = _config()
        config.edge_entities.pop("edge_lease_adopt_live_output")
        transport = ESPHomeTransport(config, RDConfig(60.0, 18.0, 1000.0))
        missing = await transport.get_button_info(
            "button.rd6018_rd_6018_safety_lease_adopt_live_output")
        self.assertEqual(missing["status"], "missing")
        await transport.close()

        transport = ESPHomeTransport(_config(), RDConfig(60.0, 18.0, 1000.0))
        original = _FakeClient.list_entities_services

        async def wrong_type(client):
            entities, services = await original(client)
            entities[-1] = SimpleNamespace(key=19,
                object_id="safety_lease_adopt_live_output", device_id=0)
            return entities, services

        with patch.object(_FakeClient, "list_entities_services", wrong_type):
            wrong = await transport.get_button_info(
                "button.rd6018_rd_6018_safety_lease_adopt_live_output")
        self.assertEqual(wrong["status"], "wrong_type")
        self.assertEqual(wrong["native_type"], "SimpleNamespace")
        await transport.close()

    def test_native_reconnect_coherence_requires_valid_independent_callback_age(self):
        from runtime.physical.transports.esp128_callback_coherence import native_batch_complete
        configured = {"output_state": "rd_output", "configured_voltage": "rd_set_voltage"}
        readings = {
            "output_state": (0.0, {"status": "ok", "age_s": 0.5}),
            "configured_voltage": (16.5, {"status": "ok", "age_s": 0.7}),
        }
        self.assertTrue(native_batch_complete(configured, readings))
        for invalid in (None, -0.1, 8.1, float("nan"), True):
            with self.subTest(age=invalid):
                degraded = dict(readings)
                degraded["configured_voltage"] = (16.5, {"status": "ok", "age_s": invalid})
                self.assertFalse(native_batch_complete(configured, degraded))
        self.assertFalse(native_batch_complete(configured, {
            "output_state": readings["output_state"],
        }))

    async def test_independent_battery_and_set_voltage_callback_loss_does_not_invent_outage(self):
        # UI incident: an aged battery callback and missing Vset readback can
        # coexist without a Native TCP outage. One sensor recovery does not
        # refresh the other's timestamp or create a synthetic disconnect.
        transport = ESPHomeTransport(_config(), RDConfig(60.0, 18.0, 1000.0))
        transport.config.entities["battery_voltage"] = "rd_battery"
        original_inventory = _FakeClient.list_entities_services

        async def with_battery(client):
            entities, services = await original_inventory(client)
            entities.append(SensorInfo(22, "rd_battery"))
            return entities, services

        with patch.object(_FakeClient, "list_entities_services", with_battery):
            try:
                await transport.get_live_values()
                client = _FakeClient.instances[-1]
                for callback in tuple(client.callbacks):
                    callback(SensorState(22, 12.75))
                battery_identity = ("SensorInfo", 22)
                number_identity = ("NumberInfo", 4)
                transport._state_updated_at[battery_identity] -= 23.7
                transport._state_cache.pop(number_identity)
                transport._state_types.pop(number_identity)
                first = await transport.get_live_values()
                self.assertIsNone(first["set_voltage_readback_v2"])
                self.assertEqual(first["_meta"]["set_voltage_readback_v2"]["status"], "unknown")
                self.assertGreater(first["_meta"]["battery_voltage"]["age_s"], 20.0)
                self.assertNotIn("_native_link_outage_since", first)

                for callback in tuple(client.callbacks):
                    callback(NumberState(4, 16.5))
                second = await transport.get_live_values()
                self.assertEqual(second["set_voltage_readback_v2"], 16.5)
                self.assertLess(second["_meta"]["set_voltage_readback_v2"]["age_s"], 8.0)
                self.assertGreater(second["_meta"]["battery_voltage"]["age_s"], 20.0)
                self.assertNotIn("_native_link_outage_since", second)

                for callback in tuple(client.callbacks):
                    callback(SensorState(22, 12.76))
                recovered = await transport.get_live_values()
                self.assertLess(recovered["_meta"]["battery_voltage"]["age_s"], 8.0)
                self.assertEqual(recovered["set_voltage_readback_v2"], 16.5)
                self.assertNotIn("_native_link_outage_since", recovered)
                self.assertEqual(len(_FakeClient.instances), 1)
            finally:
                await transport.close()

    async def test_reconnect_waits_for_delayed_complete_native_register_batch(self):
        transport = ESPHomeTransport(_config(), RDConfig(60.0, 18.0, 1000.0))
        await transport.get_live_values()
        first = _FakeClient.instances[0]
        first.disconnected = True
        _FakeClient.emit_initial = False
        recovery_ticks = []

        async def delayed_callback(seconds):
            if seconds == 0.2:
                recovery_ticks.append(seconds)
                client = _FakeClient.instances[-1]
                if len(recovery_ticks) == 1:
                    for callback in client.callbacks:
                        callback(SensorState(3, 1.0))
                if len(recovery_ticks) == 3:
                    for callback in client.callbacks:
                        callback(SensorState(1, 14.72))
                        callback(SensorState(2, 0.25))
                        callback(NumberState(4, 14.75))

        with patch("runtime.physical.transports.esp128.asyncio.sleep",
                   new=delayed_callback):
            live = await transport.get_live_values()
        self.assertEqual(len(recovery_ticks), 3)
        self.assertEqual(live["set_voltage_readback_v2"], 14.75)
        self.assertEqual(live["voltage"], 14.72)
        self.assertEqual(live["switch"], "on")
        self.assertEqual(live["_meta"]["set_voltage_readback_v2"]["status"], "ok")
        self.assertFalse(transport._reconnecting_subscription)
        self.assertNotIn("_native_link_outage_since", live)
        await transport.close()

    async def test_reconnect_still_fails_closed_after_missing_register_timeout(self):
        transport = ESPHomeTransport(_config(), RDConfig(60.0, 18.0, 1000.0))
        await transport.get_live_values()
        _FakeClient.instances[0].disconnected = True
        _FakeClient.emit_initial = False
        live = await transport.get_live_values()
        self.assertEqual(len(_FakeClient.instances), 2)
        self.assertIsNone(live["set_voltage_readback_v2"])
        self.assertEqual(live["_meta"]["set_voltage_readback_v2"]["status"], "unknown")
        self.assertIn("_native_link_outage_since", live)
        # An incomplete reconnect must not release ON admission even if
        # the bounded callback wait has expired.
        self.assertTrue(transport._reconnecting_subscription)
        with self.assertRaisesRegex(RuntimeError, "baseline is not restored"):
            await transport.command_output(True)
        # A later complete callback batch may release the same reconnect
        # without a second TCP outage or an automatic ON command.
        for callback in tuple(_FakeClient.instances[-1].callbacks):
            callback(SensorState(1, 14.72))
            callback(SensorState(2, 0.0))
            callback(SensorState(3, 0.0))
            callback(NumberState(4, 14.75))
        recovered = await transport.get_live_values()
        self.assertFalse(transport._reconnecting_subscription)
        self.assertNotIn("_native_link_outage_since", recovered)
        await transport.close()

    async def test_late_callback_from_old_connection_cannot_satisfy_native_baseline(self):
        transport = ESPHomeTransport(_config(), RDConfig(60.0, 18.0, 1000.0))
        await transport.get_live_values()
        old_client = _FakeClient.instances[0]
        old_callback = next(iter(old_client.callbacks))
        old_generation = transport._native_connection_generation

        old_client.disconnected = True
        _FakeClient.emit_initial = False
        live = await transport.get_live_values()
        new_client = _FakeClient.instances[-1]
        new_generation = transport._native_connection_generation
        self.assertIsNot(old_client, new_client)
        self.assertTrue(transport._reconnecting_subscription)
        self.assertIsNone(live["output_state_code_v2"])

        # Simulate an already-dispatched callback from the old subscription
        # arriving after the reconnect cache has been cleared.
        for key, value, state_type in (
            (1, 14.72, SensorState), (2, 0.25, SensorState),
            (3, 1.0, SensorState), (4, 14.75, NumberState),
        ):
            old_callback(state_type(key, value))

        from hass_api import HassClient
        from runtime.physical.connectors.esp_direct import ESPDirectConnector
        connector = ESPDirectConnector.__new__(ESPDirectConnector)
        connector.transport = transport
        hass = HassClient("", "", backend=connector)
        value, attrs = await hass.get_native_physical_output_report()
        self.assertIsNone(value)
        self.assertEqual(attrs["status"], "unknown")
        self.assertEqual(attrs["source"], "esp_native_api")
        self.assertEqual(attrs["connection_generation"], new_generation)
        self.assertIsNone(attrs.get("subscription_timestamp_monotonic"))
        self.assertTrue(transport._reconnecting_subscription)
        self.assertGreater(new_generation, old_generation)
        await transport.close()

    async def test_reconnects_when_cached_client_reports_disconnected(self):
        transport = ESPHomeTransport(_config(), RDConfig(60.0, 18.0, 1000.0))
        await transport.get_live_values()
        first = _FakeClient.instances[0]
        type(first).connected_state = False
        await transport.get_live_values()
        self.assertEqual(len(_FakeClient.instances), 2)
        self.assertTrue(first.disconnected)
        await transport.close()


if __name__ == "__main__":
    unittest.main()
