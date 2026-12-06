# D34 — research agent → existing RD6018 recipe owner

Updated 2026-12-02. Scope: normal charging research recipes after a **single** safe
software release. No experiment-specific code edits, Git commits, service restart
or custom DSL. No physical commands are exposed by this exchange.

## Stable ownership

* NIR generates an immutable canonical Recipe Studio document (`id/version/steps`
  or existing native `name/version/draft`). Research hypotheses, battery identity
  and operator observations remain separate from the machine executable document.
* The existing bot checkout's `tools/research_recipe_exchange.py` invokes the
  **existing** Recipe Studio validators, atomic versioned libraries, source readback
  and original execution owner. It accepts a bounded UTF-8 JSON document from
  standard input (`--stdin`) so remote handoff requires **no temporary live file**.
* The operator/agent uses an already-authorized **SSH command execution session**
  to run the installed bot's CLI; no new web listener, daemon, Gateway route,
  queue, API token, second charger executor or direct DB write. The SSH account
  needs only the already-established filesystem access to the bot's recipe library.
* In the installed bot code `bot.py` resolves the step library relative to
  the bot distribution to `state/user_recipes`. For an installation using
  `/opt/services/rd6018-bot/app/bot.py`, that is
  `/opt/services/rd6018-bot/state/user_recipes`. Confirm the actual installed
  path and permissions before using it. Native versions reside in sibling
  `state/native_recipe_drafts`.

## Contract: one implementation, multiple versions

1. **Capabilities:** `python tools/research_recipe_exchange.py capabilities`.
   Inspect action/condition catalog, revision support, Native recipe metadata,
   actual charge limits, available recipe measurements, and unsupported features.
2. **Validate:** NIR produces `recipe.json` using its
   `prepare_recipe_submission.py` or `recipe_readback.py`, with explicit prior
   revision. On the operator-owned checkout:

   ```bash
   python tools/research_recipe_exchange.py validate \
     --library-root /path/to/isolated/user_recipes --stdin < recipe.json
   ```

3. **Publish:** once code is installed and CASE-002 is over, the operator-side
   agent may use the existing authenticated SSH command channel with JSON stdin.
   Replace `<authorized-node104-ssh-host>` with the configured host alias;
   **no** credentials or secrets are in recipe JSON or command arguments.

   ```bash
   cat recipe.json | ssh -T <authorized-node104-ssh-host> \
     '/opt/services/rd6018-bot/venv/bin/python \
      /opt/services/rd6018-bot/app/tools/research_recipe_exchange.py publish \
      --library-root /opt/services/rd6018-bot/state/user_recipes \
      --kind step --stdin --expected-previous 0'
   ```

   Use `--expected-previous 1` for v2, etc. Publication is atomic and never
   overwrites an earlier version. Exact duplicate submission is idempotent.
   Different content with the same version, missing predecessor, source policy
   violation or concurrent revision changes are rejected.
   This step **does not enable Output**.
4. **Readback:** same owner-side CLI, `readback --id <recipe_id> --version N`.
   Compare the canonical `document` and existing recipe `digest` with NIR's
   original receipt. For native drafts use `--kind native` and compare the
   canonical normalized draft, not an invented second digest.
5. **Prepare:** `prepare --id <recipe_id> --version N` provides immutable
   version/digest, initial SET, model-independent planned dose/time, and named
   remaining admission gates. It does NOT replace battery/method/temperature or
   current-source qualification.
6. **START:** select the battery, intention/profile, and exact published recipe
   version using the **existing bot Telegram/operator START** transaction.
   Operator confirmation, existing lease/physical limits and currently installed
   safety owner remain authoritative. Import, Validate, Readback, and Prepare
   cannot energize Output. Do not start CASE-002 or try to resume a stale run.
7. **Status/History/Result:** read the existing
   `state/user_recipes/_runs/<session_id>/runner.json` and `events.jsonl` via
   `status/history/result --session-id <ID>`. Only the original execution owner
   emits `PENDING/VERIFIED/COMPLETE/UNVERIFIED/INTERRUPTED/STOP_REQUESTED`.
   `COMPLETE` means terminal **recipe** OFF receipt, not full SOC or current
   R18 state. Status requires matching durable runner plus exact immutable
   document; a journal-only COMPLETE cannot grant a positive result.
   STOP_REQUESTED remains a request, never evidence of actual OFF. Research
   outcome / battery fitness is a distinct D33+operator analysis.

## Actual executable content

