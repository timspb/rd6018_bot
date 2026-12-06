> **CURRENT 2026-11-29:** node104 slot30 `be10e99f` COMMITTED, OFF-idle operational acceptance PASS, immediate slot29 rollback byte-verified. Mandatory closeout incomplete: node104 cleanup blocked by tool, obsolete backups/staging remain. P3/P8 physical and Telegram visual acceptance remain open. See final entry below.

> **CURRENT OWNER DECISION 2026-11-29:** main integration authorized independently of outstanding P3/P8 physical tests. Slot29 remains installed. Historical merge HOLD is superseded.

> **CURRENT 2026-11-29:** node104 slot29 `181be822` COMMITTED; slot28 rollback retained. Operational OFF-idle acceptance PASS. See `docs/acceptance/SLOT29_ACTIVATION_20261129.md`. Older slot28 records below are historical. P3/P8 energized physical acceptance remains open.

**УТОЧНЕНИЕ 29.11.2026 (последняя уборка):** ранее созданные архивы D144 22–26, старые staging, архив логов, дубли WIP 770 и соответствующий Git stash удалены по распоряжению владельца. Утверждения ниже о сохранности этих архивов относятся к промежуточному этапу и больше не актуальны. Slot28, rollback slot27, runtime state, документация и GitHub-ветка сохранены. На GitHub 121 branches before cleanup; superseded by the verified 13-ref audit (RD6018_GITHUB_BRANCH_CLEANUP_20261129.md).

> **АКТУАЛЬНО 29.11.2026:** node104 D144 slot28 `ed0317a4`, ограниченный физический MAIN 1 А → независимый OFF принят, обычный бот работает. HOME-PC и node104 очищены с архивированием; локальный исходный checkout чистый, опубликованная GitHub feature-ветка `feat/rd6018-slot28-physical-acceptance-20261129`. Подробности: `RD6018_SLOT28_ACCEPTANCE_AND_CLEANUP_20261129.md`. Исторические HOLD ниже не описывают текущий installed slot28; оставшиеся P3/P8 и MIX по-прежнему открыты.

<!-- RD6018-MODULARIZATION-RUNBOOK-MANDATORY v1 -->
> **!!! ВЕДЕНИЕ РАНБУКА ОБЯЗАТЕЛЬНО. БЕЗ ОБНОВЛЕНИЯ РАНБУКА ЭТАП НЕ ЗАКРЫТ !!!**
> **!!! ГЛАВНАЯ ЦЕЛЬ — ПОЛНАЯ ДЕКОМПОЗИЦИЯ И ПОЛНАЯ МОДУЛЬНОСТЬ RD6018 !!!**
> Обязательный новый канон: docs/RD6018_MODULARIZATION_HANDOFF_CANON.md. Открыть его в начале каждого следующего чата, затем AGENTS.md, docs/RD6018_MODULARIZATION_MASTER_PLAN_2026-11-12.md, docs/V3_PROJECT_RUNBOOK.md и последнюю запись docs/assistant/RD6018_CURRENT_CHECKPOINT.md.
> После КАЖДОГО фактического этапа обновлять docs/V3_PROJECT_RUNBOOK.md + docs/assistant/RD6018_CURRENT_CHECKPOINT.md; архитектурные решения и чеклист — также мастер-план и handoff canon. Регистрировать owner, diff/HEAD, проверенные тесты, R7.2 execution и ACK, риски, HOLD, следующий исполнимый этап. Обязательность ведения ранбука передавать в каждый новый чат.
> ChatGPT — архитектор и независимый приёмщик. Codex CLI GPT-6 Luna (не более 2) — только руки через свой R7.2 route. Запустив Codex, не ждать в чате: R7.2 completion hook разбудит; на новом ходе принять результат и продолжить. node104 production не трогать до полного релизного допуска. После завершения модульности RD6018 — отдельно исследовать BW600 и интегрировать его модулями.

# !!! RD6018 PRIMARY OBJECTIVE — ПОЛНАЯ ДЕКОМПОЗИЦИЯ И МОДУЛЬНОСТЬ !!!
> **УТВЕРЖДЕНО 2026-11-12: ГЛАВНАЯ ЗАДАЧА ПРОЕКТА — ПОЛНАЯ ДЕКОМПОЗИЦИЯ / ПОЛНАЯ МОДУЛЬНОСТЬ.**
> **ВСЕ ЧАСТНЫЕ РЕЛИЗЫ/OVP-OCP ИСПРАВЛЕНИЯ ПОДЧИНЕНЫ ЭТОЙ ЗАДАЧЕ.**
> **ChatGPT = ЕДИНСТВЕННЫЙ АРХИТЕКТОР И ПРИЁМЩИК. Codex CLI GPT-6 Luna = ТОЛЬКО РУКИ, ДО 2 ПАРАЛЛЕЛЬНО ЧЕРЕЗ R7.2.**
> **НОВЫЙ ЧАТ ОБЯЗАН ЧИТАТЬ docs/RD6018_MODULARIZATION_MASTER_PLAN_2026-11-12.md, ЭТОТ РАНБУК, CURRENT_CHECKPOINT И ИНСПЕКТИРОВАТЬ СОБСТВЕННЫЙ R7.2 ROUTE.**
> **P0/P1 = CANON, BASELINE, ПОЛНЫЙ АУДИТ ГРАФА/ПРАВ ВЛАДЕНИЯ; P2–P9 = ПОЭТАПНАЯ КОНТРАКТНАЯ ДЕКОМПОЗИЦИЯ. НЕ ПЕРЕНОСИТЬ ФАЙЛЫ БЕЗ АРХИТЕКТУРНОГО РЕШЕНИЯ.**

# RD6018 — CURRENT CHECKPOINT (2026-11-11)

## 2026-11-25 — B927 AD004 historical source-root test alignment

B927 is the requested source-only continuation at `/tmp/rd6018-parallel-b394/B927-candidate`, branch `master`, code HEAD `aabfef1c65d61c6c20418f38bb720796472f6941`. Existing inherited dirty/untracked work was preserved; the only code path changed is `tests/test_architecture_owner_evidence_ad004.py`, with `docs/V3_PROJECT_RUNBOOK.md` and this checkpoint updated. All five AD004 assertions now explicitly analyze a temporary source tree materialized from baseline `3c692554074b27805419a9b0767133a1c8d78150` through B924's existing `materialize_source_preimage()` helper. Calls pass that root to `build_rows()`; 478-path and report/output assertions remain as before, and the assertion for source path existence checks the historical preimage. Current-source missing-path validation remains strict and is still covered by the B922 regression.

Local CPython 3.12 project venv with `.recipe-studio-local/b924-git-history/.git/objects` supplied through `GIT_ALTERNATE_OBJECT_DIRECTORIES`: AD004 **5/5 PASS**, historical-preimage module **3/3 PASS**, AD006/8/10/12/14 modules **26/26 PASS**. End-to-end `tools/architecture/prepare_historical_test_inputs.py` completed successfully: AD004 emitted 478 rows (82 review-required, 70 mixed), all downstream generators completed, and it printed `HISTORICAL_ARCHITECTURE_TEST_CORPUS=READY`. A first downstream cohort call without the alternate object source had two AD012 commit-availability errors; with the documented local object source, all 26 passed. Targeted `py_compile` and `git diff --check` passed. Both intentionally deleted `auto_strategy.py` and `diagnostic_controller.py` remain absent.

