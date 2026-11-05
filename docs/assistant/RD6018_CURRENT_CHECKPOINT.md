# RD6018 — CURRENT CHECKPOINT (2026-11-03)

Read this file first when resuming RD6018 work, then AGENTS.md and docs/V3_PROJECT_RUNBOOK.md. Older September handoffs are historical and may describe retired architectures.

## Current objective

Finish converting the existing charging programs (MAIN, Recovery/DESULFATION, MIX, SAFE_WAIT, PREP/COOLING/DONE) into versioned, configurable native recipes. There must be **one production algorithm/owner** for each stage, not a second simplified charge engine. Preserve original programs and all existing charge modes and user-created SET/OFF recipes. Reuse native controller safety, thermal compensation, MAIN guard, physical output ownership, and single canonical session document.

The visual drag-and-drop-style recipe editor is explicitly **deferred**, not abandoned. Prototype: tools/recipe_visual_editor_prototype.html, commit 1baea20. No live device interaction.

## Repo and deployment facts

- HOME-PC working tree: E:\CODEX\rd6018_bot ; own remote: https://github.com/timspb/rd6018_bot.git ; main.
- Pre-checkpoint code HEAD 5811349. Local main 111 commits ahead of origin/main as of this inspection; **GitHub not synced**.
- node104 last verified read-only 2026-11-03 12:53 UTC: rd6018-bot.service active, PID 196930, NRestarts=0, Telegram polling observed; control mode hands_off. Treat as timestamped evidence, not current guaranteed state.
- node104 contains the earlier native AUTO tick routing and read-only 12-variant Telegram catalog. **The newer native parameter editor, versioned copies, pinned-selection persistence, MAIN/MIX overrides, and native-copy START binding are local-only, NOT deployed.** Do not touch charging hardware. Before any deployment compare exact files and state on node104.

## Completed implementation

- Native variants: runtime/charge/programs/native_recipe_catalog.py describes 12 chemistry × intent variants. Original dynamic stage owners remain in service.
- Runtime parity: native_recipe_policy.py and native_recipe_runtime.py delegate MAIN/MIX/Recovery/SAFE_WAIT stage decisions and actions to existing charge owners. Parity tests cover independent and sequential ticks plus session restore.
- Single production AUTO stage routing via application/charge_session_tick.py, installed earlier on node104.
- Existing Telegram /recipes lists native variants in read-only mode (earlier deployment).
- Canonical VariableSpec parameter browser: native_recipe_parameters.py; later UI code not yet installed.
- Validated parameter copies: native_recipe_draft.py and native_recipe_draft_library.py, append-only versioned copies. Telegram commands /native_copy, /native_set, /native_show in code. Original native variants remain unchanged.
- Pinned immutable selected copy: native_recipe_session.py, recorded as native_recipe_selection_v1 in the **same atomic charge_session.json writer** (runtime/charge/session_atomic.py); restore validates identity and snapshot before modifying state. START resets previous selection.
- Native pinned MAIN/MIX voltage and C-rate overrides flow through existing select_main_target/select_mix_target and controller bounding; unpinned runtime remains unchanged.
- Telegram selection and canonical START path: production_bot_ui.py -> production_bootstrap.py -> application/production_start_route.py -> application/start_transaction_runner.py -> application/start_transaction_service.py. START rejects mismatched chemistry/intent, nonexistent version, and unsupported settings before energizing.
- Critically: ONLY wired MAIN/MIX settings are executable from native copies. Unsupported parameters remain draft-only. MAIN current C-rate limited to 0.1C. Dynamic Recovery/SAFE_WAIT parameters and transition policy overrides **still need execution wiring and validation**.

## Validation — do not overclaim

- Most recent focused Linux regression of native-copy START and related production routes: 82 PASS, 18 subtests PASS (prior to whitespace-only test amendment; latest commit 5811349). Additional target/session parity suites PASS.
- An earlier FULL repo run in the ambient WSL environment: 2812 passed, 9 failed, 5 errors, 3 skipped, 1510 subtests passed. Failure classes included missing aiohttp in a subprocess and stale/foreign test/artifact/architecture baselines. This is **NOT** a full PASS; inspect and reproduce cleanly before broad claims.
- Git working tree clean after 5811349; current docs checkpoint will become next commit. Remote GitHub sync remains unresolved; never push to foreign upstream.

## Next actions in order

1. Complete non-invasive native recipe parameter wiring: Recovery/DESULFATION and SAFE_WAIT time/transition settings, preserving chemistry/intent exclusions, and exercise on fake controller. Extend executable-key admission only when each key actually affects the correct production owner.
2. Add recipe editing/listing/version selection UX clarity in Telegram without accidental START, and ensure all supported overrides survive canonical session restore.
3. Run focused and full reproducible suites in a controlled Linux venv with no concurrent stale full-suite jobs; diagnose failures rather than manufacture acceptance gates.
4. Stage/deploy to node104 ONLY after tests, exact production file baseline, and hands_off/service state checks. Do not issue physical START/OFF/setpoint calls while an external charging process is ongoing.
5. Sync own GitHub origin once credentials and repository branch comparison are valid. No external upstream push.

## Mandatory continuity discipline

After **every substantive RD6018 stage/commit** update this checkpoint with (a) commit HEAD and local/remote delta, (b) exact implementation and constraints, (c) test results and remaining failures, (d) timestamped node104 deployment/control state and what is NOT deployed, and (e) next executable task. Update docs/V3_PROJECT_RUNBOOK.md when changing project canon or architecture. Documentation is part of the same stage: avoid code-only handoffs and avoid describing unverified hardware behavior. At a new chat, open this checkpoint before making changes.

## Implementation update — 2026-11-03 DESULFATION parameters

The following additional **local-only** native-copy parameters now use the original DESULFATION owner: `charge.desulfation.base_voltage_v`, `charge.desulfation.current_c_rate`, and `charge.desulfation.duration_hours`. They flow through `charge_controller._desulf_target()` and `runtime.charge.runtime.recovery_scaffold.apply_desulfation_authority_tick()` into canonical `select_desulfation_target` / `decide_desulfation`. The pre-existing temperature compensation, current ceiling, recipe bounding, and safe-wait transition owner remain unchanged. Normal AUTO without an explicit pinned selection uses original defaults. Diagnostic intent cannot select these parameters.

Focused Linux evidence before commit: **28 PASS, 137 subtests PASS**, including production restoration/START selection and DESULFATION strategy tests. This is not a full-suite PASS or physical proof. No node104 deployment or actuator operations. Remaining priority: SAFE_WAIT relaxation margin/timeout settings and other still-draft-only parameters, plus a clean isolated full suite; update this checkpoint with each subsequent stage.

## Implementation update — 2026-11-03 SAFE_WAIT relaxation

The canonical Recovery and Final SAFE_WAIT strategy owners now accept optional
pinned copy settings charge.safe_wait.maximum_hours and
charge.safe_wait.target_margin_v through
native_target_parameters(host, "SAFE_WAIT"). The existing runtime dispatch
and continuation/verified enable path are preserved. Output OFF freshness
remains mandatory even when the timeout is reached. No pinned copy means the
unchanged canonical defaults. Diagnostic native copies do not admit these
settings for execution.

Focused Linux regression at pre-commit state: **50 tests PASS and 437 subtests
PASS**, covering recovery/final SAFE_WAIT decisions, stale continuation parity,
session restore, START selection, and controller baselines. No full-suite PASS
claimed. This implementation is local-only; node104 is untouched, and its
last verified hands_off state remains timestamped earlier in this checkpoint.

Next: complete the remaining still-unwired native recipe settings including
MAIN transition controls and MIX finish timing; ensure UI and timer display
reports effective pinned values, not only canonical defaults; perform full
clean-suite evaluation before any deployment. Continue updating this file
with each implementation stage.

## Implementation update — 2026-11-03 effective recovery timer display

The runtime timer presentation in runtime/charge/runtime/support.py now reports
the **effective pinned** DESULFATION and SAFE_WAIT durations (when present);
both target_finish_time and stage_max_hours use the active session snapshot
and keep established defaults for unpinned AUTO. The periodic recovery
notification in runtime/charge/runtime/recovery_scaffold.py uses the same
canonical effective duration. No change to stage decision owners, safety
guards, or actuator routing.

Focused Linux tests: **23 PASS and 290 subtests PASS** before commit,
including dynamic SAFE_WAIT/Desulfation settings, timer presentation,
continuation/restoration parity and existing START. No full-suite or physical
acceptance claimed; node104 not deployed.

Next: remaining MAIN/MIX transition/finish timing parameters and any other
declared native options still rejected as not executable. Preserve a single
owner per decision and ensure runtime/UI metadata reflects effective values.

## Implementation update — 2026-11-03 pinned MAIN transition policy

The canonical MAIN transition dispatch in runtime/charge/runtime/main_scaffold.py
now consumes pinned native-copy values for fallback_hours, chemistry-specific
tail_hold_hours, and chemistry-specific max_recovery_attempts. The same
decide_main_transition strategy remains the only transition owner, including
its fail/stop behavior; a session without a pinned copy retains original
defaults. Updated executable-key admission rejects unwired settings, while
still rejecting MAIN current settings above 0.1C.

Focused Linux result: **61 PASS and 377 subtests PASS** for MAIN policy, Guard,
START, native execution parity, persistence/restore and controller paths.
No full-suite PASS claimed. Changes remain local-only; node104 untouched.
Next task: MIX finish-hold time settings and effective runtime timer reporting,
then remaining native parameters and the clean full suite.

## Implementation update — 2026-11-03 MIX finish hold

The native-copy setting charge.mix.finish_hold_hours now reaches the existing
MIX strategy decision through runtime/charge/runtime/mix_scaffold.py, not a
new engine. It also controls the runtime's MIX sticky-hold deadline and
stage_max_hours display in runtime/charge/runtime/support.py. Only native
copies with supported intent (not diagnostic) admit this override. Unpinned
MIX keeps the canonical 2-hour default. Later edits to the library cannot
change an already pinned session. The original delta evidence and active MIX
limit remain unchanged.

Focused Linux regression before commit: **56 tests PASS and 305 subtests
PASS** after updating an obsolete test that formerly rejected this key. The
full repository suite is still NOT green/fully validated. node104 was NOT
updated, charging actuation was NOT attempted. Last verified node104 state in
earlier checkpoint is timestamped, not a fresh health claim.

Next: inventory remaining declared parameters and ensure every executable
setting actually reaches its decision owner, with effective timer/UI output.
Repair the reproducible full-suite environment and historical failures before
staging a deployment. Update this checkpoint in every subsequent code commit.

## Implementation update — 2026-11-03 editable catalog execution parity

The native recipe parameters catalog now exposes only settings that the
existing production native charge owners can actually consume. In particular,
AGM uses staged MAIN voltages and does not present the generic fallback
charge.main.default_voltage_v as editable; DIAGNOSTIC mode does not present
DESULFATION, MIX or SAFE_WAIT fields. The editable copy of
charge.main.current_c_rate is bounded at 0.10C without changing the global
owner's VariableSpec declaration. Draft validation rejects unsupported
settings before START; no second charging algorithm introduced.

A new execution-parity test enumerates every visible variable in all 12 native
recipe variants and verifies that its default is accepted for a pinned copy.
Focused Linux suite: **27 PASS, 216 subtests PASS** before commit. This is
not full-suite or physical acceptance. node104 remains unchanged; only
local-source files were updated.

Next: separate audit of remaining production-only knobs (AGM staged voltage
editing and other advanced transitions) versus current recipe capabilities;
do not claim all physical behavior is editable yet. Run a clean full test
suite with correct dependencies, then stage a controlled node104 deployment
only after exact baseline and live hands_off checks. Continue checkpoint edits
in every completed code stage.

