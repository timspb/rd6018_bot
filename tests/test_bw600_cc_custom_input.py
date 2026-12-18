"""Custom CC input: pure parser, safe draft, existing operator UI route."""
from types import SimpleNamespace
import pytest
from runtime.discharge.cc_custom_input import (
    parse_custom_cc, resolve_custom_draft,
)
from runtime.discharge.cc_profiles import BatteryCCSource, Scope
from runtime.ui.telegram.discharge_cc_custom import format_draft_message


@pytest.fixture
def battery():
    return BatteryCCSource(
        "leoch72", 72, 6, 12, "model-review"
    )


@pytest.mark.parametrize(("line", "scope", "cutoff"), [
    ("/bwcc_set PACK 3,6 10,5 120 10 150", Scope.PACK, 10.5),
    ("/bwcc_set CELL 3.6 1.75 120 10 20", Scope.CELL, 1.75),
    ("/bwcc_set@bot CELL 2 1,8 30 1 4", Scope.CELL, 1.8),
])
def test_command_parses_decimal_locale_and_scope(line, scope, cutoff, battery):
    request = parse_custom_cc(line)
    assert request.scope is scope
    assert request.cutoff_v == cutoff
    draft = resolve_custom_draft(battery, request)
    assert draft.max_wall_s == pytest.approx(request.max_minutes * 60)
    assert draft.requires_hardware_admission is True
    assert draft.profile.start_authorized is False
    assert "START" in format_draft_message(draft)


@pytest.mark.parametrize("line", [
    "",
    "/bwcc_set PACK 3.6 10.5 120 10",
    "/bwcc_set PACK 3.6 10.5 120 10 150 EXTRA",
    "/bwcc_set ABC 3.6 10.5 120 10 150",
    "/bwcc_set CELL nan 1.75 120 10 150",
    "/bwcc_set PACK 3.6 10.5 0 10 150",
    "/bwcc_set PACK -1 10.5 120 10 150",
    "/bwcc_set CELL 3.6 11 120 10 150",
])
def test_rejects_bad_draft(line, battery):
    if "CELL 3.6 11" in line:
        with pytest.raises(ValueError):
            resolve_custom_draft(battery, parse_custom_cc(line))
    else:
        with pytest.raises(ValueError):
            parse_custom_cc(line)


def test_draft_no_hardware_provider_or_implicit_execution(battery):
    request = parse_custom_cc("/bwcc_set PACK 1 11 60 2 30")
    draft = resolve_custom_draft(battery, request)
    assert not hasattr(draft, "start")
    assert not hasattr(draft, "enable")
    assert draft.profile.current_a == 1