Canonical P0–P9 remains **93/103**, no checkbox advanced, and P8 remains **HOLD**. No production behavior change. Node104 HANDS_OFF/deployment and local/origin gap were not queried. No network, HA/ESP, hardware, deployment, service action, commit, push, or separate R7.2 execution/completion/ACK. Next: independent review of the bounded fixture and runbook evidence. The separate B922 report was not present in this candidate; prior B922 results and failure explanation were available in `reports/B924_WINDOWS_CANDIDATE_RECIPE.md` and the B924 runbook entry.

## 2026-11-25 — B928 exact native-Windows candidate preparation

B928 continues the accepted B927 working tree at `/tmp/rd6018-parallel-b394/B928-candidate`, branch `master`, code HEAD `aabfef1c65d61c6c20418f38bb720796472f6941`. No production behavior changed. Exact modified/untracked path inventory: `reports/B928_PATH_INVENTORY.txt` (172 entries). Native Windows assembly/runtime/full-CI steps and stdout/stderr/exit artifact inspection are specified in `reports/B928_WINDOWS_CANDIDATE_RECIPE.md`.

Linux CPython 3.12.3: B927 historical cohort **34/34 PASS**; B915 runner tests **5/5 PASS**; `py_compile` **90 changed/untracked Python files PASS**; `git diff --check` PASS. Historical commit `3c692554074b27805419a9b0767133a1c8d78150` is available through the prepared non-shallow local history clone `.recipe-studio-local/b924-git-history`, but not current candidate `.git` alone. The Windows recipe imports local canonical history and B928 candidate objects into a fresh local clone, then overlays the exact working tree; candidate-local CPython 3.12.10 is required, and the shared B905 runtime is not to be used or changed. No native Windows CI result exists yet.

Checklist remains **93/103**, P8 **HOLD**; no item advanced. Node104 HANDS_OFF/deployment status and local/origin gap were not queried. No network, HA/ESP, hardware, deployment, service action, commit, push, or separate R7.2 execution/completion/ACK. Next: controller runs the recipe on the exact local Windows candidate and returns the reviewed `B889_WINDOWS_STDOUT.txt`, `B889_WINDOWS_STDERR.txt`, and `B889_WINDOWS_EXIT.txt` artifacts.

## 2026-11-25 — B919 Windows acceptance/test portability consolidation

B919 is the requested B918-based copy at `/tmp/rd6018-parallel-b394/B919-candidate`; branch `master`, exact code HEAD `aabfef1c65d61c6c20418f38bb720796472f6941`. Existing dirty/untracked inherited work was preserved. B915's bounded Windows runner and focused runner tests are present. Preflight rejects foreign RD6018 interpreter, `sys.path`, and `_pth` contamination; requires local drive/candidate Git-root identity and historical commit `3c692554074b27805419a9b0767133a1c8d78150`; and runs the existing fixture preparer before UTF-8 CI. B917's UI test now asserts rejected START feedback in `start.message.answers` while retaining use of the captured composed route; the B861 dynamic app-attribute lookup was not restored. AD027's `FakeHass` supplies ordered current switch heartbeat timestamps, with explicit equal-heartbeat rejection. Production freshness/provenance is unchanged.

Linux CPython 3.12 project venv, inert fake environment: B918 four-module cohort plus equal-heartbeat case **57/57 PASS**; runner, route-isolation and production-start-route tests **30/30 PASS**; `git diff --check` PASS. The focused UI callback test was attempted with a 20-second timeout and stalled during aiogram handler matching before reaching its assertion; this test remains unverified on Linux. Exact Windows full acceptance command from candidate root: `.venv\Scripts\python.exe tools\run_b889_windows_acceptance.py`. Exact focused B918 Windows command is in the B919 runbook section above. Native Windows result is pending.

Canonical P0–P9 count remains **92/103**; P8 release/full-platform/physical acceptance remains **HOLD**. Node104 HANDS_OFF/deployment status and local/origin gap were not queried. No network, HA/ESP, hardware, service, deployment, commit, or push action. No separate R7.2 execution/completion/ACK. Next: execute and review the exact Windows acceptance run and its artifacts.

## 2026-11-25 — B918 Windows clock-resolution fake correction (test-only)

B918 continues the full B916 copy at `/tmp/rd6018-parallel-b394/B918-candidate`, branch `master`, source HEAD `aabfef1c65d61c6c20418f38bb720796472f6941`; inherited dirty/untracked work is preserved. Only four test files were changed: `tests/test_d087_recovery_clearance_integration.py`, `tests/test_external_temp_integrity.py`, `tests/test_modularization_physical_owner_serialization_ad027.py`, and `tests/test_operator_managed_stop.py`. Deterministic fake source timestamps and isolated clock mocks replace adjacent clock reads. Tests now explicitly show equal post-OFF callback timestamps fail strict acceptance while a later callback timestamp passes; external-temperature and managed-stop fakes use ordered timestamps within normal freshness bounds. Production and charging behavior are unchanged.

Linux CPython 3.12.3 project venv, inert Telegram token: all four parent modules passed **56/56**, covering the seven reported Windows failures plus the explicit equal-time regression. The system interpreter lacked dependencies and executed no tests; the existing project venv succeeded. `git diff --check` passed. Exact native Windows CPython 3.12.10 rerun command from this candidate:

```bat
set "TG_TOKEN=123456:ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghi"
.venv\Scripts\python.exe -m unittest tests.test_d087_recovery_clearance_integration tests.test_external_temp_integrity tests.test_modularization_physical_owner_serialization_ad027 tests.test_operator_managed_stop -v
```

Canonical P0–P9 remains **92/103**, with no checkbox change; P8 release/full-platform/physical acceptance remains **HOLD**. Node104 HANDS_OFF/deployment and local/origin gap were not queried. No network, HA/ESP, hardware, service, deployment, R7.2 execution/ACK, commit or push. Next: rerun the exact parent cohort on native Windows CPython 3.12.10 and independently review its output.

## 2026-11-25 — B916 native-Windows test-platform audit (source/test-only)

B916 is the accepted B914 continuation in `/tmp/rd6018-parallel-b394/B916-candidate`; branch `master`, exact code HEAD `aabfef1c65d61c6c20418f38bb720796472f6941`. Inherited dirty/untracked changes remain preserved. Canonical P0–P9 count remains **92/103**; no checklist item advanced for platform skips.

Fixed only test boundaries. Four D137 tests now use the existing `D137Tests.capture()` fake for `/proc/<pid>/cmdline`, avoiding real `/proc/1234/cmdline` access while retaining D137 behavior assertions. Linux CPython 3.12.3: **22/22 D137 tests PASS**. The two D063 sidecar test modules explicitly skip on Windows before import because `tools/voltage_relaxation_sidecar.py` is the node104/Linux observer with its established POSIX `fcntl.flock` contract and has no Windows implementation. AST ordering check, targeted `py_compile`, and scoped `git diff --check` passed. Linux execution of the sidecar async tests and the recorder-only module stalled in their first test and was interrupted; no pass is claimed for those modules.

