# План выпуска RD6018 / BW600 — функциональные автономные спринты

Дата: 2026-12-01. Базовый HEAD перед декомпозицией: `0414c218`. Приоритет — практически работоспособный комплекс диагностики/обслуживания АКБ, не расширение CI. Все изменения — модульно; новые контроллеры, вторые журналы, второй clock, параллельный исполнитель и искусственные подписи запрещены. Сохранить канон НИР `E:\CODEX\Pb-Research`, ветку `research/pb-acid-nir`, head `504f1d87cba1d8270d016127a923e02c4f27a503` как зафиксированный исходный ориентир до отдельной новой проверки HEAD.

## S1 — RD-only NORMAL MAIN / модельный FINISH

**Цель:** проверяемое завершение обычного заряда, корректное различение electrical endpoint / OFF request / physical OFF / manufacturer additional FINISH. Сделать отдельный типизированный bounded FINISH rule и его проверку в существующем read-only источнике, не перепрошивая исполнительную логику. **Приёмка:** low-I при CC или далёком от Utarget не признаётся endpoint; current-limit clipped не считается CV tail; неподтверждённая телеметрия, неизвестная нижняя граница и отсутствие выдержки не разрешают FINISH; exact model review сохраняется в прежнем registry, legacy читается fail-closed. Существующий MAIN → DONE и terminal OFF не меняются. Отдельная физическая программа FINISH допускается только после метода конкретного производителя и успешного source-matched full-stack dryrun.

## S2 — адаптивная RECOVERY/DESULF

**Цель:** реальные persist-reviewed P01–P12 candidate, альтернатива и их лимиты через один existing budget ledger и единственный stage owner. Сравнение исследования с independent REST и расходом upper-bound; запрещено выдавать synthetic P04 за восстановление в текущем сеансе. **Приёмка:** выбранные профили персистируют/валидируются в существующем журнале и текущей Native сессии, carry-through-OFF, RETRY без нового ON, P11 OFF работает; физический numeric Native RESERVE остаётся HOLD, пока не установлен внешний аппаратный witness.

## S3 — полное программное исполнение RD6018/ESP

**Цель:** полная программная эмуляция версии BOT + ESP (не только несколько unit tests). Проверить все обычные chemistry и intent + Native callbacks, loss/reconnect, lease 900s, crash/restart, user manual controls, execution owner, transcript and physical OFF receipt semantics. **Приёмка:** чистый согласованный source/BOT/firmware, dry-run без новых ложных completion, отчёт с точной версией; только затем вопрос о node104 deploy. Синтетическая VirtualESP — не бинарный ESP8266 и не физическая приёмка.

## S4 — BW600-FX / XH-CDC-MK, разряд и CYCLE

**Цель:** один owner-serialized load/charge switching, BW600 reader, exact mode/readback, external proof and D18 STOP, capacity/partial/load tests + mixed and cycle programs. **Приёмка:** потребление и итоговая измеренная Q/Wh обоснованы real independent OFF and firmware A1–A7; full charge/discharge direction limits and conservative through-OFF budget; no silent resume or software RUN as switch evidence. Доставленный FX и XH revision/pinout пока не квалифицированы, физические выходы без независимой приёмки не трогать.

## S5 — сервисная диагностика, HMI, полевой выпуск

**Цель:** зарегистрированная АКБ → method review → выбор ограниченного профиля → факт выполнения → независимый before/after outcome → эксплуатационное решение и журнал, понятный оператору. **Приёмка:** нет ложного C20/CCA/SOH из I(t), SG или короткого разряда; PASS/HOLD на реальном стенде, полные нормы аварийной остановки/изоляции/восстановления. Обычная автономная RD эксплуатация не блокируется бесконечным накоплением научных shadow-only механизмов.

## Правила спринтов

Работа без микроменеджмента: прочитать владельцев и НИР, внести код, прогнать таргетированную и связанную регрессию + emulator, обновить checkpoint/runbook, git diff --check, commit/push. Сообщение только по существенному результату/жёсткому блокеру, не после каждой команды. Предпочтение прогрессу функций, а не новым тестовым системам. Не расширять доверенную область без физического источника подтверждения. Не проводить действия на node104, RD6018, ESP, BW600 и XH до принятого полного dry-run.


## Зафиксированное продвижение спринтов, 2026-12-01

S1: улучшена реальная научная FINISH-стратегия: CV + отдельно методный Umin + Iset readback + hold обязательны; нет физического права ON. S4/S5: полный D18 CC CAPACITY через фактический Python `ExecutionPort` и фальшивую модель BW/XH USB+WIFI преобразуется в функциональное Qout, доказательство OFF инъецировано синтетически, не физическое. 285 Python tests/296 subtests. Коммит `02d72b94`. S3: дополнительно проведена настоящая **C++ компиляция** канонической ESPHome 2.3/2026.9.1, SHA256 dummy-only `041c5fe7...` и 82 теста/38 подтестов Python/Native contract. Физически установленная прошивка и реальное аппаратное переключение не сверялись. Документ `RD6018_S3_SOURCE_MATCHED_ESPHOME_BUILD_20261201.md`. Следующее S2: adaptive DESULF source/REST, S3 installed identity + physical; S4 actual BW/XH.


