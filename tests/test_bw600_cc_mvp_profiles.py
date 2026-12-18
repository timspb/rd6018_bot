"""Offline contract tests: pack/cell, standard/custom, metrology and STOP."""
import pytest

from runtime.discharge.cc_profiles import (
    BatteryCCSource, CCSelection, ProfileKind, Scope, menu_modes, resolve_cc,
)
from runtime.discharge.cc_measurements import CCSample, CCMeasurements
from runtime.discharge.cc_session import CCSession
from runtime.discharge.stop_policy import Limits, Reason, Result


@pytest.fixture
def battery():
    return BatteryCCSource(
        battery_id="leoch72", c20_ah=72, series_cells=6,
        nominal_pack_v=12, profile_reference="verified-C20-review",
    )


@pytest.fixture
def limits():
    return Limits(
        wall_s=1000, active_s=1000, ah=10, wh=140,
        i_upper=5, p_upper=80, stop_latency_s=1,
    )


def test_standard_pack_and_cell_same_current(battery):
    pack = resolve_cc(battery, CCSelection(Scope.PACK, ProfileKind.STANDARD))
    cell = resolve_cc(battery, CCSelection(Scope.CELL, ProfileKind.STANDARD))
    assert pack.current_a == pytest.approx(3.6)
    assert pack.cutoff_v == pytest.approx(10.5)
    assert cell.current_a == pytest.approx(3.6)
    assert cell.cutoff_v == pytest.approx(1.75)
    assert not pack.start_authorized
    assert not cell.normative_claim


def test_four_modes(battery):
    assert len(menu_modes()) == 4
    for scope in Scope:
        for kind in ProfileKind:
            selection = (CCSelection(scope, kind)
                         if kind is ProfileKind.STANDARD else
                         CCSelection(scope, kind, current_a=1.2, cutoff_v=1.5))
            result = resolve_cc(battery, selection)
            assert result.scope is scope
            assert result.kind is kind


def test_custom_and_standard_input_validation(battery):
    with pytest.raises(ValueError):
        resolve_cc(battery, CCSelection(Scope.PACK, ProfileKind.STANDARD,
                                       current_a=3.6))
    with pytest.raises(ValueError):
        resolve_cc(battery, CCSelection(Scope.CELL, ProfileKind.CUSTOM,
                                       current_a=3.0))
    with pytest.raises(ValueError):
        resolve_cc(battery, CCSelection(Scope.CELL, ProfileKind.CUSTOM,
                                       current_a=3, cutoff_v=3))


def test_measure_integral_contiguous_and_epoch_gaps():
    meter = CCMeasurements()
    assert meter.append(CCSample(0, 12, 3.6), max_gap_s=2)
    assert meter.append(CCSample(1, 12, 3.6), max_gap_s=2)
    assert meter.ah == pytest.approx(.001)
    assert meter.wh == pytest.approx(.012)
    assert not meter.append(CCSample(10, 12, 3.6), max_gap_s=2)
    assert meter.ah == pytest.approx(.001)
    assert not meter.append(CCSample(11, 12, 3.6, epoch=1), max_gap_s=2)
    assert meter.ah == pytest.approx(.001)


def test_cutoff_latches_and_awaits_off(battery, limits):
    profile = resolve_cc(battery, CCSelection(Scope.PACK, ProfileKind.STANDARD))
    session = CCSession(profile, limits)
    assert session.observe(CCSample(0, 12, 3.6),
                           max_gap_s=2, wall_s=0).reason is Reason.CONTINUE
    assert session.observe(CCSample(1, 10.5, 3.6),
                           max_gap_s=2, wall_s=1).reason is Reason.ENDPOINT
    assert session.final_result(
        off_proven=False, coverage_valid=True,
        post_stop_bounds_proven=True) is Result.PENDING
    assert session.observe(CCSample(2, 13, 3.6),
                           max_gap_s=2, wall_s=2).reason is Reason.ENDPOINT
    assert session.report()["physical_off_proven"] is False


def test_gap_fails_closed(battery, limits):
    session = CCSession(
        resolve_cc(battery, CCSelection(Scope.PACK, ProfileKind.STANDARD)),
        limits,
    )
    session.observe(CCSample(0, 12, 3.6), max_gap_s=2, wall_s=0)
    assert session.observe(CCSample(5, 12, 3.6),
                           max_gap_s=2, wall_s=5).reason is Reason.DATA
    assert session.measurements.ah == 0


def test_unsafe_overpower_requests_stop(battery, limits):
    session = CCSession(
        resolve_cc(battery, CCSelection(Scope.PACK, ProfileKind.STANDARD)),
        limits,
    )
    assert session.observe(CCSample(0, 12, 8),
                           max_gap_s=2, wall_s=0).reason is Reason.SAFETY


def test_custom_endpoint_not_gost_capacity(battery, limits):
    session = CCSession(
        resolve_cc(battery, CCSelection(Scope.CELL, ProfileKind.CUSTOM,
                                        current_a=2, cutoff_v=1.8)),
        limits,
    )
    assert session.observe(CCSample(0, 2.0, 2.0),
                           max_gap_s=2, wall_s=0).reason is Reason.CONTINUE
    assert session.observe(CCSample(1, 1.8, 2.0),
                           max_gap_s=2, wall_s=1).reason is Reason.ENDPOINT
    assert session.final_result(
        off_proven=True, coverage_valid=True,
        post_stop_bounds_proven=True) is Result.PARTIAL