## Implementation update — 2026-11-03 AGM timeout tail-CV threshold

The existing runtime MAIN timeout strategy now consumes the optional pinned
AGM-only parameter charge.main.agm_timeout_tail_current_a. This is **not** a
change to the unconditional timeout policy: at the MAIN timeout, AGM
continues to MIX only with verified CV and current at or below the selected
threshold; otherwise the existing STOP_AND_DIAGNOSE path remains in force.
Unpinned and non-AGM profiles retain original behavior. AGM stepped MAIN
voltage table remains canonical and non-editable via the current scalar
native recipe drafts; do not misrepresent it as editable.

Focused Linux suite: **59 PASS, 170 subtests PASS**, including AGM policy,
native catalog, START/restore, safety guard, and controller regression.
Changes local-only, node104 not updated, no physical commands sent. A clean
full-suite pass remains outstanding; do not claim deployment readiness.

Next: inspect full-suite failures in a reproducible isolated Python
environment, distinguish missing dependencies/stale tests from actual
regressions. Keep the checkpoint current in each completed stage.

## 2026-11-04 full-suite hygiene checkpoint

Full Linux suite on a clean, detached fa005f5 Git worktree completed with
2848 PASS, 1 FAIL, 3 SKIPPED, 1666 subtests PASS in 164.44s.
The sole failure was D123 trace-context source AST scanning: a tracked Python
file carried UTF-8 BOM and ast.parse raised U+FEFF. The earlier dirty working
copy run was unreliable (2836 PASS, 8 FAIL, 5 ERROR) because source formatting,
historical pinned archive bytes, and generated artifacts differed; do not cite
that as a production regression.

Five tracked test-only Python files were found with leading UTF-8 BOM; their
BOM bytes were removed without changing Python logic. Focused Linux D123
suite after repair: 8 PASS. The full suite has NOT yet been rerun against
the new hygiene commit, so clean full PASS is not claimed yet.

No node104 deployment, no physical commands, no charge setpoint changes.
The local branch remains ahead of own GitHub origin. Next: clean full suite on
exact hygiene HEAD, then compare live node104 baseline with planned deployed
files before any production changes. Update this checkpoint in each stage.

## 2026-11-04 — Full repository regression PASS at exact HEAD

After removing UTF-8 BOM from five tracked test-only Python files in commit
c637922, reran the **entire** pytest suite in a separate clean detached Git
worktree /tmp/rd6018-clean-c637922 with HEAD c637922 (not the dirty
Windows worktree). The result is **2849 passed, 3 skipped, 5 warnings,
1666 subtests passed, 0 failed, 0 errors**, duration 169.61 s.
Evidence log: /tmp/rd6018-full-clean-c637922.log on HOME-PC WSL.
The earlier 1-failure clean run at fa005f5 was solely an AST source scan
tripping on UTF-8 BOM; this is now resolved. Historical D061/D145 pinned
archive problems observed on the mixed Windows worktree did NOT occur in
the clean worktree. Do not change those historical pins.

Production boundary is unchanged: node104 has **not** received the local
native recipe migration commits, control mode last read-only observed
hands_off, and no hardware commands or setpoint writes were sent.
Source/test PASS is not physical acceptance or authorization to interrupt
an ongoing charge.

Follow-up priority: verify the exact code and runtime state on node104
read-only, compare production baseline with current local HEAD, confirm
existing charge/graphs/bot behavior, then prepare a minimal deployment
plan preserving the active charge session and the existing single owner.
Review the accumulated gap to own origin/main before push; no foreign
upstream push. Keep this checkpoint updated with each subsequent stage.

## 2026-11-04 node104 read-only baseline after full regression

Read-only node104 probe (remote clock 2026-11-03T14:16:24Z): service active,
MainPID=196930, NRestarts=0, persisted control mode hands_off version 1.
The installed runtime/ui/telegram/recipe_buttons.py SHA-256 was
2f57c300be58de75fe6f3c03d2f67a093250b510e7c1b75f8d1ef664b7a3ca01,
consistent with an older deployed recipe UI. Polling startup was observed
in service journal; a later TelegramNetworkError request timeout at 13:37:46
was recorded. This isolated log error is not evidence that polling was
permanently down; monitor before asserting Telegram health.
New native-copy execution, START binding, and editor files remain local only.

The source branch HEAD immediately before this entry is 3cd4ead, with 121
commits ahead of own origin/main; no push was attempted. Untracked local file
charge_session.json.mix-authority.json was observed with an inactive
test-like session (145 bytes), but has NOT been deleted while historical pytest
processes remain visible. Keep it out of commits and investigate ownership
before cleanup. Do not deploy or touch the live physical charge.

## 2026-11-04 — Full node104 source-delta and activation boundaries

Pinned-host-key read-only source SHA256 comparison to production (remote clock
2026-11-03 14:22 UTC) includes **59 runtime files**: 13 identical, 40
different, 6 absent, no unknown. The machine-readable per-file manifest is
docs/assistant/RD6018_NODE104_DEPLOY_DELTA_2026-11-04.json.
The corresponding plan is
docs/assistant/RD6018_NODE104_DEPLOY_PLAN_2026-11-04.md.
Service uses root-owned app and rd6018-writable state; rd6018.db,
user_recipes, quarantines and MIX authority state are present. No active
charge_session.json located in the checked paths. hands_off remains enabled.
Do not infer that no external charge is underway.

Only a complete coherent runtime source release may be considered, after
isolated candidate tests and exact live recheck. No node104 writes, service
restart or physical actuator calls occurred. Next: inspect existing installer
and build full source release manifest. Keep this checkpoint current.

## 2026-11-04 offline candidate and D123 source-archive test

Exact source candidate was produced locally by the existing
tools/node104_atomic_deploy.py stage command at HEAD 82659d5. Verified archive
and release manifest; no node104 access or service action during staging.
Full source-only archive suite: 2842 passed, 9 skipped, 1 failed, 1658
subtests passed. Sole failure was D123 git-archive untracked-fixture test
requiring a .git checkout, which does not exist in a deployment source.tar.
The test is now conditionally skipped in archives but still executes in Git
checkouts; 5 D123 tests passed in a local checkout. Next: commit, restage
exact HEAD, and re-run archive and clean-checkout tests. Do not deploy yet.

## 2026-11-04 — Offline staged release full regression PASS

Exact source-only candidate fa60c16 produced by existing
tools/node104_atomic_deploy.py, archive and full extracted SHA256 manifest
verified. Full candidate suite: **2842 PASS, 10 skipped, 5 warnings, 1658
subtests PASS, 0 FAIL/ERROR**, 138.71 s. See evidence log
/tmp/rd6018-candidate-fa60c16-full.log on HOME-PC WSL. The increased skipped
count reflects absent .git in the source-only archive; source checkout D123
tests were 5 PASS. This is offline software acceptance, not physical
acceptance or node104 deployment.

The current node104 baseline remains hands_off, service running, and source
runtime mismatch: 59 changed source files of which 40 differ, 6 absent,
13 identical. Candidate must be treated as one coherent release rather than
a 6-file patch. Do not stop/restart the service or overwrite state during
an ongoing externally controlled charge. Next stage: inspect exact
candidate deployment handoff and prepare a reversible activation procedure
for a safe maintenance window, preserving all operational data.

## 2026-11-04 — production D090/D145 owner reconciliation

Найден существующий production CLI `node104_d090_transaction_live.py`: `prepare`, `activate`, `recover`, `--python-release-profile`. D145 binding входит в того же D090 владельца, использует установленную блокировку и не создаёт отдельный service runner. `tools/node104_atomic_deploy.py` — лишь офлайн-упаковщик.

Свежая read-only проверка node104 (удалённое время 2026-11-03 14:45:41 UTC): `rd6018-bot.service` active, PID 196930, NRestarts=0; `rd_control_mode_v2.json` = `hands_off`. На узле существуют `/opt/services/rd6018-bot/d090/node104_d090_transaction.py`, `app/tools/node104_d124_release_profile.py` и журнал `/opt/services/rd6018-bot/D090_TRANSACTION.json`. Журнал имеет фазу **STARTED**, `source_sha=930239c670899e14ccb09154d99baf77df90da10`, поле `candidate_inventory` отсутствует. При этом `.deploy_sha=58321a866dd68195bf8264d1d9ebe7c18a60748f`. Этот исторический журнал не является корректным новым COMMITTED релизом; его нельзя переписывать или удалять для обхода проверок.

В исходном D090 `_layout()` явно отвергает существующий журнал до нового `prepare/activate`, поэтому запуск новой транзакции прямо сейчас невозможен даже при исправном архиве. Действующий D145 transition ожидает именно исторический `STARTED` без `candidate_inventory`, но требует отдельной сверки его точного профиля source/preimage/collector со свежим node104. Не менять D090 или D145 наугад, не добавлять новые доказательства и авторизации: требуется использовать существующий жизненный цикл и восстановить согласованность активного состояния.

**Развёртывания не было.** Проверенный offline-кандидат `fa60c16` не установлен; аппаратные команды, systemd stop/restart, state/ и журнал D090 не изменены. Следующая конкретная задача: проверить, какой D145 binding реально установлен на node104 и какие операции существующий owner поддерживает для перехода из `STARTED`; сопоставить точный установленный source с D090 marker/preimage; затем связать цельный релиз `fa60c16` с существующим Python-release profile без нового запускающего механизма.

## Дополнение 2026-11-04 — наличие D145 на самом node104

Повторный read-only `find` по `/opt/services/rd6018-bot` (maxdepth 5) **не обнаружил файлов D144/D145**. В установленном `/opt/services/rd6018-bot/d090/node104_d090_transaction.py` есть `--python-release-profile`, но `_layout` по-прежнему отклоняет существующий D090-журнал (`existing/incomplete D090 journal requires recovery`). Локальный `d145_owner_binding_v2.py` из HOME-PC нельзя считать установленным производственным компонентом. Следующее действие — сопоставить локальный D145 с текущим D090 owner и провести офлайн-тест их совместимости на точной копии состояния `STARTED`, затем подготовить единый релиз/обновление существующего владельца. Ничего на node104 не записано.

## 2026-11-04 — D145 entrypoint test and byte-parity diagnosis

В локальном checkout `tests/test_node104_d145_entrypoint.py` + D144 owner/transition: **25 PASS, 3 FAIL**. Все 3 отказа — один и тот же D146 profile SHA: в Windows рабочем дереве `docs/operations/evidence/D146_D138_NODE104_PROFILE.json` переведён в CRLF (`git ls-files --eol`: `i/lf w/crlf`), SHA рабочих байтов `cabf0a0d…`, ожидаемый по Git blob `a2610e4c…`. В релизном архиве `fa60c16` файл имеет строго правильные Git-байты и **8/8 D145 entrypoint PASS**. Не переписывать исходный профиль и закреплённый SHA для обхода Windows-перевода строк; использовать clean Git archive/candidate.

Существующий D145 entrypoint в исходниках строго привязан к **старому** D146 source SHA `d351c208…`, preimage digest `9651e979…` и candidate identity `45b6ae0e…`; он не является универсальным launcher для `fa60c16`. Установленный node104 D090 журнал остаётся `STARTED` с source `930239c6…`, `.deploy_sha=58321a86…`; D145 на сервере отсутствует. Следовательно, нельзя запускать старый entrypoint на новом релизе или менять его SHA без сверки exact live preimage и контрактов D090/D145.

