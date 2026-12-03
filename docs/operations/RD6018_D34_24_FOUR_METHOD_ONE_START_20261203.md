# D34.24 — четыре независимо утвержденных метода в одной программе D18

03.12.2026. Только source/virtual; основание D34.23 PR214, main merge 4eb034a2, PR CI PASS Python3.10/3.11/3.12. CASE-002/node104, ESP, действующий заряд и safety lease 900 секунд не изменялись. Физическая BW600/XH A1–A7 OPEN.

## Положительный функциональный маршрут

Действующие оригинальные владельцы теперь выполняют в пределах исходной единственной D18-сессии последовательно:
- исходная диагностика и original Native NORMAL model MAIN с фактическим original physical R18 terminal OFF;
- original D18 ANALYSIS принятого текущего результата;
- отдельно утвержденный бюджетированный original RECOVERY DESULF: Step RESERVE/SET/SETTLE/RETIRE и физический terminal OFF;
- original REST и последующий original ANALYSIS;
- второй самостоятельно допускаемый NORMAL Native MAIN и original физический terminal OFF;
- третий отдельно допускаемый RECOVERY Native/MIX с реальным для виртуального оборудования original ExecutionPort.apply_intent выставлением MIX V/I, fresh Native workpoint readback, оригинальным HOLD/SAFE_WAIT и physically verified MIX terminal OFF;
- принятая original D18 MIX stage completion, REST, итоговый D11.

Все действия выполняются только существующим original ExecutionPort, оригинальным бюджетным Step owner, оригинальным Native NORMAL/RECOVERY MIX owner, исходным D18 и одним каноническим writer. В исходной программе immutable inventory содержит четыре методических review: NORMAL/default, отдельно RECOVERY/Step scope DESULF с точной версией/digest, второй NORMAL/default, отдельно RECOVERY/default Native/MIX с независимым MixObjective. Один outer START, одна батарея, один trace ID, исходный outer_start_intent NORMAL. DESULF не является MIX, и один review не выдаёт полномочий другому.

## Исходная проверка

tests/test_d34_four_method_normal_desulf_mix.py: реальный original виртуальный ONE START до D11 с настоящими родными owner, оригинальным бюджетным RESERVE/SET/SETTLE/RETIRE и physical OFF, фактическим original Native normal terminal OFF, original D18 REST/ANALYSIS history, отдельным original Native recovery MIX target/SAFE_WAIT physical OFF, записью всего в единственный original canonical session. Никаких подмен original terminal результата готовым текстом. Положительные проверяемые пути: принятие всех четырех оригинальных независимых допусков и полное сквозное исполнение четырех методов.

Отсутствуют дополнительные аппаратные двигатели, scheduler, журнал, собственные ограничения в Ah/Wh и неподтверждённые универсальные электрохимические пороги. Виртуальный опыт НЕ доказывает физический SOC, восстановление PbSO4, фактическую эксплуатационную пригодность, длительное удержание результата или A1–A7 BW600/XH. Остаток: CAPACITY→RECOVERY→NORMAL, условный MIX по необходимости, завершение GUI программы, физическая метрология/приёмка.
