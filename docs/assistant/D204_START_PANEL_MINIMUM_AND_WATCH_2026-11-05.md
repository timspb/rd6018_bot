# D204 — Telegram START panel order, Imin semantics, and read-only charge watch (2026-11-05)

## Reported defects and root cause
User observed that after starting a charge the complete panel remained above three newer Telegram messages rather than at the bottom. Existing telegram_panel.py correctly classifies v2_battery_start, v2_quick_start and v2_mix_start as terminal callbacks, but TerminalPanelManager.ensure_last attempted _refresh_operator_panel on an existing message. Telegram edit_message_text/caption/media cannot move a message forward in chat order. The older panel therefore stayed above the newer START workflow messages even though the callback was terminal.

The user also questioned the green check next to achieved Imin shortly after charge START, with measured current below approximately 0.2A. Source examination shows SignalAnalyzer._update_minimum tracks each newly observed positive CV-current minimum, including the first eligible CV sample, with 0.005A update hysteresis. This is a *running observed extremum*, not confirmation of finishing the stage or reaching an absolute chemistry-specific 0.2A completion threshold. Actual CV reversal analysis separately requires time, rise from Imin, and confirmation; applicable recipe/hold conditions remain independent. The old operator HMI used a success-style check immediately whenever current_min_a was positive, giving a misleading completion signal.

## Source changes
- telegram_panel.py: added a scoped force_new mode to ensure_last, exercised only for v2_battery_start, v2_quick_start and v2_mix_start when terminal callback handling finishes. It skips in-place refresh and uses the current full dashboard builder's fresh_message contract when advertised, so a new panel is actually appended after the START workflow and previous tracked panel is retired. Other terminal callbacks preserve previous refresh-in-place behavior; no changes to charging authority.
- operator_hmi.py: changed the current-minimum line to a neutral observed-extremum indicator, e.g. "📉 Imin 0.18 A (наблюд.)", without success check. Likewise marked tracked CC Vmax as observed, not a confirmed finish. Does not modify any thresholds, samples, safety gates, timers or actual controller decisions.
- tools/charge_watch_snapshot.py: bounded read-only SQLite sensor_history trend summary for 30-minute surveillance, including sample freshness, voltage/current/power/external-temperature min/max/deltas, and explicit refusal to interpret missing, stale or clock-disagreeing data as current evidence. It cannot issue commands, change the charger, or attest independent ESP/HA physical state. New tests/test_charge_watch_snapshot.py verifies trends, stale age, empty sample sets, future time and unsafe symlinks.

## Verification
- Initial targeted UI and analyzer tests: 66 PASS, 70 subtests PASS.
- Wider UI navigation, active-workspace, snapshot and graph tests: 43 PASS, 70 subtests PASS.
- Regression tests now exercise a real START callback that must create a new tracked bottom message, distinguish non-START terminal callbacks that may edit their existing message, and verify that 0.18A CV Imin never prints a completion-style check.
- No live node104 deployment. While a charge is running, restarting or replacing the bot for visual-only changes is not accepted. There was no physical Output/setpoint action or session/state mutation.

## Current charge evidence and limitations
A prior authenticated read-only observation in this turn confirmed node104 D203 COMMITTED, active bot PID 211939 (zero systemd restarts), mode pb_managed, HA output_state=ON, output voltage 14.83V, output current 1.04A, battery voltage 14.83V, protection code 0, regulation code 0 and Modbus age approximately 3.53s. This is one timestamped observation, not a continuous assurance of the damaged battery's safety. A later attempt to inspect detailed recent history through the HOME-PC connection was blocked by tool security; no further live logs or min-current chronology were claimed. Do not infer that 0.2A establishes charge completion or healthy chemistry.

## Next
Keep a read-only watch of current, voltage, temperature, stage, protections and telemetry freshness; alert on anomalies and source-unavailable conditions but do not change Output or setpoints without fresh explicit authority. Ensure future deployment of these UI changes is under existing D090-locked state-preserving successor with independent physical OFF and full rollback. Preserve current charge data and backups. Continue runbook/checkpoint on each meaningful step; local GitHub remote remains unauthenticated.

## Exact D204 full Linux source acceptance
- Immutable code/test/runbook commit under test: babee0981ca0fbd588440eb1796c3216d46fe437.
- Clean user-owned Git bundle cloned under /tmp/rd6018-d204-clean-repo in HOME-PC WSL; existing canonical stage is /tmp/rd6018-d204-stage/release-babee0981ca0fbd588440eb1796c3216d46fe437-tqy2lwcq.
- source.tar SHA256 9692e260c977d1f289f3b32bbee18e795cd9e868c83710ce0064da30252d561c.
- RELEASE_MANIFEST.json SHA256 38aaa76642765a44e6db0b0f98a14ad7ae7e20c1d84a45b8bbc27102006ae59c.
- STAGED_OK exists, zero generated __pycache__ in original stage. Whole test suite ran on a disposable COPY of the tree.
- Exact-source full Linux pytest: 3049 PASS, 1680 subtests PASS, 10 SKIP, 5 WARNINGS, zero FAIL/ERROR, exit 0 in 148.58 seconds. Log /tmp/rd6018-d204-full-test.log.
- Source-only accepted, NOT installed on charging node104. Live D203 source 9242ac228f3074bb3e24d9f5736e7e47d972a06c remains running with pb_managed battery charging. No service restart or physical action for visual changes.
- The START panel and Imin icon corrections are not yet live in Telegram. The 30-minute read-only sensor-history tool does not substitute for independent HA/ESP physical readback or full assessment of a damaged battery. A later HOME-PC detailed live query was blocked by tool security; no new independent charge trend was claimed.
- Safe future release must use existing D090 owner, full rollback, fresh physical OFF, D137/D138/D140/D142, never stop active charging for a cosmetic fix.
