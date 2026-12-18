"""One-shot read-only ESPHome Native status for the existing Telegram bot.

No RUN/STOP/SET calls, subscription loop, background daemon, firmware write,
or changes to the physical panel. An independent API read cannot grant the
bot actuator authority or prove physical OFF. Uses normal ESPHome encryption
secret from runtime environment; never exposes it to chats or journal.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from math import isfinite
import os
from time import monotonic
from typing import Any


@dataclass(frozen=True)
class BW600Live:
    voltage_v: float | None = None
    current_a: float | None = None
    power_w: float | None = None
    counter_ah: float | None = None
    counter_wh: float | None = None
    cutoff_v: float | None = None
    mode: str | None = None
    running: bool | None = None
    stale: bool = True
    age_s: float | None = None
    voltage_age_s: float | None = None
    run_age_s: float | None = None
    device_reference: str = ""

    def format_telegram(self) -> str:
        from html import escape

        def fmt(value, unit):
            return "—" if value is None else f"{value:g} {unit}"

        run = ("РАЗРЯД ВКЛЮЧЁН" if self.running is True else
               "РАЗРЯД ВЫКЛЮЧЕН" if self.running is False else
               "RUN НЕИЗВЕСТЕН")
        return (
            "<b>🔻 BW600 · измерения Native</b>\n"
            f"Устройство: <code>{escape(self.device_reference)}</code>\n"
            f"Состояние MCU: <b>{run}</b>\n"
            f"Напряжение банки (MCU): {fmt(self.voltage_v, 'В')}\n"
            f"Ток нагрузки BW600: {fmt(self.current_a, 'А')}\n"
            f"Мощность нагрузки BW600: {fmt(self.power_w, 'Вт')}\n"
            f"Счётчики разряда BW600: {fmt(self.counter_ah, 'А·ч')} / {fmt(self.counter_wh, 'Вт·ч')}\n"
            f"Последняя уставка отсечки MCU (не измерение): {fmt(self.cutoff_v, 'В')}\n"
            f"Возраст U MCU: {fmt(self.voltage_age_s, 'с')}\n"
            f"Возраст RUN MCU: {fmt(self.run_age_s, 'с')}\n"
            + ("⚠️ Часть отчётов MCU устарела. Недостоверные поля скрыты.\n"
               if self.stale else "")
            + "ℹ️ Напряжение относится к клеммам BW600. "
            "При подключении к одной банке это её напряжение. "
            "Ток заряда RD6018 здесь НЕ измеряется. "
            "Физическая панель независима; состояние MCU не доказывает OFF."
        )


def _number(value: Any) -> float | None:
    if type(value) not in (int, float) or not isfinite(value):
        return None
    return float(value)


def make_live(states: dict[str, tuple[Any, float]], *, now_s: float,
              device_reference: str) -> BW600Live:
    """Raw cached measurements explicitly qualified by MCU report-age sensors."""
    def read(name: str):
        item = states.get(name)
        return item[0] if item is not None and 0 <= now_s - item[1] <= 20 else None

    def num(name: str):
        return _number(read(name))

    voltage_report_age = num("mcu_voltage_report_age")
    run_report_age = num("mcu_run_report_age")
    ages = [v for v in (voltage_report_age, run_report_age) if v is not None]
    # Passive charge-monitor display only: 10 s allows MCU burst intervals.
    # DO NOT reuse this tolerance for any D18 load START/STOP admission.
    display_age_limit_s = 10.0
    voltage_fresh = (voltage_report_age is not None
                     and 0 <= voltage_report_age <= display_age_limit_s)
    run_fresh = (run_report_age is not None
                 and 0 <= run_report_age <= display_age_limit_s)
    stale = not (voltage_fresh and run_fresh)
    run = read("load_running")
    run = run if type(run) is bool and run_fresh else None
    mode = read("mode_code")
    return BW600Live(
        voltage_v=num("input_voltage") if voltage_fresh else None,
        current_a=num("input_current") if not stale else None,
        power_w=num("input_power") if not stale else None,
        counter_ah=num("capacity") if not stale else None,
        counter_wh=num("energy") if not stale else None,
        cutoff_v=num("cutoff_voltage"),
        mode=str(mode) if mode is not None else None,
        running=run, age_s=max(ages) if ages else None, stale=stale,
        voltage_age_s=voltage_report_age, run_age_s=run_report_age,
        device_reference=device_reference,
    )


async def read_bw600_native_once(*, client_factory=None, dwell_s: float = 3.0
                                 ) -> BW600Live:
    """One bounded read-only Native subscription; never mutates MCU state."""
    host = os.getenv("BW600_NATIVE_HOST", "").strip()
    key = os.getenv("BW600_NATIVE_API_KEY", "").strip()
    if not host or not key:
        raise RuntimeError("BW600_NATIVE_HOST/BW600_NATIVE_API_KEY not configured")
    if client_factory is None:
        from aioesphomeapi import APIClient
        client_factory = APIClient
    client = client_factory(host, 6053, None, noise_psk=key)
    try:
        await asyncio.wait_for(client.connect(login=True), 8)
        info = await asyncio.wait_for(client.device_info(), 5)
        if (getattr(info, "name", "") != "bw600-t1-bench"
                or str(getattr(info, "mac_address", "")).lower() !=
                "d0:32:e7:6a:dc:47"):
            raise RuntimeError("BW600 Native identity mismatch")
        entities, _ = await asyncio.wait_for(client.list_entities_services(), 5)
        names = {int(e.key): str(e.object_id) for e in entities
                 if type(e).__name__ in ("SensorInfo", "BinarySensorInfo")}
        records: dict[str, tuple[Any, float]] = {}
        def on_state(event):
            name = names.get(getattr(event, "key", None))
            if name is not None:
                records[name] = (getattr(event, "state", None), monotonic())
        remove = client.subscribe_states(on_state)
        try:
            await asyncio.sleep(dwell_s)
        finally:
            if callable(remove):
                remove()
        live = make_live(records, now_s=monotonic(),
                         device_reference=info.name)
        # Stale MCU data is a *valid diagnostic result*, not an API failure.
        # Never pass cached battery readings off as current measurements.
        return live
    finally:
        await client.disconnect()
