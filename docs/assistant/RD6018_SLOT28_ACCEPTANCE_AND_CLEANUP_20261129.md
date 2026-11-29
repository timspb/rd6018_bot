**УТОЧНЕНИЕ 29.11.2026 (последняя уборка):** ранее созданные архивы D144 22–26, старые staging, архив логов, дубли WIP 770 и соответствующий Git stash удалены по распоряжению владельца. Утверждения ниже о сохранности этих архивов относятся к промежуточному этапу и больше не актуальны. Slot28, rollback slot27, runtime state, документация и GitHub-ветка сохранены. На GitHub 121 ветка, из них 1 НИР и 120 остальных; массовое удаление веток не выполнялось.

# RD6018 — production slot28, physical MAIN acceptance and cleanup (2026-11-29)

## Current authoritative runtime (node104)
- Release source: `ed0317a45620ab388d84b7e8be5d8523c0555257`; D144 installed slot **28**, transaction `27027ced1a3442a69d8dbd463a8a367e`. Slot27 `a4062837f46bba9cafc79767f1d3e4946413459a` is the immediate rollback predecessor.
- Bot: normal systemd service, exactly one process (PID at evidence time: **455198**), `NRestarts=0`; Telegram polling active. Firmware **2.3-ha-canonical** unchanged. No ESP flash.
- Final real native telemetry (29 Nov local): R18=OFF, physical output 0 V / 0 A, R16=0, safety lease unarmed, trip/quarantine false, AUTONOMOUS=false. Connected Leoch Ca/Ca 72Ah battery approx 12.72 V at 27 °C.
- Test-only `RD6018_PHYSICAL_TEST_CONTROL` systemd opt-in and AF_UNIX socket removed; separate `rd6018-main-smoke-stop.service` installed but inactive after successful OFF run.

## Accepted scope and limitations
- Exact source Python test suite: **4297 passed, 1 skipped, 2341 subtests passed**. Host C++ + Native/Modbus `managed_lifecycle` and `composition` PASS.
- Actual hardware bounded MAIN START→STOP with a dedicated immutable 14.4V / 1A Ca/Ca recipe: measured 0.99A and U 12.83–12.84 V, R18 ON during load, R16=0, lease generation advanced 4→5; standard verified STOP followed by independent OFF-only supervisor and `ExecStopPost` OFF proof.
- **Accepted: bounded supervised MAIN 1A start/stop path. Not accepted by this evidence:** overnight/unattended full-charge cycle, MIX or all-battery chemistry behavior, physical common-power interruption, full P3/P8 architectural acceptance.
- Existing normal MAIN 7.2A is not overwritten; only the temporary test recipe was explicitly capped at 1A. 900s hardware lease and existing intrinsic protection retained.

## Documentation precedence
- Current state: this report and this file's linked `docs/assistant/RD6018_CURRENT_CHECKPOINT.md` latest dated section.
- Owner architecture and target: `docs/RD6018_MODULARIZATION_HANDOFF_CANON.md`, `docs/RD6018_MODULARIZATION_MASTER_PLAN_2026-11-12.md`. The historical P0–P9 **98/103** statement referred to its source-modularization checklist; a successful bounded MAIN test does **not** automatically close its remaining three P3 and two P8 conditions.
- Full chronological history is preserved in `docs/V3_PROJECT_RUNBOOK.md`; earlier HOLD/NOT DEPLOYED notes are historical snapshots and **must not be read as the current production state**.
- Physical proof and operator scripts: HOME-PC `E:\CODEX\rd6018_dryrun_20261128\MAIN_SMOKE_PHYSICAL_PASS_20261129.md`, `MAIN_SMOKE_ACCEPTANCE_RUNBOOK_20261129.md`. Historical sandbox checkpoint remains unmodified as evidence, not the primary active-state pointer.

## Clean repository and archival rules
- The former `E:\CODEX\rd6018_bot` 770-entry dirty working tree was isolated with Git stash and independent local tracked/untracked archives, **not discarded**; working tree points to the accepted slot28 source. Keep the stash recoverable until explicitly reconciled into a separate feature branch.
- Never clean production `state/`, `.env`, transaction journals, installed app/venv, or the immediate rollback slot27/slot28 backups.
- Obsolete node104 D144 slots 22–26 can be transferred to HOME-PC only with SHA-256 verified archives, then removed from node104, leaving transaction ledgers and immediate rollback untouched. Archived slot directories are forensic history, not active dependencies.
- Avoid committing test outputs, transient host fixtures, private credentials, `env.secrets`, compiled ESP binaries, service state, or staged release tarballs to Git.
- The exact release and its source archive are local until verified GitHub publication. Do not represent the locally installed HEAD as already pushed to `origin/main` or merged into PR #182 without a remote commit check.

## Next work
Continue independently with the remaining P3/P8 physical/architecture checklist under the canonical program; evaluate sustained MAIN and MIX separately. Before any new release, require exact full dryrun, source-paired D145 stage, fresh OFF proof, preserved rollback and live post-deployment Native verification.

## 2026-11-29 — cleanup completed and remote source published

node104: D144 historical slots 22–26 and inactive staging/candidates archived to HOME-PC with verified SHA-256, then removed from node104. Immediate rollback slots 27/28, D090/D144 transaction journals, production app/venv/state/.env and firmware retained. Free disk increased from 734 MiB to about 3.7 GiB; bot.service remained active with MainPID 455198 and NRestarts=0. HOME-PC: 770 dirty WIP files preserved in stash and independent tracked/untracked archives; active checkout clean on slot28 source. 2437 old log files (~1.14 GB) moved into SHA-verified compressed archive; caches and redundant staged-source copies removed. Canonical archive index: E:/CODEX/rd6018_dryrun_20261128/HOUSEKEEPING_INDEX_20261129.md. Exact local source published on GitHub branch `feat/rd6018-slot28-physical-acceptance-20261129` at 7848a66c, without changing main or PR #182. This cleanup does not advance outstanding P3/P8 acceptance.