Canonical step recipe: 1–128 steps, `set`, `off`, `wait`; each transition uses
one bounded `after_seconds` or `voltage/current/temperature` comparison with
`timeout_seconds`. Explicit bounded cycles already work by expanding each
iteration into `SET → OFF → WAIT` (the same as `/recipe_cycle`), not by
introducing a run-time loop. Unknown sensor data stops, not falsely completes.
The `planned_exposure` view sums nominal step time, SET exposure, charge Ah and
Wh at *setpoints*; it excludes command/physical OFF latency and is not an
independent dose regulator. Model envelope/charge method still decides if those
setpoints are applicable to a particular battery.

Conditional branches, composite/trend/plateau predicates, arbitrary scripts,
manual SG as an automatic live sensor, and cyclic discharge are NOT active
step-runner capabilities. For actual model-specific MIX, DESULF, and FINISH
continue to use their existing native owners rather than forcing those methods
into generic SET/OFF timed loops. BW600 is a separate optional owner after
physical A1–A7 acceptance. Do not pretend CAPACITY from arbitrary initial SOC.

## Current acceptance

**Source:** two distinct NIR-compatible v1/v2 immutable step revisions
were published through stdin, read back and executed by
`application.recipe_existing_session.advance_in_existing_session` with the
existing durable journal and an isolated FakePort. Real ledger terminal
`COMPLETE`, history, readback and status have positive tests; changed duplicate
fails, identical duplicate does not overwrite; STOP without OFF is not marked
completed. Normal main/finish regressions remain checked.

**Installed:** not deployed; GitHub source alone does not replace the installed
bot or enable this new CLI on node104. **Hardware:** none. CASE-002, ESP, bot,
observer/D063, R7, and 900-second lease unchanged.

Next physical acceptance after CASE-002: confirm exact installed source and
recipe root, authorized one-shot SSH CLI handoff, selected version visible in
bot UI, one explicit owner START on a safe approved battery, durable journal/
current hardware verification, and operator result classification. Do not
silently activate a source-only staged release.


## D34.37 — предметная проверка практических маршрутов по НИР (04.12.2026)

Источник: E:/CODEX/Pb-Research/CHAT_MEMORY.md, CHAT_MEMORY_CASE002.md,
CURRENT_CHECKPOINT.md, PRACTICAL_WORKFLOW.md, PRACTICAL_CHARGE_DECISIONS.md,
PRACTICAL_CHARGE_OBSERVABILITY.md, PRACTICAL_RECOVERY_METHODS.md,
PRACTICAL_DISCHARGE_PROGRAMS.md, PRACTICAL_SERVICE_DECISIONS.md,
PRACTICAL_OUTCOME_ASSESSMENT.md, INTEGRATION_RD6018.md,
BW600_INTEGRATION_CONTRACT.md. Базовый source main D34.36
b9a353fdf1e547efe341efedc0b5db83fbca0be8, post-merge CI SUCCESS.
Current source-only D34.37 work: draft PR #229, branch
work/d34-37-outcome-history-method-selection.

Обозначения: **S** — реализованная source/virtual positive integration,
**H** — физическая приёмка/реальный установленный маршрут НЕ подтверждены,
**M** — модельная применимость/документ конкретной АКБ необходим,
**N/A** — аспект не требуется. Ни один S не означает приёмку оборудования.