Исполнительный путь: использовать действующие `D090Transaction` и `D144 OwnerTransition` в офлайн-моделировании фазы `STARTED`, сверить реальный current app/venv inventory и D146 software release profile, затем готовить **один** согласованный релиз и путь установки через прежнего владельца. Пока node104 только read-only, зарядка и сервис не затрагивались. Полный релизный pytest `fa60c16`: 2842 PASS, 10 skipped; новая диагностика D145 не отменяет этот результат.

## 2026-11-04 — D137/D144 realistic offline regression

Added regression cases to `tests/test_d137_observed_preimage.py` and `tests/test_d144_state_preserving_transition.py`. Fixture based on the observed node104 condition: historical D090 `phase=STARTED`, source `930239c6…`, no `candidate_inventory`, deployed marker different from the D090 source, and active `charge_session.json` absent. D144 successfully completes an isolated transaction preserving legacy journal and marker exactly, while keeping `state/` unchanged. D137 refuses to describe a missing session as retired, and does not clear a quarantined state. **18 PASS, 7 subtests PASS** with `PYTHONPATH=tools:venv/site-packages`. Initial import failure without tools on the path was environmental, not a test failure.

The current D137 observer insists on verified retired-session evidence and non-quarantined recovery; node104 currently lacks the session file. Do not fabricate a retired session or silently weaken this requirement during an external charge. The next step is a fresh read-only comparison of actual physical output/controller ownership and D090 preimage with the assumed observation. The existing D145 binding must only be used when its inputs match actual state. No production deployment/restart/actuation occurred.

## 2026-11-04 — node104 fresh read-only reconciliation after D137/D144 test

Remote node104 clock `2026-11-03T15:09:05Z`: `rd6018-bot.service` active, PID 196930, NRestarts=0 (start `2026-11-03 11:34:55Z`). Control mode `hands_off` unchanged. Active `state/charge_session.json` **absent**; recovery quarantine file present since 2026-11-01. `rd6018.db` was modified at 15:08:39Z (fresh writes consistent with telemetry/storage; not evidence of control over physical charge). `charging_history.log` last modified at 11:35:34Z. D090 journal last modified 2026-10-21, phase `STARTED`, source `930239c6…`, still no `candidate_inventory`, baseline contains app/env/marker/observer/state/unit/venv, backup name `d090-818df047a6e64a22905d6da900162a86`.

Combined conclusion: **legacy transaction is historical, not changing now**; D144 synthetic fixture supports preserving its exact old journal. D137 *cannot* produce its legacy retired-session preimage from the current absent session. Do not synthesize a session or clear quarantine. Existing verified offline candidate `fa60c16` remains undeployed. Actual external physical charge/Output state is not independently proven by these file/DB observations; do not restart service or actuate. Next work should use read-only HA/native owner observations to establish whether the physical charge is currently running and then use existing owner code to reconcile authentic state; don't add a second lifecycle mechanism.

## 2026-11-04 — physical Output ON confirmed; activation must remain deferred

Read-only Home Assistant REST observation performed on node104 at `2026-11-03T15:12:59Z` (node clock): `sensor.rd_6018_output_voltage=14.67 V`, `sensor.rd_6018_output_current=0.05 A`, `sensor.rd6018_rd_6018_output_power_v2≈0.82 W`, `sensor.rd6018_rd_6018_output_state_code_v2=1` (**Output ON**), battery voltage ≈14.66 V. Modbus safety age at 15:13:01Z ≈2.48 s, protection code 0. Lease remaining 0, persisted bot mode `hands_off`. The HA `switch.rd_6018_output` also reports on, but its last_changed/updated was earlier; priority evidence is the fresh output-state code and live V/I. This demonstrates active external hardware output despite absent `state/charge_session.json`. Absence of a bot-owned session is **not** proof that physical charging has stopped.

Added focused tests for D142's existing OFF-only proof on the observed hands_off Output ON (as well as independent HA/ESP source disagreement). No new guard was added: the unchanged D142/D090 release validator must reject ON while awaiting a genuine safe maintenance condition. Linux regression `tests/test_d142_readonly_prestop.py`, D137, D144: **27 PASS, 7 subtests PASS**. Do not stop or restart the bot, adopt output, take lease, or alter volt/current. Existing D090/D145 journal/preimage issue remains. Next: maintain the verified offline candidate and recheck physical state only read-only; do not activate while Output ON.

## 2026-11-04 — exact offline candidate 095e545 and physical status

Staged a **new exact-head source release** via existing `tools/node104_atomic_deploy.py stage` (no node104 writes): source SHA `095e545dcd092c84776f6196296f69848aff40e5`, offline candidate `/tmp/rd6018-release-candidate-20261104/release-095e545dcd092c84776f6196296f69848aff40e5-h78vpxwf`. Focused D137/D142/D144/D145 tests in extracted candidate **35 PASS, 7 subtests PASS**. Full extracted-candidate pytest **2848 PASS, 10 skipped, 5 warnings, 1658 subtests PASS, 0 failures/errors** in 141.58 s. Log `/tmp/rd6018-candidate-095e545-full.log`. Source-only archive intentionally skips VCS-only tests; this does not authorize physical activation.

Read-only HA REST (`2026-11-03 15:12–15:13 UTC`, remote clock) confirmed **Output ON** by fresh `sensor.rd6018_rd_6018_output_state_code_v2=1`, `sensor.rd_6018_output_voltage≈14.67 V`, `sensor.rd_6018_output_current≈0.05 A`, `sensor.rd6018_rd_6018_output_power_v2≈0.82 W`, battery voltage ≈14.66 V; Modbus age ≈2.48 s, protection code 0. `hands_off` and lease remaining 0 (lease sensor itself last updated 2026-11-02). The HA switch entity's last update was older, so fresh Output-state and measured electrical values are primary. **No active bot-owned `charge_session.json` does NOT mean OFF.** The existing OFF-only D142/D090 release condition must reject current output state; extra tests for ON and divergent HA/ESP claims were added without introducing a new guard.

**Deployment HOLD because physical Output is ON**; no service restart, physical START/OFF/setpoint change, takeover, or journal modification. On HOME-PC older pytest processes remain running despite completed historical logs; the untracked root `charge_session.json.mix-authority.json` is 145 bytes and may be re-created by their tests. Leave it out of Git/deploy and do not kill processes/erase their artifact without attributing ownership. New clean candidate is available for a later safe maintenance window; hardware status must be re-observed then. Next: reconcile historical D090 `STARTED` and current D137 retired-session assumption through existing owner only, when genuine physical state permits; do not fake retirement or install D145 while Output ON.

## 2026-11-04 — physical OFF confirmed; authentic D137 retired-v2 path

User explicitly stopped charging. Fresh read-only HA at remote `2026-11-03T15:25:46Z` confirmed `sensor.rd6018_rd_6018_output_state_code_v2=0`, `sensor.rd_6018_output_voltage=0 V`, `sensor.rd_6018_output_current=0 A`, `output_power=0 W`, battery voltage ≈13.86 V, Modbus age 5.28 s. node104 service remains Active PID 196930, NRestarts=0, bot `hands_off`. No physical commands issued by ChatGPT. As of that observation there is no operating physical charging output; **repeat live OFF checks before service stop/activation**.

Read-only state examination: `/opt/services/rd6018-bot/state/session_recovery_quarantine.json` has `owner=runtime.charge.recovery_quarantine_journal`, `schema_version=2`, `state=retired`, `quarantined=false`, and authentic retirement keys including `session_id`, `confirmed_off_evidence`, `retired_utc`. Canonical `charge_session.json` is absent. This is authentic post-retirement state, not a fabricated tombstone. Historical D090 remains `STARTED`, source `930239c6…`, marker `58321a86…`.

Changed only local `tools/d137_observed_preimage.py`: it now reads the existing **retired v2 quarantine without a charge_session.json** as an explicit `session_absent=true`, `session_sha256=null` preimage. The original retired-session-file path remains supported; symlink/unknown/missing retirement evidence is rejected. D137 does not claim *current* physical OFF; D142/D091 still independently verify that immediately before any stop. New D137→D138 fixture checks genuine no-session retirement and guarantees no state writes or false activation admission. Linux focus: **34 PASS, 10 subtests PASS**. No node104 deployment or service restart. Next: stage and fully test the exact new source revision, then reconcile the currently missing D145 installation/profile with D090 owner before any production switchover. Keep all operational state intact.

## 2026-11-04 — user stopped charge; new candidate and node104 source staging

User explicitly stopped charging. Independently checked HA twice: at remote `2026-11-03T15:25:46Z`, RD6018 `output_state_code_v2=0`, output 0 V / 0 A / 0 W, battery ≈13.86 V; at remote `2026-11-03T15:38:05Z` still `output_state_code_v2=0`, output 0 V / 0 A, battery ≈13.30 V, Modbus age ≈3.22 s. Node104 systemd service active MainPID=196930, NRestarts=0, control mode `hands_off` retained. There was no bot-owned charge_session.json; the existing quarantine file has authentic schema v2 `state=retired`, `quarantined=false`, retirement `session_id`, `confirmed_off_evidence`, `retired_utc`.

Implemented local source update `tools/d137_observed_preimage.py` to represent genuine no-session retirement v2 as `session_absent=true` and `session_sha256=null`, without manufacturing a session or asserting current physical OFF. Existing D142 independently checks live OFF. Added D137 and real D137→D138 integration tests, including invalid/unknown retirement and no state writes. Focused Linux **34 PASS, 10 subtests PASS**; commit `daa6bff2d8b2997884dbd7102c44a1d266950ba9` (code plus checkpoint).

Built exact Git source-only candidate `daa6bff` via existing `tools/node104_atomic_deploy.py stage`. Full extracted release suite: **2851 PASS, 10 skipped, 5 warnings, 1661 subtests PASS, 0 FAIL/ERROR**, log `/tmp/rd6018-candidate-daa6bff-full.log` on HOME-PC WSL, 137.98 seconds. Its `source.tar` SHA256 `8b61353b3fd9ca05901200825dfa7402fca295e20f3f5b569d381d11b4c197ed` (9,420,800 bytes); `RELEASE_MANIFEST.json` SHA256 `1eb08b777cf5f40ee1588bae121213b7e4327a99353b4b9e08f7912c7ed8b898` (256,087 bytes).

Transferred ONLY these two files to node104 `/tmp/rd6018_source_daa6bff2d8b2997884dbd7102c44a1d266950ba9.tar` and `/tmp/rd6018_manifest_daa6bff2d8b2997884dbd7102c44a1d266950ba9.json`. **Remote SHA256s match local exactly**; bot still active PID 196930 / zero restarts afterward. The subsequent attempted remote extraction into another `/tmp` path was rejected by the tool; DO NOT claim successful extraction. No installation, no service stop/restart, no D090 state/journal modification, and no RD6018 actuation performed.

Remaining release issue: installed production D090 journal still `STARTED` source `930239c6…` with no `candidate_inventory`, deploy marker `58321a86…`; D145 entrypoint in source still pins historical `d351c208…` and is **not installed** on node104. Reconcile exact D090/D145 owner profile and live preimage rather than forge retirement, change historical pins blindly, install parallel bot, or bypass physical OFF evidence. Repeat fresh OFF observations before any operational switchover. Current source archive is staged only, not an activation-ready deployed release.

## 2026-11-04 — node104 D150 production COMMITTED (verified)

