# D34.14 — единый original RECOVERY START: DESULF budget → Native MAIN/MIX

03.12.2026. Только source/virtual, исходная база D34.13b PR204 + merged D34.13a. Реальный CASE-002/node104/ESP/safety lease900s не трогались. BW600/XH A1–A7 OPEN.

## Что стало действительно исполняемым

Реализован первоначальный положительный специализированный маршрут при одном оригинальном START и одном original review ID/scope, без второго оборудования:

Диагностика → оригинальный физический DESULF Step с независимой ведомостью дозы и лимитами StepContainmentBounds → оригинальный verified OFF и budget SETTLE/RETIRE → D18 положительно фиксирует реальные budget_phases/OFF/отсутствие доказательства химической цели → оригинальный Native RECOVERY MAIN → оригинальный, методно/диагностически reviewed MIX с физическим SET/readback/наблюдением, при подтверждённом оригинальным authority tail → оригинальный ограниченный finish hold → исходный физический SAFE_WAIT OFF и независимый MIX witness → D18 MIX review → REST/заключение D11.

Это один из допустимых маршрутов; DESULF и MIX не выбираются автоматически только по химии или времени. Если программа не содержит обоих точно названных и обоснованных методов, прежний standalone DESULF и standalone MIX не расширяются.

### Единственный оригинальный владелец, без новой API аппаратуры

Новый application.research_combined_recovery — PURE статическая, runtime и durable проверка строгого участка DESULF→Native RECOVERY→MIX, exact pin к original Step budget, native draft, evidence/model, сам D18 journal и session_id. Никаких токенов полномочий, нового регистратора, таймера, аппаратного START или второго контроллера. reviewed_desulf_stage, reviewed_mix_pair расширены только на эту точную композицию; все иные energizing комбинации остаются под теми же original gates.

Исходный battery_registry обязан иметь ОДНО актуальное явно независимо рассмотренное основание, содержащее ВМЕСТЕ ReviewedBudgetPlan/DesulfationResearchDomain и MixObjective для того же EFB и того же original RECOVERY/CONDITIONING intent; Step scope по оригинальному service_review_v1, exact review_id и original session binding остаются неизменными. В preflight_original_research_mix новое разрешение для scope Step допустимо ТОЛЬКО при этом exact paired review. В revalidate_bound_service_review после первой budgeted Step стадии исходный review остаётся действителен только при положительном original D18 DESULF receipt с физическим OFF, законченными Step budget phases и actual transition to exact pinned Recovery Native. Так же в research_native_scope_in_document проверяется durable history до регистрации нового Native SET. Ни один scope или intent не переписывается по пути, исправления MAIN Current Guard/D18 не обходятся.

MIX по-прежнему запускается решением исходного Native MAIN authority, а не D34. Каждый аппаратный SET оригинально проходит ExecutionPort с live readback; физический MIX STOP происходит только от исходного hold authority. Если original Recovery MAIN после отдельной budgeted DESULF пытается войти в непредусмотренный ВТОРОЙ DESULF внутри Native, D34 не возвращает SET и вызывает original emergency OFF/STOP. Никакая физически неподтверждённая Step completion, отсутствующий независимый MIX objective, неустановленный budget clock/source, superseded registry review или изменение scope не выдаёт следующий START.

### Что не объявлено завершённым

Это первая положительная составная специализированная recovery программа, НЕ полный NORMAL+DESULF/MIX+CAPACITY→NORMAL. При дальнейшем подключении полного обычного заряда под одним RECOVERY intent требуется отдельная положительная модельно reviewed ступень: сейчас original Native NORMAL требует NORMAL intent и canonical service_review запрещает смену intent/scope в той же сессии. Не разблокировать это через подмену отметки stage, второй START или ручной сброс защиты. Полная физическая BW600/XH A1–A7 и метрология не приняты. Из виртуального прогона и actual original charge/REST witnesses не следует устранение PbSO4, адекватная функция или прогноз ресурса.

### Проверка

tests/test_d34_combined_desulf_mix_owner.py использует два существующих original fixtures: настоящий виртуальный SQLite battery_registry, один same actual independently reviewed ServiceReviewEvidence с desulf budget+mix objective, original RecipeSession RESERVE/SET/SETTLE/RETIRE с fixed monotonic bounds, canonical D18 cursor, оригинальный Native Recovery recipe, оригинальный MIX active authority, original controller SET+readback, independently certified MIX SAFE_WAIT OFF, D18 MIX review и final service disposition. Негативные проверки: нет оригинального независимого MIX objective или budget/source — START не разрешает никакой ON; superseded review между DESULF и RECOVERY — Native ON отсутствует; не подтверждён physical DESULF OFF — D18 не переходит; в текущей конфигурации не разрешён второй неучтённый DESULF при выходе из MAIN.

В этой source-only ветке, виртуальные факты всегда помечены test/source. Дополнительные физические операции на node104 запрещены.
