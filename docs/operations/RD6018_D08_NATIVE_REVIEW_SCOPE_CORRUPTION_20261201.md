# D08 — восстановленная Native-сессия с повреждённым review scope

Дата: 2026-12-01. База: `0a446dcd`; HOME-PC source-only. Корневой принцип: один Native selector, один `ExecutionPort`, незамкнутая физическая предельная экспозиция → числовой RECOVERY HOLD.

## Реальный обход

`application/native_budget_runtime_interlock._bound_native_recovery` прежде использовал строку `SessionServiceReview.scope.startswith('native:')` как **условие необходимости проверки**. Если восстановленная сессия сохраняла действующую типизированную `NativeRecipeSessionSelection`, но scope был повреждён/заменён на `step:*`, функция возвращала `None`; приложение и `ExecutionPort` воспринимали её как непривязанную. В результате возможность сделать реальный прямой `ExecutionPort.enable()` зависела от недоверенного scope, а не наличия Native selection.

Изменение: если одновременно имеются `SessionServiceReview` и типизированный `NativeRecipeSessionSelection`, **обязательна** проверка Native связности независимо от текста review.scope. Проверяющий `inspect_native_runtime_disposition` затем отвергает несоответствие полей session, battery, intent, scope, текущей immutable registry revision и digest. Прежние действительно непривязанные step-рецепты и обычные режимы заряда не получают новый Native guard. Если Native scope есть, но Native selection повреждён, сохраняется прежний запрет.

В существующем `tests/test_d08_native_budget_runtime_interlock.py` синтетическая RECOVERY с реальной Native selection и намеренно заменённым `review.scope='step:synthetic:1'` обязана получить `native_runtime_binding_mismatch`. Через единственный физический `ExecutionPort.enable()` (VirtualESP, без Modbus ON/U/I) выполняется только запрос защитного FC06 R18 OFF с подтверждением UNKNOWN, защёлкивается текущий SessionRecoveryGuard. Эта правка не разрешает нативное числовое воздействие и не меняет ни 900-секундный ESP lease, ни алгоритм программы. Направленный комплексный тест START / Native / P09 / P11 / BW600-XH / VirtualESP: **224 passed, 161 subtests passed**, 0 failures; `git diff --check` PASS.

## Не решено программно

Купленная XH-CDC-MK ещё не прошла физическую проверку ревизии, полярности, обратного тока, реального OPEN и реакции на пропадание управления. Нет независимого nonrenewable timed cutoff, который гарантированно прекращает заряд, даже если R18=ON и Modbus FC06 OFF не проходит. Исходный существующий VirtualESP доказывает эту проблему отказовым сценарием в `0a446dcd`, но не доказывает существование аппаратного размыкателя. Никаких обещаний о bounded through-OFF или запуске числового RECOVERY. Следующий предметный шаг — аппаратная идентификация имеющейся платы, отдельно от source-only ревизий; не плодить дублирующие программные Safety-owner, а интегрировать физически принятый cutoff через существующий физический порт и durability ledger.

Node104, ESP, реальный RD6018, BW600 и силовые соединения не затрагивались.