Full execution evidence and recovery instructions: `docs/operations/D150_NODE104_PRODUCTION_CUTOVER_2026-11-04.md`.
Installed exact source `9a1f5ea4784dc37b19156c462e36c3b4a3de81c9` on node104; D144 journal `COMMITTED` transaction `92da4ab76639468ea538a4e63c8f1ffd` and installed identity match. Service active PID 200637, NRestarts=0, hands_off, fresh HA+Native output OFF (0 V/0 A), DB/state/recipes and durable backup retained. Historical D090 STARTED and .deploy_sha intentionally unchanged.
The initial D145 execute stopped at `new service not positively stable` despite a healthy new bot due to its 30-second polling-log window and slower startup; a single verified forward-completion through existing owner lock finalized D144, without service restart or actuation. Follow-up is to correct startup stability measurement and test Telegram UI, not to redeploy.

### D151 future-release-only startup stability fix
Fix checked into development branch only: D090 `SystemdService._stable_process` checks polling since the actual `ActiveEnterTimestamp`, not a rolling 30-second window. Offline full suite **2868 PASS, 3 SKIP, 0 FAIL**, 1669 subtests PASS. **Not deployed on node104**; installed exact release remains `9a1f5ea`, already D144 COMMITTED. See full D150 cutover runbook.

### D152 — post-deploy operator and data read-only acceptance
At node104 clock 2026-11-03 18:11 UTC: D144 remains COMMITTED for `9a1f5ea`, PID 200637 active NRestarts=0 hands_off; HA/ESP Native OFF 0V/0A; read-only SQLite quick_check OK, history 81,621 rows up to 18:09:53Z, recipe directory exists but has zero user files, charge_sessions table 0 rows. Focused Telegram graph, hands_off UI, recipe editor/catalog/atomic save and callback chain tests: 22 PASS. Real Telegram callback delivery and UI recipe save are *not yet proven*. One INFO startup string includes TelegramConflictError but polling startup follows. No physical actions. Full evidence: `docs/operations/D150_NODE104_PRODUCTION_CUTOVER_2026-11-04.md`.

### D153 live telemetry/graph 24h check
At node104 2026-11-03 18:39 UTC: 30m/2h/24h sensor_history windows 59/235/2822 rows, newest lag ~19s, maximum gap 31/72/97s, U/I/P complete. Hands_off 24h uses 500-point uniform downsampling preserving start and latest endpoints (source and 3100-row test inspected). Regression 13 PASS (3 deprecation warnings). Telegram media send is still unverified. Details in D150 cutover runbook.

### D154 — production PNG renderer proven
node104 installed release `9a1f5ea`, 2026-11-03 around 19:08 UTC: production SQLite → installed `graphing.generate_chart` produced valid PNG at 30m (59 samples, 20,715 B), 2h (235, 22,696 B) and 24h (500 samples, 28,547 B), all 740×440 px, with newest endpoint retained. Production service active PID 200637, NRestarts=0. Focused UI/Telegram presentation and graph tests 30 PASS. Telegram remote send/edit and user callback remain unverified; no output commands, duplicate polling client, or DB writes. Details in D150 cutover runbook.

### D155 — periodic graph Telegram message recovery (dev only)
Found a real edge case in periodic `edit_message_media`: after permanent message disappearance the refresh loop would retry an inaccessible message forever. Source fix now sends a replacement only for permanent message-identity failures, rebinds tracked message IDs only after successful delivery and keeps transient errors retryable. 4 new edge tests plus existing tests: 22 PASS. Production node104 unchanged at `9a1f5ea`; read-only refreshed PNGs remain valid and bot healthy. See D150 runbook.
D155 complete regression: **2872 PASS, 3 SKIP, 0 FAIL**, 1669 subtests PASS. Source patch NOT installed to node104.

### D156 — prevent cross-chat background graph routing (source only)
Inspected periodic Telegram graph refresh: chat ID was inferred by searching for matching message ID across all chats, unsafe because Telegram IDs are chat-scoped. Corrected source to record explicit per-user chat ID, validate it before edit/retire, and skip missing/stale bindings. Test cases include same message ID in two chats, missing binding and stale mapping. Focused tests 25 PASS. Node104 production unchanged; no physical actuation. Full detail in D150 cutover runbook.
D156 final full regression after explicit app namespace contract update: **2875 PASS, 3 SKIP, 0 FAIL**, 1669 subtests PASS. Production unaffected (PID 200637, NRestarts=0).

### D157 — multi-chat Telegram graph integrated mocks
Added three production-handler transport tests: distinct chats with same Telegram message ID; rejection of wrong-chat refresh; replacement in only one chat without disturbing second. 10 scoped PASS, 36 broader UI/regression PASS. node104 read-only remains active PID 200637 NRestarts=0 and recorder current. No app changes, no production deploy, no Telegram live API call. Details in D150 runbook.

### D158 — recipe selection already wired; correct stale UI claims
Source inspection established user-recipe and native-copy version picker in `production_bot_ui.py` and guarded recipe-backed START in `application/start_transaction_service.py`. Older text in Telegram recipe catalogue incorrectly claimed that recipes cannot be launched. Corrected three captions (source-only) to describe selection in START preview; active session stays unchanged. Focused 21 PASS/17 subtests before change, 14 PASS after. Production still `9a1f5ea` and OFF/hands_off last independently confirmed previously; no new physical START. See D150 runbook.

### D159 — recipe START preview source/integration regression
Four new tests confirm latest user recipe version appears in START preview, archived recipe hides without erasing versions, native draft and user recipe coexist, empty catalogue exposes create option. Targeted D159+native START selection suites **12 PASS**. Existing 24-choice preview cap has no pagination; explicitly tracked. No physical START, no live Telegram action and no production deploy. Details in D150 operations runbook.

### D160 — recipe START preview now paginated (source only)
Replaced hidden truncation at 24 recipe choices with pages of 12, preserving existing START/back, saved user/native recipe pickers, ACL and pending-start scope. Added 3 tests of 30 available recipes across 3 pages, navigation/clamping and archived versions. Targeted 9 PASS. Production untouched and live Telegram interaction still unverified. See D150 runbook.
D160 final full regression: **2885 PASS, 3 SKIP, 0 FAIL**, 1669 subtests PASS. Updated two outdated D158 native draft text assertions; no operator approval or deployed release changes.

### D161 — cumulative release candidate staged locally, production unchanged
Prepared immutable candidate SHA `2aa732db23cc6a8f120698f818a1295e9baf3e36` from installed source `9a1f5ea`, 14 tracked file changes. `node104_atomic_deploy.py stage` created 1350-file complete verified tree, archive SHA256 `d9c451f496f1e07948e6621fe0ca730f2a08acc6c315467f4a714b32bc578dea`, manifest SHA256 `9dfb697b8642ad15bf96644066ead7b0cf91272ee97544c138286b9ed3130ea7`. Extracted-tree focused suite 25 PASS + 17 subtests. Independent live node104 HA/ESP Native OFF 0V/0A, lease unarmed, active PID 200637 and NRestarts=0. **Candidate is LOCAL only, not installed on node104.** Before update construct/validate the next transaction's real installed preimage with existing D145/D090; never replay D144. Full details in D150 operations runbook.
D161 archive and manifest uploaded to node104 isolated /tmp and independently checksum-verified. SHA256 archive d9c451f496f1e07948e6621fe0ca730f2a08acc6c315467f4a714b32bc578dea; manifest 9dfb697b8642ad15bf96644066ead7b0cf91272ee97544c138286b9ed3130ea7. No new stage venv or production activation yet.

### D162 — critical next-release transaction finding
Read-only inspection proves D144 is one-shot: its fixed D144 journal, identity and backup paths already exist on node104, with phase COMMITTED. Re-running old D145/D144 to update to 2aa732d would fail preflight and must not be attempted or bypassed by deletion. Original legacy D090 remains STARTED historically. Need a *successor* transaction identity/storage under the same D090 owner and rebind the installed 9a1f5ea preimage. Candidate archive+manifest still checksum verified under node104 /tmp. No production mutation. See D150 cutover runbook.

D162 SOURCE-ONLY: extended existing D144 state-preserving engine and D090 owner binding with validated `transaction_slot`, default d144 and version-scoped successor journal/identity/backup/old-component names. Isolated D144→D162 upgrade/replay/crash recovery and old D144 tests 38 PASS + 12 subtests. No production changes. Existing D145 entrypoint pinned to earlier profile and is NOT ready for successor. Existing on-node 2aa732d tarball predates D162 code; next release must be rebuilt from a fresh SHA. See D150 runbook.
D162 full source regression 2889 PASS / 3 SKIP / 0 FAIL, 1674 subtests PASS; code not deployed.

D162 successor compatibility commit `f8727588a39628811d0bbd058b7f967d92289f44`. Local exact-SHA stage generated in /tmp/rd6018-d162-candidate-staging; archive SHA256 eccb57ee9d127f4dd9d52b17ac3277c1f5a29811d4a38469c368e6efeab6c465 and manifest SHA256 fdc4a69a989943ff6068abb8d7d302614ed03c56c739360e39238c196e7c587a. Extracted-tree tests 38 PASS / 12 subtests. Not on node104 and not production deployed. Next: new D145 entrypoint profile binding to current installed 9a1f5ea, same owner, D162 slot. Historical D144 COMMITTED untouched.

### D163 — node104 exact successor tarball + installed preimage read
D162 candidate f8727588... transferred to node104 /tmp and archive/manifest checksums independently confirmed (eccb57ee9d12..., fdc4a69a9899...). D137 read-only actual installed preimage digest 51e0845b68a3bac65a750c3fc885fc3b1d7da2c79692913ec733175708ccd0ba for installed 9a1f5ea, PID 200637 active NRestarts0. No extract/venv/execute, physical command or state changes. Next create actual successor D145 profile+entrypoint under existing D090 owner with D162 slot.

D163 next-release profile locally validated by canonical D124 schema: /tmp/rd6018-d163-successor-profile-f872758.json, SHA256 4acc83c181427e2a83089cd240ee532ce3013f1a5b0b3e8255cba8e13bdd0f6f; old source 9a1f5ea, candidate f872758, 17 changed paths, preimage 51e0845b...; provisional local only, no D145 successor entrypoint yet.

### D163 — SUCCESSOR RELEASE INSTALLED on node104 (D162 COMMITTED)
Installed `f8727588a39628811d0bbd058b7f967d92289f44` via D090-owned, D162-slotted D145 transition. First execute early stability check returned failure after service startup (actual polling delayed by Telegram bootstrap timeout); did NOT rerun execute. One-off forward completion under same owner lock after exact app/venv/backup inventories, historical D090/D144 ledger preservation, live HA/ESP Native OFF, polling and no restarts; dry-run PASS then once --commit PASS. D162 transaction `0c96dc21eabe48bba6d5b138dd2c8a58` now `COMMITTED`, installed D162 identity exact source f872758. node104 service PID 202373 active NRestarts0, hands_off, lease unarmed, 0V/0A both physical sources, SQLite quick_check=ok, user recipe dir exists, 30m/2h/24h actual production PNG all valid. Old D144 COMMITTED and historical D090 STARTED preserved. Real Telegram user callbacks still unverified. Next fix D164 bounded polling wait for future releases, source-only; do not redeploy or replay D162. Full details in D150 operations runbook.

### D164 — D145 bounded polling wait (source-only)
The D163 install exposed a readiness race: real Telegram polling can start 67 s after service start while D145 checked only once. Existing D090-owned D145 now waits up to 150 s (monotonic, every 3 s) for **actual** strict readiness; fails immediately on dead service, PID drift or restart and on timeout. Physical OFF proof still required; restore path unchanged. 7 added cases; focused 37 PASS, 12 subtests PASS. Production unchanged at `f872758`, D162 COMMITTED; independent HA and native OFF 0V/0A, unarmed lease, PID 202373 NRestarts0. Full details in D150 operations runbook.
D164 final full regression **2896 PASS / 3 SKIP / zero FAIL**, 1674 subtests PASS. D145 wait remains source-only, not deployed.