The manual-observer historical `git show 3c692554074b27805419a9b0767133a1c8d78150:manual_mode.py` test was run and fails because the referenced object/path is absent from current Git history, also on Linux. It is not skipped; next prerequisite is restoring the relevant history in the candidate lineage and rerunning parity coverage.

Only test files and these status documents changed; no charging/runtime behavior changed. No network, node104, HA/ESP, physical action, deployment, service operation, commit, push, or destructive Git action. Node104 HANDS_OFF/deployment status and local/origin gap were not queried. No separate R7.2 execution or ACK. P8 full-platform, release, and physical acceptance remain **HOLD**. Next: resolve the manual-observer history prerequisite, then rerun relevant Linux tests and the authorized native-Windows collection cohort.


## 2026-11-25 — B896 P1/P9 registry and canonical checkbox reconciliation (source/evidence only)

B896 is a new candidate copied from the complete B892 worktree including Git metadata; B745 was only the launcher. Source HEAD is `aabfef1c65d61c6c20418f38bb720796472f6941`. The canonical execution-plan source was read directly from `/mnt/e/CODEX/rd6018_bot/docs/RD6018_MODULARIZATION_EXECUTION_PLAN_P0-P9_2026-11-17.md`; the 103 original checkbox identities and wording were restored. Original state is 83 checked / 20 unchecked. B874/B876 typed public-contract evidence is explicitly retained as accepted per owner instruction, so its exact P2 public DTO/Protocol/ports checkbox is checked: B896 totals **84 checked / 19 unchecked**. The plan's three P1 criteria and P9 registry criterion remain unchecked because current full dynamic/hidden-I/O/persistence/task ownership is not yet proven against all exact B892 deltas. No blanket owner or approval inferred.

B894's eight accepted non-AI paths and function-level `error_policy.py` split are carried into `B893_FINAL_OWNER_REGISTRY.csv` / `B893_EFFECT_REVIEW.csv`. The actual 27-row cross-tree path reconciliation is preserved. The B892 extraction's nine `integrations/ai/*.py` modules are reconciled: three existing AI rows are updated and six module rows added, for 517 registry rows total; all paths exist and Python sources parse. Optional AI formatting/context/history/trend/strategy snapshot/dialog/analysis implementation is assigned to Integrations with advisory-only scope. Shared Application read source/snapshot, Telemetry evidence and Telegram screen/callback/transport contracts remain separate. Compatibility modules are forwarding boundaries. `B896_B892_SOURCE_DELTA_OWNER_RECONCILIATION.csv` records exact top-level declarations and current bounded owner scopes for 32 changed production Python paths. It does not claim the older B893 effect scan is a complete B892 dynamic/hidden-IO review for non-AI paths; this is why P1/P9 remain open.

Focused fake/architecture cohort using `/home/home-pc/.venvs/pcp-test/bin/python` with inert `TG_TOKEN` and loopback fake HA: **31 PASS** (`test_ai_integration_isolation`, `test_ai_dialog_context`, `test_v3_ui_analysis_cutover`, `test_v3_modular_architecture_contract`, `test_phase6_1_architecture_guardrails`). Targeted `compileall` and `git diff --check` PASS. A first test invocation without `PYTHONPATH=tests` failed collection; the corrected invocation above passed. B892's prior bounded result was 104/104; its separate `test_production_entrypoint` was 18/19 with an unchanged status UI error. B736 is historical Linux regression evidence only; no current full-suite run or full regression PASS is claimed here.

Exact B896 path: `/tmp/rd6018-parallel-b394/B896-candidate`. No R7.2 execution/ACK, commit/push, network, physical action, HA/ESP/native read, node104 query/change, deployment or destructive Git action. Node state and local/origin gap not queried. P8 remains HOLD. Next: finish source-exact dynamic binding, hidden IO, persistence and background-task reconciliation for all changed B892 paths against current callers, then decide P1/P9 closure without changing department boundaries.


## 2026-11-12 — D123/D125/D153 and WIP-source-audit continuation (source-only HOLD)

After the latest Codex report, the controlling chat verified the source audit
change: current Git-checkout inventory ignores tracked files deliberately
removed in the uncommitted WIP, but strict release-manifest inventory still
rejects missing files. Linux **15/15** source-audit and D123 trace tests PASS;
Windows **14 PASS, 1 symlink privilege deselected**.

The D153 obsolete zero-OVP/OCP programming tests were replaced with positive
regressions asserting that RuntimeSafetyGuard, HassClient and ExecutionPort
have no retired OVP/OCP setter interfaces/calls; direct hardware OVP/OCP
writes remain forbidden. Recovery policy parity tests no longer pass
OVP/OCP-trigger booleans that no longer exist in its dataclass, while
independent input-voltage and cold-start deny rules remain. Combined D153
and link recovery tests: **6 PASS, 6 subtests PASS** on Windows.

The obsolete D123 application execution test kwargs were removed while
preserving controller commit-after-verified-ON, verified-OFF on commit
failure, and V/I recipe ceiling assertions: **8 PASS**. D125 cold-start
tests were migrated to the V/I-only recovery authorization signature:
**3 PASS**, with automatic re-enable still denied after cold start.

With 23 Unix/permissions-only test modules excluded and explicitly
individual Windows symlink tests deselected, the broad Windows run passed
**484 tests plus 96 subtests** before a further permission-only failure in
`tests/test_d133_live_byte_baseline.py::LiveBaselineTests::test_invalid_symlink_rejected`
(WinError 1314, lacks symlink privilege). This is not an OVP/OCP regression;
the symlink safety test must remain mandatory for Linux.

The full 2,898-test cross-platform acceptance and remaining test-contract
cleanup are not yet complete. Source-only **HOLD**. About 155 tracked files
are modified/deleted in WIP; Git HEAD and index have not been intentionally
changed. No node104/ESP/HA access, physical action, deployment, service
restart, commit or push. Do not interpret historical source/test tokens as
active software OVP/OCP controls.

## 2026-11-12 — WIP checkout source inventory repair (source-only HOLD)

Continued the existing OVP/OCP-removal WIP at source HEAD
`3c692554074b27805419a9b0767133a1c8d78150`; preserved the working tree and
the three intentional deletions (`application/recipe_restart_limits.py`,
`protection_utils.py`, `runtime/charge/strategy/post_mix.py`). No index
operation, commit, push, deployment, restart, node104/ESP/HA access, or
physical test occurred in this stage. The user's last deployment/node status
is unchanged by this work; it was not independently rechecked.

`tests/source_audit_inventory.py` used `git ls-files`, which includes an
unstaged deleted tracked path. Checkout audit now skips absent tracked files
after path/symlink validation; verified release-manifest trees remain strict
and still reject missing manifest files. Added a mocked checkout-deletion
regression; the existing missing-manifest-file regression continues to cover
strict release behavior.

**Evidence:** `PYTHONPATH=tests python3 -m unittest test_source_audit_inventory
test_d123_p2_trace_context` — **15 PASS**. `py_compile` passed for the inventory
module and both test modules. `git diff --check` passed (Git emitted only its
existing CRLF conversion notices). The controlling Windows assistant reported
the preceding broad run at **331 PASS + 59 subtests**, with one symlink test
deselected and 23 Windows-incompatible modules ignored; that run stopped at the
D123 inventory error and is not full acceptance.

