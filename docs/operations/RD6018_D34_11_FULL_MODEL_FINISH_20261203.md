# D34.11 — повторный полный модельный заряд, включая штатный FINISH

03.12.2026. Только исходники/виртуальный стенд; основа D34.10c c64f4ca6, PR200 MERGED main 423a13c3. Реальный CASE-002 на node104, ESP, safety lease 900 s не трогались.

## Функциональное замыкание

Единый original START → original D18:
Диагностика → Native NORMAL (MAIN) → manufacturer FINISH → D063 REST → D18 CAPACITY #1 → Native NORMAL (MAIN) → manufacturer FINISH → D063 REST #2 → D18 CAPACITY #2 → Native NORMAL (MAIN) → manufacturer FINISH → disposition.

Это пример положительного маршрута, не обязательный КТЦ. Ни разряд, ни FINISH не возникают автоматически без точного исходного NIR метода. Если метод MAIN_ONLY, прежний Native-only маршрут сохраняется. Программы без разрядника BW600 независимы от его наличия.

В каждой из трех модельных зарядных серий:
- исходный тот же original Native PREP/MAIN с отдельным initial read_live: U батареи, Iactual до ON, температура, выбранные оригинальным методом Uset/Iset, подтвержденный Output OFF и отдельный original execution trace visit;
- собственные original текущие аналитические окна и критерии электрического завершения;
- manufacturer FINISH выполняется только через original D08 MAIN→FINISH/Step owner по original accepted battery model: физический MAIN OFF, отдельный Step session/journal, отдельный настоящий edge watchdog ARM, endpoint/trailing OFF, CLEAR с положительными readback;
- три оригинальные независимые физические OFF-ссылки (MAIN, FINISH endpoint, FINISH terminal) и manufacturer review хранятся в original D18 visit history;
- после полного D18 CAPACITY и original paired RD/BW/XH dual-OFF новый Native физический сегмент допускается без ручного повторного START; previous adaptive MAIN guard Iset не переносится в новый независимый сегмент, но все глобальные защиты, методный и аппаратный Iset лимиты остаются.

## Модульные границы

application.research_finish_existing_owner: несколько точных paired Native/FINISH с pinned identical manufacturer method, выбор по текущему идентификатору этапа, не по первому в программе. Никакого Step в D34 как второго физического исполнителя.

application.research_finish_visit_plans: immutable tuple исходных ModelFinishContinuation, полученных из **одного** original START/admission и одного pinned model. Каждый Native получает отдельные пути оригинального durable Step runner/journal, чтобы Step FINISH #1 не стал свидетельством завершения FINISH #2. Внутренний оригинальный D08 owner снова проверяет актуальный физический upper-off envelope при каждом FINISH; каждое ARM/CLEAR имеет самостоятельный оригинальный edge UUID/readback. Источник максимального физического OFF не конструируется.

runtime.charge.programs.research_step_retirement: модуль проверки положительного завершения original Step FINISH, edge watchdog clear, трех OFF witness, D18 CAPACITY FULL, finalized dual OFF, точной следующей Native стадии и прежнего session ID. Только при этой истории original canonical StepSessionIdentity освобождается внутри единственного session_atomic writer, на этапе PREP и до выбора нового Native. Нет произвольного удаления Step/прошлой истории, второго START или права авторестарта.

application.research_native_reentry: после original D18 CAPACITY FULL и положительного FINISH/Step retirement сбрасывает **только** локальные поля законченного manufacturer FINISH (Step selection, state, endpoint, edge request) и назначает следующий исходный ModelFinishContinuation. Создаёт отдельный MAIN Current Guard segment через документированный D34.10c контракт и фиксирует PREP исходным canonical writer до новых физических команд. Никакого обнуления глобального budget, fault и safety lease. Невыполненный Step, pending, или неочищенный watchdog не разрешают запуск нового Native.

application.research_capacity_preparation: допускает триады manufacturer FINISH→REST→CAPACITY из двух и более независимых зарядных серий, по одинаковому original source/model, при совпадении научно закрепленных REST/CC методов. Каждый отдельный original FINISH full-charge producer подтверждается своей фактической OFF-ссылкой и не может повторить старый результат. Дальнейший comparable scientific review D34.10b остаётся независимым от hardware owner.

application.research_native_initial_observation: read-only сохранение фактических U, I, T до original ON и выбранных target U/I в каждом D18 visit; эти данные исходят из существующего original ExecutionPort, отдельного recorder, драйвера или выдачи разрешений нет.

## Положительная виртуальная приемка и ограничения

Виртуальный original проход включает полный original FINISH (фактический original Step runner и его Native endpoint, ARM/CLEAR), реальный D063 SQLite journal, D18 CC load FULL/physical paired STOP для каждой из двух серий и третий full manufacturer FINISH; один исходный trace/session/START, 6 исходных RD enable и три независимых watchdog ARM/CLEAR. Проверки отрицательных маршрутов: Step FINISH не имеет права исчезнуть до original D18 CAPACITY FULL, faulted Step evidence не принимается, потерянный edge ARM второго FINISH останавливает программу до нового Step Output ON. Точные результаты regression и GitHub CI фиксировать отдельно.

**Не означает физическую приемку** BW600/XH A1–A7, независимой метрологии charge/REST/temp или реальной эффективности восстановления. На реальный CASE-002 не применять. DESULF/MIX/STEP смешанные программы и полностью диагностически обоснованный recovery path остаются работой следующих отдельных модулей, их нельзя активировать обходом исходного метода или safety.