### D165 — live HANDS_OFF Mix UI regression
Real Telegram screenshot shows no panel after D061 live observer takeover; /start falsely offers new charge. Confirmed on node104 `rd_live_mix_observer_v2.json.state=active`, `mode=delta_then_off`, `Leoch_72Ah`, `rd_control_mode=hands_off`, output measurements about 16.57V/3.06A/50.9W and bot PID 202373 NRestarts0. Causes: observer callback omitted dashboard publication; /start checked only AUTO controller; /start deleted tracked graph before trying in-place refresh. D165 source-only fixes + focused 24 PASS. Do not restart/deploy while Mix observer active; high-voltage observation isn't restored by restart. User can select “К панели” via existing operator_done handler; avoid new START. Full runbook details in D150 operations document.
D165 final source full regression **2907 PASS, 3 SKIP, 0 FAIL**, 1674 subtests PASS. Live Mix still active; no hold started; PID 202373 NRestarts0. DO NOT deploy/restart while session active.

### D166 — D165 install candidate prepared, NOT installed: physical Output ON block
User approved interrupting D061 to update/re-adopt; first read-only HA/ESP proof showed Output OFF and observer already completed. Staged exact candidate `48bae75219a586f2d3a91b530dadbfeadcb9eb2a` with corrected truthful classifier (bot.py/rd_live_adoption.py control relevant): full suite 2908 PASS, 3 SKIP, 0 FAIL; node104 1354-file verified stage + Python 3.11 venv, D138 candidate identity `7518279bb7ccbba4d853e589b2029c80d87264672f96dc4d84eff46d2129bf37`, installed preimage `a3158770fc104a61a7fb54506a972ddc8f6b9cc75eca1a92f7675ec044162dee`. Crucially, before D145 prepare latest physical R18 **not OFF**, latest SQLite **16.60V/3.07A/50.98W**, D061 observer is `completed` (no active automatic finish). Official D145 prepare refused `fresh D091 observation failed`. NO execute, NO restart, NO installed change; production remains `f872758`, D162 COMMITTED, PID 202373 NRestarts0. For install first obtain operator physical OFF and fresh independent OFF proof, retry prepare. Do not bypass D145 OFF requirement. Main D150 operations runbook records exact hashes and staging.

### D166 — PRODUCTION COMMITTED 2026-11-04
After operator Output OFF, HA+ESP Native independently OFF 0V/0A, no active session, unarmed lease. D145 prepare PASS; one execute to versioned slot d166 succeeded COMMITTED. Installed SHA `48bae75219a586f2d3a91b530dadbfeadcb9eb2a`, D166 transaction `1b40dd2f28ed4a48b2334250dad43f12`; historical D090/D144/D162 untouched. New service active PID 204216 NRestarts0; Telegram polling started. Independent POST_START D150 OFF both sources PASS; SQLite quick_check=ok, 9 tables and rolling sensor history preserved, user_recipes directory intact, hands_off. Candidate full suite 2908 PASS, 0 FAIL. New live-Mix panel and /start fixes installed, but actual phone Telegram UI not yet user-accepted. Details: D150 operations runbook.

### D167 — handled /start edited old panel off-screen, not new message
Real Telegram screenshot and read-only node104 journal: D061 takeover `rd_live_mix_start_delta_off` handled, two `/start` updates handled (2.3s/2.2s), but user saw no new bottom-of-chat panel. Cause: D165's dashboard builder reused/edit-in-place the previously tracked graph or dashboard message, which Telegram keeps at its original chat position. Source fix D167 explicitly publishes new photo+live panel at bottom on takeover and active /start; only afterward retires old message, with text fallback and no old-message deletion if both sends fail. Focused 14 PASS. Installed D166 remains in service; live observer active, NO restart while high-voltage Mix. Full runbook details in D150 operations file.
D167 final regression 2911 PASS / 3 SKIP / 0 FAIL, 1674 subtests PASS; installed D166 not yet changed because Mix observer active.

D167 immutable release staged and checksum-verified on node104: source `532dcc5dba6558d08e525ba158f0d7511891f452`, 1355 source files, isolated Python 3.11 venv pip check PASS, D138 candidate identity `e7472ea31d4dbd78c0a5ffcc2bca4f20066bf6600470cd7caf4626bb74049542`, D137 preimage `9fd5a4aa445dd626bc6b8d6c105cfc6273252b8f0f344a834f40627a4aaf4347`. Pinned profile and entrypoint staged under D167 slot, extracted-tree tests 14 PASS. **Not installed**: D061 current Mix active with new finish_hold_started_at_s=1793762901.4017224, latest U/I 16.47V/3.06A. Preserve automatic 2h-then-OFF ownership; no restart, execute or bypass of strict physical OFF gate. Once OFF, perform fresh D145 prepare, then single successor execute. See D150 runbook.

### D168 — missing Mix terminal report root cause
Live D061 Mix `delta_then_off` for Leoch_72Ah started 03:10:32 UTC; Delta+2h hold started 03:28:21 UTC, expected end 05:28:21 UTC. Observer switched to `completed` at 04:29:53 UTC with `Output became OFF externally`; SQLite ON 16.38V/3.06A at 04:29:33, OFF 13.84V/0A at 04:30:03, ~58m before planned hold end. ESPHome connection reset occurred 04:29:37 UTC but actual OFF actor not proven. Independent native/HA strict Output OFF PASS; SQLite later 12.98V/0A battery residual. Existing /logs charging_history.log contains no D061 event because observer's external-OFF branch returned after _persist without _notify or journal log. D168 source-only adds start/Delta/terminal entries to existing charging_history.log plus one explicit early external-OFF Telegram notification; distinct from verified Delta+2h OFF, no actuator changes. Old event NOT backfilled, installed release stays 48bae75 D166 COMMITTED; D167 staged separately. Full detail in D150 runbook.
D168 full source regression 2914 PASS / 3 SKIP / 0 FAIL, 1674 subtests PASS. No deployment, no fake historical log insertion.

### D169 — 600-second HA/ESP communication grace (source-only)
User requires survivability across short communication loss. Read firmware: HANDS_OFF releases managed lease, so a plain Wi-Fi disconnection should NOT cause 900s managed lease or stale-Modbus 20s OFF. Boot quarantine on **ESP reboot** is separate and can command OFF; HA history of 04:29:35Z shows sensors briefly unavailable and returning with lease_tripped/intrinsic_fault=off, but no definitive reboot or OFF actor attribution yet. Existing D061 had two bugs: HA read exception marked FAILED, and unknown switch state incorrectly marked COMPLETED. Source patch adds 600s monotonic grace for HA read failure/unknown or stale source, no physical command, resets Delta+hold after recovery to require new evidence; at timeout INTERRUPTED and warns; genuine OFF still immediate. Focused 11 PASS. Firmware 900s lease and boot safeguards unchanged; D169 NOT DEPLOYED. Main D150 runbook has full investigation.

D169 HA logbook for `switch.rd_6018_output` at event: 04:29:35.550Z unavailable, 04:29:35.948Z off; no actor/context in returned events. Other ESP sensors concurrently unavailable then off; no proven ESP reboot, user action or lease trip. D169 full 2920 PASS, 3 SKIP, 0 FAIL, 1674 subtests PASS. 600s observer grace is source-only, no production deploy, firmware lease 900s/boot quarantine unchanged.

### D170 — ROOT CAUSE ESP reboot, not brief network outage
HA Recorder `sensor.rd_6018_uptime`: previous boot date 2026-10-18T14:38:56Z; unavailable at 2026-11-04T04:29:35.55Z; NEW boot estimate 2026-11-04T04:28:48Z on reconnect. This proves a restart, though reset cause unknown and later uptime sync value was unstable. ESP `rd6018_safety_lease.yaml` on_boot when managed=false/autonomous=false sets boot_quarantine; its 5s interval can turn Output OFF. HANDS_OFF is deliberately non-autonomous, so ESP reboot likely produced this early physical OFF. HA logbook Output OFF 04:29:35.948Z; telemetry 0A by 04:30:03Z. D169 600s bot communications grace does not override firmware boot quarantine. Need separate safe bounded HANDS_OFF reboot continuation design; do NOT globally disable boot quarantine or alter 900s lease without physical proof. No flashing/restart/deployment. Details D150 ops runbook.

### D171 — explicit one-shot ESP reboot continuity, source-only
Added new ESPHome hands_off_reboot package and limited safety_lease on_boot branch: permission defaults false, operator-armed only with direct Output ON + fresh Modbus + no faults, consumed on first ESP reboot; 20s for direct RTU verification before ordinary boot quarantine resumes, while D169 allows 600s loss of Wi-Fi/API. No commands Output ON; keeps 900s managed lease, OVP/OCP and intrinsic 55C. D061 DELTA_THEN_OFF can opt in with env RD6018_HANDS_OFF_REBOOT_CONTINUITY=1 after verifying ESP button, armed sensor and boot timestamp; changed boot epoch resets prior Delta evidence, cancel attempts disarm. Default feature off. YAML syntax and focused suites PASS; ESPHome compiler not installed and source project still says 2.2 whereas actual device runs 2.3-ha-canonical. NOT compiled, NOT flashed, NOT physically accepted. Full details in D150 runbook.

### D172 — HA102 source and live ESP firmware verified, D171 not deployable as-is
18 October assistant uploaded 5 ESPHome 2.3 YAML sources to HA102 /homeassistant/esphome and compiled using builder ESPHome 2026.9.1; user physically flashed ESP and reported "я прошил 2.3". D172 direct HA102 read-only WinSCP SHA256 of all 5 files matches saved D111 2.3 zip lock byte-for-byte; HA root version 2.3-ha-canonical; no D171 package on HA. node104 pinned direct ESP Native shows running device 192.168.1.28, version 2.3-ha-canonical, compiled 2026-10-19 00:25:43 +1000, no D171 entities; Output ON, ~16.59V/3.07A, lease unarmed, autonomous=false. D171 WIP was incorrectly built over old local 2.2 root and is NOT deployable without rebasing on exact HA 2.3 source and re-locking source/build. Current 2.3 boot code indeed quarantines non-autonomous HANDS_OFF after ESP reboot and can send OFF every 5s, but 4 Nov exact physical OFF actor remains untraced. No HA/ESP mutation. Do not flash while Output ON. See D150 ops runbook.

### D175 — CC/CV hybrid Delta test profile, NO physical OFF authority
Source-only `hybrid_delta_trial.py` and editable `tools/hybrid_delta_trial_v1.json`, read-only `tools/replay_hybrid_delta_trial.py`. CC max(0.1V,0.5%Vmax) sustained filtered voltage fall, CV max(0.03A,30%Imin) sustained filtered current rise; 5m median, 15m trend +15m sustained, reset on gap/mode and candidates never eligible_to_stop. node104 real CC read-only SQLite replay 191 samples 10:03–11:40 UTC: zero candidates; final Delta~0.12V but persistence 610s<900s. CV synthetic candidate and spike rejection tested. Not wired into live observer or constructor UI yet; old D061 physical finish unchanged. See D150 runbook.

D175 full project suite: **2941 PASS, 3 SKIP, 5 warnings, 1674 subtests PASS, 0 FAIL**, log `/tmp/rd6018-d175-full.log`. Focused analyzer/replay/D061 suite 27 PASS. No production service restart, firmware flash, Output control, or test-triggered OFF.

