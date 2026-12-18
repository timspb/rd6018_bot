"""Native BW600 offline replay from previously captured OFF UART reports."""
import json
from pathlib import Path

from integrations.bw600_cc.native_observer import BW600NativeCCObserver


FIXTURE = Path(__file__).parent / "fixtures" / "bw600_fx_native_off_frames.json"


def test_replayed_original_frames_never_grant_CC_or_OFF_authority():
    rows = json.loads(FIXTURE.read_text(encoding="utf-8"))
    observer = BW600NativeCCObserver("fx:research:captured")
    results = []
    for row in rows:
        result = observer.ingest(row["entity"], row["raw"], row["received_s"])
        if result is not None:
            results.append(result)
    assert len(results) >= 6
    for result in results:
        assert result.candidate.device_reference == "fx:research:captured"
        assert result.candidate.native_frame_references
        assert result.measured_discharge_current_a is None
        assert result.physical_off_proven is False
        assert result.may_start is False
        assert result.candidate.describe()["actuator_authority"] is False



def test_native_observer_reports_passive_without_claiming_output_authority():
    from runtime.discharge.cc_operation_ownership import LoadAuthority
    observer = BW600NativeCCObserver("fx:passive:original")
    rows = json.loads(FIXTURE.read_text(encoding="utf-8"))
    results = [
        result
        for row in rows
        if (result := observer.ingest(row["entity"], row["raw"], row["received_s"]))
        is not None
    ]
    assert results
    assert all(result.authority is LoadAuthority.PASSIVE for result in results)
    assert all(result.may_start is False for result in results)
    assert all(result.physical_off_proven is False for result in results)
