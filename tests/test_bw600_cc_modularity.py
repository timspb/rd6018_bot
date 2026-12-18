"""Modular BW600 preview/evidence and default-off behavior."""
import json
from types import SimpleNamespace
from unittest.mock import patch

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from runtime.optional_modules import ModuleManager, configured_enabled
from runtime.discharge.cc_profiles import (
    BatteryCCSource, CCSelection, ProfileKind, Scope, resolve_cc,
)
from runtime.discharge.cc_session import CCSession
from runtime.discharge.cc_measurements import CCSample
from runtime.discharge.cc_evidence import export_json, export_csv
from runtime.discharge.stop_policy import Limits, Reason
from runtime.ui.telegram.discharge_cc import (
    ENTRY, _preview, add_discharge_button, discharge_menu,
)


def test_discharge_opt_in_only():
    with patch.dict("os.environ", {}, clear=True):
        assert configured_enabled("bw600_cc") is False
        assert ModuleManager().status("bw600_cc") == "disabled"
    with patch.dict("os.environ", {"RD6018_MODULE_BW600_CC": "1"}):
        assert configured_enabled("bw600_cc") is True


def test_dashboard_add_button_readonly_without_removing_existing():
    original = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Заряд", callback_data="v2_charge")],
    ])
    modified = add_discharge_button(original)
    assert original.inline_keyboard[0][0].callback_data == "v2_charge"
    assert modified.inline_keyboard[0][0].callback_data == "v2_charge"
    assert modified.inline_keyboard[-1][0].callback_data == ENTRY
    assert len(modified.inline_keyboard) == 2
    assert len(add_discharge_button(modified).inline_keyboard) == 2
    assert len(discharge_menu().inline_keyboard) == 5


def test_preview_is_explicitly_non_operational():
    record = SimpleNamespace(identity=SimpleNamespace(
        battery_id="leoch72", nominal_capacity_ah=72,
    ))
    preview = _preview(record, Scope.CELL, ProfileKind.STANDARD)
    assert "3.6" in preview
    assert "1.75" in preview
    assert "START" in preview
    assert "не подтверждены" in preview


def test_raw_evidence_retains_bad_sample_and_serializes_json():
    profile = resolve_cc(
        BatteryCCSource("b72", 72, 6, 12, "model-C20"),
        CCSelection(Scope.PACK, ProfileKind.STANDARD),
    )
    limits = Limits(100, 100, 1, 15, 5, 80, 1)
    session = CCSession(profile, limits)
    session.observe(CCSample(0, 12, 3.6), max_gap_s=2, wall_s=0)
    result = session.observe(CCSample(1, 12, 3.6, fresh=False),
                             max_gap_s=2, wall_s=1)
    assert result.reason is Reason.DATA
    obj = json.loads(export_json(session))
    assert obj["schema"] == "bw600_cc_offline_v1"
    assert len(obj["samples"]) == 2
    assert obj["samples"][-1]["valid"] is False
    assert "fresh" in export_csv(session)



def test_chart_reuses_existing_renderer_and_refuses_gap():
    from runtime.discharge.cc_measurements import CCMeasurements
    from runtime.ui.telegram.discharge_cc_chart import render_discharge_ui_chart
    meter = CCMeasurements()
    meter.append(CCSample(0, 12, 3.6,
                          source_timestamp_utc="2026-12-18T00:00:00Z"),
                 max_gap_s=2)
    meter.append(CCSample(1, 11.9, 3.6,
                          source_timestamp_utc="2026-12-18T00:00:01Z"),
                 max_gap_s=2)
    with patch("graphing.generate_chart", return_value="existing-renderer") as render:
        assert render_discharge_ui_chart(meter) == "existing-renderer"
        assert render.call_args.args[1] == [12, 11.9]
    meter.gaps += 1
    assert render_discharge_ui_chart(meter) is None



def test_standard_ui_uses_reviewed_instance_metadata_not_guessed_cells():
    record = SimpleNamespace(identity=SimpleNamespace(
        battery_id="6V-model", nominal_capacity_ah=100,
    ))
    from runtime.discharge.cc_profiles import BatteryCCSource
    source = BatteryCCSource(
        "6V-model", 100, 3, 6, "reviewed-C20:6V", c20_pack_cutoff_v=5.25,
    )
    text = _preview(record, Scope.CELL, ProfileKind.STANDARD,
                    reviewed_source=source)
    assert "5" in text
    assert "1.75" in text
    assert "reviewed-C20:6V" in text
    assert "ПРЕДВАРИТЕЛЬНО" not in text
    assert "START" in text