## D180 — Unified charge-event journal (2026-11-05)
Source-only branch `feature/dryrun-virtual-devices`: new append-only `charge_event_journal` in existing `rd6018.db`, capturing paired telemetry, owner/mode/readback changes, retained trace calibration/metrics, execution-port post-results and observed HANDS_OFF session epochs. Detailed acceptance and remaining gaps: `docs/assistant/D180_UNIFIED_CHARGE_EVENT_JOURNAL_2026-11-05.md`. Focused tests: **80 PASS + 12 subtests PASS**. NOT deployed or published; origin/main ancestry mismatch remains. Do not clear the separate node104 historical D061 `off_pending` file manually. Next: durable pre-command intent/receipt correlation, live coverage/freshness monitoring, backup/archival plan, safe branch reconciliation.

## D185 — 2026-11-05
Node104 read-only investigation tied Nov 4 12:45:18 UTC D061 OFF_PENDING to Recorder Output OFF 12:45:22–23. Installed node104 source still has pre-D176 OFF-confirmation and observer-loop issues; physical command/ACK sender not definitively proven. Corrective reliability improvements applied and tested locally in the existing feature branch. Full account: `docs/assistant/D185_D061_OFF_ROOT_CAUSE_AND_RECOVERY_2026-11-05.md`. Focus: **88 PASS + 7 subtests PASS**. No live commands or node104 deployment. Preserve the existing D061 state file and dirty main checkout.

## D186 release-source acceptance (2026-11-05)
Exact code commit `8ebbab3c0dd7f58e71728379bb1885143326b47a` staged and verified in WSL through canonical `tools/node104_atomic_deploy.py` (`/tmp/rd6018-d186-source-candidates/release-8ebbab3c0dd7f58e71728379bb1885143326b47a-lev9ogmw`). Full unpacked-source suite **2980 PASS, 1677 subtests PASS, 10 SKIP, 0 FAIL/ERROR**, log `/tmp/rd6018-d186-complete-test.log`. SHA256 archive `914c4986f32becc03fd6818e6055ccb0f1fe5f579fdd229c24a68df97fd91700`; manifest `7b7623ddf8f868f1af068bcd79986e94b23ee14b1955c503e96011e72532592e`. Earlier `33a50e1` stage REJECTED (BOM architecture failures); all 14 BOM bytes removed in D186 with no behavioral changes. **No node104 install.** See D186 runbook. Next: refresh live install/physical evidence, D090 owner transaction, safe full-app deployment path, and postinstall journal verification. Keep existing pending D061 and original dirty main checkout unchanged.

### D186 node104 current read-only checkpoint
At node104 UTC 2026-11-04 16:58 service active PID 204216/NRestarts=0, fresh HA Output OFF/0V/0A, protection 0, battery ~12.91V, Modbus age ~3.4s; control file `rd_control_mode_v2.json` says `hands_off`, D061 remains `off_pending`. Existing D090_TRANSACTION phase remains `STARTED` source 930239c6..., deploy marker 58321a86...; no owner/lifecycle rewrite, no deploy. D186 source/test accepted offline only. Refer to D186 runbook for hash/test evidence and operational blockers.

## D187 — validated release lineage (2026-11-05)
Read-only: D144, D162, D166 all COMMITTED with exact installed identity, chained to unchanged historical D090 STARTED digest; latest D166 source SHA 48bae752. Live D166 venv inventory 10191/10191 exact; app 1415 expected source objects exact plus 104 Python cache-only extras. D090 historic STARTED without candidate_inventory should not be reconciled/rolled back just for cosmetic status. Next release can use the same D090-locked OwnerTransition with free successor slot, but legacy D145 entrypoint is SHA-pinned to old source. Linux slot-chain regression 17 PASS, 12 subtests. D186 source-only ACCEPTED; node104 unchanged. Details: docs/assistant/D187_RELEASE_LINEAGE_NODE104_2026-11-05.md.

## D188 — read-only D166 lineage audit (2026-11-05)
Created tools/d188_release_lineage_audit.py and tests. In-memory read-only production execution: D090 historical STARTED unchanged, D144/D162/D166 COMMITTED identities pass, D166 app 1415 expected objects exact plus 104 bytecode-cache objects; venv 10191 exact. Live inventory hashes app=5443bda628a040f1bb382700ca9fa33cc4b3c56af94f3f660edf159b567f1288, venv=538ce4cf227a7ca41164a99a563a6ac12faf4b69a36fb2219d569dda3f0200b4. Linux tests 47 PASS, 15 subtests. No node104 installation/commands, D061 state untouched; these hashes must be refreshed at cutover. Detailed runbook: docs/assistant/D188_RELEASE_LINEAGE_AUDIT_2026-11-05.md.

### D188 full-source release acceptance
Exact offline staged candidate 436d6a6c1816567f093d0da54f50d70f962fc1a1 passed full Linux suite 2989 PASS, 1680 subtests PASS, 10 SKIP, zero FAIL, log /tmp/rd6018-d188-complete-test.log. Source archive SHA256 a47fba595a166e62347d7ba00cad6b7629002c8d9f063d67695637951035eb7b; release manifest e50907e1645395fa2e796168f4a488f838d60b3a7498765f0ea37f5b645d1da7. Stage is HOME-PC WSL only, not node104. New docs commit does not retroactively change this candidate. GitHub publication remains blocked by invalid HOME-PC credentials; never claim remote main updated.

## D189 — D138 schema3 stage support, 2026-11-05
Existing D138 rejected canonical node104_atomic_deploy schema3 manifests; fixed in the original D138 preflight while preserving all safety/venv checks. New pristine real D188 source archive passes source validation and stops correctly on missing Python 3.11 venv. Previous pytest-modified stage correctly fails exact source file-set validation. Focused Linux 39 PASS, 5 subtests; new full exact-source release still required. node104 untouched. Detailed runbook D189_D138_STAGE_INTEROPERABILITY_2026-11-05.md.

### D189 full tested exact-source candidate
Immutable code SHA fe5b2a399c9d7ca4f45eb5eea21fdf9e1bc5de75 staged via canonical builder, source-only HOME-PC WSL path /tmp/rd6018-d189-candidates/release-fe5b2a399c9d7ca4f45eb5eea21fdf9e1bc5de75-zi4k9joa. Full Linux pytest in separate disposable copy 2992 PASS, 1680 subtests PASS, 10 SKIP, 0 FAIL, exit 0. source.tar hash 461d82d155133f530038d9e1b1e071aeaa128324822b7e11d8b7aff858b1b2e4; manifest hash 58d0a3c1655abf51d760c1c3642ff17fcfc21572f92b13dad7740d30c5b2a0a8. Actual stage pristine with no generated __pycache__. Python 3.11 target venv and fresh owner-bound physical preflight remain NOT DONE; no node104 deployment.

## D190 — observed D166 to D189 successor profile, 2026-11-05
Read-only D137 composite preimage 9fd5a4aa445dd626bc6b8d6c105cfc6273252b8f0f344a834f40627a4aaf4347 and separate app inventory 2f361582c6ed00b9f76d787eb4abde46f72a176750e2269a84650c31f0983061. No secret values read; service env hash 374d4b0decee7d04d0f4358bdcb30a58737c5edd2d3f743cc65d10e56dabc6b3; unit hash 74146a925d8c80a6a240f78877e76e060e674f6928f748db43891e7ff1b0e068. D190 draft profile pins installed D166 48bae752 to accepted D189 fe5b2a3, 54 Python-only paths, unchanged firmware and 900s lease; accepted by existing profile loader. Focused tests 53 PASS/12 subtests. Source-only; Python 3.11 target venv and fresh physical OFF proof not prepared, node104 untouched. See D190_D166_TO_D189_RELEASE_PROFILE_2026-11-05.md.

## D191 — read-only disk capacity projection (2026-11-05)
Node104 live Python 3.11.2 and installed pip check pass. Production / root disk 86 percent used; D140 actual installed app/venv allocations 12169216 + 275894272 bytes, observed free ~1122443264. Existing D140 requires 573276160 bytes before backup. Assuming two additional equivalent-size stage/candidate copies leaves only 546316288, projected shortfall 26959872 bytes, so production stage/transaction capacity is not yet established. /tmp contains ~2.1 GiB previous staging; historical rollback stores and durable records preserved. Existing D140 now includes advisory read-only project_successor_capacity; 28 PASS / 7 subtests targeted. No node104 writes or cleanup. Details docs/assistant/D191_PRESTAGE_CAPACITY_2026-11-05.md. GitHub remote publication remains blocked by HOME-PC auth.

### D191 full exact-source test and immutable stage
Code commit 4e7f65bd025f4857708cc2af7d4875655cd1c0b2, complete Linux suite in disposable source copy 2998 PASS/1680 subtests, 10 SKIP, 0 FAIL, exit 0. Source archive SHA256 2461f4392d6e997f6bd36d01adefdb0e49aba9e0513be5f0e5ec64012650cdaf; manifest SHA256 7112e65f38855bf288cfc325838611688ddbe7656531a072b94f30a0e660e158; clean STAGED_OK source-only candidate on HOME-PC WSL. D190 pinned profile remains for older fe5b2a3 target and must be regenerated for any later deployment of 4e7f65b. Node104 untouched; capacity projection is below D140 policy. See D191 runbook.

## D192 - APT archive cleanup with D140 margin recheck
Verified no apt/dpkg/transaction running, then host-pinned SSH executed only sudo -n apt-get clean, exit 0. APT archive cache 113376348 -> 16384 bytes; root free 1122443264 -> 1317892096; service remains active PID 204216, no restart. Read-only existing D140 allocation: app 12169216 bytes, venv 275894272, required free at backup 573276160; assuming equivalent-size stage and candidate, projected margin is **+168488960 bytes** (previously -26959872). Estimate only: new 3.11 venv and real final D140 remain prerequisites. No old /tmp stages, rollback snapshots, SQLite or charge-history cleanup; D061 OFF_PENDING and D090 unchanged. Details: docs/assistant/D192_APT_CACHE_CLEAN_D140_SPACE_2026-11-05.md.

## D193 — actual isolated Python 3.11 staging and D138/D142 on node104 (2026-11-05)
Installed release D166 unchanged. New D193 D166->D191 profile draft validated by existing D124 loader (60 changed paths, no firmware). Verified D191 source SHA 4e7f65bd025f4857708cc2af7d4875655cd1c0b2, source archive SHA256 2461f4392d6e997f6bd36d01adefdb0e49aba9e0513be5f0e5ec64012650cdaf, source manifest 7112e65f38855bf288cfc325838611688ddbe7656531a072b94f30a0e660e158. Uploaded and verified 1396 source files only inside /tmp/rd6018_stage_d193_4e7f65bd025f4857708cc2af7d4875655cd1c0b2. Built isolated Python 3.11 venv and installed requirements, pip check PASS. Real node104 D138 SOURCE_AND_VENV_PREPARED_NOT_ACTIVATED candidate identity 385660efa94ccd94f4733fb197bb6ddea3b72c281103a55b795b5e8d0a704391, D137 preimage 9fd5a4aa445dd626bc6b8d6c105cfc6273252b8f0f344a834f40627a4aaf4347. D142 PASS_AT_OBSERVATION_ONLY fresh D091 OFF and D140 capacity PASS: 1016221696 free vs 573276160 required, activation_authorized FALSE. On target Python 3.11, 48 focused unittest PASS (22 journal, 11 D061, 8 D138, 7 D140); corrected initial /tmp/tools import shadow by running cwd /, with no source changes. Repeated D138 still PASS. No service stop, actual candidate copy, owner transaction or Output actuation; D061/D090/rollback/state preserved. See docs/assistant/D193_NODE104_STAGED_PY311_D138_D142_2026-11-05.md. Existing GitHub remote auth issue unresolved.

