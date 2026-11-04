#!/usr/bin/env python3
"""Read-only replay of exported recovery_trace_points JSON (no node access)."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from runtime.charge.delta_comparison import compare_delta


def replay_trace(document: dict) -> dict:
    """Require unambiguous persisted CC/CV flags; never infer mode from U/I."""
    rows = document.get("rows")
    if not isinstance(rows, list):
        raise ValueError("recovery trace rows must be a list")
    points = []
    unknown = 0
    for row in rows:
        if not isinstance(row, (tuple, list)) or len(row) != 8:
            raise ValueError("invalid recovery trace shape")
        timestamp_s, stage, is_cc, is_cv, voltage, current, temp, output_on = row
        if is_cc == 1 and is_cv == 0:
            mode = "cc"
        elif is_cv == 1 and is_cc == 0:
            mode = "cv"
        else:
            unknown += 1
            # Unknown mode breaks continuity; do not bridge with adjacent points.
            points.append({"at_s": timestamp_s, "mode": "unverified",
                           "voltage_v": voltage, "current_a": current,
                           "temperature_c": temp})
            continue
        points.append({"at_s": timestamp_s, "mode": mode,
                       "voltage_v": voltage, "current_a": current,
                       "temperature_c": temp})
    analysis = compare_delta(points)
    return {"source": "recovery_trace_points_json_export", "session_id": document.get("session_id"),
            "total_rows": len(rows), "ambiguous_mode_rows": unknown,
            "first_old_evidence_at_s": analysis["first_old_evidence_at_s"],
            "first_d175_candidate_at_s": analysis["first_d175_candidate_at_s"],
            "valid_samples": analysis["valid_samples"],
            "invalid_samples": analysis["invalid_samples"],
            "physical_actuation": False, "comparison_only": True}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("json_file", type=Path, help="Previously exported, local-only session JSON")
    args = ap.parse_args()
    result = replay_trace(json.loads(args.json_file.read_text(encoding="utf-8")))
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
