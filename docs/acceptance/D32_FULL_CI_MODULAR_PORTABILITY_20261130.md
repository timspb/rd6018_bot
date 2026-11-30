# RD6018 — D08/P5/P6: полная исходная CI-приёмка и восстановление границ владения

**Дата:** 30.11.2026. Репозиторий `timspb/rd6018_bot`. Исходный `main` на начало проверки: `e711b569`. Работы проводились только на HOME-PC и в программных тестах, без запуска, остановки, прошивки или изменения уставок реального RD6018/ESPHome/BW600/XH.

## Реальный результат CI

Запуск: Windows project virtualenv Python **3.14.5**, `E:/CODEX/rd6018_bot/.venv/Scripts/python.exe tools/ci_unittest_runner.py`, полный `unittest discover tests/test_*.py` через штатный CI-раннер `tools/ci_unittest_runner.py`. Это не ограниченный pytest-когорт.

- Первый полный диагностический прогон: **4 584 теста; 6 FAIL, 8 ERROR, 191 SKIP; exit 1**. Отчёт исследован по конкретным точкам отказа — он не принят как green.
- Повторный полный прогон на исправленном исходном дереве: **4 584 теста, OK (skipped=191), exit 0, 441.875 с**. Полный вывод был сохранён в локальном (gitignored) журнале `.recipe-studio-local/D32_FULL_CI_FINAL_20261130.log`; статус завершения `D32_FULL_CI_FINAL_20261130.status = EXIT=0`.
- Адресная регрессия после исправлений: P5/P6/optional/service D08 **74 PASS +31 subtests**, D109/checkpoint **31 PASS +4 subtests**, D123 owner architecture **11 PASS**, D08 Storage **2 PASS +4 subtests**, Visual Recipe Studio **10 PASS**, Native Studio **5 PASS +6 subtests**, autonomous resource lifetime **1 PASS**. Не использовать числа из отдельного теста вместо полной CI-приёмки.

## Что исправлено — без ослабления физических защит

**Модульная граница D08.** `application/operator_functional_pair.py` был назван UI-подобно и напрямую импортировал модели `runtime.charge`, нарушая сформированный P5/P6 import boundary, запрещающий зависимость `application/operator_*.py` от runtime/physical owner. Модуль перенесён в **`application/service_functional_pair_record.py`** — отдельный функциональный read/write service для существующего `battery_service_reviews`, без собственной БД, actuator, таймера или статуса. Сохранена функция `append_operator_functional_pair`; Telegram-подключение `runtime/ui/telegram/functional_pair_route.py` и потребители обновлены. Никакие электрофизические параметры не изменены. Проверки P5/P6 прошли без изменения самих правил.

**Фиксированная карта владельцев.** В `tests/test_runtime_app_namespace_contract.py` явно внесены три уже внедрённых optional-атрибута `app`: `_initial_service_assessment_route_installed` (один UI adapter), `_functional_pair_route_installed` (один UI adapter), `bw600_candidate_reader` (один read-only BW600 candidate). Три модуля-производителя зафиксированы в `CRITICAL_OWNERSHIP`; один из них никогда не является исполнительным владельцем RD/BW. Не изменён список существующих критических владельцев.

**Тестовый процесс D109.** В `tests/test_d109_main_guard_runtime.py` отрицательный случай вечного mismatch Iset теперь локально устанавливает `POSTWRITE_CONVERGENCE_S=0` **только в синтетическом тесте** через monkeypatch. Полноценный рабочий предел ожидания Native readback в `application/main_guard_transaction.py` остаётся **120 секунд**, как и последующая физическая containment-логика. Не уменьшен timeout в production.

**Работа тестов под Windows.** В `tests/test_autonomous_resource_lifetime.py` subprocess получил независимый `stdin=DEVNULL` (без сломанного унаследованного handle). В D123 архитектурных проверках и D08 guarded Storage чтение UTF-8 файлов стало явно `encoding='utf-8'`; ошибки CP1251/UnicodeDecodeError не обходятся игнорированием. В `tests/test_recipe_visual_canonical_bridge.py` и `tests/test_recipe_studio_native_ui.py` Node.js/Python subprocess получает stdin DEVNULL и явные `encoding='utf-8',errors='strict'`. Кириллические сообщения проверяются без искажения. Проверки не пропущены.

Результат первого полного CI разбит по корням: 4 D123 encode error, 2 Native Studio encode error, 2 Visual bridge encode error +1 visual Cyrillic assertion, 1 guarded Storage CP1251, 2 P5/P6 boundary, 2 namespace inventory = **14**. Число 14 соответствует 6 FAIL +8 ERROR.

## Ограничения / приёмка

- Full CI запущен на Windows Python **3.14.5**. Указанный в `.github/workflows/ci.yml` матрикс Python 3.10/3.11/3.12 на Linux **этим запуском не воспроизводился**; не утверждать его PASS без GitHub job evidence.
- Git/source integration — не производственный релиз. Установленный node104 по последней read-only инспекции — источник `be10e99fa...`, а новейший main отличается. Исполнение на физическом стенде, ESP native прошивка/сборка и A1–A7 BW600/XH остаются без полного аппаратного доказательства. A6 exact binary/producer/callsites **PARTIAL/HOLD**.
- CANON не изменён: один ExecutionPort, один владелец Safety и lease 900s, MAIN Guard 30 min, hardware OVP/OCP как наблюдение и операторское управление, software R16 OPP/unknown trip. Нового физического ON, изменения уставок, Modbus/USB/Tuya команд или обновления ESP/node104 здесь не было.

**Следующий критерий:** после фиксации source CI привести документацию и Git main в синхронный чистый вид, затем продолжать реальные A1–A7 только после появления BW600-FX/XH и отдельного аппаратного допуска; полный firmware-paired A6 пока не объявлен принятым.


### Final independent source acceptance — 30.11.2026

An additional Git-index isolated build was created from `git archive HEAD=e711b569` and **exactly 18 staged paths**, including the tracked rename `application/operator_functional_pair.py` → `application/service_functional_pair_record.py`. The retired path was explicitly absent in the clean archive, preventing the P5/P6 import boundary from being accidentally bypassed by stale source. The clean temporary tree did not contain HOME-PC dirty files or a linked `Pb-Research` directory. Windows project Python, 16 chosen owner-boundary/D08/Recipe Studio/D109/CLI/optional module test files: **140 passed, 39 subtests passed, exit 0 (133.04 s)**; temporary archive was removed.

This confirms the source's testability outside the original dirty worktree; the full 4,584-test source CI and physical release gates remain as stated above.


### 2026-11-30 — итоговая фиксация полной CI-приёмки

Исправления модульной границы D08 и переносимости тестов приняты исходным кодом и опубликованы в `main` коммитом **`1e94f35e`** (`fix(d08): restore modular service owner and full CI portability`). Проверена синхронизация `HEAD=origin/main=1e94f35e`, отслеживаемое рабочее дерево чистое, индекс без незакоммиченных изменений. Подтверждения: полный 4 584-тестовый CI exit0 и независимое Git-index испытание 140 tests/39 subtests exit0. Старый operator service-модуль физически отсутствует в новом source tree; подключение `/battery_pair` ссылается на `application/service_functional_pair_record.py`.

В установленном node104 по последней read-only проверке всё ещё `be10e99f`; `1e94f35e` **не устанавливался**. ESPHome и BW600/XH физически не изменялись, A6 firmware image и A1–A7 по-прежнему NOT_ESTABLISHED. GitHub Actions Linux Python 3.10–3.12 в этой записи не объявляются PASS: подтвердить отдельно через CI workflow evidence, не по Windows-прогону.