**Remaining HOLD:** the 112-file OVP/OCP token inventory is not fully
classified. Immediate contradictory active test contracts include
`test_d153_zero_protection_off_only.py` (asserts software OVP/OCP zero writes)
and `test_link_session_recovery_policy.py` (OVP/OCP trigger inputs gate
recovery). Continue classifying executable contracts while preserving V/I,
temperature, verified OFF, 900 s lease, raw R16 OPP code 3, neutral codes 1/2,
and MAIN/MIX chemistry tests. Next run Windows regressions for source audit,
D123 P2 trace context, and the remaining edited modules, then the focused
owner cohorts for these two contradictory test contracts. Exact source HEAD
remains `3c692554074b27805419a9b0767133a1c8d78150`; local/origin gap was not
queried in this restricted continuation. No ACCEPT claim.

## 2026-11-12 — Residual fixture sweep Windows result (source-only HOLD)

Codex removed obsolete OVP/OCP fields, setters and assertions from four
test modules, preserving independent V/I readback, measured state and
verified OFF assertions. The controlling chat ran all four on Windows Python:
**19 tests PASS and 4 subtests PASS**.
Modules: test_current_readback_authority.py, test_manual_mode.py,
test_live_transition_interlock.py, test_programmed_readback_v2_contract.py.
Earlier D118 lease fixture checks passed 45 tests and 2 subtests.

Full acceptance remains **HOLD**: the wider suite has yet to complete, and
112 test files still mention OVP/OCP, including historical incidents and
potentially stale executable expectations. No production hardware actions,
deployment, node104/ESP/HA access, restart, commit or push.

## 2026-11-12 — Remaining legacy test-contract sweep (source-only HOLD)

Continued the existing uncommitted WIP at source HEAD
`3c692554074b27805419a9b0767133a1c8d78150`. In
`test_current_readback_authority.py`, removed unrelated OVP/OCP readback
fixture fields and mock setters while retaining fresh V2 programmed-current
authority and fail-closed tests. In `test_manual_mode.py`, removed obsolete
derived protection assertions and kept the 17.5 V admission, mode labels,
transaction payload V/I and session behavior. In `test_live_transition_interlock.py`,
removed obsolete OVP/OCP tightening tests and fixture/mocks; retained the
V/I stage ordering and measured-state containment checks. No production code
was changed in this stage. `rd_managed_adoption.py` migration and
`runtime.production_runtime.ENTITY_MAP` were not modified here. Also narrowed
`test_programmed_readback_v2_contract.py` to its active V/I readback contract;
the production `ENTITY_MAP` was preserved as instructed.

**Verification:** `py_compile` passed for all four edited test modules.
Dependency-free Linux unittest invocation was attempted for those modules,
but all three failed collection because `python-dotenv` is unavailable in this
WSL environment. `git diff --check` passes after trimming two whitespace-only
document lines. Residual audit of `tests/*.py` still reports retired-token
mentions in historical fixtures, negative architecture assertions, and older
executable contracts; this bounded stage does not claim complete test audit or
suite acceptance. Windows assistant should run
`tests.test_current_readback_authority`, `tests.test_manual_mode`, and
`tests.test_live_transition_interlock`, and
`tests.test_programmed_readback_v2_contract`, followed by the previously identified
broad V/I safety cohort. No hardware, node104, deployment, restart, commit,
push, or branch action. **HOLD.**

## 2026-11-12 — Wider Windows regression and v1 state recovery correction (source-only HOLD)

The controlling chat inspected the completed OVP/OCP collection repair report
and reran the Windows collection. The seven obsolete OVP/OCP test import/
constructor failures are resolved: **2,898 collected**, with **19 Windows-only
fcntl/grp collection errors** remaining. The seven repaired modules passed
**26/26**; the combined safety/coordinator cohort passed **139 tests plus
34 subtests**, with one Windows symlink privilege test deselected.

The broad Windows run additionally exposed a real persisted-state migration
regression: `ManagedLiveAdoptionCoordinator.VERSION=2` rejected persisted
v1 active/off-pending sessions and silently left the coordinator IDLE. Fixed
`rd_managed_adoption.py::_restore` to accept both v1 and v2, preserving
the existing restart containment rule: active/adoption_pending/off_pending
must enter OFF_PENDING and require verified Output OFF, and persistence
is rewritten as the current v2 V/I-only document. The original v1 restart
audit now passes **2/2**. No OVP/OCP setters were restored.

The obsolete `_apply_phase_protection` AST expectation in the D072 owner-lock
test was removed while preserving V/I and verified Output ON/OFF contract
assertions. D072 tests passed **10/10**. The D118 lease/coordinator fixture
was migrated to V/I-only `OutputRequest`; D118 tests passed **45 tests and
2 subtests**. All these were source-only unit tests.

Broad Windows maxfail=1 runs (23 Unix/permission-only modules excluded, one
symlink test deselected) progressed to **317 PASS and 59 subtests** before the
stale D118 contract was repaired. That run is not full acceptance. Unix
permissions checks (0600) must not be weakened to make Windows green.

**Current status HOLD.** The full cross-platform suite, remaining stale
OVP/OCP test contracts and full safety acceptance remain outstanding.
No device access, physical actions, node104/ESP/HA changes, service
restart, deployment, commit or push.

## 2026-11-12 — Combined Windows V/I-only regression verification (source-only HOLD)

Following repair of seven stale OVP/OCP-era test contracts, a Windows Python
3.14.5 `pytest --collect-only` run found **2,898 collected tests and 19
collection errors**. All 19 are platform-only `fcntl`/`grp` imports in
Unix-specific modules, rather than the previously broken source contracts.
Three further known Unix-only collection tests were explicitly ignored.

Executed a combined Windows test cohort covering recipe V/I limits,
readback authority, OPP, MIX containment, production composition,
Managed Safety, Hass Safe Output, MAIN Guard and temperature: **139 PASS,
34 subtests PASS; 1 Windows symlink privilege test deselected**.
The same seven repaired test modules separately passed **26/26**.
Windows commands were invoked via HOME-PC PowerShell using
`E:\CODEX\rd6018_bot\.venv\Scripts\python.exe` with `PYTHONUTF8=1`.
Evidence: `.recipe-studio-local/ovp_windows_collect_after_repairs.log`,
`.recipe-studio-local/ovp_windows_repaired_tests.log`, and
`.recipe-studio-local/ovp_windows_combined_regression.log`.

Production retired OVP/OCP setters/readbacks are absent under the targeted
source audit. The independent existing-session voltage ceiling now rejects
unsafe updates before command dispatch. Hardware registers were not touched.
**Full source acceptance remains HOLD:** the complete cross-platform suite
and classification of retired fields in old tests have not been completed.
No node104/ESP/HA reads, physical actions, deployment, restart, commit or push.

## 2026-11-12 — Windows collection stale-contract repair (source-only HOLD)

Working source HEAD remains `3c692554074b27805419a9b0767133a1c8d78150`; the
existing uncommitted WIP is preserved. The 26 Windows collection errors in
`.recipe-studio-local/ovp_windows_collect.log` were classified: 19 are
Windows-host failures importing Unix-only `fcntl`/`grp` modules, and seven are
retired test contracts. No production `fcntl` compatibility work was attempted.

