# D34.43 — автоматическая публикация независимо допущенного Native MIX

Baseline: D34.42 PR235 merge 0cde3f73b6bcdd2ff18de46e6c6ed50b853b400f; postmerge CI #2654 SUCCESS. Issue #236.

## Реализовано
- Новые небольшие модули только для составления исходно допустимой записи каталога: runtime/charge/programs/research_mix_service_factory.py и application/research_mix_service_publisher.py. Электрический исполнитель НЕ изменялся.
- Автоматический кандидат M01 создаётся только по текущему исходному SQLite review: точная выбранная АКБ, intent=RECOVERY/scope=default, независимый MixObjective purpose=MIXING, подтверждённая свободная жидкая фаза, применимость метода и безопасная область, отсутствие опасного дефекта, подтверждённая недостаточная функция. Нельзя считать любой EFB/Ca/Ca автоматически допущенным. AGM и неподтверждённая цель не публикуются.
- Не создаются уставки U/I/температуры. Запись pin оригинального Native recovery с overrides={}, оригинальные пределы MAIN fallback и MIX active limit применяются только как верхний D18 traversal wall-clock; физические пределы определяют прежние владельцы.
- Составная программа diagnostics → оригинальный Native RECOVERY → оригинальный MIX verified SAFE_WAIT OFF → REST → независимо сопоставимый D11 function → disposition. Не объявляется полный SOC/эффективность химического восстановления.
- Оригинальный Telegram battery-specific browser автоматически публикует M01, показывает лишь актуальный reviewed identity, вызывает тот же pending START в режиме RECOVERY. Смена оригинального review_id создаёт новую неизменяемую identity; старый callback заново проверяется и отвергается. START обязан повторно проверить физическую готовность и текущий реестр, никаких новых полномочий публикация не создаёт.
- R01/R02/S01 и ручные опубликованные программы неизменны.

## Проверки
tests/test_d34_mix_auto_catalog.py: оригинальный реальный virtual Native/ExecutionPort/SQLite/D18 MIX через физически моделируемый OFF, REST и независимый matched D11; каталог, Telegram callback, повторный показ без новой записи, ревокация, смена review, посторонняя АКБ, AGM. Виртуальная проверка не заменяет аппаратную.

## Границы
Только RECOVERY/default автоматический M01. CONDITIONING и сложные составные альтернативы не создаются по одной только химии. Node104, ESP, CASE-002 не трогали. safety lease 900s. BW600/XH A1–A7 OPEN.
