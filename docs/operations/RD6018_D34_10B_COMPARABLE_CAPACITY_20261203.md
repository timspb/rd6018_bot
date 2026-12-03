# D34.10b — повторные контрольные CAPACITY и длительное Native наблюдение

03.12.2026. Только исходники/виртуальный стенд. Base main 3ecca2249f22ad9124d0123f0227d25049d573a0 (D34.10a PR198 MERGED; CI47029688181 SUCCESS). CASE-002/node104/ESP/safety lease 900 s не изменялись.

## Фактический маршрут

**Один оригинальный START → диагностика → Native NORMAL (полный модельный заряд) → D063 REST → D18 CAPACITY #1 → Native NORMAL #2 → D063 REST #2 → D18 CAPACITY #2 → Native NORMAL #3 (финальный возврат в заряженное состояние) → disposition.** Реализован виртуальный маршрут без восстановительного воздействия между измерениями. Это проверка воспроизводимости измерений, а не эффективности восстановления.

application.research_native_reentry допускает последовательные явно именованные original Native NORMAL заряды по одной immutable pinned recipe. Каждому повторному ON обязательно предшествуют подтверждённый D18 CAPACITY FULL, оба Output OFF, переключение XH исходным paired owner и независимый fresh readback charge-path. Нет второго START/сессии, второго драйвера, базы данных или нового аппаратного owner. MAIN Guard сохраняет текущий сниженный предел без неразрешённого повышения.

application.research_capacity_preparation вводит типизированные CapacityPreparationLeg для каждой собственной тройки charge/REST/CAPACITY. Требуются одинаковые точные model scope, model charge, pinned D18 CC cutoff/current/protection и REST method, но независимые реальные OFF и D063 REST для каждого измерения. Заряд и REST с неизвестными/устаревшими доказательствами не подтверждают CAPACITY. D18 сохраняет разные discharge attempt IDs, полную исходную дозу Ah/Wh и собственный dual OFF.

application.research_capacity_comparison — отдельный read-only аналитический модуль. Проверяет два original D18 FULL, два distinct OFF и REST, согласованность модельной зарядки и идентичность научного метода. Сырые Qout/Wh доступны отдельно, но числовая разность и процент появляются **только** при наличии IndependentCapacityPairReview от независимой метрологии с точными ID двух попыток, той же pinned D18 методикой и подтверждением сопоставимости температуры и подготовки. Без этого результат COMPARABILITY_NOT_ESTABLISHED, восстановление не заявляется. Даже после научной проверки автоматически эффективность восстановления не утверждается: между этими опытами нет восстановительного воздействия. Всё в существующей history/canonical readback, без новой SQL-схемы.

runtime.telemetry.recovery_exposure_stream — оригинальный D08 интегратор Native callback перенесён в инкрементальную форму. Старый batch summarize_recovery_exposure пользуется тем же reducer, второй формулы интеграции нет. Тот же отбор эпохи/generation, монотонных stamp, Native source, readback, интервалы OFF, restart/gap/replay. Нет накопления всех callback и O(N²) полного пересчёта каждый такт; отсутствует искусственное прекращение длительного профиля при 2400 callback. application.research_observation_window вычисляет научно необходимый horizon по вложенным AND/OR листовым predicates, не весь stage max_s. Прежняя искусственная отсечка аналитических samples 2400 удалена, остаётся реальный ограниченный окном метода буфер. Все time/U/I/T/exposure лимиты, OFF и original guards сохранены.

## Границы и следующий шаг

Это синтетическая приемка исходников; реальные BW600/XH A1–A7, независимые charge/isolation/temperature providers и physical through-OFF DESULF не приняты. Повторный FINISH с отдельными per-visit original watchdog/Step receipts ещё не подключён. Для сравнения «до/после лечения» потребуется фактическое выбранное по диагностике допустимое восстановительное воздействие между двумя одинаково подготовленными CAPACITY; повышение Q при двух простых циклах не доказывает восстановление. Не модифицировать активный CASE-002 или node104.

Тесты: синтетическая двухкратная CC CAPACITY + D063 REST + исходный Native recharge в одной START, положительный и отрицательный независимый temperature reviewer; long Native >6000 callback с сохранением исходных Ah/Wh, отказ на gap/replay и неизменный D08 batch. Общий регрессионный и CI результат фиксировать отдельно только после фактического завершения.