Repaired the stale contracts: programmed readback now constructs the three-field
V/I `OutputRequest` and its fixtures carry only V/I readbacks; recipe-session
restart coverage now checks the existing active-session voltage ceiling and
current cap. This exposed a missing voltage-ceiling check before dispatch in
`application.recipe_existing_session`; that owner now rejects a SET above its
active session ceiling before invoking the session owner. Replaced deleted
protection utility/reset-intent assertions with retained measured V/I, missing
readback, OPP, temperature, MIX containment, and verified-OFF intent coverage.
Removed the retired DESULFATION OCP margin from its migration test. No OVP/OCP
setter, readback, trigger, field, or gating was restored.

**Verification:** changed Python files compile; Python 3.12.3 dependency-light
unittest cohort: **18 PASS** across six modules; `git diff --check` passes
(the output contains Git CRLF conversion warnings for the pre-existing WIP).
The complete Windows collection was not rerun after these repairs. Expected
remaining collection failures are environment-only `fcntl`/`grp` imports, but
this is not yet confirmed by a rerun. The recovery migration test was attempted
locally and cannot collect because `python-dotenv` is unavailable. Full
suite/source acceptance remains
**HOLD**.

**Node104/deployment:** no ESP Native/HA/node104 read, physical test or command,
service action, deployment, commit, or push. **Local/origin gap:** not
re-evaluated. **Blockers:** Windows collection rerun; platform-only import
errors under Windows; missing `python-dotenv` for recovery migration suite; broad
suite and remaining retired-token audit. **Next:**
rerun collection in the controlling Windows environment, then complete the
Linux-supported suite when dependencies are available and record the exact
residuals.

## 2026-11-12 — Windows focused verification after fixture sweep (source-only HOLD)

The controlling ChatGPT session directly invoked the Windows Python 3.14.5
virtualenv via HOME-PC PowerShell (not the WSL Windows-interop path). The
production composition/managed-safety/contraction cohort passed **58 tests
and 2 subtests**. After adapting the V/I-only Hass fixture with fresh raw R16
OPP metadata, the independent Hass gate/safe-output/MAIN Guard admission/
MAIN Guard transaction/live-protection cohort passed **55 tests and 32
subtests**, with **one Windows-only symlink privilege test deselected**.
Windows Python required PYTHONUTF8=1 for source text defaults; that is an
environment setting, not a code change. These are two focused cohorts, not a
full-suite acceptance; their membership may overlap.

Current source audit found no production OVP/OCP setters/readback fields.
Software protection continues to use V/I/temperature/Output/lease and raw OPP.
The broader legacy test suite still contains retired OVP/OCP contracts and
has not passed. **HOLD.** No node104/ESP/HA commands, deployment, restart,
commit or push were performed by these verification runs.

## 2026-11-12 — Test fixture sweep continuation (source-only HOLD)

Working HEAD remains `3c692554074b27805419a9b0767133a1c8d78150`; all existing
dirty WIP is preserved and uncommitted. Replaced the current safe-output test
fixture contract with V/I-only programming/readback, measured V/I ceilings,
temperature/battery limits, verified OFF cleanup, and separate R16 assertions:
codes 1/2 neutral, code 3 OPP. Updated live temperature policy tests and MAIN
Guard fixtures so OCP readback is not an authority and OPP remains a fresh raw
R16 safety check. Replaced the stale Hass gate setup with a V/I-only fixture.

**Verification:** Linux Python 3.12 cohort `test_safe_output`,
`test_live_protection_policy`, `test_main_guard_admission`, and
`test_main_guard_transaction`: **52 PASS**. Changed test modules compile. The
expanded cohort including Hass/other tests cannot be reproduced in this WSL
environment because `python-dotenv` is unavailable; Windows PowerShell's Python
3.14 remains the supported local route but cannot be launched from WSL. The
production source grep for retired setter/field names returned no matches.
`git diff --check` was run over the full 130+ file WIP, but Windows CRLF
conversion warnings dominate output; no focused whitespace error was observed.

The systematic test audit is **not complete**: a broad literal sweep still
reports legacy OVP/OCP tokens in 123 test files, spanning old fixtures and
assertions plus historical migration/architecture sentinels. Do not treat that
count as active production use; each remaining current test contract needs
classification and repair before source acceptance. The restored
`runtime.production_runtime.ENTITY_MAP` and its regression remain untouched.
Node104/deployment/service and physical state were not accessed; no hardware
tests, commands, commit, or push. Local/origin gap not re-evaluated. **HOLD.**

Next: finish the remaining test fixture/contract audit, run the expanded Windows
Python cohort, repair only genuine runtime failures without restoring OVP/OCP,
then record exact broader test evidence and residual audit.

## 2026-11-12 — OVP/OCP test-contract correction (source-only HOLD)

Working HEAD remains `3c692554074b27805419a9b0767133a1c8d78150`; the uncommitted
WIP is preserved. Removed the stale OVP/OCP margin imports and assertions from
`test_v3_charge_logic_dependency_contraction.py`. Added a production composition
regression requiring `runtime.production_runtime.ENTITY_MAP` to be the canonical
`config.ENTITY_MAP` object. At that historical checkpoint the managed runtime raw R16 regression was
changed to describe codes 1/2 as neutral and code 3 as OPP. This interpretation
was superseded by the user's explicit 2026-11-14 decision: R16 1/2 are OVP/OCP
trips respectively and code 3 is OPP. Do not use this historical test description
as current policy; see the 2026-11-15 protection correction at the end of this file.

Validation for this small follow-up: changed test files compile; `git diff --check`
passes. Linux focused unittest collection is blocked by unavailable `aiohttp` and
`python-dotenv`. The Windows Python 3.14 executable exists, but launching
`powershell.exe` from this WSL session fails with `Exec format error`; it was not
possible to run the targeted suite through PowerShell here. No full suite, physical
read, live test, service action, commit, push, or deployment. Existing tracked test
and historical acceptance references still need an exhaustive retirement audit;
source acceptance is not claimed. Local/origin gap not re-evaluated. **HOLD.**

## 2026-11-12 — Third OVP/OCP retirement pass (source-only HOLD)

**Working source SHA:** `3c692554074b27805419a9b0767133a1c8d78150`; the full
uncommitted WIP is preserved. **Node104/deployment:** no ESP/HA/native read,
physical command/test, service action, deployment, commit, or push. **Local/origin
gap:** not re-evaluated.

Removed OVP/OCP from B16 programmed-readback and source-fault same-value writes,
from D061 takeover target/fingerprint/readback/proof schemas, and from transient
acceptance CLI/payload. Adapted B16, D061, and transient fixtures to V/I only.
Updated raw R16 tests at that historical checkpoint to describe codes 1/2 as
neutral and code 3 as active OPP. This interpretation was superseded by the
user's explicit 2026-11-14 decision: R16 1/2 are OVP/OCP trips respectively and
code 3 is OPP. Do not use this historical test description as current policy;
see the 2026-11-15 protection correction at the end of this file. D061 exact
proof keys were then 17, with Output, lease, temperature, raw R16, and V/I
checks retained. Removed stale OVP/OCP display fields from managed Mix and
readback fields from live-session tooling. Legacy incident-prefix acceptance is
retained only to retire already-persisted quarantine records safely.

