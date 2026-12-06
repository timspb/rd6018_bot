# D34.44 — независимый CONDITIONING MIX в исходном каталоге

Baseline: D34.43 PR #237 merged into main 7cc9eab4b3a0ec1bd4cec8e4b9ebb38c3d52d104; postmerge CI #2656 SUCCESS.

## Практическая реализация
- Расширен только существующий источник публикации M01 MIX. Два явно различных и независимо допускаемых исходных намерения: RECOVERY/default (предыдущий M01) и CONDITIONING/default (новый M02).
- CONDITIONING не наследует RECOVERY review/область/согласие. Для M02 требуется текущий отдельный battery_registry ServiceReview для intent=CONDITIONING, scope=default с точным battery_id/chemistry/capacity, подтверждённым функциональным дефицитом и независимым MixObjective для flooded конструкции. Отсутствие такого review НЕ приводит к публикации M02.
- M02 привязывает отдельный неизменяемый оригинальный Native `native_<profile>_conditioning` без переопределений U/I. Режим START устанавливается в CONDITIONING через существующий Telegram callback. Смена/отзыв conditioning-review создаёт новую идентичность или удаляет старую из текущего каталога, не изменяя RECOVERY.
- Оба режима разделяют только ранее проверенный исходный MIX-исполнитель. Именно он владеет уставками, активной фазой, оконечной логикой и физическим OFF; D18 продолжает REST → независимое сопоставимое D11 → disposition.
- Никакой новый state machine, исполнитель, сервисный реестр, DB, Telegram-панель, условие химии либо дополнительные силовые уставки не созданы.
- Сохранена прежняя идентичность M01 RECOVERY и предыдущие программы S01/R01/R02.

## Проверки
tests/test_d34_conditioning_mix_auto.py: независимая запись, публикация M02, separation/AGM по исходной библиотеке, исходный Native/ExecutionPort START, физически моделируемый MIX OFF/REST/D11 GOAL_REACHED/один START, Telegram callback, отзыв и независимость RECOVERY.
tests/test_d34_mix_auto_catalog.py: первоначальные маршруты RECOVERY без регрессии. Научные числа из фикстур не являются паспортными настройками реальных АКБ.

## Границы
Только source-only. Node104, ESP, CASE-002 не трогали, safety lease 900 s не меняли, BW600/XH A1–A7 OPEN. Реальная аппаратная приёмка НЕ подтверждена.
