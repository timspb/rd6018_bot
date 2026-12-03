# D34.26b — Четыре действительных исходных FINISH и типизированная история DESULF между C20

Дата: 03.12.2026. Только source/virtual; основание D34.25 PR216, merge c72948469d46dc8cb36bc55ae673546e700c8a3c, CI SUCCESS Python 3.10, 3.11, 3.12. CASE-002/node104 live, ESP, физическое оборудование BW600/XH не затронуты, lease 900 s не менялся, A1–A7 OPEN.

## Закрыт положительный исходный путь

Реальный для виртуального оборудования original D18 один START, один исходный canonical charge_session, один ExecutionPort и четыре отдельные оригинальные модельные NORMAL+manufacturer FINISH с независимыми D08 Step/watchdog/physical endpoint/terminal OFF:

1. Диагностика, исходный модельный NORMAL MAIN→проверенный manufacturer FINISH, D063 REST с independent isolation, первый полный квалифицированный CC/C20 через исходного D18 paired BW/XH owner (sample Ah/Wh, actual RD/BW/path/through-OFF).
2. Второй законченный оригинальный NORMAL MAIN→manufacturer FINISH после первого C20; отдельно допущенный budgeted RECOVERY/DESULF Step с исходным budget RESERVE/SET/SETTLE/RETIRE и физическим terminal OFF, ранее исходным paired owner закрыт XH charge path перед первым SET.
3. Третий независимый NORMAL MAIN→manufacturer FINISH после DESULF, новый D063 REST и отдельный original CC/C20 FULL с тем же точным методом, но новым измерением/отключением BW/XH.
4. Финальный четвёртый original NORMAL MAIN→manufacturer FINISH после второго C20, затем D11: MODEL_CHARGE_AFTER_CAPACITY_OBSERVED, два полных C20, один original reviewed DESULF; SOC, пригодность АКБ и химическое устранение PbSO4 не доказаны.

Все четыре FINISH физически для virtual owner запускают оригинальный edge watchdog ARM/CLEAR, сохраняют свои Step runner journal paths и различные MAIN/endpoint/terminal OFF witnesses, один исходный trace ID. Все D18 Ah/Wh получены исходным наблюдателем, а не записаны как готовые события.

## Реальный пробел истории вмешательств устранён

Прежний application/research_intervention_trace.py учитывал между C20 только generic Step; оригинальный approved budgeted DESULF имеет D18 operation=desulf и ошибочно пропускался, хотя метод действительно выполнен. Новый маленький pure read-model application/research_intervention_desulf_read_model.py включает фактически выполненный original DESULF только при точном совпадении version-pinned Step recipe/digest/method, original D18 completed visit, original independent recovery-review ID, budget-retirement reference, completed phase inventory, физическом original terminal OFF и явно НЕ доказанном chemical effect. Поле intervening_original_steps теперь содержит настоящую типизированную запись original_reviewed_budgeted_DESULF с review, budget retirement и физическим OFF. Переход на новый исполнитель, другое хранилище, новый протокол, собственный регулятор или автоматическое заключение о восстановлении не вводятся.

## Проверка и границы

Положительная фактическая для virtual-схемы полная приёмка tests/test_d34_prepost_desulf_model_finishes.py: четыре отдельных original D08 MAIN/FINISH и watchdog, один исходный START, два C20 FULL_PROTOCOL_RESULT из original D18 paired BW/XH, реальные для виртуального стенда Ah/Wh и физические OFF, выполненный independently budgeted DESULF, отдельные rest epochs, original comparison и D11 после завершающего полного заряда. tests/test_d34_prepost_recovery_capacity.py также требует сохранение вмешательства DESULF в научном отчёте. COMPARABLE_REVIEWED здесь synthetic independent comparability of protocol; absolute experimental uncertainty and statistically significant recovery НЕ доказаны. Реальная аппаратная приёмка A1–A7, электрическая метрология, исходные научные методики и исходная температура/SOC отдельных реальных батарей остаются открытыми.

Следующее: самостоятельное NIR decision-based условное включение восстановления при доказанном показании, а при его отсутствии прямой положительный штатный заряд/завершение без опасного метода. Физическая приемка BW600/XH, модельно-специфичная библиотека программ и удобный интерфейс.
