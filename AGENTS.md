<!-- RD6018-MODULARIZATION-RUNBOOK-MANDATORY v1 -->
> **!!! ВЕДЕНИЕ РАНБУКА ОБЯЗАТЕЛЬНО. БЕЗ ОБНОВЛЕНИЯ РАНБУКА ЭТАП НЕ ЗАКРЫТ !!!**
> **!!! ГЛАВНАЯ ЦЕЛЬ — ПОЛНАЯ ДЕКОМПОЗИЦИЯ И ПОЛНАЯ МОДУЛЬНОСТЬ RD6018 !!!**
> Обязательный новый канон: docs/RD6018_MODULARIZATION_HANDOFF_CANON.md. Единый утверждённый план P0–P9 и полный чеклист: docs/RD6018_MODULARIZATION_EXECUTION_PLAN_P0-P9_2026-11-17.md; его идентичный статусный блок обязан совпадать в HANDOFF CANON, MASTER PLAN, RUNBOOK и CURRENT CHECKPOINT. Открыть в начале каждого следующего чата этот план, канон, AGENTS.md, docs/RD6018_MODULARIZATION_MASTER_PLAN_2026-11-12.md, docs/V3_PROJECT_RUNBOOK.md и последнюю запись docs/assistant/RD6018_CURRENT_CHECKPOINT.md.
> После КАЖДОГО фактического этапа обновлять docs/V3_PROJECT_RUNBOOK.md + docs/assistant/RD6018_CURRENT_CHECKPOINT.md; архитектурные решения и чеклист — также мастер-план и handoff canon. Регистрировать owner, diff/HEAD, проверенные тесты, R7.2 execution и ACK, риски, HOLD, следующий исполнимый этап. Обязательность ведения ранбука передавать в каждый новый чат.
> ChatGPT — архитектор и независимый приёмщик. Codex CLI GPT-6 Luna (не более 2) — только руки через свой R7.2 route. Запустив Codex, не ждать в чате: R7.2 completion hook разбудит; на новом ходе принять результат и продолжить. node104 production не трогать до полного релизного допуска. После завершения модульности RD6018 — отдельно исследовать BW600 и интегрировать его модулями.

# !!! RD6018 PRIMARY OBJECTIVE — ПОЛНАЯ ДЕКОМПОЗИЦИЯ И МОДУЛЬНОСТЬ !!!
> **УТВЕРЖДЕНО 2026-11-12: ГЛАВНАЯ ЗАДАЧА ПРОЕКТА — ПОЛНАЯ ДЕКОМПОЗИЦИЯ / ПОЛНАЯ МОДУЛЬНОСТЬ.**
> **ВСЕ ЧАСТНЫЕ РЕЛИЗЫ/OVP-OCP ИСПРАВЛЕНИЯ ПОДЧИНЕНЫ ЭТОЙ ЗАДАЧЕ.**
> **ChatGPT = ЕДИНСТВЕННЫЙ АРХИТЕКТОР И ПРИЁМЩИК. Codex CLI GPT-6 Luna = ТОЛЬКО РУКИ, ДО 2 ПАРАЛЛЕЛЬНО ЧЕРЕЗ R7.2.**
> **НОВЫЙ ЧАТ ОБЯЗАН ЧИТАТЬ docs/RD6018_MODULARIZATION_MASTER_PLAN_2026-11-12.md, ЭТОТ РАНБУК, CURRENT_CHECKPOINT И ИНСПЕКТИРОВАТЬ СОБСТВЕННЫЙ R7.2 ROUTE.**
> **P0/P1 = CANON, BASELINE, ПОЛНЫЙ АУДИТ ГРАФА/ПРАВ ВЛАДЕНИЯ; P2–P9 = ПОЭТАПНАЯ КОНТРАКТНАЯ ДЕКОМПОЗИЦИЯ. НЕ ПЕРЕНОСИТЬ ФАЙЛЫ БЕЗ АРХИТЕКТУРНОГО РЕШЕНИЯ.**


