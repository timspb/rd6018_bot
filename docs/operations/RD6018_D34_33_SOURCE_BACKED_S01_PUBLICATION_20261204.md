# D34.33 — автоматическая публикация S01 для конкретной АКБ

Дата 04.12.2026. База: main `2802dba6471733e24da50149881014bc6a776b57` (D34.32, PR #224). Исходная НИР: `E:\CODEX\Pb-Research\PRACTICAL_SERVICE_DECISIONS.md`, `PRACTICAL_WORKFLOW.md`, `PRACTICAL_CHARGE_DECISIONS.md`. **Никаких численных методик, не подтверждённых для конкретной модели, не добавлено**.

## Реальный положительный маршрут оператора

В существующем Telegram pending START для выбранной зарегистрированной АКБ появилась постоянно доступная точка «📚 Программы АКБ», даже если ранее не было опубликованных JSON-программ. При открытии каталог считывает последнюю **текущую** NORMAL/default оценку оригинального `battery_registry` и её точную `ManufacturerFinishReview`; только при совпадении `battery_id`, химии, производителя и модели создаётся версия S01 — `Штатный заряд` либо `Штатный заряд + FINISH`. Образец из НИР `research_program_examples/d34_nir_composite*.json` **синтетический, не копируется и не запускается**.

Используется один штатный `NativeRecipeDraft` `native_<chemistry>_normal` **без электрических overrides**. Граница времени Native — исходный `MAIN_FALLBACK_HOURS` (включая его настоящие уже закреплённые overrides), а не придуманное модельное напряжение, SG/CCA/ёмкость или ток. При однозначном `MAIN_ONLY` результат: `diagnose → native_main → disposition`. При документированном `SEPARATE_FINISH_REQUIRED` и наличии полного оригинального численного `FinishProgram`: `diagnose → native_main → manufacturer_finish → disposition`. Реальную работу выполняют только существующие Native/ExecutionPort/D08 FINISH/watchdog/D18/D11 через исходный START. Если модельный документ отсутствует, S01 **не публикуется**; обычный одиночный заряд остаётся доступен.

## Неизменность и состояние

Данные сохраняются только в **существующих** `NativeRecipeDraftLibrary` и `ResearchProgramLibrary`. Батарея получает стабильный ID `S01_model_normal_<hash(battery_id)>`, источник Native — `s01_normal_<hash(battery_id)>`. Повторный просмотр не пишет дубликат, сравниваются и каноническая структура, и точные зависимые immutable bindings. Изменившаяся исходная модельная методика порождает **новую** последовательную версию, не меняет историческую; каталог показывает только текущую S01, старая callback-кнопка отклоняется при изменении/устаревании модели. Статусы review `current=False`, dangerous_defect=true, чужой battery/model/chemistry, отсутствие модели/численного обязательного FINISH исключают новую публикацию. Старые опубликованные пользовательские программы не затрагиваются.

Публикация не подтверждает пригодность, не разрешает START и не выполняет ON/SET/OFF. Обязательные оригинальные START CAS, safety/lease, модельная проверка FINISH и физическая остановка сохраняются. Никакой новый аппаратный исполнитель, модель U/I/T, автоматический DESULF, MIX, LOAD_TEST или C20 в каталоге не создаётся. Для специализированных S02–S05/R01–R04/D01–D02 требуются реально рассмотренные отдельные методы, пороги и физические допуски; их нельзя честно собрать из одних синтетических примеров JSON.

## Файлы

- `runtime/charge/programs/research_service_program_factory.py` — чистый S01 композиционный конструктор, исходное значение Native, независимый maker FINISH.
- `application/research_service_program_publisher.py` — оригинальный registry → native draft → immutable research program; без новых таблиц/полномочий.
- `runtime/ui/telegram/start_recipe_selection_buttons.py` — existing browser/selection, текущая S01 и проверка версии перед preview.
- `runtime/ui/telegram/research_program_browser.py` — понятное название вместо hash, фильтрация устаревших автоматических версий.
- `tests/test_d34_auto_service_publisher.py` — положительные исходные virtual one START: MAIN_ONLY, настоящий D08 manufacturer FINISH/watchdog с физическим OFF, immutable pin + Telegram token + повторное открытие, смена ревизии без перезаписи, отсутствие реального model-review и invalidation.
- `tests/test_d34_research_program_browser.py` — регрессия для первой публикации при ещё пустом каталоге.

## Допуск реального исполнения

Только source-only/virtual испытания. Node104, ESP, CASE-002, safety lease 900 s, реальные RD6018 и BW600/XH не затронуты. `S01` может быть предложена пользователю лишь после наличия актуального модельного source; START заново проверяет исходный оригинальный admission. Физическая A1–A7 приёмка BW600/XH остаётся открытой. НИР не подтверждает опубликованные синтетические напряжения/критерии как товарные заводские профили.
