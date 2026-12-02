from __future__ import annotations

import os
import time
import asyncio
import inspect
import json
import math
import uuid
from datetime import datetime, timezone
from collections.abc import Callable
from typing import Any

from aioesphomeapi import APIClient

from runtime.config.models import PhysicalTransportConfig, RDConfig
from runtime.output.bridge import HardwareCapability, HardwareSnapshot
from runtime.output.command_receipt import OutputCommandReceipt

from .base import ReadOnlyTransport
from .esp128_callback_coherence import REQUIRED_NATIVE_CALLBACKS, native_batch_complete

OUTPUT_COMMAND_TIMEOUT_S = 20.0
OUTPUT_COMMAND_TERMINAL_STATES = {"APPLIED", "REJECTED", "OUTCOME_UNCERTAIN", "NOT_QUEUED", "CANCELED"}


class ESPHomeTransport(ReadOnlyTransport):
    def __init__(self, config: PhysicalTransportConfig, rd: RDConfig):
        self.config, self.rd = config, rd
        self.client: APIClient | None = None
        self.entities: tuple[Any, ...] = ()
        self.services: tuple[Any, ...] = ()
        self._entities_by_key: dict[int, list[Any]] = {}
        # Native keys identify callback streams. object_id is not unique across
        # ESPHome domains (for example SensorInfo and NumberInfo can collide).
        self._state_cache: dict[tuple[str, int], dict[str, Any]] = {}
        self._state_updated_at: dict[tuple[str, int], float] = {}
        self._state_reported_at: dict[tuple[str, int], float] = {}
        self._state_types: dict[tuple[str, int], str] = {}
        # Keep the exact callback objects for request-scoped Native evidence.
        # Keys include the Native info domain because ESPHome keys can collide.
        self._native_callback_records: dict[tuple[str, int], tuple[Any, float, int, Any, Any]] = {}
        self._state_subscription_remover: Callable[[], None] | None = None
        self._connection_closed_remover: Callable[[], None] | None = None
        self._state_subscription_lock = asyncio.Lock()
        # After a broken Native link, one read must wait for the complete
        # *new* register callback set before feeding the safety guard.
        self._reconnecting_subscription = False
        self._native_link_outage_since: float | None = None
        self._native_connection_generation = 0
        self._output_receipts: dict[str, dict[str, Any]] = {}
        self._output_receipt_events: dict[str, asyncio.Event] = {}

    async def _connect(self):
        key = os.getenv(self.config.connection.key_env or "", "")
        if not key:
            raise RuntimeError("ESPHome encryption key environment variable is not set")
        self.client = APIClient(self.config.connection.host, self.config.connection.port, None, noise_psk=key)
        await self.client.connect(login=True)
        self._native_connection_generation += 1
        add_closed_callback = getattr(self.client, "add_connection_closed_callback", None)
        if callable(add_closed_callback):
            client = self.client
            generation = self._native_connection_generation
            self._connection_closed_remover = add_closed_callback(
                lambda event: self._on_connection_closed(
                    event, connection_generation=generation, source_client=client
                )
            )
        self.entities, self.services = await self.client.list_entities_services()
        self._entities_by_key = {}
        for entity in self.entities:
            self._entities_by_key.setdefault(int(entity.key), []).append(entity)

    def _on_connection_closed(self, _event: Any, *,
                              connection_generation: int | None = None,
                              source_client: Any = None) -> None:
        """Invalidate the cached subscription when aioesphomeapi loses the link."""
        if (connection_generation is not None
                and (connection_generation != self._native_connection_generation
                     or source_client is not self.client)):
            return
        self._reconnecting_subscription = True
        self._native_connection_generation += 1
        if self._native_link_outage_since is None:
            self._native_link_outage_since = time.monotonic()
        self._state_subscription_remover = None
        self._state_cache.clear()
        self._state_updated_at.clear()
        self._state_reported_at.clear()
        self._state_types.clear()
        self._native_callback_records.clear()
        self._output_receipts.clear()
        for event in self._output_receipt_events.values():
            event.set()
        self._output_receipt_events.clear()

    async def _ensure_connected(self) -> None:
        client = self.client
        if client is not None and bool(getattr(client, "is_connected", True)):
            return
        if client is not None:
            if self._native_link_outage_since is None:
                self._native_link_outage_since = time.monotonic()
            await self.close()
            self._reconnecting_subscription = True
        await self._connect()

    def _on_state(self, state: Any, *, connection_generation: int | None = None,
                  source_client: Any = None) -> None:
        """Retain only the latest primitive value for each entity."""
        if (connection_generation is not None
                and (connection_generation != self._native_connection_generation
                     or source_client is not self.client)):
            return
        key = getattr(state, "key", None)
        if key is None:
            return
        state_type = type(state).__name__
        value = getattr(state, "state", None)
        # Compatibility with the existing D061 output guard. Output state is a
        # dedicated sensor; keep its legacy timestamp lookup without sharing
        # voltage/current measurements with number setpoints.
        output_id = self.config.entities.get("output_state")
        if any(str(entity.object_id) == output_id for entity in self._entities_by_key.get(int(key), ())):
            self._state_updated_at[output_id] = time.monotonic()
        expected_info = {"SensorState": "SensorInfo", "NumberState": "NumberInfo",
                         "BinarySensorState": "BinarySensorInfo", "SwitchState": "SwitchInfo",
                         "TextSensorState": "TextSensorInfo"}.get(state_type)
        for entity in self._entities_by_key.get(int(key), ()):
            if type(entity).__name__ != expected_info:
                continue
            identity = (type(entity).__name__, int(entity.key))
            callback_monotonic = time.monotonic()
            self._native_callback_records[identity] = (
                state, callback_monotonic, self._native_connection_generation, self.client, self
            )
            self._state_cache.setdefault(identity, {})[state_type] = value
            self._state_updated_at[identity] = callback_monotonic
            self._state_reported_at[identity] = time.time()
            self._state_types[identity] = state_type
            status_id = self.config.entities.get("output_command_status")
            if state_type == "TextSensorState" and str(entity.object_id) == status_id and isinstance(value, str):
                try:
                    receipt = json.loads(value)
                except (TypeError, ValueError):
                    receipt = None
                if isinstance(receipt, dict) and isinstance(receipt.get("request_id"), str):
                    request_id = receipt["request_id"]
                    event = self._output_receipt_events.get(request_id)
                    if event is not None:
                        self._output_receipts[request_id] = receipt
                        event.set()

            # Keep the read-only object_id cache shape used by pinned D147/D148
            # collectors. ESPHome object_ids can collide across domains, so
            # measurements own that projection whenever a SensorInfo exists;
            # a colliding NumberState can never replace a measured SensorState.
            object_id = str(entity.object_id)
            candidates = [item for entities in self._entities_by_key.values()
                          for item in entities if str(item.object_id) == object_id]
            sensors = [item for item in candidates if type(item).__name__ == "SensorInfo"]
            legacy_entity = sensors[0] if len(sensors) == 1 else (
                candidates[0] if len(candidates) == 1 else None)
            if legacy_entity is entity:
                self._state_cache[object_id] = {state_type: value}
                self._state_updated_at[object_id] = self._state_updated_at[identity]
                self._state_reported_at[object_id] = self._state_reported_at[identity]
                self._state_types[object_id] = state_type

    def _edge_object_id(self, entity_id: str) -> str | None:
        """Resolve a HA-shaped lease ID to the configured native object ID."""
        configured = self.config.edge_entities
        for object_id in configured.values():
            if entity_id == object_id or entity_id.endswith(f".{object_id}"):
                return object_id
        suffix = str(entity_id).rsplit(".", 1)[-1]
        if suffix in {
            "safety_lease_armed",
            "safety_lease_tripped",
            "safety_boot_quarantine",
            "safety_lease_generation",
            "safety_modbus_age",
            "safety_lease_remaining",
        }:
            return configured.get(
                {
                    "safety_lease_armed": "edge_lease_armed",
                    "safety_lease_tripped": "edge_lease_tripped",
                    "safety_boot_quarantine": "edge_boot_quarantine",
                    "safety_lease_generation": "edge_lease_generation",
                    "safety_modbus_age": "edge_modbus_age",
                    "safety_lease_remaining": "edge_lease_remaining",
                }[suffix],
                suffix,
            )
        for key, object_id in configured.items():
            if entity_id.endswith(str(object_id)):
                return object_id
        return None

    def _read_object_id(self, entity_id: str) -> str | None:
        """Resolve reads only through explicitly configured entity mappings.

        Reads may cover ordinary configured sensors as well as edge entities, but
        native inventory remains closed: a caller cannot probe an arbitrary object.
        Keep this separate from _edge_object_id so the button write whitelist does
        not expand with the read mappings.
        """
        candidate = str(entity_id)
        configured_ids = set(map(str, self.config.entities.values()))
        configured_ids.update(map(str, self.config.edge_entities.values()))
        for object_id in configured_ids:
            # HA may include a registry/device prefix before the ESPHome object ID.
            # This suffix match remains safe because object_id came from the explicit
            # configuration whitelist above.
            if (candidate == object_id or candidate.endswith("." + object_id)
                    or candidate.endswith("_" + object_id)):
                return object_id
        return None

    async def get_entity_state(self, entity_id: str) -> tuple[Any, dict[str, Any]]:
        """Read one native state with its source type and monotonic age."""
        await self._ensure_state_subscription()
        await asyncio.sleep(0.5)
        object_id = self._read_object_id(entity_id)
        domain = str(entity_id).split(".", 1)[0]
        expected = {
            "sensor": "SensorInfo", "number": "NumberInfo",
            "binary_sensor": "BinarySensorInfo", "switch": "SwitchInfo",
        }.get(domain)
        return self._read_subscribed_state(object_id, expected)

    async def get_button_info(self, entity_id: str) -> dict[str, Any]:
        """Read native inventory for one explicitly configured edge button.

        This deliberately uses entity inventory only: it does not subscribe to
        state and cannot invoke a command. Restrict resolution to configured
        ``edge_*`` button mappings so preflight cannot probe arbitrary objects.
        """
        configured_ids = {
            str(object_id) for key, object_id in self.config.edge_entities.items()
            if str(key).startswith("edge_") and str(object_id)
        }
        candidate = str(entity_id)
        object_id = next((item for item in configured_ids
                          if candidate == "button." + item
                          or candidate.endswith("." + item)
                          or candidate.endswith("_" + item)), None)
        if not str(entity_id).startswith("button.") or object_id is None:
            return {"status": "missing", "object_id": None, "native_type": None}
        await self._ensure_connected()
        entity = next((item for item in self.entities
                       if str(item.object_id) == object_id), None)
        if entity is None:
            return {"status": "missing", "object_id": object_id, "native_type": None}
        native_type = type(entity).__name__
        return {
            "status": "ok" if native_type == "ButtonInfo" else "wrong_type",
            "exists": True,
            "object_id": object_id,
            "native_type": native_type,
            "key": int(entity.key),
            "device_id": int(entity.device_id),
        }

    def _read_subscribed_state(self, object_id: str | None,
                               expected_entity_type: str | None = None) -> tuple[Any, dict[str, Any]]:
        matches = [item for item in self.entities
                   if str(item.object_id) == object_id
                   and (expected_entity_type is None
                        or type(item).__name__ == expected_entity_type)]
        entity = matches[0] if len(matches) == 1 else None
        base = {
            "source": "esp_native_api",
            "object_id": object_id,
            "connection_generation": self._native_connection_generation,
        }
        if object_id is None:
            return None, {**base, "status": "missing", "age_s": None}
        if entity is None:
            has_object_id = any(str(item.object_id) == object_id for item in self.entities)
            return None, {**base, "status": "wrong_entity_type" if has_object_id
                          else "missing", "age_s": None}
        identity = (type(entity).__name__, int(entity.key))
        values = self._state_cache.get(identity, {})
        if not values:
            return None, {
                **base,
                "status": "unknown",
                "native_type": type(entity).__name__,
                "age_s": None,
            }
        state_type = self._state_types.get(identity, "")
        value = values.get(state_type)
        updated = self._state_updated_at.get(identity)
        age_s = None if updated is None else max(0.0, time.monotonic() - updated)
        return value, {
            **base,
            "status": "ok",
            "native_type": state_type,
            "entity_type": type(entity).__name__,
            "age_s": age_s,
            "subscription_timestamp_monotonic": updated,
            "key": int(entity.key),
            "device_id": int(entity.device_id),
        }

    async def get_physical_output_report(self) -> tuple[Any, dict[str, Any]]:
        """Read the configured physical output sensor from the native subscription.

        This is deliberately separate from lease-edge lookup: it is read-only and
        cannot expand the object whitelist used by press_button().
        """
        live = await self.get_live_values()
        object_id = self.config.entities.get("output_state")
        if self._reconnecting_subscription:
            return None, {
                "source": "esp_native_api",
                "object_id": object_id,
                "connection_generation": self._native_connection_generation,
                "status": "unknown",
                "age_s": None,
            }
        value = live.get("output_state")
        meta = live.get("_meta", {}).get("output_state", {})
        if meta.get("status") != "ok":
            return value, meta
        if meta.get("native_type") != "SensorState":
            return None, {**meta, "status": "wrong_type", "expected_native_type": "SensorState"}
        updated = meta.get("subscription_timestamp_monotonic")
        age_s = (time.monotonic() - updated
                 if isinstance(updated, (int, float)) and not isinstance(updated, bool) else None)
        if age_s is None or not 0 <= age_s <= 8:
            return None, {**meta, "status": "stale", "age_s": age_s}
        if isinstance(value, bool):
            return None, {**meta, "status": "invalid_value", "expected_values": [0, 1]}
        try:
            numeric = float(value)
        except (TypeError, ValueError, OverflowError):
            return None, {**meta, "status": "invalid_value", "expected_values": [0, 1]}
        if numeric not in (0.0, 1.0):
            return None, {**meta, "status": "invalid_value", "expected_values": [0, 1]}
        return value, meta

    async def get_physical_current_report(self) -> tuple[Any, dict[str, Any]]:
        """Read R11 measured current from the direct ESP Native subscription.

        HA state, programmable-current setpoint and Modbus inferred zeros
        are never accepted as physical current proof for D084 clearance.
        """
        live = await self.get_live_values()
        meta = live.get("_meta", {}).get("current", {})
        if not isinstance(meta, dict):
            return None, {"status": "unknown"}
        if self._reconnecting_subscription:
            return None, {**meta, "status": "unknown"}
        timestamp = meta.get("subscription_timestamp_monotonic")
        age_s = (time.monotonic() - timestamp
                 if isinstance(timestamp, (float, int)) and not isinstance(timestamp, bool)
                 else None)
        value = live.get("current")
        if (meta.get("source") != "esp_native_api"
                or meta.get("native_type") != "SensorState"
                or meta.get("status") != "ok"
                or type(meta.get("connection_generation")) is not int
                or meta["connection_generation"] != self._native_connection_generation
                or age_s is None or not 0 <= age_s <= 8.0
                or isinstance(value, bool)):
            return None, {**meta, "status": "unproven"}
        try:
            numeric = float(value)
        except (TypeError, ValueError, OverflowError):
            numeric = float("nan")
        if not math.isfinite(numeric) or numeric < 0:
            return None, {**meta, "status": "invalid_value"}
        return numeric, {**meta, "age_s": age_s}

    async def get_physical_autonomous_report(self) -> tuple[Any, dict[str, Any]]:
        """Read actual persistent ESP Native autonomous-mode BinarySensorState."""
        live = await self.get_live_values()
        meta = live.get("_meta", {}).get("autonomous_mode", {})
        if not isinstance(meta, dict) or self._reconnecting_subscription:
            return None, {"status": "unknown"}
        value = live.get("autonomous_mode")
        stamp = meta.get("subscription_timestamp_monotonic")
        age_s = (time.monotonic() - stamp
                 if isinstance(stamp, (int, float)) and not isinstance(stamp, bool)
                 else None)
        if (type(value) is not bool or meta.get("status") != "ok"
                or meta.get("source") != "esp_native_api"
                or meta.get("native_type") != "BinarySensorState"
                or type(meta.get("connection_generation")) is not int
                or meta["connection_generation"] != self._native_connection_generation
                or age_s is None or not 0 <= age_s <= 8.0):
            return None, {**meta, "status": "unproven"}
        return value, {**meta, "age_s": age_s}

    def get_post_on_native_phase(self, receipt: OutputCommandReceipt) -> dict[str, Any]:
        """Project callback records from this transport after an accepted ON/OFF."""
        from runtime.output.command_receipt_observation import same_observation_origin
        if not same_observation_origin(receipt, source_transport=self, source_client=self.client):
            return {"status": "NOT_OBSERVED", "reason": "command_transport_origin_mismatch"}
        generation = self._native_connection_generation
        if (self._reconnecting_subscription or self.client is None
                or not isinstance(receipt, OutputCommandReceipt)
                or type(receipt.connection_generation) is not int
                or isinstance(receipt.terminal_completed_monotonic, bool)
                or not isinstance(receipt.terminal_completed_monotonic, (int, float))
                or not math.isfinite(float(receipt.terminal_completed_monotonic))
                or receipt.connection_generation != generation
                or receipt.terminal_status != "APPLIED"
                or type(receipt.requested_target) is not bool
                or type(receipt.observed_r18) is not int
                or receipt.observed_r18 != (1 if receipt.requested_target else 0)):
            return {"status": "NOT_OBSERVED", "reason": "connection_or_receipt_mismatch"}
        fields = {"output_r18": "output_state", "voltage_v": "voltage", "current_a": "current"}
        records: dict[str, Any] = {}
        captured_at = time.monotonic()
        for field, config_key in fields.items():
            object_id = self.config.entities.get(config_key)
            matches = [item for item in self.entities
                       if str(item.object_id) == str(object_id)
                       and type(item).__name__ == "SensorInfo"]
            if len(matches) != 1:
                return {"status": "NOT_OBSERVED", "reason": "native_sensor_missing_or_ambiguous"}
            entity = matches[0]
            if (type(entity.key) is not int or type(entity.device_id) is not int):
                return {"status": "NOT_OBSERVED", "reason": "native_sensor_metadata_invalid"}
            identity = ("SensorInfo", int(entity.key))
            record = self._native_callback_records.get(identity)
            if record is None:
                return {"status": "NOT_OBSERVED", "reason": "native_callback_missing"}
            state, timestamp, callback_generation, source_client, source_transport = record
            if (type(state).__name__ != "SensorState" or source_client is not self.client
                    or source_transport is not self
                    or isinstance(timestamp, bool) or not isinstance(timestamp, (int, float))
                    or not math.isfinite(float(timestamp))
                    or type(callback_generation) is not int
                    or callback_generation != generation or type(state.key) is not int
                    or state.key != int(entity.key)
                    or timestamp <= receipt.terminal_completed_monotonic
                    or timestamp > captured_at
                    or captured_at - timestamp > 8.0):
                return {"status": "NOT_OBSERVED", "reason": "native_callback_not_post_on_same_connection"}
            records[field] = {
                "sensor_info": entity, "state": state, "value": getattr(state, "state", None),
                "object_id": str(entity.object_id), "key": int(entity.key),
                "device_id": int(entity.device_id), "native_type": type(state).__name__,
                "source": "esp_native_api", "subscription_timestamp_monotonic": timestamp,
                "age_s": captured_at - timestamp,
                "connection_generation": callback_generation,
            }
        expected_r18 = 1 if receipt.requested_target else 0
        if (self._native_connection_generation != generation or self.client is None
                or any(item["connection_generation"] != generation for item in records.values())
                or len({item["device_id"] for item in records.values()}) != 1
                or any(type(records[field]["value"]) not in (float, int)
                       or not math.isfinite(float(records[field]["value"]))
                       for field in ("voltage_v", "current_a"))
                or type(records["output_r18"]["value"]) is not int
                or records["output_r18"]["value"] != expected_r18
                or (not receipt.requested_target and any(
                    records[field]["value"] != 0 for field in ("voltage_v", "current_a")
                ))):
            return {"status": "NOT_OBSERVED", "reason": "connection_changed_or_receipt_state_mismatch"}
        # These are read-only references to the client and transport already
        # used by this request. They let a later in-process consumer compare
        # actual objects across accepted ON/OFF callbacks; generation numbers
        # remain local counters and are not session identities.
        return {"status": "OBSERVED", "records": records, "connection_generation": generation,
                "source_transport": self, "source_client": self.client}

    async def press_button(self, entity_id: str) -> bool:
        """Invoke one explicitly mapped native ESPHome button."""
        await self._ensure_connected()
        object_id = self._edge_object_id(entity_id)
        entity = next((item for item in self.entities if str(item.object_id) == object_id), None)
        if entity is None or self.client is None:
            raise RuntimeError(f"ESPHome edge button is not available: {entity_id}")
        if "button" not in type(entity).__name__.lower():
            raise RuntimeError(f"ESPHome edge entity is not a button: {entity_id}")
        self.client.button_command(int(entity.key), int(entity.device_id))
        return True

    def _dispatch_subscribed_state(self, state: Any, *, connection_generation: int,
                                   source_client: Any) -> None:
        """Guard a Native callback before forwarding to a read-only observer.

        The pinned D151 observer has a legacy observe(state) signature while
        current D091 observers accept connection_generation/source_client.
        In both cases reject stale generations or foreign clients FIRST;
        otherwise a legacy observer could count an old SensorState as fresh.
        """
        if (type(connection_generation) is not int
                or connection_generation != self._native_connection_generation
                or source_client is not self.client):
            return
        callback = self._on_state
        signature = inspect.signature(callback)
        params = tuple(signature.parameters.values())
        if (len(params) == 1 and params[0].name == "state"
                and params[0].kind in (inspect.Parameter.POSITIONAL_ONLY,
                                       inspect.Parameter.POSITIONAL_OR_KEYWORD)):
            callback(state)
            return
        # Check the signature, not a caught callback TypeError: a callback's
        # own TypeError must fail closed and must never trigger a second call.
        signature.bind(state, connection_generation=connection_generation,
                       source_client=source_client)
        callback(state, connection_generation=connection_generation,
                 source_client=source_client)

    async def _ensure_state_subscription(self) -> None:
        """Connect and install at most one state subscription per connection."""
        async with self._state_subscription_lock:
            await self._ensure_connected()
            if self._state_subscription_remover is not None:
                return

            self._state_cache.clear()
            self._state_updated_at.clear()
            self._state_reported_at.clear()
            self._state_types.clear()
            client = self.client
            if client is None:
                raise RuntimeError("ESPHome Native client is unavailable for state subscription")
            generation = self._native_connection_generation
            remover = client.subscribe_states(
                lambda state: self._dispatch_subscribed_state(
                    state, connection_generation=generation, source_client=client
                )
            )
            # Some aioesphomeapi versions return an unsubscribe callable and
            # others keep this subscription until APIConnection.disconnect().
            # close() bounds the connection lifetime; retain a no-op marker
            # when no remover is provided, avoiding duplicate subscriptions.
            self._state_subscription_remover = remover if callable(remover) else (lambda: None)

    async def discover(self):
        await self._ensure_connected()
        return self.entities

    async def get_snapshot(self):
        live = await self.get_live_values()
        def number(name):
            try: return float(live.get(name))
            except (TypeError, ValueError): return None
        output = live.get("output_state_code_v2")
        output_state = None if output is None else bool(float(output))
        return HardwareSnapshot(time.time(), "connected", output_state=output_state, measured_voltage=number("voltage"), measured_current=number("current"), configured_voltage=number("configured_voltage"), configured_current=number("configured_current"), ovp=number("ovp"), ocp=number("ocp"), temperature=number("temperature"), battery_voltage=number("battery_voltage"))

    async def get_live_values(self) -> dict[str, Any]:
        await self._ensure_state_subscription()
        await asyncio.sleep(0.5)
        def expected_type(name, object_id):
            # Configurations may expose programmable values as NumberInfo,
            # while the production ESP reports dedicated readback sensors.
            # Preserve NumberInfo precedence when object IDs collide.
            if name in {"configured_voltage", "configured_current", "ovp", "ocp", "regulation_code"}:
                kinds = {type(e).__name__ for e in self.entities
                         if str(e.object_id) == str(object_id)}
                return "NumberInfo" if "NumberInfo" in kinds else "SensorInfo"
            return None
        def value(name):
            if name == "control_output":
                expected = "SwitchInfo"
            elif name in {"autonomous_mode", "take_ok", "take_out", "boot_power"}:
                expected = "BinarySensorInfo"
            elif name == "output_command_status":
                expected = "TextSensorInfo"
            elif name in {
                "voltage", "current", "temperature", "output_state", "protection_code",
                "battery_voltage", "temp_int", "temp_ext", "power",
                "configured_voltage", "configured_current", "ovp", "ocp",
            }:
                expected = "SensorInfo"
            else:
                expected = "NumberInfo"
            object_id = self.config.entities.get(name)
            return self._read_subscribed_state(object_id, expected_type(name, object_id) or expected)

        if self._reconnecting_subscription:
            if self._state_subscription_remover is None:
                # Also recover a link that closed during this very read.
                await self._ensure_state_subscription()
            # A broken TCP link clears the Native subscription cache. The
            # initial callback batch may need a full Modbus poll (more than
            # 0.5s). Do not expose a half-populated cache to the existing
            # safety guard when the link has just been re-established.
            for _ in range(40):  # at most 8s; never a safety bypass
                callback_reads = {
                    name: value(name) for name in REQUIRED_NATIVE_CALLBACKS
                    if name in self.config.entities
                }
                if native_batch_complete(self.config.entities, callback_reads):
                    break
                await asyncio.sleep(0.2)
            # A bounded wait expiring is not proof that the Native baseline
            # recovered. Keep ON blocked until a complete callback batch.
            self._reconnecting_subscription = not native_batch_complete(
                self.config.entities, callback_reads
            )

        if self._reconnecting_subscription:
            reads = {
                key: (None, {
                    "source": "esp_native_api",
                    "object_id": self.config.entities.get(key),
                    "connection_generation": self._native_connection_generation,
                    "status": "unknown",
                    "age_s": None,
                })
                for key in self.config.entities
            }
        else:
            reads = {key: value(key) for key in self.config.entities}
        result = {key: item[0] for key, item in reads.items()}
        result["output_state_code_v2"] = result.get("output_state")
        raw_output = result.get("output_state")
        if raw_output in (0, 0.0, "0", "0.0", False):
            result["switch"] = "off"
        elif raw_output in (1, 1.0, "1", "1.0", True):
            result["switch"] = "on"
        else:
            # Missing/invalid R18 is UNKNOWN, never an invented physical OFF.
            result["switch"] = "unknown"
        result["set_voltage_readback_v2"] = result.get("configured_voltage")
        result["set_current_readback_v2"] = result.get("configured_current")
        result["ovp_readback_v2"] = result.get("ovp")
        result["ocp_readback_v2"] = result.get("ocp")
        result["temp_int_v2"] = result.get("temp_int")
        result["temp_ext_v2"] = result.get("temp_ext")
        result["power_v2"] = result.get("power")
        # Native state-cache read time is not an ESP sensor heartbeat.
        # The canonical verified-OFF path requires an actual post-command
        # output_state_code_v2 update. Preserve the monotonic subscription
        # timestamp of every source (including derived aliases) instead of
        # advertising every cache read as age=0 / freshly reported.
        aliases = {
            "output_state_code_v2": "output_state",
            "switch": "output_state",
            "set_voltage_readback_v2": "configured_voltage",
            "set_current_readback_v2": "configured_current",
            "ovp_readback_v2": "ovp",
            "ocp_readback_v2": "ocp",
            "temp_int_v2": "temp_int",
            "temp_ext_v2": "temp_ext",
            "power_v2": "power",
        }
        monotonic_now = time.monotonic()
        wall_now = time.time()
        meta = {}
        for name, item in result.items():
            source = aliases.get(name, name)
            object_id = self.config.entities.get(source)
            if source == "control_output":
                expected = "SwitchInfo"
            elif source in {"autonomous_mode", "take_ok", "take_out", "boot_power"}:
                expected = "BinarySensorInfo"
            elif source == "output_command_status":
                expected = "TextSensorInfo"
            elif source in {
                "voltage", "current", "temperature", "output_state", "protection_code",
                "battery_voltage", "temp_int", "temp_ext", "power",
                "configured_voltage", "configured_current", "ovp", "ocp",
            }:
                expected = "SensorInfo"
            else:
                expected = "NumberInfo"
            expected = expected_type(source, object_id) or expected
            entity = next((candidate for candidate in self.entities
                           if str(candidate.object_id) == str(object_id)
                           and type(candidate).__name__ == expected), None)
            identity = ((expected, int(entity.key)) if entity is not None else None)
            updated = self._state_updated_at.get(identity)
            age = (monotonic_now - updated
                   if isinstance(updated, (float, int))
                   and not isinstance(updated, bool) else None)
            valid_age = (age is not None and 0 <= age < float('inf'))
            report = {
                "status": "ok" if item is not None and valid_age else "unknown",
                "source": "esp_native_api",
                "native_type": self._state_types.get(identity),
                "age_s": age if valid_age else None,
                "fetched_at": wall_now,
                "source_key": "output_state_code_v2" if source == "output_state" else source,
            }
            selected_meta = reads.get(source, (None, {}))[1]
            for key in ("entity_type", "key", "device_id", "connection_generation"):
                if key in selected_meta:
                    report[key] = selected_meta[key]
            if isinstance(updated, (int, float)) and not isinstance(updated, bool):
                report["subscription_timestamp_monotonic"] = updated
            # A stored native callback timestamp must not drift on subsequent
            # cache reads. Otherwise tiny clock-conversion jitter could forge
            # a post-command heartbeat even when the sensor never updated.
            reported_at = self._state_reported_at.get(identity)
            if (valid_age and isinstance(reported_at, (float, int))
                    and not isinstance(reported_at, bool)
                    and 0 < reported_at < float('inf')):
                report["last_reported"] = datetime.fromtimestamp(
                    reported_at, timezone.utc).isoformat()
            meta[name] = report
        result["_meta"] = meta
        if self._native_link_outage_since is not None:
            # Retain the original connection-loss epoch across partial callbacks.
            complete = native_batch_complete(self.config.entities, reads)
            if complete:
                self._native_link_outage_since = None
            else:
                result["_native_link_outage_since"] = self._native_link_outage_since
        return result

    async def disable_output(self) -> None:
        await self.command_output(False)

    async def command_output(self, enabled: bool) -> dict[str, Any]:
        receipt = await self.command_output_with_receipt(enabled)
        if enabled:
            from runtime.output.command_receipt_observation import observe_applied_on
            observe_applied_on(receipt, source_transport=self, source_client=getattr(self, "client", None))
        return json.loads(receipt.raw_terminal_identity)

    async def verify_output_command_contract(self) -> None:
        """Inspect the active firmware's mandatory AD051 Native API before START writes.

        Merely observing R18 or SwitchInfo(output) is not command/receipt support.
        This read-only check never executes the firmware action.
        """
        await self._ensure_connected()
        if self.client is None or not bool(getattr(self.client, "is_connected", True)):
            raise RuntimeError("ESPHome Native Output contract unavailable: transport disconnected")
        if self._reconnecting_subscription:
            await self._ensure_state_subscription()
            if self._reconnecting_subscription:
                raise RuntimeError("ESPHome Native Output contract unavailable: reconnect baseline pending")
        matches = [
            service for service in self.services
            if str(getattr(service, "name", "")) == "rd6018_output_command"
        ]
        if len(matches) != 1:
            raise RuntimeError("ESPHome Native Output contract unavailable: rd6018_output_command absent/ambiguous")
        from aioesphomeapi.model import UserServiceArgType
        arguments = getattr(matches[0], "args", None)
        if arguments is None or {
            str(getattr(arg, "name", "")): getattr(arg, "type", None)
            for arg in arguments
        } != {"request_id": UserServiceArgType.STRING, "enabled": UserServiceArgType.BOOL}:
            raise RuntimeError("ESPHome Native Output contract unavailable: action arguments incompatible")
        status_id = self.config.entities.get("output_command_status")
        status_entities = [
            entity for entity in self.entities
            if str(getattr(entity, "object_id", "")) == status_id
            and type(entity).__name__ == "TextSensorInfo"
        ]
        if not status_id or len(status_entities) != 1:
            raise RuntimeError("ESPHome Native Output contract unavailable: receipt status TextSensor absent")

    async def get_finish_watchdog_native(self):
        """Read only explicitly named edge FINISH Native sensor cohorts."""
        from .esp128_finish_watchdog import read_finish_watchdog_native
        return await read_finish_watchdog_native(self)

    async def dispatch_finish_watchdog_action(
        self, *, action: str, request_id: str, budget_ms: int | None = None,
    ):
        """One correlated FINISH arm/clear, called ONLY by the original port."""
        from .esp128_finish_watchdog import execute_finish_watchdog_action
        return await execute_finish_watchdog_action(
            self,action=action,request_id=request_id,budget_ms=budget_ms,
        )

    async def command_output_with_receipt(self, enabled: bool) -> OutputCommandReceipt:
        """Send one correlated static firmware action and await its subscribed receipt."""
        await self._ensure_state_subscription()
        client = self.client
        if client is None or not bool(getattr(client, "is_connected", True)):
            raise RuntimeError("ESPHome output command transport is unavailable")
        if enabled and self._reconnecting_subscription:
            raise RuntimeError("ESPHome Native readback baseline is not restored after reconnect")
        connection_generation = self._native_connection_generation
        service = next((item for item in self.services
                        if str(getattr(item, "name", "")) == "rd6018_output_command"), None)
        if service is None:
            raise RuntimeError("ESPHome static output command action is unavailable")

        request_id = uuid.uuid4().hex
        event = asyncio.Event()
        self._output_receipt_events[request_id] = event
        self._output_receipts.pop(request_id, None)
        deadline = time.monotonic() + OUTPUT_COMMAND_TIMEOUT_S
        try:
            result = client.execute_service(
                service, {"request_id": request_id, "enabled": bool(enabled)})
            if inspect.isawaitable(result):
                await result

            while True:
                if (self.client is not client
                        or self._native_connection_generation != connection_generation
                        or not bool(getattr(client, "is_connected", True))):
                    raise RuntimeError("ESPHome Native link dropped during output command")

                receipt = self._output_receipts.get(request_id)
                if isinstance(receipt, dict):
                    state = receipt.get("state")
                    if state in OUTPUT_COMMAND_TERMINAL_STATES:
                        if state != "APPLIED":
                            raise RuntimeError(f"ESPHome output command failed: {state}")
                        if (receipt.get("target") is not bool(enabled)
                                or type(receipt.get("observed_r18")) is not int
                                or receipt.get("observed_r18") != (1 if enabled else 0)):
                            raise RuntimeError("ESPHome APPLIED receipt does not match requested R18 state")
                        completed = time.monotonic()
                        completed_receipt = OutputCommandReceipt(
                            request_id=request_id,
                            requested_target=bool(enabled),
                            terminal_status=state,
                            observed_r18=receipt.get("observed_r18"),
                            terminal_completed_monotonic=completed,
                            connection_generation=connection_generation,
                            raw_terminal_identity=json.dumps(receipt, sort_keys=True, separators=(",", ":")),
                        )
                        if not enabled:
                            from runtime.output.command_receipt_observation import observe_applied_off
                            observe_applied_off(completed_receipt, source_transport=self, source_client=client)
                        return completed_receipt

                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise asyncio.TimeoutError
                event.clear()
                # Recheck after clearing to close the callback-between-check-and-wait race.
                receipt = self._output_receipts.get(request_id)
                if isinstance(receipt, dict) and receipt.get("state") in OUTPUT_COMMAND_TERMINAL_STATES:
                    continue
                await asyncio.wait_for(event.wait(), timeout=remaining)
        except asyncio.TimeoutError as exc:
            raise RuntimeError("ESPHome output command receipt timed out; reconcile R18 before retry") from exc
        finally:
            self._output_receipt_events.pop(request_id, None)
            self._output_receipts.pop(request_id, None)

    async def get_capabilities(self):
        return HardwareCapability(True, True, 0.01, self.rd.max_voltage_v, 0.01, 0.01, self.rd.max_current_a, 0.01, True, True, True)

    async def health_check(self):
        await self.discover()
        return {"connected": True, "transport": self.config.name, "read_only": True, "entities": len(self.entities)}

    async def close(self):
        # A subsequent connect is a new Native generation. It must earn a
        # complete callback baseline before reads or ON admission can recover.
        if self.client is not None:
            self._reconnecting_subscription = True
        remover = self._state_subscription_remover
        self._state_subscription_remover = None
        self._state_cache.clear()
        self._state_updated_at.clear()
        self._state_reported_at.clear()
        self._state_types.clear()
        self._native_callback_records.clear()
        self._output_receipts.clear()
        for event in self._output_receipt_events.values():
            event.set()
        self._output_receipt_events.clear()
        self.entities = ()
        self.services = ()
        self._entities_by_key.clear()
        client = self.client
        self.client = None
        closed_remover = self._connection_closed_remover
        self._connection_closed_remover = None
        if remover is not None:
            remover()
        if closed_remover is not None:
            closed_remover()
        if client is not None:
            await client.disconnect()