## Owner directive — simplify first (2026-11-17)

- Do not introduce digital signatures, signing keys, PKI, attestation systems, or new cryptographic fingerprints/digest-pinned acceptance records. No SHA-256/SHA-512 pinning as a new authorization or release gate.
- Do not add tiny artificial time windows or nanosecond/microsecond timeout rules. Reuse the existing duration owner and ordinary operational bounds; add a timeout only for a demonstrated external operation that otherwise can hang.
- Prefer removing duplication and extracting one existing responsibility into one cohesive module. Preserve the existing owner and public behavior.
- Do not add another manager, store, lock, queue, timer, observer, proof layer, or gate when an existing owner can perform the job.
- Retain only checks that directly protect an existing transaction or physical invariant. If an existing digest/check/guard appears redundant, audit its purpose and simplify it; do not expand it into a security or authorization subsystem.
- Codex implements only the bounded change approved by ChatGPT. No architecture redesign, no unrelated cleanup, and no production/physical action under a source-only task.


# AGENTS.md

## ОБЯЗАТЕЛЬНО: актуальные физические данные — напрямую с ESP Native API

**БРАТЬ АКТУАЛЬНЫЕ ДАННЫЕ С ESP, А НЕ ИЗ HA, СТАРОГО ОТЧЁТА ИЛИ КЭША.**
На node104 авторитетный физический источник — непосредственно ESPHome Native API
контроллера ESP (текущий адрес стенда `192.168.1.28:6053`), через уже
существующий `esp_direct` / `aioesphomeapi` клиент и свежую подписку на
`SensorState` / `BinarySensorState`. Это первый шаг **каждой** проверки
Output, START, STOP, lease, аварии, деплоя и физической приёмки.
Доступность TCP-порта сама по себе **не является** физическим readback.

Каждый раз заново читать с ESP: физический Output **R18**, измеренные U/I,
напряжение АКБ, уставки Vset/Iset, raw-код R16, lease
armed/generation/remaining/Modbus age, trip/quarantine/autonomous. Проверять
идентичность ESP, типы полей, источник `esp_native_api`, временные метки
подписки и фактическую свежесть; для post-STOP доказательства применять
имеющийся строгий post-command критерий свежего R18 и нулевых U/I.

HA102 — **вторичный путь к тому же ESP**, полезный для независимой сверки,
но не заменяющий прямые ESP Native callbacks. Старые снимки, журналы,
показания Telegram UI и HA-кэш описывают только историю. Не заявлять
`Output OFF` или `PHYSICAL PASS` по ним.

При отсутствии доступа к Native API сначала найти **уже установленный**
ESP direct-клиент и штатный read-only collector, разобраться с доступом.
Если чтение действительно невозможно, написать **ESP ACCESS BLOCKED**,
а не «физическое состояние неизвестно, потому что HA не свежий». Не
симулировать значения, не обходить запреты инструментов и не отправлять
непосредственные ESP-кнопки/Modbus-команды вне единственного ExecutionPort.

Канон и порядок: `docs/ESP_NATIVE_LIVE_EVIDENCE.md`.


This repository controls a physical RD6018 power supply and lead-acid batteries. Treat actuator changes as safety-critical.

## Non-negotiable modularity and configuration canon (2026-11-07)

## OVP/OCP: monitoring and operator management, NOT software protection (owner canon)

Standing operator policy reconfirmed 2026-11-26: **OVP/OCP are excluded from
the bot's software protection and charge-admission policy.** Preserve the
register 82/83 telemetry, status/readback, diagnostics, and ability to manage
these thresholds explicitly via the existing authorized physical owner.
Readability and controllability do NOT make them protection conditions.

Never require OVP/OCP setpoints, a protective margin or OVP/OCP readback to
authorize or reconcile START, MAIN/MIX, MAIN Guard, recovery, pre-ON, lease,
or charging stages. Do not use OVP/OCP as software trip, managed-session
stop, quarantine or emergency-off triggers. Do not add
`PROTECTION_OCP_MARGIN_A`, `PROTECTION_OVP_MARGIN_V`, or new mandatory
`ocp_readback_v2` / `ovp_readback_v2` Guard checks. No automatic threshold
programming in charge strategies. Explicit operator management remains
separate from automatic charge control.