S2 checkpoint 2026-12-01: реализована сверка экспертно рассмотренных P09/P11 операций с единственным текущим SQLite Native-журналом. Владелец исполнения и протокол физического OFF не менялись; потреблённые попытки, pending, повтор/чужая фаза инвентаризируются строго с HOLD, после settled требуется REST reassessment без автоматического нового ON. 276 PASS /320 subtests. `RD6018_S2_PERSISTED_DESULF_ATTEMPT_RECONCILIATION_20261201.md`. Остаётся привязка полноценного практического RECOVERY к квалифицированному metrology/physical OFF источнику, без неё S2 не объявляется физически готовым.


S2 continuation 2026-12-01: actual Native last execution boundary fixed P11 mixed-ON/setpoint bypass; pure terminal P11 OFF preserved. Persisted DESULF journal pending now status HOLD. Combined 287 PASS /283 subtests. See `RD6018_S2_P11_LAST_BOUNDARY_HOLD_FIX_20261201.md`. S2 physical execution remains blocked pending external through-OFF and isolated REST witness, not another CI layer.


S4/S5 checkpoint 2026-12-01: D18 *paired* fully qualified physical-off capacity reports now pass directly into canonical append-only battery-service `functional_comparison` using existing writer, without manual reconstruction or secondary journal. Same battery+method+preparation, distinct test session/witness, exact temporal order, typed reviewer limits, preservation of danger/charge need and no RECOVERY repin. 242 PASS /254 subtests (related D08/D18/D19/D32/START/VirtualRD). `RD6018_S4_S5_BW600_CAPACITY_TO_SERVICE_REGISTRY_20261201.md`. Hardware A1–A7 and S3 installed ESP binary remain outside acceptance; full unittest runner blocked by tool policy and not bypassed.


S3 checkpoint 2026-12-01: реализована настоящая связка NORMAL electrical MAIN endpoint -> существующий ExecutionPort Native post-OFF proof -> окончательный журнал `NORMAL_CHARGE_COMPLETE`, с карантином при отсутствии подтверждения и проверкой смешанных команд. Это программная реализация, проверенная Python/VirtualESP (222 tests/227 subtests). Прошивка ESP8266 на реальном node104 и аппаратный upper OFF latency остаются без приёмки. `RD6018_S3_NORMAL_TERMINAL_NATIVE_OFF_20261201.md`.


S3 critical correction 2026-12-01: isolated native terminal OFF proof `af4fb5ea` was not integrated into real production `data_logger` because DONE makes `is_active=False`; new modular action gate now dispatches terminal OFF in inactive DONE under original owner lock, and genuine ManagedChargeController MAIN→DONE plus Python ExecutionPort/VirtualESP test proves path. 227 PASS /229 subtests; `RD6018_S3_DONE_TERMINAL_DISPATCH_FIX_20261201.md`. Physical node104/ESP remains unverified.


Functional integration update 2026-12-01: actual refreshed NIR branch `504f1d87`, local Pb-Research D11 endpoints and recovery, shared real PC Studio/Telegram immutable recipe creation `/recipe_quick U I minutes` (optional human label) plus readable display, and real cold-IDLE restored terminal DONE ON → existing Native confirmed OFF or quarantine. Native PC catalog stale snapshot regenerated by existing tool. Exact functional statuses recorded separately in `RD6018_FUNCTIONAL_INTEGRATION_MATRIX_20261201.md`. Model FINISH/Native numeric budget/MIX equalization still require **actual** executor integration, not accepted on physical hardware. No production deployment.


Next sprint closure, 2026-12-01: actual shared PC Studio and Telegram cyclic charge/REST authoring with no JSON/internal IDs; same canonical recipe content and digest. Existing production step-recipe stage owner executed 2 timed cycles including OFF and fresh Native R18 REST witnesses on virtual ports, durable terminal state; loss of Native while OFF/WAIT now stops and requests OFF (was skipped). Emulator now uses identical OFF/WAIT qualifier. 196 integration PASS + 151 subtests. This is **not** a BW600 discharge cycle, proof of scientific recovery, or deployment. Next primary functional integration remains actual reviewed FINISH execution in existing stage authority and Native DESULF budget owner, with physical experimental HOLD maintained.


