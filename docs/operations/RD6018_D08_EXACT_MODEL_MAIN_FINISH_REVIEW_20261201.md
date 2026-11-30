# D08 — точная модель АКБ и отдельный FINISH после MAIN

**Дата:** 2026-12-01; исходный HEAD `57e552d8`. Реализация на HOME-PC, физический стенд не затронут.

## Реализовано

Добавлен отдельный модуль `runtime/charge/evidence/manufacturer_finish_review.py` с `ManufacturerFinishReview`: точные **производитель, модель, химический тип, редакция метода, независимый документ-источник**, явная `FinishRequirement.MAIN_ONLY` или `SEPARATE_FINISH_REQUIRED`. Это **не универсальный** Ca/Ca/EFB/AGM критерий, не числовой рецепт и не обещание эффективности заряда. Пустая/неизвестная модель, редакция, источник либо неверный тип отклоняются. `finish_status` различает электрически незавершённый MAIN, рассмотренное соответствие MAIN-only и отдельно необходимый, но не выполненный FINISH. Положительное утверждение возможно **только** при точном соответствии записи зарегистрированной АКБ и реально подтверждённом MAIN electrical endpoint; даже оно не доказывает SOC/SG, C20 или причину восстановления.

Новая необязательная `ServiceReviewEvidence.manufacturer_finish_review` сохраняется через **существующий append-only** `battery_registry.record_service_review`, читается `latest_service_review` с точным типизированным восстановлением. Добавлена проверка, что производитель/модель/химия соответствуют фактическому зарегистрированному battery row перед сохранением. Старые записи без поля остаются допустимы, у них `MODEL_METHOD_UNESTABLISHED`, никогда не придумывается FINISH.

`application/main_manufacturer_finish_source.py::inspect_main_manufacturer_finish` читает актуальную запись для **текущей NORMAL-сессии**, проверяет существующий battery ID, intent, chemistry, exact `default` scope или pinned Native recipe scope, current registry snapshot, полученную рассмотренную модель. `charge_session_tick` после неизменённого единственного MAIN-owner вкладывает ответ в `recovery_shadow.trace_point.main_endpoint.model_finish` и существующий `_main_endpoint_latest` для UI support snapshot. Электрический endpoint остаётся в `main_authority`, Stage/ExecutionPort/Safety не изменены. Результат read-only (`may_actuate=False`) и не может запустить отдельный повышенный ток/напряжение.

В частности, режим `SEPARATE_FINISH_REQUIRED` означает **практически важную незавершённость** процедуры после MAIN: модельно-зависимый независимый FINISH нужно выполнить отдельно после утверждения его полного числового протокола и аппаратных границ; автоматический HV/MIX из одного флага запрещён. Ранее сделанное `MixObjective` с целью FINISH не переинтерпретируется как MIXING и не открывает его actuator owner. Existing Normal MAIN terminal OFF unchanged.

## Приёмка

Тесты на реальном изолированном SQLite проверяют сохранение/чтение в одной прежней таблице; точную модель и неподходящие источники, отдельный FINISH, legacy unestablished, stale review и native scope mismatch. Отдельно проверен **реальный `run_charge_session_tick`** на программном MAIN/Native runtime: результат проходит в прежние trace + UI snapshot без дополнительного ON/U/OFF. Вместе с текущими D08/P09/P11/Native, D18 BW600, MAIN/MIX, START, RD6018/ESP Virtual model: **223 PASS / 178 подтестов PASS** на базовой совместной регрессии; focused follow-up **21 PASS /20 подтестов PASS** после синхронизации UI, `git diff --check` PASS.

## Незакрытая функциональная граница

Это решение определяет необходимость модельного FINISH, но **не реализует отдельную исполняемую стадию FINISH с числовым профилем**. Требуется отдельный manufacturer-reviewed finite numeric procedure с явными voltage/current/duration/end/temperature ceilings, интеграция в текущий stage owner и полный BOT+ESP dry-run до реального деплоя. При отсутствии независимых manufacturer требований нельзя выводить безопасность повышенного напряжения только из химии аккумулятора. Native numeric RECOVERY RESERVE и BW600/XH physical A1–A7 remain HOLD. Node104, HA, ESP, RD6018, BW600, XH не изменялись.


2026-12-01 follow-up: The same exact-model FINISH source is also attached to the existing NORMAL terminal service_followup completion receipt on an independently accepted MAIN electrical endpoint. The original turn_off/persistence are preserved. A real charge tick with a synthetic completion owner validates trace + receipt identity and no new turn_on/set_voltage. Focused 8 PASS/6 subtests; not a new FINISH executor.


2026-12-01 live receipt correction: an exact current manufacturer MAIN_ONLY review, combined with an independently accepted MAIN electrical endpoint, now replaces generic MODEL_PROFILE_REQUIRED in original NORMAL completion service_followup with REVIEWED_MAIN_ONLY_COMPLETE. Separate manufacturer FINISH still remains required/not executed, missing/stale evidence stays unknown, and original OFF/persistence is unchanged. Actual Python charge_session_tick tests validate both alternatives and no new ON/U setpoint. Combined D08/D18/START/Native/VirtualESP regression 226 passed/178 subtests passed.