Keep independent safety paths for actual R18 Output state, measured V/I,
Native provenance where required, **R16=3 OPP and unknown nonzero R16**, internal
overtemperature and the existing ESP-local 900-second lease, with one
ExecutionPort. The ESPHome local `rd6018_intrinsic_safety.yaml` OFF predicate
must NOT trip on R16=1 (OVP) or R16=2 (OCP); those codes are observable only.
Retain local OFF on R16=3, unknown nonzero R16 and overtemperature. This
changes the ESP firmware source policy only: NEVER flash/deploy without the
separate accepted hardware release. Do not disable RD6018 built-in intrinsic
hardware mechanisms. HANDS_OFF/AUTONOMOUS stays read-only.

The earlier 2026-11-14 AGENTS.md assertion requiring managed OVP/OCP
software-trip enforcement was an incorrect statement of the standing owner
policy, and is superseded. Do not reintroduce it from old B987/B990 source,
historical test assertions, logs, or handoff text.

**No new monoliths.** This applies to all RD6018 changes, including operator HMI, charging algorithms, recovery, telemetry, logging, and release tooling. An existing oversized file is not a license to add another feature branch to it.

- One module owns each capability, state transition, clock, renderer, configuration value, and side effect. Separate read models, pure policy/formatting, orchestration, Telegram adapter, hardware execution, and persistence. Composition wires them; it must not reimplement their rules.
- Every user-tunable duration, threshold, limit, recipe parameter, choice, and policy belongs in the owning module's declared typed `variables.py` / `config.py` (or the canonical existing recipe/spec registry). Define units, default, range, provenance, override policy, and change effect. All consumers read that same definition; no scattered literals, shadow settings, duplicate copies, or hidden environment overrides.
- All meaningful hard-coded numeric and semantic values must have one declared owner: charge thresholds, intervals, limits, mode/reason enums, switches, and display labels. UI text belongs to focused label catalogs; behavioral values belong to the existing owner typed config or recipe spec. Do not create redundant settings files or turn protocol constants and trivial math into arbitrary knobs.
- When touching an existing monolith, incrementally extract the affected responsibility into cohesive modules, remove the moved logic from the monolith, and protect interfaces and behavior with tests. No wrappers that leave duplicated ownership.
- Presentational countdowns **derive** from the existing SignalAnalyzer/MAIN authority timestamps and configured hold duration. They never establish their own timer, storage, charge transition authority, or additional polling process. Different chemistry/intent must not be inferred from ad-hoc UI constants.
- Preserve exactly one Telegram panel lifecycle owner, one 60-second refresh task, and in-place edits. New UI features belong in focused read-model/presenter/component modules; the Telegram adapter stays transport-only. Do not expand `operator_hmi.py`, `runtime/production_runtime.py`, or `bot.py` with new cross-layer policy.
- Before each change: identify existing canonical owner and config source, perform the smallest source modification that implements the requirement, and remove superseded code rather than adding shims. Do not construct a parallel abstraction, extra proof/authorization, new service, duplicate observer, or alternative rollback path.
- Acceptance: focused module tests + existing architecture/UI regressions + actual entrypoint behavior where relevant. Record evidence, exact changed paths, branch/HEAD, diff and test outcomes in the runbook. Do not create file-hash, digest-pinned, signature-based or other cryptographic authorization/release gates. Keep the deployed known-good baseline untouched until an explicit safe D145/D144 installation is authorized; never confuse source acceptance with live hardware/UI acceptance.
- If requested work needs a new setting or subsystem, extend the original semantic owner rather than opening an independent control plane. Reject any design that makes two modules authoritative for the same state.

## Production entrypoint

