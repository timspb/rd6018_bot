# D34.35 — D01 по реальным Native U/I/T с R18=OFF, без запуска заряда

Дата: 04.12.2026. База: main ce85eb269ad1e5163c546a965d7377e81445e66b (D34.34 PR #226 merged, post-merge CI 3.10/3.11/3.12 PASS). НИР: E:/CODEX/Pb-Research/PRACTICAL_SERVICE_DECISIONS.md (D13.7, D17, D18) и PRACTICAL_CHARGE_OBSERVABILITY.md (D12.2, D12.9), PRACTICAL_CHARGE_DECISIONS.md (D01).

## Практический маршрут оператора

В существующем Telegram pending-START выборе АКБ появляется одна компактная кнопка **«D01 · Измерить АКБ»**; она НЕ выбирает, не запускает и не изменяет текущую программу/уставку/intent. При нажатии исходный read-only OperatorReadSource запрашивает ровно один существующий HASS/ESP Native snapshot. Исходная проверка rd_native_observation + qualify_native_fields подтверждает свежесть Native Ubat/I/T и отдельно того же поколения R18=OFF, общий допустимый timestamp skew — из существующей канонической Native telemetry, без новых условных порогов.

Если Output не доказан OFF, HA cache, временная метка устарела, поколение или другой источник не совпали, отдельное измерение не записывается. Никогда не выдавать состояние OFF из предыдущего START/ACK/GUI или длительное отсутствие событий за доказательство. Если source квалифицирован — добавить операторский on-demand measurement в исходную battery SQLite через дополнительную append-only таблицу battery_d01_passive_rd, и вернуть фактические Ubat, ток канала RD, T внешнего датчика, epoch/время/source id. Сравнить с последним сохраненным источником этой зарегистрированной АКБ: фактические delta U, delta T и elapsed. При смене исходного registry_snapshot, невозможном ходе часов, отсутствии предыдущей точки — не считать изменения сопоставимыми; старые наблюдения не перезаписываются. **Два RD R18 OFF не доказывают открытой электрической цепи АКБ, отсутствия внешней нагрузки, тепловой релаксации, полной зарядки или химического саморазряда**. Нет вывода о SOC, C20, SOH, внутреннем КЗ, эффективности DESULF, восстановленной ёмкости и нет назначения MIX/HV.

В отчет D01 допускается только отдельная актуальная human-reviewed запись из original battery_registry, если она существует (dangerous defect, charge needed, separately reviewed adequate function); она не становится выводом самого D01. Диагностическая запись не добавляет новый service-review и не может стать полномочием на электрические действия. Физическая связь аккумулятора с выбранным battery_id устанавливается выбором оператора, не физическим распознаванием по U.

## Реализовано

- runtime/charge/evidence/passive_rd_d01.py: pure typed original Native evidence + descriptive same-ID paired calculation; original DEFAULT_CRITICAL_MAX_SKEW_S, no new chemistry thresholds.
- battery_diagnostics_d01_store.py: append-only typed on-demand battery evidence using same original database/get_db; no second recorder/poller.
- battery_diagnostics_store.py: existing initialization connects the D01 schema alongside SG and original dynamic-loop probes.
- application/passive_rd_d01.py: one OperatorReadSource.read_live(), original get_battery identity, original latest_service_review read-only; only qualified RD OFF creates append-only sample.
- runtime/ui/telegram/passive_rd_d01_report.py: one measurement and two-measurement numerical result with science limits.
- runtime/ui/telegram/start_recipe_selection_buttons.py: existing pending-START one-click callback and explicit repeat button, no additional handler owner, no START dispatch.
- tests/test_d34_operator_passive_d01.py: original virtual provenance/time/generation, Output ON and cache rejection, actual SQLite append/comparison, unrelated battery and re-registration, original Telegram pending state retention; real hardware untouched.

## Приёмка и продолжение

D01 является положительной read-only on-demand операцией в существующем Telegram, а НЕ фиктивной иммутабельной D18 программой пустых этапов. Никаких искусственных интервалов, импульсов, разрядов и новых hardware/lease контроллеров. D02 BW600/XH остаётся в ожидании реального A1–A7 и точной рассмотренной научной модели/критерия. После получения пригодных отдельных данных D01 может быть расширен независимыми SG/functional records, но не путём автоматического порога U или SOC. Node104, ESP, CASE-002, lease 900s не изменялись. Только GitHub CI/synthetic tests являются software acceptance.