**Validation:** all 1,033 present tracked Python files compile; `git diff
--check` passes. Dependency-light D061 supervisor, acceptance transient, and
acceptance guard transient cohort: **47 passed**. Full suite: **HOLD**; pytest
collection stopped at 20 errors from unavailable WSL packages (`aiohttp`,
`aiosqlite`, `python-dotenv`, `aiogram`) and one stale 19-predicate count. The
count was corrected and the dependent cohort passed. A direct run of the three
changed B16/D061 suites stops during collection: two import failures from
missing `aiosqlite`, one from missing `python-dotenv`. The Windows venv
executable and `cmd.exe` both fail with `Exec format error` in this WSL session;
the earlier 141 PASS + 168 subtests could not be reproduced. The non-document
tracked grep returns 131 paths including tests; excluding tests, four
paths remain: R16 historical-code comment, MAIN current-setpoint comments, and
legacy persisted quarantine reason readers. These are preserved/needs-review
references, not OVP/OCP setter or register-read paths. The physical/runtime
test contract is not fully accepted. Keep HOLD until a runnable supported
Python environment completes the broad suite and residual audit.

## 2026-11-12 — OVP/OCP software retirement (source-only HOLD)

**Working source SHA:** `3c692554074b27805419a9b0767133a1c8d78150` (uncommitted
working tree; no commit created). **Deployment/node104:** unchanged; no service
restart, deployment, ESP Native read, or physical control was performed in this
stage. **Local/origin gap:** not re-evaluated; do not infer synchronization.

The active production path was refactored to remove OVP/OCP setter/readback and
preflight/fault dependencies while retaining V/I limits, measured envelopes,
temperature, Output OFF, lease, and separate OPP logic. Canonical documents now
state that hardware protections remain untouched and software must not read or
write them. MAIN→MIX logic was not intentionally changed.

**Acceptance is incomplete; HOLD.** The tracked-source audit still finds active
OVP/OCP references in physical acceptance utilities, diagnostics, wake telemetry,
and tests. The Linux `.venv` is a Windows Python 3.14 environment and has no
`bin/python`; system Python is 3.12.3 but required project dependencies were not
verified. A full suite was not completed. `compileall` was interrupted because
the unrestricted tree walk included the Windows venv. Therefore this checkpoint
does not claim source acceptance or preservation proof for every safety path.

**Next:** complete removal from every active tracked code/config/test path,
replace obsolete protection tests with tests for ignored stale flags and retained
independent guards, run focused and full tests in Linux/WSL, audit all tracked
files, and update this checkpoint/runbook with actual results. Do not deploy or
perform physical acceptance as part of this source-only task.

### Continuation — 2026-11-12 (source-only, still HOLD)

Starting commit remains `3c692554074b27805419a9b0767133a1c8d78150`; all prior
99-source-change WIP is preserved and this continuation is uncommitted. Removed
OVP/OCP fields from wake connector payload/HA mappings, D106 observer/projection
and socket contracts, D090 trial proof schema, acceptance kill/readback checks,
physical diagnostic V/I envelope, PB-mode programmed readback list, and UI
journal trigger labels. ESP Native evidence canon now excludes OVP/OCP. No
hardware, ESP, HA, node104, deployment, service, commit, or push action occurred.

Validation so far: tracked Python syntax compile covered 1,033 present files;
only the three already-deleted tracked Python paths were uncompileable. An
isolated Python 3.12 venv was created at `/tmp/rd6018-ovp-venv`; dependency
installation failed because package index DNS/network is unavailable (`aiogram`
not found). Focused unittest invocation is **FAIL** (42 tests, 1 failure, 84
errors): absent `aiohttp` blocks runtime tests, while D090/D106 fixtures still
use the retired proof schema. These fixtures must be updated before retesting.
The tracked executable-code/config/test audit still has many OVP/OCP matches,
including acceptance takeover and physical test wrappers; no full suite or
source acceptance is claimed. Local/origin gap not re-evaluated. Next: finish
all tracked executable/config/test contracts, add direct R16 1/2 neutral and
3 OPP regressions plus independent-guard regressions, update stale fixtures,
then rerun focused/full tests when dependencies are available. Keep HOLD until
the residual audit is clean and required regressions pass.

## 2026-11-11 — Telegram polling isolated from critical charger alarm

Source commit `6ab26bf`: `aiogram.dispatcher` polling timeout no longer maps
to `charger.fault/service_error`. Brief failure/recovery is silent. Sustained
outage >=300s emits `charger.telegram_unavailable` warning once, subsequent
recovery `charger.telegram_recovered` info. No impact on watchdog, MAIN Guard,
physical incidents. 44/44 observer/connector offline tests PASS. Installed
only `/opt/rd6018-wake-observer/{observer.py,connector.py}` on node104:
SHA256 observer `7a584d280c451860523a8ed38fcb6a03e9ace2502e6182eca6f3693e82a4f812`,
connector `03528a427cabaa03448618ecc6d90d7f23918b3d7264215958f39c111b2590b8`.
Replayed real 07:56:39 UTC incident through installed `journal_errors`:
`telegram_poll_failed` then `telegram_poll_recovered` at 07:56:51;
**no service_error**. Observer PID 256489 active NRestarts=0; live charging
bot PID 255365 unchanged, active NRestarts=0. No new actuation or recharge.
Installer copy/backup cleanup `PASS`; root disk 5.3G free, 28% occupied.

## 2026-11-11 — Wake observer START report after confirmed Output ON

Source commit `1aad40c`; only separate observer/connector files deployed on node104.
Files: `/opt/rd6018-wake-observer/observer.py` SHA256
`4b109bad952594ab768773b415e9e0f62a99c1be65595d090f87ec19fec018e3`,
`connector.py` SHA256
`544fafcfe3e90ecd40a4a2f1960f73eae8f4af9cb92b33cec50ffee469b0bc60`.
Observer PID 256053 ActiveState=active NRestarts=0; charging bot preserved PID
255365 (no restart). Source uses recovery_trace_points timestamp_s for
`output_observed_at` and sensor_history freshness; active false→true waits for
fresh post-start Output ON, then sends single `charger.start_confirmed` event.
Warning `charger.start_output_unconfirmed` only on 120 s timeout or interrupted
START. During waiting period suppress routine heartbeat; faults remain immediate.
40 observer/connector tests PASS in WSL. Read-only root snapshot after install:
Main Charge, program_active=true, Output=true, 14.85 V, 0.26 A, Guard OK,
service running. Restarting observer mid-charge does not synthesize a START.
Backups and remote upload files removed (`DEPLOY_CLEANUP_PASS`); disk free
5.3 GiB of 7.7 GiB, 28% occupied. No physical new START done to test the event
end-to-end; live delivery of next start-confirmation remains to be observed.

## 2026-11-11 — node104 release slot21 COMMITTED + full postrelease cleanup

Installed SHA `955985968205224ee7e550e422b652880e0ad65c`, D144 slot21,
transaction `f391bf9edbc940f280d8ba6ad24edeed`, phase COMMITTED.
D145 was corrected to use D151 independent software-only OFF proof in all
phases even with no active quarantine (battery voltage need not be zero).
31 focused tests PASS; D145 PREPARE, D144 EXECUTE and live verification PASS.