- Production: `python bot.py`
- `bot.py` is the small canonical composition/lifecycle entrypoint.
- `ProductionComposition` composes the canonical `runtime.production_runtime`; retired V2/legacy/shadow runtimes are absent and must not be recreated.
- Current charge, Manual, ownership, safety, execution, telemetry, persistence and UI behavior belongs to its modular production owner rather than an in-process compatibility fallback.
- Production supports Python **3.10+**. CI covers Python 3.10 / 3.11 / 3.12; Python 3.9 is not a supported deployment interpreter.

Do not add a second production entrypoint or compatibility runtime.

## Rollback controls

- Rollback is performed by reverting/deploying a previous known-good commit after the same safety prechecks used for deployment.
- There is no supported in-process legacy owner or runtime fallback.
- Existing persisted/protocol/configuration identifiers that still contain historical `v2` text are compatibility boundaries, not permission to restore V2 architecture.

Do not add environment flags or forwarding shims that resurrect superseded owners.

## Active RD6018 checkpoint (mandatory)

**Before starting or continuing any RD6018 task**, read
`docs/assistant/RD6018_CURRENT_CHECKPOINT.md`. After **every substantive
implementation stage**, update that checkpoint **in the same commit or stage**
with exact code HEAD, test evidence, node104 hands_off/deployment status,
local vs origin gap, remaining blockers, and next work. Keep the project
runbook in sync when architecture/canon changes. Do not count historical
handoffs as current state. Retain the independent visual-editor prototype
without diverting from native recipe completion.

## Source of truth

Read these before changing control behavior:

1. `docs/V3_PROJECT_RUNBOOK.md` — current project state, merged boundaries and operational evidence.
2. `docs/V3_MODULAR_ARCHITECTURE.md` — current module/ownership contract.
3. `docs/V3_UI_MODULAR_ARCHITECTURE.md` — UI/application/transport boundary.
4. `docs/RD6018_COMPOSITION_ROOT_MODEL.md` — single production composition-root contract.
5. `docs/RD6018_FAILSAFE.md` — physical and edge fail-safe rules.
   **Also mandatory:** `docs/ESP_NATIVE_LIVE_EVIDENCE.md` — fetch fresh direct ESP data first.
6. `README.md` — current operator/repository overview.
7. `docs/DEPLOYMENT.md` — deployment, validation and rollback runbook.
8. `docs/README.md` — documentation authority classification.
9. `docs/assistant/CHARGE_STRATEGY.md` — current charge-strategy detail where not superseded by the authorities above.
10. `docs/RECOVERY_TRACE_REPLAY.md` — trace/replay tooling.

If code and these current documents disagree, resolve the inconsistency against current `main` and the runbook; do not promote a migration-era document, old comment, deleted compatibility test or historical commit back into production authority.


## Branch hygiene

- `main` is the only long-lived canonical remote branch.
- Create short-lived `fix/*`, `feat/*`, `test/*`, `refactor/*` or `codex/*` branches from current `main` only when isolated work is needed.
- After integration, delete the remote working branch. Do **not** keep completed branches alive by fast-forwarding or force-moving them to follow `main`.
- Production authority is an exact deployed commit SHA, not a permanent release branch.
- If a retired divergent branch contains unique history worth keeping, preserve its head with an `archive/retired-YYYYMMDD/<name>` tag before deleting the branch.
- Never reset, rebase, stash or overwrite a dirty local WIP worktree merely to make its branch match `main`; preserve it and integrate it explicitly when ready.

## Control invariants

