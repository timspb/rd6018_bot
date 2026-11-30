# D08 — MAIN/FINISH: действие после электрического завершения и отдельная проверка полезной функции

**Дата:** 2026-12-01. **База:** `2c9226d3`. Источники НИР: `E:/CODEX/Pb-Research/PRACTICAL_CHARGE_DECISIONS.md` D11/D12.3/D12.12, `PRACTICAL_CHARGE_ENDPOINTS.md`, `PRACTICAL_CHARGE_OBSERVABILITY.md`; матрица `docs/operations/RD6018_RD_ONLY_FUNCTIONAL_MATRIX_20261130.md` A.2.

## Реализована практическая функция

Разделён электрический результат MAIN и следующее действие обслуживания. Новый узкий модуль `runtime/charge/evidence/main_finish_followup.py` принимает **результат уже существующего** Native `assess_main_endpoint`, не измеряет заново, не решает ON/OFF и не меняет заряжаемый ток/напряжение.

- `PROFILE_COMPLETE`: документирует фактическое электрическое завершение существующего профиля; следующая задача — `VERIFY_FUNCTION` (сопоставимые измерения функции, отдых, SG там, где технически применима, либо независимый нагрузочный тест), `functional_assessment=UNKNOWN`, `manufacturer_finish=MODEL_PROFILE_REQUIRED`. Не приравнивает достижение CV-tail к 100% SOC, доказанной Q или равномерной плотности.
- `CURRENT_LIMITED`: `REVIEW_CURRENT_LIMIT` — отсечённый Iset нельзя выдавать за свободный CV tail; `CC/CV_IN_PROGRESS`: `CONTINUE_MAIN` по существующему алгоритму, без новых часов и порогов.
- `DATA_INVALID/UNKNOWN`: `RECHECK_TELEMETRY`; `LIMIT_STOP`: `REVIEW_LIMIT_STOP`; `SAFETY_STOP`: `REVIEW_SAFETY`; `TARGET_UNESTABLISHED`: `REVIEW_UNESTABLISHED_TARGET`; переход в MIX/DESULF/AGM/SAFE_WAIT: `REVIEW_STAGE_TRANSITION`, не ложное «АКБ восстановлена».

`application/main_endpoint_projection.py` добавляет `service_followup` в **уже существующую** `host._main_endpoint_latest` и `recovery_shadow.trace_point.main_endpoint`. В `runtime/charge/runtime/normal_completion.py` настоящий NORMAL terminal action дополнительно содержит `service_followup` и расширенный `log_event_sub` с `service_next=VERIFY_FUNCTION` и `manufacturer_finish=MODEL_PROFILE_REQUIRED`. Штатная `TerminalPersistenceRequest(DONE_COMPLETION_TERMINAL, DONE_OUTPUT_OFF)` и existing physical `turn_off` сохраняются без изменений; включение MIX/DESULF/FINISH не вводится.

## Принцип model-dependent FINISH

В текущем зарегистрированном Native-драфте нет нормативно верифицированной завершённой карты FINISH для конкретной модели батареи. Поэтому система **не придумывает** норматив U/I/time/SG из названия химии. `MODEL_PROFILE_REQUIRED` — явная прикладная потребность отдельного модельного FINISH; это не блокировка прежнего NORMAL и не новый device admission. Следующая разработка — структура документированного manufacturer FINISH для конкретной модели и его связь с зарегистрированной АКБ и существующей Native recipe, а не universal threshold. Действующий AGM алгоритм не менялся.

## Приёмка

Unit: все категории NEXT_STEP, строгий typed input, независимый functional UNKNOWN. Integration: настоящий `run_charge_session_tick` с невалидным clipped CV даёт `REVIEW_CURRENT_LIMIT` в trace/UI; существующий NORMAL terminal completion выдаёт `VERIFY_FUNCTION`, модельный FINISH остаётся отдельным, физическая команда только OFF. Регрессия MAIN/native/P09/DESULF/START/full-stack VirtualESP: **114 passed, 86 subtests passed**, 0 failures; `git diff --check` PASS. Это программная и виртуальная приёмка, не физический опыт.

**Никаких изменений node104, HA, ESP, реального RD6018 и силовых цепей.** Независимый physical timeout для числового RECOVERY остаётся OPEN, но не мешает научно-программной разработке MAIN/DESULF/MIX и сервисной аналитики.