## D194 — owner-locked successor preparation, 2026-11-05
Created exact D191 pinned entrypoint in tools/node104_d194_successor_entrypoint.py using original D090 owner, D144 transition and unused d194 slot, not a new orchestrator. New/related Linux tests 33 PASS/12 subtests. Node104 stage auxiliary CLI and exact D193 profile, unchanged verified source tree. Actual D090-locked prepare-only PASS: PID 204216, D137 preimage 9fd5a4aa..., D138 identity 385660ef..., fresh D091 OFF, D140 capacity PASS, activation_authorized false. No actual transaction/service stop, no output command, no D090/D061/history rewrite. See docs/assistant/D194_SUCCESSOR_OWNER_PREPARE_2026-11-05.md. Do not reuse transient prepare proof for activation.

## D195 — D194 production cutover COMMITTED, postdeploy PASS
Via the original D090 lock/D144 successor, source D191 4e7f65bd025f4857708cc2af7d4875655cd1c0b2 installed in d194, process exit 0, transaction bf470eceffef4ee4b8419bdc704071c1 COMMITTED and installed identity matches. Service active PID 209663, no restarts, one Telegram polling bot, Python 3.11/pip check pass; HA physical Output OFF/0V/0A, protection 0, Modbus fresh, mode hands_off. D061 moved from off_pending to completed/Output verified OFF during normal startup reconciliation, not manual intervention. sensor_history 81543, recovery_trace_points 7356 preserved; unified charge_event_journal progresses 5 -> 7 -> 10. Installed app 1457 expected exact (+13 cache extras), venv 10191 exact; d194-backup predecessor app/venv exact; old D090 SHA unchanged. Free root 427835392 bytes; retain rollback evidence and D193 stage. Details: docs/assistant/D195_D194_PRODUCTION_POSTDEPLOY_2026-11-05.md. Local feature Git branch not published to remote due prior auth failure.

## D196 - startup recovery unified journal coverage
Pinned node104 read-only: active D191 / D194 COMMITTED, PID 209663, hands_off, D061 completed. Unified journal 36 rows all telemetry_sample; sensor_history 81574, recovery_trace_points 7356, immutable UPDATE/DELETE triggers intact, disk free 427835392 bytes. Source-only D196 adds best-effort lifecycle/startup_recovery/managed_startup_recovery_outcome for success and block paths with no changes to safety ownership. Linux focused tests 45 PASS, 6 subtests. Not deployed; no historical synthetic events. See docs/assistant/D196_UNIFIED_JOURNAL_STARTUP_RECOVERY_2026-11-05.md.

### D196 Linux profile reproducibility correction
Initial 794d5a2 full Linux suite 3004 pass and five D194 profile-digest failures. Git text=auto normalized D193 profile CRLF to LF, changing SHA256 from historical deployed 4d103125... to ddfba426.... Added .gitattributes -text for this one immutable D193 profile, preserving exact 4392-byte deployed profile and the existing strict D194 hash verification. Focused Linux regressions 41 pass/6 subtests; full exact-source rerun pending. No node104 action.

### D196 exact offline release acceptance
Corrected source commit 60b395df2938052aaa0f677d7646d6382f6acc67, clean Linux clone with exact deployed D193 CRLF SHA 4d103125..., stage path /tmp/rd6018-d196-final-stage/release-60b395df2938052aaa0f677d7646d6382f6acc67-32wxl7g_, archive sha256 e90c80a5732d702dc23ff07945398be9464a6b20669474df21bd1278e3ab244f, manifest sha256 fef95711b20d0e1e169279d08cde9bf45c57fa34578237696d5ce988eec3b5fc, STAGED_OK. Full Linux suite on disposable copy 3009 PASS, 1680 subtests PASS, 10 SKIP, 0 FAIL, exit 0, 147.54 s. D196 not deployed: node104 still active D194-installed D191. See D196 runbook.

## D197 — stage reclaim and D124 control classification (2026-11-05)
Node104 D194 remains COMMITTED, D191 active PID 209663, hands_off. Removed only three unreferenced retired /tmp stages (532dcc5d, 5c763312, daa6bff2) after ledger/process checks, reclaiming 874389504 bytes: free 427757568 -> 1302147072. D193 staging, d194-backup, service, SQLite, charge history and firmware untouched. Fresh D137 predecessor composite fa4ce93607a1628d30afbcf7425a05b76820b2f57fc5e6d97295bfd6e5872047. Fixed existing D124 classifier to include runtime/startup_recovery.py and node104_d* successor tools as control code; targeted Linux 32 PASS. Requires new exact source/tested candidate before later deployment. See docs/assistant/D197_STAGE_RECLAIM_RELEASE_ADMISSION_2026-11-05.md.

## D198 — successor profile for D197 source
Exact source code commit 2699cdac2dd4894d5432ed055f4bc879094b905f staged in clean WSL, full Linux suite 3010 PASS/1680 subtests, 10 SKIP, 0 FAIL. Source archive SHA256 b8166e92042e8f206d8f69d94bcaef40c94622f514fd723eac9ad8ea1ffa3dda; manifest f6cd85b99e8c2d660b8e91c25346b46da4c2cf38f986210b218282a4f08f71a6. D198 draft profile pins current D194-installed D191 to exact D197 source, 17 truthful changed paths, mode python_control_change, observed D137 fa4ce93607a1628d30afbcf7425a05b76820b2f57fc5e6d97295bfd6e5872047, unchanged firmware/lease. D124 profile and classifier tests 25 PASS. Node104 target not yet staged/deployed; current D194 remains active, D193 stage and rollback retained. See docs/assistant/D198_D194_TO_D197_PROFILE_2026-11-05.md.

## D199 production / D200 retention correction
D199 owner-locked D197 source 2699cdac2dd4894d5432ed055f4bc879094b905f deployed, transaction 9692d57c00ed4a89889eeb3c00848dca COMMITTED; new PID 210586, no restarts, single polling bot, HA Output OFF 0V/0A, hands_off. Installed app 1466 exact and venv 10191 exact, d199-backup exact. Unified journal observed 222 rows including genuine startup_recovery lifecycle completion at seq 219. Free root ~403677184 bytes; keep backups and stage. Found legacy cleanup_old_records still deletes sensor_history/charge_log older than 30 days and charge_sessions beyond last 100; D200 source disables these DELETE statements to preserve full historical charge evidence. Focused Linux 39 PASS/6 subtests; D200 NOT YET DEPLOYED. See docs/assistant/D199_PRODUCTION_D197_CUTOVER_2026-11-05.md and D200_LEGACY_HISTORY_RETENTION_2026-11-05.md.

## D200 full exact-source offline acceptance
Exact source edc3ff84e0bdafcd3a6f9becd0bd9da7a33729db, source archive 0fd09eebcc023dec59a43422e688ad988cf40c627d17c2d0e3109c9b8550539c, manifest 7a07f93b97fd2369a8c6b08c28790cc76f0bc6e00e87cb5ee4836d09f78dd663. Full Linux suite in throwaway copy 3021 PASS, 1680 subtests PASS, 10 SKIP, zero FAIL, process exit 0, log /tmp/rd6018-d200-full-test.log. No production D200 deployment; node104 still runs D199-installed D197 and currently retains the older cleanup implementation until another owner-bound release.

## D201 — D200 retention fix installed and production accepted
Existing D090/D144 owner executed D199->D200 successor in free d201 slot, COMMITTED transaction da5dffe260904094afb9222da54fdfe5. Source edc3ff84e0bdafcd3a6f9becd0bd9da7a33729db installed, candidate identity 6b117d19dad21b09a68284fe2e1c964146456461f6e15c8b808354461ab7d0c6; profile SHA 23c0ecaff35863838fbea29bb5b5aed92c79e3cfd18bc793bb9b0bc9ee449458. Preflight D138 1412 files, D142 independent Output OFF and D140 capacity PASS; auxiliary controller D201 tests 24 PASS. New PID 211236, no restarts, one Telegram bot, HA OFF/0V/0A, hands_off. Installed app 1473 exact, venv 10191 exact; d201-backup app/venv parity PASS, D090 unchanged. New runtime confirms Database cleanup skipped: charging history retention is unlimited. SQLite sensor_history 81570, recovery_trace_points 7356, unified journal 253 (2 lifecycle recovery events). Previous destructive retention may have purged older records; no synthetic restoration. Root free ~389570560 bytes; preserve backups and stage. See docs/assistant/D201_PRODUCTION_HISTORY_RETENTION_2026-11-05.md.

## D202 — disable automatic text charging history loss
Pinned node104 read-only D201 COMMITTED, active PID 211236, hands_off; unified journal 269 rows (267 telemetry, 2 startup lifecycle); legacy sensor_history 81586, root free ~389464064 bytes. Found remaining destructive charging_log.py trim (30 days) and archive limit (keep 10) despite D201 disabling SQLite cleanup. D202 source preserves all text history during legacy trim and every size-rotated archive, prevents same-second archive-name collision. Focused Linux charging log/unified journal/stage-history 33 PASS/6 subtests. Not yet deployed; no node104 writes or retroactive synthetic evidence. Runbook: docs/assistant/D202_CHARGING_HISTORY_TEXT_RETENTION_2026-11-05.md.

### D202 full source-only Linux acceptance
Exact code SHA 9242ac228f3074bb3e24d9f5736e7e47d972a06c, archive SHA256 735fcb5f6b0de817625ea05d6db3d820c5bc663460eb2e408b5e845ee1b944b6, manifest SHA256 1c1ab8c73cee3fce41b6cd39fc63ff900d577933ec70f1799de50cad9cf42db8. Existing canonical builder; STAGED_OK and pristine tree in /tmp/rd6018-d202-stage/release-9242ac228f3074bb3e24d9f5736e7e47d972a06c-0nqf_ne7. Full isolated Linux 3031 PASS/1680 subtests, 10 SKIP, 5 WARNINGS, exit 0, 148.56s, log /tmp/rd6018-d202-full-test.log. NOT YET DEPLOYED: production remains D201. No new physical operation or charge-state mutation.

## D203 — D202 installed; text charging history retained
User-authorized D203 source 9242ac228f3074bb3e24d9f5736e7e47d972a06c deployed via original D090/D144 locked owner. D203 COMMITTED transaction 3d54eb2b9dc24bb3824b892b32bdb5d2, candidate 323ac9ba042426e3544ec5bd780c8a303a1f779c9e1ce64909104a226b5b4c94, durable d203-backup. Real D138 verified 1417 files, D142 fresh OFF/D140 PASS; targeted successor tests 28 PASS/7 subtests. New service PID 211939 active, 0 restarts, single polling bot, hands_off; HA physical OFF/0V/0A. Installed app 1478/1478, venv 10191/10191 exact and backup exact. SQLite sensor_history 82010, charge_event_journal 694 (3 startup lifecycle). Installed charging_log.py disables automatic trimming/deletion and preserves rotated archives. Free root 393420800 bytes; rollback retained. See docs/assistant/D203_PRODUCTION_TEXT_HISTORY_RETENTION_2026-11-05.md. Remote GitHub still unsynced.