- Chemistry, intent, battery condition, program mode and actuator ownership are separate inputs.
- `Normal` is the canonical automatic chain: bounded recovery and final Mix may occur when deterministic evidence/strategy allows them.
- `Diagnostic` is the explicit no-new-automatic-HV intent.
- `Recovery` / `Conditioning` express operator purpose/context; they do not bypass evidence, recipe or safety authority.
- CV finish evidence is current-based: `Imin -> confirmed delta-I`.
- CC finish evidence is voltage-based: `Vmax -> confirmed delta-V`.
- Confirmed Mix delta starts a sticky 2-hour finish hold.
- Maximum automatic active-Mix authority is Ca/Ca 20 h / EFB 24 h / AGM 10 h. Expiry without an accepted hold is `MIX_TIMEOUT -> STOP_AND_DIAGNOSE -> verified Output OFF`, never successful Storage completion.
- Generic EFB AUTO/Recovery/Conditioning may not exceed 16.5 V. The 17.5 V outer limit is Manual/Custom authority, not an EFB entitlement.
- Independent thermal, telemetry, hardware and communication safety outrank all finish/transition logic.
- Output enable must remain transactional and fail-closed through `HassClient.safe_enable_output()` / `SafeOutputCoordinator`.
- Never reintroduce a generic PB-managed UI action that turns RD6018 ON with arbitrary pre-existing setpoints.
- `HANDS_OFF` is an explicit general-purpose PSU ownership state. Bot Pb rules and normal bot actuator writes do not own the RD while it is active.
- Normal edge-lease disarm is a verified-Output-OFF operation. Releasing an already-running managed Output to `HANDS_OFF` is a separate, explicit, session-bound ownership-transfer transaction with its own edge command and positive acknowledgement; never substitute ordinary disarm for it.
- Once durable `HANDS_OFF` has been committed, loss of the edge release acknowledgement must not silently restore `PB_MANAGED`: the release command may already have reached the edge. Preserve conservative HANDS_OFF containment and surface the uncertainty.
- Returning from `HANDS_OFF` to Pb control requires confirmed Output OFF and never silently resumes an old AUTO session.
- D061 managed live adoption and D062 `MIX_ADOPTED` are distinct authorities. D061 Adopted Manual grants no chemistry transition authority; D062 may own only an already-running high-voltage Mix after explicit battery/chemistry and prior-age confirmation.
- D062 takeover must not write Output/V/I. It reuses the D061 live-adoption edge primitive, starts Delta evidence from fresh post-adoption source reports only, and cannot re-energize Output after it becomes OFF.
- D063 prior external Mix age is conservative authority: Recorder is authoritative only with a proven uninterrupted `OFF -> ON -> ... -> current ON` edge; otherwise an explicit operator declaration is required. An already-accepted preview age is a floor that ages forward and can never be reduced by a later Recorder snapshot or Recorder outage.
- D062 chemistry budget is prior active age plus post-adoption active time. A Delta hold started before the Ca20/EFB24/AGM10 boundary may finish its sticky 2 h after the boundary; without a started hold, boundary expiry is `MIX_TIMEOUT -> verified OFF + diagnose`.
- D062 edge-command uncertainty is local to the current transaction. Failures before a new edge command may have executed are read-only and must leave the external HANDS_OFF program untouched; only an actually ambiguous edge-command invocation may enter verified-OFF containment.
- D062 software implementation is not physical validation. Do not rely on managed live takeover until the exact D061/D062 ESPHome live-adoption/900 s lease/raw-OPP contract has been compiled, flashed and bench-validated on the target node.

## Deployment-only tasks

For a deployment request:

- Do not refactor code.
- Do not change `.env`, secrets, HA entity IDs, Telegram token or local runtime configuration unless explicitly requested.
- Preserve the existing service manager and service name discovered on the node.
- Back up the currently deployed working tree before replacing it.
- Check out the exact requested branch/SHA.
- Use Python 3.10+. If the current system interpreter is older or its pip is broken, do **not** repair/replace `/usr/bin/python3` in place. Provision an isolated supported interpreter/venv, validate it completely before changing the service, and change only the service interpreter path during the final handover.
- Install/update `requirements.txt` in the selected supported Python environment.
- Run:

```bash
python -m compileall -q .
python -m unittest discover -s tests -p 'test_*.py'
```

- If tests fail, do not start the new service; restore/retain the previous deployment.
- After restart, verify service state and recent logs.
- Do not start a real charge or turn RD6018 output ON as a deployment smoke test.
- Do not deploy a new edge-lease/HANDS_OFF/live-adoption contract until the exact ESPHome node/package has been compiled, flashed and bench-validated together with the matching Python version.

