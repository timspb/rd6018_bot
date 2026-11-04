# D180 — Canonical unified charge-event journal (2026-11-05)

## User canon / boundaries
Every observable charging event should be captured in one chronological journal across AUTO, MANUAL, HANDS_OFF, externally adopted MIX and future recipes: observed telemetry, hardware readbacks, commands, confirmations, protection, stage/mode transitions, errors and diagnostic evidence. Use **one** SQLite source of truth, not a second journal service or a second charge controller. Physical output authority, 900s lease, HANDS_OFF semantics and existing stage policies must not change because of evidence collection.

## Implemented offline code
- New append-only `charge_event_journal` table in existing `rd6018.db`, with monotonic SQLite `seq`, observed/recorded timestamps, category, source, session_id, event and bounded JSON payload. Triggers reject ordinary UPDATE/DELETE; no retention cleanup currently deletes unified events. Indexed on time/session and bounded cursor reader `read_journal(after_seq,limit,session_id)`.
- `database.add_record`: keeps legacy `sensor_history`, adds canonical sample in same shared-connection write transaction. Captures U/I/T/P, measured output/battery voltage, programmed U/I, Output, CC/CV flags as **reported by HA**, owner mode (HANDS_OFF first when composition exposes that manager; else MANUAL/AUTO/UNMANAGED), stage, Ah, OVP/OCP, internal temperature, Vin. No guessed regulation modes.
- Readback changes generate explicit **observed** events (not claims of software actuation): Output state, stage, owner, CC/CV, setpoint readback, OVP/OCP. Correlated session ID is authoritative for managed AUTO when `_v2_trace_session_id` is known. For HANDS_OFF and other unattributed ON intervals, `observed:<uuid>` identifies only the first *observed* active interval. The ID is recoverable from last journal sample after process restart and closes on observed OFF. Actual start/stop times remain unknown within polling gaps.
- `database.add_charge_log`: legacy text retained in old source; canonical journal records a minimal no-secret envelope, not a copy of potentially sensitive free text.
- `record_shadow_trace`: keeps legacy `recovery_trace_points` and adds curated analyzer events, delta metrics, capture-time calibration, observed CC/CV, stage, targets, decisions, audit and chemistry/capacity context in the shared journal. Existing 180-day diagnostic trace cleanup does not affect canonical immutable events.
- `ExecutionPort` normal decorated operations and emergency-safe `request_verified_off` / `disable` now persist **post-operation** results (bool, verification, accepted, controlled reason, numeric target when applicable, exception type); no new authorization, lock for emergency OFF, or pre-command database delay is introduced. Operational event persistence is best-effort and cannot prevent emergency OFF.
- Shared asyncio write lock for the new multi-record telemetry / charge-log / recovery trace transactions. Failures rollback paired legacy and unified writes instead of committing an orphan. Nested payload keys containing credential names rejected; payloads bounded to 32KiB/6 levels. No secrets are intentionally copied.

## Verified test results
- Focused integration suite across unified journal, trace persistence/reports, physical execution-port paths, production entrypoint, HANDS_OFF monitoring, D177 scenario replay and D179 historical replay: **80 passed, 12 subtests passed, zero failures** on HOME-PC Python.
- Explicitly checked: concurrent telemetry writers, UTC timestamps, immutable events, bounded paging/session filtering, nested-secret rejection, rollback and next-write recovery, unchanged legacy tables, true HANDS_OFF observed epoch persistence across close/init DB, identity precedence, readback change events, post-action OFF/voltage port results and transport exception propagation.
- No production node104 deployment, restart, state/firmware/Output command or modifications to D061 historical OFF_PENDING. This is source+test work only.

## Remaining before claiming COMPLETE
1. Record **durable pre-command intent and correlated physical receipt** for all execution paths. Current port instrumentation is post-completion, so hard process death between actuation and logging can leave a gap. Must not delay emergency OFF or violate single-owner execution.
2. Instrument source-level HA/Native/Modbus telemetry freshness and exception events (not just successful polls), external Mix observer's state/Delta checkpoints and MANUAL/HANDS_OFF operator intents; do not merely infer physical cause from state changes.
3. Audit and connect source paths outside `ExecutionPort` and `charge_session_tick` without adding bypasses or new physical owners. Distinguish *reported CC/CV* from proven regulation telemetry; source freshness and authority must be explicit.
4. Add journal integrity/coverage monitor, disk sizing, archival with backups, and **verified restore** before any retention. Current table intentionally has no pruning; long-term unbounded growth needs an operational plan.
5. Reconcile ancestor branch history: `feature/dryrun-virtual-devices` descends from the D175 canonical working line not currently present in remote `origin/main` at e6a1fe0. Do not misrepresent D180 as merged, remote-published or node104-activated.
6. End-to-end physical read-only validation after an explicitly reviewed deployment, including real recording under HANDS_OFF and protection events. Current 80/12 test evidence does not prove live completeness.

## Non-goals
No new charge algorithms or command arbitration, no automatic ON, no deletion/cleanup of existing DB tables, no archival of secrets, and no change to output safety lease. The journal describes evidence and does not authorize actuation.

## Git lineage and publication verification
- `origin/main` at e6a1fe0 is an **ancestor** of this feature branch (`git merge-base --is-ancestor`: success); the branch is currently **174 commits ahead**, not a conflicting/divergent fork. The accumulated commits include significant canonical user-recipe work absent from remote main. Review/partition prior to any main merge instead of silently merging all 174.
- Local D180 commit `139d019` passes 80 focused tests + 12 subtests; branch working tree is clean.
- Attempted `git push -u origin feature/dryrun-virtual-devices` to the confirmed **owned** remote `https://github.com/timspb/rd6018_bot.git`. It failed because Git on HOME-PC has no non-interactive HTTPS credentials (`could not read Username`); **no remote publication occurred**. Do not claim remote branch or PR exists. Do not put GitHub credentials into chat or code.
- Existing unrelated dirty working copy `E:\CODEX\rd6018_bot` remains untouched. No reset, broad cleanup, or deployment has been performed.
