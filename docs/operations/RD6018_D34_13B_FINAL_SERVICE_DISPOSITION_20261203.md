# D34.13b — итоги полного D18 обслуживания и D11/D14 научное решение

03.12.2026. Только source/virtual. Нет изменений CASE-002/node104/ESP/safety lease900s. BW600/XH A1–A7 OPEN.

## Положительная функция

Существующий original D18 SequenceCursor на SERVICE_DISPOSITION получает read-only интерпретацию истории завершённых фактических этапов. Итог записывается в уже существующий D18 visit-history через original canonical session writer; нет второго журнала, сессии, аппаратного владельца.

application.research_service_disposition.disposition_from_original_history проверяет pinned programme и battery_id, actual current original D18 stage=disposition, не halted, fresh R18 OFF в момент закрытия (НЕ право нового START), действительный D18 CAPACITY FULL и recorded paired OFF, собственные оригинальные физические terminal receipts Step/MIX/DESULF. Завершение метода не является устранением сульфатации. Историю не заменяем; добавляем service_disposition schema1: original Q/charge/treatment visits, D14 comparable/matched statistical status, рекомендованное НЕИСПОЛНИТЕЛЬНОЕ действие и явные неизвестные function/sulfate/durability. Никакой automatic NEXT_CYCLE.

Научно корректные варианты: без сопоставимости/погрешности — REVIEW; подтверждённое ухудшение Q — STOP_METHOD_AND_REVIEW; подтверждённый рост доступной Q — ASSESS_OPERATIONAL_FUNCTION без заявления пригодности или причинности; интервал практической эквивалентности — REVIEW_UNPRODUCTIVE_METHOD при реальном Step или ASSESS_OPERATIONAL_FUNCTION без лечения. Ни один результат не разрешает новый START, заряд, разряд или treatment.

В UI /program показывается исходное научное решение, статус пригодности UNKNOWN. Отчёт из history не претендует на current hardware OFF.

## Приёмка и границы

tests/test_d34_final_service_disposition.py: оригинальный один START, Native MAIN+D08 manufacturer FINISH, D063 REST, настоящий original D18 virtual CAPACITY FULL/paired physical OFF, actual original final disposition, durable readback и UI. Второй сквозной fixture — три manufacturer FINISH, два D18 CAPACITY FULL и положительное закрытие общего D18. Чистые NIR D11 варианты observed gain/loss/unknown, false OFF и halted D18 — без выдачи разрешения.

Следующий специализированный recovery stage requires per-visit independently scoped original method review: текущая service_review_v1 атомарно удерживает единый intent/scope; original DESULF budget RECOVERY + exact Step review, original Native NORMAL требует NORMAL, MIX требует default RECOVERY objective. Подменять глобальный intent или обходить original service-review нельзя. DESULF+MIX inside NORMAL multi-cycle пока НЕ завершён. Physical A1–A7 и independent metrology не приняты. Не изменять CASE-002.