Independent D151 physical proof: HA and ESP Native Output OFF, both currents
0 A, safety lease disarmed, no active charge session, fresh Native samples.
Running services: bot PID 255365, wake observer PID 253821, voltage relaxation
PID 62502; all active, NRestarts=0. No errors in new bot journal since startup.
Deployed code verified for 120 s Iset convergence, 180 s complete transaction,
retired previous Guard START fix and software-only release OFF proof.

Postrelease cleanup COMPLETE: pruned old D144 slots 13–21 backup/app/venv
copies and candidates, obsolete D144 history, 479 MiB old reinstall archive,
D138 staging, installer upload files, temp scripts and pip leftovers. Final
`/tmp` pass removed 77 objects. Kept only latest slot21 COMMITTED ledger and
identity, immutable D090, working app/venv/state/services/secrets/proof and
required logs. Filesystem 7.7 GiB: occupancy fell from 100% to 28%, free
space 5.3 GiB. Unrelated active emotion-dashboard service not changed.
Canonical policy `docs/V3_PROJECT_RUNBOOK.md`: release not DONE without
verified COMMITTED, physical/service acceptance and full cleanup. No charge
was started by the deployment.

## 2026-11-11 — EFB 65 Ah START rejected by stale in-memory MAIN Guard

At 05:58:56–05:58:58 UTC, node104's `v2_quick_start` for EFB 65 Ah recovery
failed before Output ON with `main_guard_identity_or_ceiling_disagrees`.
The controller reset the program but retained the prior session's in-memory
MAIN Guard. At new direct-MAIN target calculation, the old Guard identity
was compared against new session/capacity and rejected.

Source-only repair in `application/start_transaction_service.py`: under the
serialized START owner lock, after OFF preflight and before creating a new
session, release old in-memory Guard only if exact session/battery identity
matches a canonical operator clearance tombstone with verified OFF evidence.
If failed START removed the retired session file, accept instead only the
separate retired schema-2 quarantine journal with matching identity and OFF
receipt. Active/unknown/mismatched evidence fails closed. No Output commands
from this helper. New regression `tests/test_retired_guard_fresh_start.py`;
29 PASS, 25 subtests PASS in focused WSL cohort. **NOT YET DEPLOYED.**
Production remains D144 slot20 `04191c9`; D138 `5d0a215` staged only.

# RD6018 — CURRENT CHECKPOINT (2026-11-11)

## 2026-11-11 — node104 observer QUIET_IDLE installed

The separate read-only `rd6018-wake-observer.service` was updated on node104 with
`observer.py` SHA256 `2081345b53f67a8a15768c58c088b3e6d4a3a1d0dee9f7371c81eefb5bbbbc66`
and `connector.py` SHA256 `e21bd13806b13f0d7bbccc3bc9a7e528f6e9fe6d3c2b32f96ae93fea45b68c0c`.
Separate service active PID 253821, NRestarts=0; charging bot active unchanged PID 252075,
NRestarts=0. Verified live snapshot: `program_active=False`, current 0.0 A,
`freshness_known=True`, `guard_state=ok`, `service_state=running`,
`output_state` unknown (not asserted ON), `QUIET_IDLE=True`.
When idle, omit routine 30-minute heartbeat from Gateway while preserving
critical faults, service loss, transitions and recovery. Quarantined periodic
heartbeats and duplicate setpoint-ACK alerts remain suppressed. 36/36
observer/connector unittest PASS on WSL. Earlier Windows test limitations
on chmod/symlink are environment-specific. Source changes must be committed.
Production charging bot still uses D144 slot20 `04191c9`; standalone D138
`5d0a215` staged but NOT activated, so its 120s MAIN Guard confirmation
is NOT installed. Do not infer charging bot deployment from observer update.

# RD6018 — CURRENT CHECKPOINT (2026-11-10)

## 2026-11-10 — R7.2 producer binding cutover: PASS

Owner-authorized run `rd6018-r72-producer-bind-cutover-20261110-01` completed.
The trusted chat inspector confirmed this chat's enabled route:
`e4df14fbac534f2086fa70fa7dc16c62`. Fresh VM110 preflight through the existing
HOME-PC pinned SSH identity and strict known-host checking confirmed producer
`rd6018/node104` was enabled on old route
`10dd32de00d144b398c2d3f89127be0c`, target route enabled, and
`wake-event-gateway.service` active.

The official R7.2 operator API `wakebridge.cli producer-bind --replace` was
executed for that producer and exact target route. The official
`producer-list` then showed exactly one enabled producer row on
`e4df14fbac534f2086fa70fa7dc16c62` with `route_enabled=1`; the other
producer binding remained unchanged. A second trusted chat inspection still
resolved this chat to the same route. **Binding cutover PASS.**

The first Codex CLI attempt could not invoke MCP connector tools under its
`approval=never` policy and recorded an interim HOLD. The controlling ChatGPT
session completed the operation through the already-authorized HOME-PC
connector and pinned VM110 host identity. No direct SQLite edits were made.
No event was emitted and no new delivery ACK is claimed. Gateway config/token,
node104 observer/service, outbox, charger, ESP, HA, Output, setpoints,
protections and lease were not changed. Full evidence:
`reports/CODEX_RD6018_R72_PRODUCER_BIND_CUTOVER_20261110.txt`.

## CURRENT OBSERVER STATUS — RD6018 → Event Gateway → Wake Bridge R7.2

**Scope:** finish the separate read-only node104 observer and event delivery only. Do not modify the charger, active charge session, RD6018 bot, ESP firmware, Output, setpoints, protection, lease, or D144/D145 production slot.

**Local source:** branch `feature/main-mix-countdown-display`; observer implementation commit `5cc1bf9` (`feat(rd6018): add rate-limited read-only event observer`). Checkpoint/runbook updates are committed locally as separate documentation commits. The local branch is ahead of the displayed `origin` tracking ref; no push was attempted and the live remote head was not refreshed. The observer is separate from the charging controller and reads the existing RD6018 SQLite history, bounded state documents, service state and journal only. It has no actuator, Modbus, ESP Native, HA write, or RD6018 command path.

**Notification policy:** internal poll 20 s; ordinary telemetry summary at most every 1800 s; stage/control-mode transitions immediately; alarm/error/guard/service/telemetry-loss transitions immediately; repeated identical active conditions suppressed; recovery is a separate event. Durable local outbox preserves occurrence IDs and quarantines uncertain Gateway submission instead of blindly replaying.

**Validation:** observer + connector focused suite **31/31 PASS** on HOME-PC WSL. This is source/mock validation only, not node104 runtime or end-to-end delivery acceptance.

**Reported deployment/network state (not independently re-verified in this chat):** operator's preceding handoff says observer package is staged but inactive on node104; Gateway listens at `192.168.1.110:8765`; node104 TCP connectivity and `/healthz` were reported PASS; producer `rd6018/node104` was reported bound to the preceding chat route. Do not treat these as current-chat route proof or current service-state proof.

