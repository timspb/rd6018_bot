# RD6018 / D08 — исполняемая ограниченная адаптация DESULF P09

**30.11.2026. Направление A — только RD6018 + действующая ESPHome.**
Источник: `E:/CODEX/Pb-Research/PRACTICAL_RECOVERY_METHODS.md` D12.8–D12.11,
`PRACTICAL_CHARGE_OBSERVABILITY.md` D12.9–D12.10,
`PRACTICAL_CHARGE_DECISIONS.md`, `INTEGRATION_RD6018.md`,
НИР ref `504f1d87cba1d8270d016127a923e02c4f27a503`.
Это исходная программная реализация, **не** разрешение нового силового режима на node104.

## Функция НИР → фактический владелец → изменение → приёмка

| Функция | Реальный владелец/предыдущий пробел | Новое исходное поведение | Критерий |
| --- | --- | --- | --- |
| P09 — CC при достижении рассмотренной рабочей границы U | `runtime.charge.runtime.recovery_scaffold.apply_desulfation_authority_tick`; раньше только фиксированный stage duration | При `CONTINUE` и текущем safety owner предлагает **однократное уменьшение Iset**; никаких увеличений U/I | Реальный Native R17=CC, Output R18=ON, реальный U и Iset, одна Native generation и подтверждённая pinned версия |
| Научно оправданная альтернатива, не новый универсальный профиль | `runtime.charge.programs.native_recipe_parameters/session` | `charge.desulfation.cc_boundary_v` и `lower_current_c_rate` допускаются **только** вместе с уже закреплёнными исходными `base_voltage_v/current_c_rate`, Ca/Ca/EFB recovery/conditioning. Zero/default = OFF; AGM/DIAGNOSTIC/NORMAL не получают новых параметров | Профиль конкретной АКБ и метод проверены отдельно; меньше текущего лимита, 0.01A представимость; отсутствие данных = no new action |
| Независимые измерения и научный диагноз | `runtime.telemetry.accumulator.recovery_exposure_sample`, прежний `SignalAnalyzer`, `assess_desulf_response` | `runtime.charge.strategy.desulf_workpoint.decide_lower_current` потребляет **уже существующий** Native snapshot; не измеряет массу PbSO4/SOC/Q и не присваивает восстановление | Недостоверный Native, CV, replay/interrupted, текущая неустойчивая стадия → HOLD/STOP; признанный unsafe сигнал и stage limits имеют приоритет |
| Физическая проверка установки | Единственный `ExecutionPort.execute_controller_actions` и штатный `GuardExecutionOwnerLock` | `application.desulf_verified_reduction` выполняет уменьшение через `port.program_current`; revalidate текущего battery/review/immutable pinned native, до записи проверяет R18, Native Iset, независимую Safety, после ждёт **новый Native Iset в той же device/key/generation**, лишь затем возвращает VERIFIED | Отрицательный response или stale Native не является ACK. Повтор той же ступени при уже сниженном Iset не подаёт новый ток |
| OFF при неопределённом физическом результате | Прежний emergency OFF и Native recovery-clearance owner | `application.desulf_off_containment` сначала запрашивает emergency OFF. **ACK OFF не означает физического OFF**: успешным считается только независимое последующее Native свидетельство `VerifiedOffEvidence`; иначе старый recovery guard удерживает quarantine, никакого auto resume | Неподтверждённый readback, смена Native epoch, отмена во время записи, ошибка исполнителя → аварийный OFF и карантин до реальной recovery-clearance |
| Существующий режим управления и история | `application.charge_session_tick`, `application.controller_action_execution` | В пределах прежней системы `actions.desulf_workpoint` попадает в уже существующий trace; подтверждённое снижение актуализирует `_phase_current_limit`. Не добавлены планировщик, цикл, исполнение, дополнительная таблица или периодический poller | Действующий DESULF/SAFE_WAIT/MAIN переход и MAIN Guard/профили AGM остаются прежними |

## Важные ограничения

1. Это **P09 — один ограниченный вариант вниз по току**, а не полностью законченный P01–P12 adaptive DESULF. P01/P02/P07 STOP и контроль конечной длительности уже существовали. **P11** — самостоятельный выбор нового воздействия и необходимых диагностических пауз, физически и научно рассмотренных сессией — **не реализован**. Его нельзя имитировать случайной ступенью напряжения.
2. Действующая `review_automatic_start` по-прежнему отклоняет отдельный необеспеченный `desulfation_domain` с `numeric_domain_budget_not_executable`. Действующие START/Safety не обходятся. Для P09 необходимо current reviewed метод/рецепт и конечная исходная стадия; новые силовые верхние границы не вводились. Лимиты P03 (wall/active/Ah/Wh/attempt) для произвольных новых восстановительных операций не получили автоматического допуска.
3. После успешного Native Iset текущая RAM-копия `_phase_current_limit` обновляется; в историческом canonical session это поле **не имеет самостоятельного явного persisted proof**. После сбоя полное воспроизведение активного P09 процесса и гарантия отсутствия повторной эскалации в чужом restoration path требуют отдельной проверки. До её завершения новый P09 не считать подходящим для unattended physical release.
4. Не утверждать, что уменьшение I или изменение зарядоприёмности доказывает уменьшение PbSO4. Для эффекта необходимы сравнимые независимые функциональные измерения и установленная эксплуатационная цель; `UNKNOWN` остаётся UNKNOWN.
5. Цифры 72Ah/16.3V/1.44→0.72A в тестах — **искусственный пример**, не новый рецепт конкретного Leoch или другого аккумулятора. Ни AGM/GEL, ни устройства без конкретно подтверждённого безопасного метода не переводятся на этот профиль. Значения рабочей AGM не пересматривались.
6. Исполнение самого P09 не зависит от BW600; направление B, его физические A1–A7 и автономный cutoff разрядной нагрузки не являются gate для обычной RD-only программы.

**Предметная приёмка**: последовательность `existing DESULF tick → qualified Native CC snapshot → immutable pinned workpoint → single ExecutionPort.program_current → fresh same-generation native Iset → existing phase current limit`, повторное окно без повторной команды, невалидная/подменённая provenance и Superseded review без I-write, ошибка после сеттера → запрос OFF и карантин до независимого R18, сохранение существующих MAIN/AGM/STOP и normal charge без P09.

**После source acceptance**: завершать ещё не реализованный P11 и физически проверяемую bounded-recovery admission в существующем программном контуре, затем полноценный RD6018-only BOT+ESP dry-run и отдельно допускаемые пользовательские физические испытания. Реальных команд на node104/ESP/RD6018 в этой задаче не отправлялось.