| Метод | Диагностическое основание | Профиль | Исполнение | Аналитика окончания | Обычный/аварийный OFF | Независимый результат | Следующее действие | Композиция |
|---|---|---|---|---|---|---|---|---|
| D01 Native U/I/T, OFF | S | N/A | S read-only, installed H | N/A | N/A | Только наблюдение; эффекта нет | S D18 | Оригинальный diagnostics/read-only |
| SG побаночно | S при физическом доступе | N/A | Оператор вручную, не автоматический датчик | N/A | N/A | SG-разбаланс — вопрос для проверки | S D18 | S manual |
| D11 эксплуатационная функция | S независимый протокол | M | Самостоятельный тест/ввод; не подмена C20 | S при сопоставимости | N/A | S UNKNOWN/adequate/insufficient | S D34.37 | S disposition |
| NORMAL / MAIN CC/CV | S registry+D18 | M exact model | S original Native/ExecutionPort virtual, H installed | S model endpoint, live CV | S virtual OFF/guard, H physical | D11 отдельно от полного SOC | S D18 | S one START |
| Manufacturer FINISH | S по отдельному maker review | M FinishProgram | S original Step/watchdog virtual, H installed | S exact endpoint | S source virtual, H physical | D11 отдельно | S | S repeated |
| REST | S если нужен для измерения | M условия из метода | S D063 virtual, H actual disconnected isolation | S epoch/observations | S original separation virtual | Не доказывает unloaded без подтверждения | S | S |
| Budgeted DESULF / R02 | S independent deficit + review | M exact Step+budget/domain | S original Step and reserve/retire virtual, H physical | S bounded phase/edge | S original terminal OFF virtual, H physical | S comparison, chemical effect UNKNOWN | S D34.37, no automatic repeat | S |
| Native MIX/conditioning | S separately reviewed flooded objective | M exact model purpose, no generic HV | S original owner virtual, H physical | S original hold/SAFE_WAIT | S original physical-owner virtual, H real | D11/SG independent | S D18 | S |
| Diagnostic LOAD_TEST / partial | S known load goal | M exact source-backed D18 method pending for real model | S D18 BW/XH virtual; H BW600 A1–A7 | S bounded load / stop | S paired dual OFF virtual, H physical | D11 load function, not CCA | S conditional | S |
| C20 / capacity | S only reproducible model charge+REST+matched discharge | M exact Q protocol and BW600 | S paired virtual, H BW600 A1–A7 | S actual Ah/Wh/cutoff virtual | S paired OFF virtual, H physical | S comparable assessment, not generic SOC | S D11 | S pre/post + final charge |
| Composite one START | S D18 reviewed local method stages | M each method independent review | S real original virtual owners; H integrated live | S per-method analytic | S original controls virtual; H actual | S D11 terminal results | S, D34.37 connects post-service | S |

**Оставшиеся реальные пробелы:** (a) квалифицированный физический контур
BW600/XH A1–A7 и подключённые модельные LOAD_TEST/CAPACITY;
(b) installed versus source D34.36/37 и реальный безопасный аппаратный
маршрут после активного CASE-002; (c) модельно-специфичные положительные
источники для S02–S05/R01/R03/R04 — не подменять test JSON универсальным
методом; (d) доказательность последующего эффекта восстановления при
сопоставимых испытаниях; (e) полностью проследить battery-instance
provenance для каждого оригинального store/read model.

**D34.37 code:** original post_service_recommendation now affects read-only
next method; no further recovery on adequate function, no repeat for worsening
or unproductive outcomes, noncomparable UNKNOWN not called failure. Multiple
reviewed R02 are shown as operator alternatives, never first by catalog order.
Same battery_id can represent a replaced physical battery: existing registry
acquires stable battery_instance_id, explicit replace_instance transition;
SG/DynamicLoop/D01/recovery cycle writes attribute it. Legacy no-key rows
remain durable with UNKNOWN attribution and are not used automatically.
The current D18 and physical START owners remain unchanged.

**No physical deployment**: CASE-002 and its independent temperature guard,
node104/ESP, 900 s lease and BW600 acceptance are untouched. Draft PR #229
is NOT main; required CI and application regression remain open until verified.


## D34.38 — критерий завершения восстановления (06.12.2026)

Научное основание: E:/CODEX/Pb-Research/PRACTICAL_SERVICE_DECISIONS.md (D14 K04, D18 S03) и PRACTICAL_OUTCOME_ASSESSMENT.md. Основная цель — достаточная функция для назначения АКБ, не максимальный прирост Q или количество циклов. При сопоставимом независимом результате ADEQUATE малый прирост сам по себе **не** основание для следующего RECOVERY. Подтверждённое ухудшение сохраняет STOP_METHOD_AND_REVIEW, опасный дефект — STOP_SAFETY. Если необходимость обычного заряда или отсутствие опасного дефекта не подтверждены, это отдельные нерешённые вопросы: итоговая disposition не объявляет АКБ готовой к эксплуатации и не выдаёт START.

Используются два существующих read-only владельца: runtime/charge/evidence/post_service_recommendation.py (D11) и application/research_service_disposition.py (D18). Нового scheduler/engine/БД нет. Положительные тесты: tests/test_d08_post_service_recommendation.py и tests/test_d34_final_service_disposition.py. Source-only PR #230; реальный Node104/ESP/CASE-002, safety lease 900s и BW600 A1–A7 не изменялись. Полная CI-приёмка и физическая установка оцениваются отдельно.


## D34.39 — R01 отдельный метод по 8 критериям (06.12.2026)