## Test expectations

The branch is expected to pass the complete unittest matrix on Python 3.10, 3.11 and 3.12. Do not weaken or delete safety/control tests merely to make CI green.

For ownership/watchdog changes, fake Python lease tests are not sufficient by themselves. Keep an exact ESPHome contract test and a BENCH gate for the real node because Python and edge semantics must agree.

## Scope discipline

For narrow operational tasks, make only the requested operational changes. Do not redesign charging thresholds, recipes, Telegram UX or database schema unless the task explicitly asks for it.

## Current autonomous new-chat handoff (2026-11-08)
For source-only autonomous continuation read docs/assistant/RD6018_AUTONOMOUS_HANDOFF_2026-11-08.md after this AGENTS.md and the latest docs/assistant/RD6018_CURRENT_CHECKPOINT.md. Its ready prompt is docs/assistant/RD6018_NEW_CHAT_PROMPT_2026-11-08.md. It does not authorize production node104 deployment, restart or hardware acts; the receiving chat owner sets wake schedule separately.


## 2026-11-18 P0–P9 batch handoff

The owner-approved HOME-PC batch `rd6018-mod-p0p9-batch-luna-20261118-01` is documented at `.recipe-studio-local/REPORT_RD6018_P0P9_BATCH_LUNA_20261118_01.md`. It records the accepted-versus-HOLD ownership evidence, reviewed production call graph, exact modified paths, test-environment limitations, and next executable stage. P1/P2/P6/P7 remain open at their documented scopes; P8 release/physical acceptance remains HOLD. This batch did not run a separate R7.2/Codex CLI executor, commit, push, or touch node104/ESP/HA/hardware. The five canonical P0–P9 status blocks in the execution plan, master plan, handoff canon, runbook, and current checkpoint are synchronized.

## B1040 — необязательные модули и демонтаж AI (2026-11-27)

- Единственная точка подключения необязательных модулей — существующая `bot.ProductionComposition`, использующая allowlisted `runtime.optional_modules.ModuleManager`. Core Charge Engine, Safety, ExecutionPort, persistence, recovery, 900 s ESP lease и Physical Execution не регистрируются как отключаемые модули.
- Новый необязательный модуль получает отдельный пакет, явный `ModuleSpec`, `install(app)`, при необходимости `shutdown(app)`; отсутствие пакета не должно ломать импорт/композицию ядра. Не добавлять новый общий bootstrap, сканирующий произвольный Python-код plugin framework или второй цикл зарядки.
- AI можно отключить `RD6018_MODULE_AI=0` с последующим обычным перезапуском. Когда `integrations/ai` физически отсутствует в новой сборке, основное приложение обязано стартовать без него, не регистрируя AI routes/Telegram commands и не вызывая AI из зарядной политики. Удаление файлов действующего процесса, hot-unload и прямые действия менеджера по оборудованию запрещены.
- Перед приёмкой нового необязательного модуля: source/fake enabled/disabled/physically-missing tests, shutdown, зависимости на уровне явных интерфейсов, UI отсутствие при disable и Guard/ExecutionPort regression. Полный релиз/бенч node104 остаётся отдельным P3/P8 HOLD.
- Единственный актуальный P0–P9 чеклист содержит 104 пункта, 99 отмечены после source/fake B1040. Канонический блок синхронизирован в execution plan, master plan, handoff canon, runbook и current checkpoint. Принятая политика R16: OVP/OCP 1/2 — диагностические, 3/unknown nonzero fail-closed.

## Autonomous task completion

These rules apply to both the ChatGPT operator and Codex workers, within the existing user-authorized scope, canon, tool policy, and safety requirements.

