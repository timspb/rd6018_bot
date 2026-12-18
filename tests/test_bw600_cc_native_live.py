"""Read-only live state adapter: device report age, not Native cache age."""
from integrations.bw600_cc.native_live import BW600Live, make_live
from runtime.ui.telegram.discharge_cc import discharge_menu


def sample_states(age):
    values = {
        "input_voltage": 12.94, "input_current": 0.0,
        "input_power": 0.0, "load_running": True,
        "capacity": 40.9, "energy": 480.3,
        "cutoff_voltage": 10.5, "mcu_voltage_report_age": age,
        "mcu_run_report_age": age,
    }
    return {key: (value, 100.) for key, value in values.items()}


def test_mcu_stale_does_not_claim_manual_run():
    live = make_live(sample_states(4623.), now_s=101.,
                     device_reference="bw600-t1-bench")
    assert live.voltage_v is None
    assert live.current_a is None
    assert live.counter_ah is None
    assert live.running is None
    assert live.stale is True
    assert live.age_s == 4623.
    text = live.format_telegram()
    assert "Часть отчётов MCU устарела" in text
    assert "RUN НЕИЗВЕСТЕН" in text
    assert "Напряжение банки (MCU): —" in text


def test_fresh_mcu_can_display_reported_run_without_claiming_physical_off():
    live = make_live(sample_states(0.7), now_s=101.,
                     device_reference="bw600-t1-bench")
    assert live.running is True
    assert live.stale is False
    assert "РАЗРЯД ВКЛЮЧЁН" in live.format_telegram()
    assert "не доказывает OFF" in live.format_telegram()
    assert "Ток заряда RD6018 здесь НЕ измеряется" in live.format_telegram()


def test_dashboard_has_live_button():
    markup = discharge_menu()
    assert any(button.callback_data == "bwcc:live"
               for row in markup.inline_keyboard for button in row)



def test_fresh_cell_voltage_survives_stale_run_report():
    states = sample_states(1.0)
    states["mcu_run_report_age"] = (3600.0, 100.0)
    live = make_live(states, now_s=101.,
                     device_reference="bw600-t1-bench")
    assert live.voltage_v == 12.94
    assert live.running is None
    assert live.current_a is None
    assert live.stale is True
    assert live.voltage_age_s == 1.0
    assert live.run_age_s == 3600.
    assert "Возраст U MCU: 1 с" in live.format_telegram()


def test_passive_display_accepts_brief_mcu_burst_gap_not_long_stale_cache():
    recent = make_live(sample_states(8.5), now_s=101.,
                       device_reference="bw600-t1-bench")
    assert recent.voltage_v == 12.94
    assert recent.running is True
    old = make_live(sample_states(15.0), now_s=101.,
                    device_reference="bw600-t1-bench")
    assert old.voltage_v is None
    assert old.running is None
