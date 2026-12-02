# D34.4 — полноценный оригинальный Native NORMAL под D18 (03.12.2026)

**Исходники, отдельная ветка `work/d34-native-original-owner`; физический node104 и CASE-002 не трогать.** Это следующий позитивный маршрут после D34.3.1 `7ddb5667`. ESP safety lease 900 с и прежний физический аварийный OFF не изменяются.

## Что действительно подключено

На опубликованный составной `operation=native` с точной парой `name/version` D34 теперь может вызвать **ровно одного штатного владельца Native NORMAL**, без второго планировщика, независимого контроллера, потока или нового журнала. Полный рецепт Native состоит из его исходных PREP/MAIN/охлаждения/политики переходов и терминальной операции; это НЕ просто SET/CV. Новый самостоятельный модуль `application/research_native_existing_owner.py` закрепляет границу метода и проверку исходного типа.

После одного обычного транзакционного START (первый этап диагностика при физически OFF) original D18 `SequenceCursor` направляет к Native. При входе:
- штатный `NativeRecipeDraftLibrary` повторно выдаёт точную сохранённую версию; `select_native_recipe_version` сверяет профиль EFB/Ca/Ca/AGM, пользовательский intent и содержание pin документа с `bindings`; разрешается пока **только NORMAL** без встроенного исследовательского раннего отключения;
- тот же существующий `ExecutionPort` снова проверяет текущий контракт ESP, источник Output OFF и управляющее владение; штатная `_select_initial_auto_target` выбирает PREP либо MAIN по актуальным показаниям и применяет прежние компенсации;
- намерение включить Native записывается **до команды** в основной `charge_session.json` как `pending_native_enable_command`; вызывается исходный `port.enable`, а не отдельный исполнитель. Только `verified` закрывает pending; неопределённое ON приводит к OFF и `RECONCILE_UNCERTAIN_ON` без автоматического повтора;
- далее `application.charge_session_tick.run_charge_session_tick` делегирует **через собственный оригинальный код** PREP/MAIN/охлаждение/защиты и обработку всех original actions. D18-курсор всё время остаётся на родительской канонической сессии, в т.ч. при промежуточных `_save_session`. Отдельных тиков/тасков и физического драйвера нет;
- `runtime.production_runtime` не пропускает исходный `run_main_guard_cycle` **только пока D34 Native MAIN реально активен**; для обычного D34 Step он, как раньше, не создаёт конкурирующих SET.
- логический `Done` и `turn_off` **не завершают** этап. Нужен изначальный стандартный `normal_terminal_off_observed_v1`, записанный после физического Native R18 OFF исходным `persist_normal_terminal_off_observation`; D34 проверяет оригинальную сессию, идентичность АКБ, признак `completion_kind=terminal`, original OFF reference и отсутствие claims о полной модельной подготовке. Только после этого сохраняются original D18 history, наблюдаемые Ah/Wh и переход к штатному REST/анализу.

Составная программа с Native не разрешает соседние одновременные Step/Native/MAIN/FINISH/MIX/DESULF и не допускает повторения Native внутри этой версии композиций: это отдельные будущие границы с независимым положительным сценарием. Нормальный Step-only, D18 и ручная SG не меняются. До входа в Native-владелец и после его завершённого OFF работает остальной единый research tick. Конкурирующий START при логическом `Done`, но не завершённой D18-сессии запрещён.

## Проверки

`tests/test_d34_single_start_native_model.py` — source-only виртуальные Native данные, original pending START, original ExecutePort first ON, делегированный оригинальный charge tick, проверка одного ON; две версии одного иммутабельного Native-рецепта с оригинальным NORMAL terminal writer и отдельным CAS физического OFF; логический Done без CAS не завершает D18; после CAS REST и D34 result. Отдельно проверены потеря результата первого ON (`RECONCILE_UNCERTAIN_ON`, никакого повторного enable), конкурирующий START, несоответствующий intent. **5/5 PASS**.

В терминальном виртуальном тесте исследовательская финальная телеметрия **НЕ доказывает методический критерий окончания производителя**: тест напрямую вызывает исходный `complete_normal_charge`, чтобы проверить после него то, что D34 требует настоящего terminal receipt и не подменяет его логическим Done. Это тест передачи исходного owner endpoint в составную программу. Сам критерий MAIN проверяется отдельными исходными наборами из репозитория.

Ранее 22/22 регрессии D34.3 в отдельном worktree — PASS. Широкая приёмка и CI подлежат записи после их завершения.

## Принципиально не готово

- Отдельные `main`, `finish`, `mix`, `desulf` как независимые положительно скомпонованные этапы пока **не включены**. Метод `native` — только целая программа NORMAL стандартного владельца.
- Модельный FINISH при отдельном требовании изготовителя нуждается в действующем физическом watchdog/through-OFF контракте исходного `FinishExistingOwner` и конкретной методике. Не считать результат `native` равным доказанному model FINISH.
- D18 CAPACITY требует реальный завершённый модельный charge review, сопоставимый REST, original `ReviewedFullChargePreparation/ReviewedPostChargeRest` и физический BW/XH A1–A7. Native `Done` + OFF автоматически **не** квалифицирует ёмкость, SOC, полноту восстановления или химию. Реальный A1–A7 на node104 не выполнен.
- Не деплоить, не перезапускать бота, не прошивать ESP, не менять заряд, пороги и Output во время CASE-002. Сохранить принятую архитектуру, 900 s lease и независимый аварийный OFF.

**НИР**: экспортирует только точные версии методик, НИР не участвует в исполнении; `research_program_schema`, `research_method_bindings` и `research_program_checkpoint` — форматы передачи, original `application.charge_session_tick` и original D18 — владельцы работы.


### Acceptance update (D34.4 isolated source branch)

Full targeted D34 + D18 + legacy START + D08 MAIN/FINISH + D32 + architecture regression: **172/172 PASS** in clean isolated worktree. Latest independent D34 Native-only run after MAIN Guard stage gating: **5/5 PASS**. This acceptance is virtual/software only; model NORMAL endpoint in the handoff test is emitted by the original normal-terminal owner, not inferred from synthetic CC/CV data. Manufacturer FINISH/MIX/DESULF as independent D34 stages remain unadmitted. Commit/PR/CI status must be recorded only after GitHub confirms it. No CASE-002 or installed node104 changes.