- For an implementation request, inspect the actual state, perform the next useful authorized action, verify the result, and update the relevant runbook/checkpoint. A status report, plan, launched process, or one passing test is not completion.
- Continue within the assigned scope while a feasible action advances the requested outcome. Do not stop merely to ask whether to perform the next routine, reversible step. Keep updates concise, not the work.
- Diagnose the exact cause of an error using the current environment, documented interfaces and evidence. Respect tool denials and explicit approval boundaries; do not invent blockers or bypass them. Continue independent authorized work when appropriate.
- Reuse the existing owners and interfaces, avoid unnecessary layers or repeated proofs, and run tests that protect changed behavior and meaningful regressions. Do not weaken existing safeguards or confuse source acceptance with live deployment.
- Stop at actual completion, a genuine blocker, a decision requiring user authority, or a verified handoff to an existing executor. For Wake Bridge work, verify the real launch, release the chat, then accept the actual report on completion and continue with the next useful authorized task. Do not duplicate running jobs or poll indefinitely.

For RD6018, prioritize the current modularization checkpoint and meaningful ownership extraction. No task-completion instruction permits physical actuator changes, node104 deployment, weakening charge protections, or claiming physical acceptance without the canonical evidence and authorization.


## 2026-11-29 - owner decision: separate main integration from physical acceptance

The owner explicitly removed the P9 restriction on merging the accepted source into main before P3/P8 physical completion. Main is the canonical development/source baseline, not a certificate of physical acceptance. PR #189 is authorized for source integration and obsolete remote branch cleanup, preserving all ancestry and the independent research/pb-acid-nir branch. Installed node104 slot29 remains 181be822; subsequent documentation commits do not require deployment. All unfinished P3/P8 physical tests and safety requirements remain open and unchanged, including fresh Native evidence, independent OFF, 900 s lease, R16 policy, supervised energized tests and separate authorization for hardware actions. Historical merge HOLD statements describe earlier decisions and are superseded only with respect to Git integration. No physical gate is marked PASS by this decision.

## Обязательное закрытие каждого релиза (решение владельца, 2026-11-29)

Релиз не считается завершённым после одной установки. После успешного деплоя выполнить единый цикл без дополнительного запроса:
1. Проверить установленную версию, работоспособность, журнал, фактическое состояние RD по Native API; не запускать заряд ради уборки. При активной сессии не нарушать её работу.
2. Провести инвентаризацию node104: удалить только доказанно неактивные старые слоты, временные кандидаты, промежуточные файлы и отработанные тестовые материалы. Сохранить текущую рабочую версию, один проверенный предыдущий резерв отката, необходимые журналы транзакций, состояние, конфигурацию, данные АКБ и секреты.
3. Привести в порядок HOME-PC и локальный репозиторий: убрать ненужные промежуточные сборки, кэши, тестовые артефакты и дубли, не создавать архивы ради архивов. Не удалять незавершённую чужую работу, действующие материалы НИР или единственные необходимые доказательства.
4. Актуализировать AGENTS, канон, планы (если изменились), RUNBOOK и CURRENT_CHECKPOINT: точная установленная версия, приёмка, оставшиеся ограничения, результат уборки и ближайшая задача. Старые записи — история, не текущий статус.
5. Синхронизировать main с GitHub, проверить чистый Git, разобрать завершённые PR и ненужные ветки. Постоянные ветки — main и research/pb-acid-nir. НИР не изменять. Не переписывать историю Git.
6. Повторно проверить работу сервиса, наличие рабочего отката, свободное место и отсутствие лишних незавершённых операций. Зафиксировать фактический итог. При блокере релиз не считать полностью закрытым.

Процедура использует действующих владельцев деплоя и приёмки; не вводит новых разрешений, подписей, блокировок или менеджеров. Физические испытания и защиты не заменяются уборкой. Документальные коммиты после установки не требуют повторного деплоя неизменённого исполняемого кода.


## 2026-11-29 - D08 NIR source implementation, first slice

