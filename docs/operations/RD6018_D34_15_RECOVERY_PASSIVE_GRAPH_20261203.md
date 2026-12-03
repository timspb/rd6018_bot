# D34.15 — ветвящаяся композиция DESULF → пассивные D18-этапы → RECOVERY MAIN/MIX

03.12.2026. Только source/virtual; основание main 9fe64854 (D34.14 PR205, original owner positive). Нет изменений CASE-002/node104/ESP/safety lease900s. BW600/XH A1–A7 OPEN.

## Устранена искусственная зависимость от соседних стадий

Ранее специализированная положительная композиция original DESULF Step budget и original Native RECOVERY MAIN/MIX распознавалась только при непосредственной записи подряд DESULF→Native→MIX. Это не свойство электрохимии и не требование оригинального D18. Теперь между завершённым физически budgeted DESULF и следующей оригинальной RECOVERY MAIN допускаются предусмотренные программой оригинальные пассивные REST/ANALYSIS/MANUAL этапы с их max_s, max_visits, экспериментальными условиями и переходами. MIX по-прежнему является оригинальной физической частью того же Native RECOVERY; его passive D18 обзор следует непосредственно за Native. Никаких новых аппаратных SET/START или планировщиков.

Новый модуль application.research_combined_recovery НЕ выбирает программу вместо диагноста и НЕ устанавливает химические пороги. Он проверяет exact immutable original DESULF method (Step budget, recipe digest, физический terminal OFF, actual reservation/settlement/retirement), exact Native RECOVERY + independently reviewed MixObjective в том же текущем исходном battery_registry review, D18 current stage и действительную цепочку зарегистрированных D18 посещений между ними. Для каждого промежуточного пассивного этапа требуется:
- оригинальная D18 предыдущая запись с next_stage, равным следующей фактической позиции, а не место в исходном массиве;
- positive D18 COMPLETE/GOAL_REACHED/PLANNED_DOSE, не SAFETY_STOP/NO_EFFECT/DATA_INVALID;
- bounded original visit max_visits, возрастающий номер, неизменная опубликованная стадия;
- qualified original RD Native или operator source observation под original session/stage/visit (для REST/ANALYSIS реальный R18 OFF исходно проверяет original research tick).

Оригинальные D18 ветвления сохраняются: ANALYSIS может направить на RECOVERY Native только при выполненном методном условии, а иначе направить на DISPOSITION. Исходный D18 сохраняет max_total_s, max_transitions, max_visits и все аппаратные/analytical guards. Положительное разрешение Native после DESULF никогда не выводится из простого наличия имени Native/REST в программе: runtime и durable source проверяют каждый оригинальный event и physical receipt. Отсутствие хотя бы одной промежуточной записи, неквалифицированная телеметрия, неверный route target, foreign stage/visit запрещают new Native (через original service-review и canonical writer). Старые программы с непосредственным DESULF→Native/MIX продолжают работать без изменения.

## Сквозная исходная виртуальная регрессия

tests/test_d34_recovery_passive_d18_route.py фактически запускает ONE оригинальный START, R18-authenticated original DESULF with original SQLite ledger, original native passive REST (physical OFF), затем original Recovery Native MAIN / actual MIX authority, physical SET/readback/hold/verified SAFE_WAIT OFF, D18 MIX review, REST and D11 final programme disposition. Ещё одна программа добавляет ANALYSIS после пассивного OFF и вызывает оригинальный D18 condition по уже зарегистрированному исходному этапу reviewed_desulf с результатом COMPLETED: оригинальный D18 выбирает Native по MATCH, а не по жёсткому adjacent index. Отдельный положительный тест выбирает fallback ANALYSIS→DISPOSITION, когда method condition не выполнен: D18 завершает сохранённый результат уже проведённого DESULF с D11 и не включает Native/MIX. Негативные проверки портят различные evidence/route поля уже полученной реальной canonical session: новое оригинальное разрешение Native не появляется. Все шаги виртуально используют прежних owner; никакой притворной метрологии, функции АКБ или химического эффекта восстановления.

## Остающиеся контракты

Это усовершенствование универсальности D18 в пределах одного исходного RECOVERY intent и одного текущего независимо reviewed service record. Модельный NORMAL заряд до/после специального RECOVERY под этим же intent требует положительного оригинального методного контракта нескольких intent в общей сессии, которого текущий исходный service_review_v1 НЕ ИМЕЕТ. Не расширять его неявной подменой или новым START. Отдельно физическая приёмка BW600/XH A1–A7 и диагностика ёмкости/температуры/операционных свойств. Выявленное D14 изменение Ah даже при сопоставимости не доказывает причинность DESULF/MIX, долговечность или пригодность.