**Current blockers/evidence (fresh read-only check):** direct OpenSSH without the pinned wrapper failed authentication; the existing pinned HOME-PC executor (`node104_exec_pinned.py`) works and is the canonical access path. On node104, `rd6018-bot.service` is active; `rd6018-wake-observer.service` is installed but `inactive/dead`; `/etc/rd6018-wake-observer.env` is absent; the dedicated Gateway URL/token are therefore not provisioned. From node104, TCP to `192.168.1.110:8765` is connected and `/healthz` returns HTTP 200. Local observer outbox contains one pending `charger.guard_fault` event. Fresh snapshot reports 0.01 V / 0.00 A, telemetry age 24.4 s, `guard_state=quarantined`, `fault_code=guard_readback_fault`. `charge_session.json` is absent; the persisted quarantine journal is still `quarantined=true` with the legacy reason prefix `main_guard_current_ocp_transaction_unconfirmed` and `programmed_current_readback_mismatch`. This is a persisted guard quarantine, not evidence that an OCP control path was restored. No quarantine/session/charger state was changed. After the user reconnected the existing R7.2 app, trusted `wake_r72_inspect_this_chat({})` returned `ok=true`, current enabled route `e4df14fbac534f2086fa70fa7dc16c62`, `last_ack=null`. Read-only SQLite inspection on VM110 then showed `producer_routes` still binds `rd6018/node104` to old route `10dd32de00d144b398c2d3f89127be0c` (enabled=1), while the current chat route is enabled. Therefore chat route recovery is PASS but producer binding cutover is NOT DONE. R7.2's `wakebridge.producers.bind` is explicitly a trusted-local operator function and is not exposed as a model-facing MCP action; do not bypass that boundary by directly mutating SQLite or invoking the private CLI over SSH/WinSCP. No event has been submitted.

**Next:** owner-authorized cutover of producer `rd6018/node104` from its old route to the current enabled route via the trusted R7.2 operator surface; then verify the exact binding read-only. After that, provision the existing Gateway token into `/etc/rd6018-wake-observer.env` (root:root, mode 0600, never print values), start only `rd6018-wake-observer.service`, and prove one harmless unique event through exact current route + matching R7.2 ACK. Keep the pending guard event under the existing idempotency policy; do not replay an uncertain event or clear the charger quarantine. Until producer binding and credential gates pass, production activation remains HOLD.

---

## ACTUAL SOURCE-ONLY STATUS — Recipe Studio RS-0…RS-4

**Active scope:** HOME-PC-only Recipe Studio source, tests and handoff. No node104 deployment, D138/D145 preparation, physical START/OFF, ESP, HA or firmware actions. Installed node104 source remains historically documented as D144 slot16 3f50133b0dca9d274a08d4dd7999f730ce90e962 (not a fresh observation).

**Git baseline before this documentation update:** owned remote https://github.com/timspb/rd6018_bot.git; branch feature/main-mix-countdown-display; HEAD f1edc48, 27 local commits ahead of origin, clean worktree. Recheck HEAD after committing this update; no push performed.

**Done locally:** RS-0/1/2 canonical separate step/native models and PC editor with library save, history, compare, archive, prior real Microsoft Edge E2E for both recipe kinds. RS-3 native Telegram inline +/- parameter editing, canonical VariableSpec and supported-execution validation, ACL, immutable versions, archive and stale refusal (123fad7). RS-4 optional explicit native store injection for controlled isolated PC↔Telegram shared-root testing; actual PC HTTP save → existing Telegram callback edit → PC HTTP load and stale/archive/invalid override refusals (f1edc48). No new charging engine or secondary owner.

**Validation:** 106 passed, 0 failed (20-module WSL Python cohort, 100.33s); prior real-browser Edge E2E for step and native passed on 2026-11-09. Current static JS syntax (save/history/native editor/catalog), Python compileall and diff --check passed. Zero tracked files from .recipe-studio-local. Full-repository suite and physical/production validation not executed in this stage.

**Open:** local PC Studio uses isolated steps/native folders, production Telegram still uses its existing library paths. Shared library exists only when explicitly injected and tested; production sync has NOT been implemented, deployed or approved. No production UX acceptance, manual mode physical START, MAIN→MIX, OVP/OCP semantics or BW600 hardware testing. BW600 + XH-CDC-MK R4 selected for later evaluation after shipment.

**Next:** maintain source-only finished milestone unless a concrete UX issue is demonstrated; otherwise a production integration/deployment requires independent owner approval, matching library ACL/storage and established D145/D144 safe procedure. Historical notes below are chronology, not current installed state.

---

## Historical checkpoint (originally 2026-11-03; superseded where conflicting)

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

## 2026-11-04 — D145 prepare PASS; D148 POST_START root cause

node104 D138 completed on the actual installed preimage and a complete isolated Python 3.11 stage: `source_sha=daa6bff2d8b2997884dbd7102c44a1d266950ba9`, 1340 verified source files, Python 3.11.2 venv with `pip check` PASS (9351 regular files), observed D137 preimage SHA256 `9a3c035495a5f72d76ed7932d1fe2aa2c0e96a2dd97816f386518c9dbca0bd22`, D138 candidate identity `2b7acc9790fd1ed42b88ca4e8bbc01899f495e88f508e55712df0659b098a83c`, D138 manifest SHA256 `88f855475399a599f7e9f22b2c0bfebc2327c25403546cd14015cb17e766b75d`. Root-owned D147 observer was installed using the existing exact pin (`1127e9e3...`) and historical D148 observer (`a738f08e...`) installed from its original legacy stage; both read-only, unchanged service PID 196930. Exact D146 target profile was generated with actual current env/unit hashes and validated (`python_control_change`, 411 paths, no firmware change); SHA256 `a07457a755ceddb44e367ab0273fe53b9b9c94e24a03df39c0b5d87371f34c82`. Frozen existing D145 entrypoint copy for this exact target was staged in `/tmp`, SHA256 `66991fa62fcb1d60f6ecd44253904d7d96c0e976effdb60e46b6ef2ccae4c929`. D145 `prepare` returned **PREPARE_ONLY_PASS**, fresh independent OFF true, capacity true, matching candidate and preimage. No service stop or activation.

Before execute, independently tested D148 `POST_START` and found **failure**: `ProofError: quarantine journal is active or uncertain`. This was traced to the source D091 collector's logical bug: it validated `_journal_state(journal_path)` successfully but then set `snapshot['journal_clear'] = recovery_mode`, which is false for normal POST_START, so `assemble_proof()` invariably rejected even a valid retired v2 quarantine. Corrected local `tools/node104_d091_physical_proof_collector.py` to set clear only after `_journal_state` succeeds; Recovery still reports not cleared without making a false claim. Added focused tests; Linux **39 PASS** (D091, D149, D142). This fix is NOT yet deployed, and the old D148 pin remains archived for recovery. Next: create an exact revised D148 observer pin (versioned, retaining legacy), update D149 routing, rebuild and test a new complete source release and Python 3.11 candidate, then rerun real D145 prepare before any execute. Do not activate stale `daa6bff` candidate: POST_START observer is incompatible with it. Physical actuation untouched, service remains active.

## 2026-11-05 — read-only HA102 RD6018 dashboard

Source/docs implementation commit: `3229f77247758a1c5d093e68a371f2595ef307bf`.
Added `docs/operations/ha_dashboard/rd6018_control.yaml` and its install and
entity-mapping runbook. Installed a separate storage dashboard on HA102 at
`/rd6018-control`; the existing `dashboard-rd6018` remains listed and its