Owner requested D08 development against NIR f56e42dc11c8e482a11bb9cea177d5b97b4c679e. See docs/RD6018_D08_IMPLEMENTATION_PLAN_2026-11-29.md for F1-F5 audit, provisional requirements trace, staged implementation and acceptance matrix. Exact D08 blob contains 4863 literal question marks in place of Cyrillic; no complete requirement signoff until corrected. Existing MAIN owner now stops/reviews on timeout or exhausted recovery attempts; safety/data veto precedes timeout. Existing stage journal distinguishes profile completion, limit and target unestablished, data invalid and known safety stops from physical OFF and functional outcome. Old AGM timeout-to-MIX override is readable in archival drafts but not executable; check saved/active revisions before release. BW600 contracts and synthetic observation provider are optional and read-only; no real device, no driver or new command owner. Existing RD-only execution, safety, firmware, numeric recipe parameters unchanged except stated MAIN transition policy. Targeted combined tests 135 PASS +171 subtests before final safety-priority regression. Further work: corrected NIR text; reviewed recovery admission, explicit MIX purpose, DESULF active-time evidence, bounded Recipe Studio steps, trace and outcome UI/persistence, full exact BOT/ESP emulator cycle. No new physical acceptance or P0-P9 item advanced. No deployment or actuator action; installed slot30 be10e99f and rollback slot29 unchanged. NIR branch untouched.

Final targeted safety-priority regression: 63 PASS + 6 subtests. Full candidate CI/ESP emulator and D08 acceptance remain open.


## 2026-11-29 - D08 corrected NIR reconciliation

Pinned corrected NIR commit 830cf129bcc1a5776f73ded45fe7226825a0933f read from Git, D12.7/D08 fully restored. See docs/RD6018_D08_IMPLEMENTATION_PLAN_2026-11-29.md, "Corrected D08 source" for authoritative F1-F5, REQ-01-09, A1-A7 matrix superseding provisional interpretation; earlier tests not full acceptance. Retained existing MAIN timeout/exhaustion stop, optional BW contracts and numerical protection/profile settings. Added explicit sensor-step timeout to existing recipe schema/preflight/runner/editor/Studio; old unbounded versions readable but non-executable until new bounded revision. Existing session fault/failed receipt path requests OFF only, no replay/fallback; not proof of physical OFF. Recovery review supports confirmed loss history OR adequate ordinary charge; still descriptive, not START admission. Retired AGM timeout field removed from active catalog while historical draft reading preserved. Corrected prior CI 46236101305 failures (retired parameter catalog, generated snapshot, obsolete timeout-based MIX fixture). Combined targeted regression 184 PASS +194 subtests. A1/A3/A4/A5/A6 PARTIAL; A2 OPEN, A7 not executed. Remaining admission/model FINISH/independent MIX, qualified Native MAIN evidence, adaptive bounded DESULF, remaining phase budgets/restart, telemetry/outcome and optional BW dynamic simulator. No P0-P9 acceptance advancement, production deployment, ESP or node104 change. Installed slot30 and rollback29 untouched; NIR branch untouched. Full exact BOT+ESP emulator before separate release task, then mandatory housekeeping.


## 2026-11-29 - D08 owner correction: mandatory modularity

When in doubt, extract a cohesive responsibility into its own module. Scientific basis NIR 6d8555e93966c447cf5e396a34259a3cf6725862 D12.10-12.12. Canonical data flow: Telemetry -> SignalAnalyzer -> diagnostics / ServiceAssessment -> RecoveryDecisionPolicy -> existing native/step program -> ExecutionPort. No duplicate analytic or actuator owner, poller or database. Optional analytic extensions via existing ModuleManager; independent mandatory protections and safety lease never optional. Separate observations, hypotheses, uncertainty, function, useful effect and termination. Shared conclusion and P01-P12 policy are implemented as modules, dual phase/program budget arithmetic extracted; no live adaptive control until complete enforceable and persistent budgets. UNKNOWN allows finite reviewed observation, independently justified alternatives can move U/I both ways; budget expiry is not MIX. Existing MAIN Guard and AGM values preserved. Actual owner audit and staged work/acceptance in D08 plan, latest owner correction section. Manual/step/diagnostic/BW projections, diagnostics consolidation, durable reservations and actual policy execution remain open. Exact BOT+ESP emulator before separate release; no node104, ESP or NIR changes.