| Метод | Основание | Профиль | Исполнение | Аналитика | OFF | Результат | Следующий метод | Композиция |
|---|---|---|---|---|---|---|---|---|
| R01: ограниченный дополнительный CV | Независимый post-NORMAL INSUFFICIENT; не автоматически по типу АКБ | Exact independently reviewed Step CV recipe/current_lte + timeout, battery-specific envelope, phase and total budgets | Existing original Step runner + ExecutionPort + SQLite BudgetLedger, not separate driver | Original Native actual is_cv/current under qualified source, goal requires same recorded source; goal alone never retires physical budget | Original Step terminal verified OFF + actual Native R18 OFF, full RESERVE/SET/OFF/SETTLE/RETIRE; independent physical through-OFF | Independent D11 matched function after R01; chemical effect UNKNOWN until established separately | D18 REST, relaxation/analysis, independently justified next NORMAL or specialist method | Same original START/session and original owner; positive virtual test test_d34_original_r01_cv_one_start.py; installed/physical not accepted |

NIR origin: E:/CODEX/Pb-Research/PRACTICAL_CHARGE_DECISIONS.md, D12.12 R01 is extra limited CV for an unresolved post-model charge result, distinct from R02 DESULF, standard FINISH and MIX. No generic model-specific R01 setpoints for Leoch/PITWORK are adopted from synthetic fixtures.

Positive original-owner routes audited: tests/test_d34_single_start_manufacturer_finish.py (NORMAL→FINISH), tests/test_d34_post_normal_function_branch.py (NORMAL→diagnostic→R02→REST→NORMAL), tests/test_d34_four_method_normal_desulf_mix.py (NORMAL/R02/NORMAL/MIX), tests/test_d34_original_r01_cv_one_start.py (NORMAL→R01→REST→NORMAL→D11), tests/test_d34_prepost_recovery_capacity.py (virtual D18 C20). Existing original D18 cursor; no alternate engine or database.

D18 in-program post-NORMAL function gate blocks ADEQUATE/UNKNOWN recovery fallback to R01/R02/MIX, allows independently reviewed method when INSUFFICIENT. This is separate from original D11 post-service recommendation and from actual START/port admission.

Operator route: /battery_replace ID_АКБ explicitly registers another physical battery under same card, under original START lock and only when inactive. Old SG/D01/recovery evidence is archived; new physical instance gets new instance_id. Routine card update retains specimen identity. Tests test_d34_battery_physical_replacement.py.

Status PR #231 draft; source/virtual only, CI unverified until final head. Node104, ESP, CASE-002 and lease 900s untouched. BW600/XH A1–A7 OPEN.


## D34.40 — D11 outcome while original D18 programme is running (06.12.2026)

The original D18 ANALYSIS stage consumes the *existing* independently reviewed D11 matched-function comparison AFTER the SAME physical intervention and a completed REST, not just at final programme outcome. Original source owners: Step/SQLite budget and physical OFF for R01/R02, Native MIX OFF for MIX, existing D18 cursor and qualified REST Native R18 OFF. Every comparison treatment reference matches the original retired treatment visit; post-treatment measurement timestamp is at or after the REST wall boundary captured by the ORIGINAL charge tick. Never compare monotonic Native time directly to independent measurement wall timestamps. No second database/journal/runner.

GOAL_REACHED: independently adequate function, separately verified no dangerous defect/ordinary charge need, ends specialist treatments and routes to disposition. Reviewed WORSENED: original STOP and safe OFF, no new method automatically. Reviewed INSUFFICIENT with inadequate effect: eligible for ANOTHER independently reviewed method under original admission and budget. UNKNOWN/mismatched/stale/not-reviewed: no proof of recovery or harm and no specialist actuation grant; ordinary charge if independently needed is a separate branch. No chemical recovery or causality asserted from step completion or Ah.

Positive virtual original-owner one START scenarios: tests/test_d34_post_treatment_d11_in_program.py (R01→REST→D11 adequate/worse/UNKNOWN), source-qualified Step/ExecutionPort/SQLite/D18 and same session. Code: application/research_post_treatment_function.py and existing research_program_tick/research_program_schema/research_method_bindings. SOURCE/VIRTUAL ≠ installed/physical acceptance. Node104/ESP/CASE-002 and lease 900s untouched; BW600/XH A1–A7 OPEN.


## D34.41 — positive original R02/MIX after-treatment D11 acceptance (06.12.2026)