## D204 — START panel bottom, Imin indicator semantics, 30-minute read-only trends
User reported complete panel left above 3 Telegram messages after charge START and green-check Imin when CV current was below ~0.2A. Code confirms ensure_last refreshed existing Telegram message in place (Telegram cannot reorder edited messages), and Imin check was shown as soon as any valid positive CV minimum was observed, not as actual stage completion or an absolute 0.2A threshold. Fixed START terminal callbacks to force fresh bottom dashboard via existing builder fresh_message contract; non-START terminal refresh unchanged. Changed Imin and CC Vmax display to neutral observed extrema, never green finish icons; no physical/program threshold changes. Added bounded read-only SQLite charge_watch_snapshot tool with freshness and trend summaries. Targeted Linux UI tests 66 PASS/70 subtests, additional wider navigation regression 43 PASS/70 subtests. node104 live charge not altered; current UI code is source-only until safe D090-owner deployment. Earlier live state was pb_managed/Output ON 14.83V,1.04A, protection 0, fresh Modbus; detailed follow-up live read blocked by tool security. See docs/assistant/D204_START_PANEL_MINIMUM_AND_WATCH_2026-11-05.md.

### D204 exact offline release acceptance
Tested code SHA babee0981ca0fbd588440eb1796c3216d46fe437. Source-only stage /tmp/rd6018-d204-stage/release-babee0981ca0fbd588440eb1796c3216d46fe437-tqy2lwcq (HOME-PC WSL), source.tar SHA256 9692e260c977d1f289f3b32bbee18e795cd9e868c83710ce0064da30252d561c, manifest SHA256 38aaa76642765a44e6db0b0f98a14ad7ae7e20c1d84a45b8bbc27102006ae59c. Full Linux pytest on disposable source copy 3049 PASS/1680 subtests, 10 SKIP, 0 FAIL, exit 0, original stage pristine. NOT deployed: node104 currently charging with D203 code in pb_managed. No physical Output or service action.

## D206 read-only damaged EFB65 charge observation
D203 active PID 211939, zero restarts, pb_managed. Latest observed HA Output ON 14.83V/0.27A, battery 14.83V, protection/regulation 0, Modbus fresh. Main Charge started ~13:13 local; current declined 1.86A to 0.27A by ~13:48, external temp 23-24C. MAIN Guard automatically reduced current limit/OCP to 1.28A at 13:44:58. SQLite unified journal 798 measurement, 68 trace and 73 paired command/receipt events, zero unmatched or error outcomes among checked fields. Disk 97% used (~295 MiB free). No charger control or setpoint changes. Details in docs/assistant/D206_CHARGE_MONITOR_READONLY_2026-11-05.md.

## D207 — active-charge-safe disk reclaim (2026-11-05)
While pb_managed was charging, node104 active service PID 211939, zero restarts. Read-only inventory identified superseded D201 staging. After confirming it was not referenced in transaction/identity ledgers or process cmdline/cwd/exe/fd, and current D203 stage and d203/d201 backups were present, removed only /tmp/rd6018_stage_d201_edc3ff84e0bdafcd3a6f9becd0bd9da7a33729db. Free space 308166656 -> 610004992 bytes (+301838336); follow-up df 609992704 bytes, filesystem 93% used instead of 97%. D203 stage/rollback intact, active service unchanged, charge mode pb_managed, SQLite/history untouched. APT cleanup skipped because unattended-upgr was active. Details docs/assistant/D207_SAFE_DISK_RECLAIM_ACTIVE_CHARGE_2026-11-05.md. No further release or charge actuation.

## D208 — live charge automatically stopped by MAIN Guard OCP ACK mismatch
User requested read-only monitoring only. At ~04:14 UTC (14:14 bot local) D203 MAIN Guard attempted Iset 1.25 A / OCP 1.35 A while measured current ~0.25 A. Independent Native OCP readback was 1.38 A, mismatch +0.03 A exceeds strict 0.02 A tolerance; postflight_guard_ack_rejected:OCP_readback_mismatch. Software issued and independently verified OFF, then durable D084 quarantine blocked automatic restart/tick. HA subsequent OFF/0V/0A, battery 13.54 V, protection 0, fresh Modbus; subsequent OCP readback became 1.35 A, but cause of initial transient is not established and no clearance authorized. Latest SQLite sensor sample 04:18:53Z 13.51 V/0 A/24C, 8 of 12 latest samples with zero current. Unified journal intent/receipt seq 1213-1217 and observed output/session close seq 1220-1221; max seq 1246. Service remains active PID 211939, 0 restarts, mode remains pb_managed but physical charge OFF, free disk ~609832960 bytes. No Output, setpoint, mode, rollback, firmware, service restart, or SQLite writes made. Detailed docs/assistant/D208_CHARGE_GUARD_CONTAINMENT_READONLY_2026-11-05.md.

## D209 - MAIN Guard OCP callback timing, Telegram D084 alert and truthful UI
D208 verified OFF after automatic Iset1.25/OCP1.35 write with Native OCP1.38, delta0.03 > 0.02 tolerance, older Native callback age ~5.8s against prior 5s convergence, later fresh OCP1.35. Delayed callback strongly suggested but not conclusively proven. Confirmed source defects: MAIN Guard failure only logged in systemd, no Telegram notice; HMI prioritized saved AUTO MAIN session rather than durable D084 quarantine. Sent one real overdue Telegram emergency message through authorized bot after independent HA OFF/0V/0A and persistent D084 checks; Telegram send_message succeeded. D209 source-only patch: 18s bounded postwrite convergence with independently advanced Iset/OCP Native callback stamps (same strict readback and physical OFF gates), critical Telegram plus fault journal on guard failure, D084 FAULT/CONTAINMENT UI with no active charging controls. Targeted Linux 161 PASS and 88 subtests. NOT deployed: current D137 preimage blocks on live D084; do not clear or bypass. Details D209_MAIN_GUARD_OCP_ALERT_AND_HMI_2026-11-05.md.

### D209 source acceptance, not installed
Exact D209 source SHA 601f119bbcfc0e431fa3667b71d241c42f2c1239. Canonical source archive SHA256 6e505a850ee0607e3df8488d070d6ef04c1ddd33aeb8b475b1db0c0c8099b81d, manifest SHA256 dd485dc3333f6ee47a6aa6807145812c0b75e05368cb071ee2057d0735889c6c, STAGED_OK on HOME-PC WSL. Complete Linux suite 3058 PASS, 1680 subtests PASS, 10 SKIP, 0 FAIL, exit 0; log /tmp/rd6018-d209-full-test.log. Code changes are not on node104 while D084 quarantine prevents legitimate D137 preimage acceptance. One manual overdue Telegram incident notice was delivered and independently OFF-verified without restarting charge. See docs/assistant/D209_MAIN_GUARD_OCP_ALERT_AND_HMI_2026-11-05.md.

## D210 — operator D084 retirement, exact D209 stage, owner prepare blocked
User requested install. Existing private Telegram recovery_clear workflow was completed by operator: durable quarantine schema2 retired/false; charge_session retired and verified-OFF ID matches, D137 preimage PASS 923ad3e12043d2d407d1a30dad53e414a17e2d9779c863a80718849cce481586. Removed only byte/mode-identical d144/d162/d166 old-venv duplicates after matching saved committed backups and no live process refs; backups/SQLite/D203 stage retained. Freed 837758976 bytes, available 1447219200, service PID 211939 unchanged. Exact D209 source 601f119 staged in isolated node104 /tmp/rd6018_stage_d210_601f119bbcfc0e431fa3667b71d241c42f2c1239; 1430 files verified, Python3.11 venv/pip check PASS. Real D138 candidate identity 5897eb5a56e23aae7877fab6d48a013af314564b0bcbd8c137e55d115f513f3a; D142 PASS_AT_OBSERVATION_ONLY, fresh D091 OFF and D140 capacity PASS (1145139200 free vs 573251584 required). D210 successor profile SHA 04fad46c818001b1b49b229bb3cf63d4765f0f54abde2d096bb2b26fac6e3d3c, 26 changed paths. D210 exact owner helper/tests 60 PASS/17 subtests. Attempted owner-prepare auxiliary upload was blocked by the tool safety guard before execution. D210 NOT DEPLOYED; no rollback/service restart or charge action. Detailed runbook docs/assistant/D210_D209_STAGING_OWNER_BLOCKED_2026-11-05.md.

## D211 — D210 COMMITTED, D209 production deployed
Fixed the HOME-PC invocation syntax, confirmed simple pwd and git commands work. Pinned-SSH D210 auxiliary upload succeeded; existing D090 owner prepare PASS, fresh D091 OFF and D140 capacity PASS; execute exit 0 D210 COMMITTED, transaction f3da1c26c84d49519775305770092598, d210-backup. Installed D209 source 601f119bbcfc0e431fa3667b71d241c42f2c1239. Independent postdeploy service active PID 213548, NRestarts 0, one Telegram polling process, no startup traceback; app 1491/1491 and venv 10191/10191 bytes/modes exact; predecessor backup parity PASS and historical D090 SHA unchanged. D084 previously retired legitimately via Telegram recovery_clear, no charge START after deployment. HA fresh Output OFF/0V/0A, battery ~13.07V, protection 0, Modbus ~1.49s; SQLite journal 1504 entries, sensor history 82286, traces 7472. Free root 556597248 bytes. Code corrections are installed, but no new MAIN Guard failure was induced to demonstrate Telegram alert live. Details docs/assistant/D211_D210_PRODUCTION_D209_ACCEPTANCE_2026-11-05.md.

## D212 — node104 old-release cleanup while EFB charge active (2026-11-05)
User explicitly instructed maximal removal of old releases even archived. Live D209 source 601f119 in D210 COMMITTED was preserved (bot PID 213548, zero restarts, charge Main Charge). All D144–D210 software backup, old-app/old-venv and candidate directories, historical D203/D210 staging, stale source copies under state, retired D090 app/venv and 31 old /tmp source/wheelhouse archives removed. Before removal, legacy frozen archive with state/.env and D090 historical state-only backup were securely transferred and SHA-verified on HOME-PC under private evidence directory, **not Git**. Free bytes **556441600 → 5605076992** (+5048635392 bytes, root 31% used). Current app, venv, charging database, user recipes, operational journals, .env, systemd, historical transaction identity JSON kept. No onsite old-release rollback remains; next deployment must create new backup from current app/venv or use HOME-PC source, not assume D210-backup exists. APT cache not purged while unattended-upgrades active; journal kept. HA at post-cleanup: Output ON 14.83V/0.24A, OCP 6.60A, protection 0, fresh Modbus, D084 retired. External temperature HA state timestamp stale (~2h); do not treat as fresh. Detailed docs/assistant/D212_NODE104_DISK_CLEANUP_2026-11-05.md.

## D213 — HOME-PC RD6018 cleanup
User requested cleanup of old local RD6018 artifacts. Deleted 1244 top-level RD6018/Dxxx temp files (380799639 bytes), 13 obsolete snapshot/staging folders (93376512 bytes), 20 obsolete wheelhouse/source archives and overlays from the private evidence location (339505152 bytes), and root pytest/Python caches. Properly removed four clean Git worktrees; preserved unique detached D144 HEAD and standalone audit clone in verified Git bundles before removing parent checkout. Two invalid orphan worktrees were tar-archived with complete readback before deleting directories. In WSL /tmp removed 46 **unreferenced** RD6018 scratch objects, freeing 695857152 bytes on WSL filesystem; active test processes and linked worktrees still referencing 52 objects were preserved, as was one test venv. E: free space increased from 140041814016 to at least 140909133824 bytes (~867 MB observed before final cache/script cleanup), excluding virtual WSL logical reclaim. Preserve original dirty main, active clean feature, dirty integration and its PR44 Git parent, private node104 snapshot archives and SSH pinned helper. No change to node104 or charging. Detailed docs/assistant/D213_HOMEPC_RD6018_HYGIENE_2026-11-05.md.