D18/S5 user completion checkpoint 2026-12-01: measured paired CAPACITY result now visible on actual selected-battery Telegram screen via `/battery_capacity`, using current existing SQLite service revision, uncertainty+comparable method, existing post-treatment guidance, no internal IDs. Native cyclic REST guard now rejects repeated but still age-fresh callbacks and values preceding last physical receipt; real production owner and emulator share rule. Functional tests 224/105 PASS. Source only, no physical deploy; model FINISH and experimental DESULF execution still not integrated.


2026-12-01 D08 FINISH functional sprint: existing stage owner now executes exact-model reviewed FINISH software procedure on VirtualESP, using same durable step runner, typed finite manufacturer's hold/limits and strict new Native R18 after both OFFs. Current safety-cleared selected-battery Telegram `/recipe_finish` authors identical immutable PC recipe without JSON/settings. Generic physical START of FINISH remains HOLD and owner-supplied physical clock bounds absent, so no real FINISH actuation or MAIN->FINISH automatic continuation. 202 PASS/139 subtests, docs `RD6018_D08_FINISH_EXISTING_OWNER_EMULATOR_20261201.md`.


D08 following integration 2026-12-01: automatic recipe stage errors now produce durable idempotent STOP_REQUESTED and optional existing Native budget HALT via original execution owner AFTER strict fresh Native R18 OFF request. Actual stage tick->production dispatcher->VirtualESP->fsynced journal software acceptance; pending remains unresolved. 187 tests / 100 subtests PASS; `RD6018_D08_RECIPE_STOP_DURABLE_NATIVE_20261201.md`. Physical experimental execution remains blocked; not a RESERVE/SETTLE/RETIRE acceptance.


D08 Native/step budget terminal integration 2026-12-01: actual existing durable recipe runner now calls `ReviewedRecipeBudget.retire_if_completed` after verified final Output OFF, with strict current review/phase coverage, unique independent OFF settlements. Real SQLite BEGIN/RESERVE/SETTLE/RETIRE two-phase charge+REST virtual application test accepted, early missing bounds/changed review/unknown OFF/restart fail closed. 136 tests+74 subtests PASS. Only software/virtual: real Native DESULF P09/P11 adaptive follow-up, physical through-OFF bound and HW START remain HOLD. `RD6018_D08_BUDGET_FULL_VIRTUAL_RECIPE_20261201.md`.


D08 MIX software integration 2026-12-01: actual existing MAIN->MIX->delta finish hold->SAFE_WAIT with current reviewed flooded MIXING purpose accepted in production-path virtual tests; EQUALIZATION/FINISH purposes held. Physical end needs new strict Native R18 after R18 OFF, added via existing ExecutionPort and dispatcher, unqualified/mixed command quarantined. 115 tests, 51 subtests PASS. Real HV tests/deployment not done; `RD6018_D08_MIX_FULL_STAGE_NATIVE_OFF_20261201.md`.


2026-12-01 D08 budget terminal patch: exact planned SET phase/immutable operation identity and unique physical OFF receipt evidence required at RETIRE; duplicate/reordered phases no longer accepted by count equality. 161 tests, 70 subtests PASS. `RD6018_D08_BUDGET_RETIRE_PHASE_IDENTITY_20261201.md`.


2026-12-01 D32 full virtual service functional acceptance: existing one-owner RD/VirtualESP + synthetic BW/XH + D18 actual sample reducer + sequence + independent before/after Qout SQLite writer + installed Telegram result/next decision route. Negative synthetic BW OFF, ESP producer reconnect and incomparable REST prevent continuation or results. Fixed sequence's transferable `Decision`/`Result` pair: now exact latched DischargeTick with reviewed program, source coverage, repeated session exclusion. 117 PASS+161 subtests. No physical BW600/XH A1–A7, no live deployment; `RD6018_D32_COMPLETE_VIRTUAL_SERVICE_SCENARIO_20261201.md`.


2026-12-01 D18/D27–D32 scientific correction: previous D32 baseline-from-unknown-SOC test is withdrawn scientifically. Correct virtual composition: initial diagnosis, independent qualified full charge and postcharge REST before EACH optional CC capacity test, diagnosed treatment, same program/settings, final charge or reviewed retirement. D18 unknown-SOC `RESIDUAL_CHARGE` returns PARTIAL diagnostic Ah, not Cmax. D18 typed and persisted functional evidence requires charge/rest witnesses, real chronological preparation, and matched temperature/method/current; historical missing witness remains noncomparable. D27-D31 previews/ledgers are NOT preparation proof. PC Studio and Telegram warn. Physical A1–A7/NIR HW HOLD unchanged. `RD6018_D08_D18_D27_D32_SOC_METHOD_CORRECTION_20261201.md`.

Final scientific correction acceptance: 279 pytest PASS / 264 subtests PASS, diff --check PASS; existing firmware 5s fail-closed OFF retry remained unchanged (corrected test expectation). No physical BW/XH acceptance nor node104 deployment.