**Functional code/virtual acceptance**, not physical: tests/test_d34_original_r02_d11_one_start.py and tests/test_d34_original_mix_d11_one_start.py. Real existing START/SQLite review/ExecutionPort virtual physical commands, actual R18 OFF, original R02 Step RESERVE/SET/OFF/SETTLE/RETIRE and Native MIX physical OFF, D18 REST, then independently reviewed matched D11 (source intervention witness and after-REST measurement). For each R02 and MIX, one outer START reaches adequate-operation GOAL_REACHED without another recovery ON, or confirmed worsening terminates original method without another ON. These are positive execution tests, not JSON/schema unit-only. D34.40 PR232 and postmerge CI2650 SUCCESS.
Unknown results remain UNKNOWN; before/after comparison requires a completed treatment, REST and matched independent function. R02/MIX evidence is not chemical restoration proof. Original physical reviewers, charge current guard, finite budgets, and operator admission are preserved. No Node104/ESP/CASE-002 or 900s lease changes. BW600/XH A1–A7 OPEN.


## D34.42 — R01: automatic current-only source-backed program catalog (2026-12-06)
D34.41 merged main 8905d693, source-only D34.42 work/d34-42-r01-catalog, issue #234. Existing battery-specific Telegram programme browser now publishes R01 only with current exact battery S01 model NORMAL + independently marked R01 Step review, finite source current-lte, original reviewed Step budget/terminal OFF. R01 is conditional post-model additional CV, not R02 and not factory FINISH. D18 after NORMAL checks function, only NO_EFFECT permits original R01; after actual OFF+REST original D11 matched function determines outcome; no new recovery for adequate/uncertain result. Optional original model recharge and maker FINISH is source-backed, not synthesized. Existing pending START, original Step/Native/SQLite/ExecutionPort, no new actuator/db/engine. Tests in tests/test_d34_r01_auto_catalog.py; technical note docs/operations/RD6018_D34_42_AUTO_REVIEWED_R01_CATALOG_20261206.md. Physical hardware untouched; safety lease 900 s; BW600/XH A1–A7 OPEN.


## D34.43 — reviewed Native MIX automatically in existing battery programme browser (2026-12-06)
Source-only branch work/d34-43-mix-catalog issue236 from main 0cde3f73 D34.42. Current independent RECOVERY/default MixObjective with exact flooded battery model is required. Native original recovery with no overrides is pinned in original library, actual Native MIX owner supplies all electrical U/I/termination, original ExecutionPort supplies verified OFF. D18 then REST → matched D11 function → disposition; Telegram existing pending START uses RECOVERY and checks review again. Review ID change causes fresh published ID and old button cannot be selected. Physical acceptance NOT established; node104/ESP/CASE-002 unchanged, safety lease 900sec, BW600/XH A1–A7 OPEN.


## D34.44 — original per-intent CONDITIONING MIX auto-catalog (2026-12-06)
D34.43 merged 7cc9eab4, postmerge CI2656 SUCCESS. The previously accepted M01 RECOVERY/default remains independent; a second CONDITIONING/default current battery_registry MixObjective source is required to publish M02. M02 pins existing original Native conditioning with no U/I override, original START selects CONDITIONING; physical MIX owner/ExecutionPort OFF, REST, matched D11 and D18 disposition remain unchanged. Old/stale M02 review not selectable. No automatic AGM/VRLA gas mix. Tests tests/test_d34_conditioning_mix_auto.py. Physical acceptance unavailable, node104/ESP/CASE-002 unchanged, safety lease 900s, BW600/XH A1–A7 OPEN.


## D34.45 — S02 original D18 short LOAD_TEST from actual independent source (2026-12-06)
D34.44 merged main 019018fd, postmerge CI2658 SUCCESS. Factory/publisher/Telegram existing catalogue now support immutable S02: exact current S01 Native NORMAL (+ maker FINISH if specified), source-reviewed REST, source-reviewed original D18 CC LOAD_TEST and use-case voltage criterion, original D11 measured use-case function and postload-charge-state review. Original ExecutionPort/paired RD/BW/XH owns physical commands. The only method source is same installed, physically qualified paired D18 owner; without accepted BW600/XH S02 is absent, ordinary RD-only unaffected. No new method database, no invented U/I/cutoff/SOC/C20. Existing virtual positive one START D18 dual OFF and D11 in tests/test_d34_s02_auto_load_test.py; synthetic acceptance not real hardware. HOME-PC read-only HID 0483:5750 enumeration returned empty, no hardware command. A1–A7, Node104/ESP/CASE002 and safety lease900 unchanged. See docs/operations/RD6018_D34_45_S02_SOURCE_BACKED_LOAD_TEST_20261206.md.
