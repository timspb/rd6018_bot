# D34.32 — оригинальные заводские FINISH до и после конечного диагностического LOAD_TEST

Дата 04.12.2026. Только source/virtual; реальный node104, ESP, CASE-002 и текущий 900-секундный safety lease не менялись. Реальная аппаратная приёмка BW600/XH A1–A7 OPEN.

## Полученная функциональность

В одном исходном D18 START работает составная программа с двумя **фактически выполненными** отдельными экземплярами штатного D08 manufacturer FINISH там, где он предусмотрен моделью:

- NORMAL → оригинальный D08 FINISH №1, независимый original MAIN OFF, endpoint OFF, terminal OFF и edge watchdog ARM/CLEAR → REST → фактическая ограниченная CC-проба BW600/XH, оригинальные измерения Kelvin и весь paired физический OFF → D18 FUNCTION.
- При достаточной функции (`GOAL_REACHED`) — пропуск DESULF, повторный оригинальный Native NORMAL → оригинальный D08 manufacturer FINISH №2 с новым независимым Step/watched physical OFF → D11.
- При недостаточной (`NO_EFFECT`) — отдельно рассмотренный оригинальный бюджетированный DESULF (реальные virtual Step RESERVE/SET/SETTLE/RETIRE и физический OFF) → REST → оригинальный Native NORMAL → самостоятельный D08 FINISH №2 → D11.
- При неопределённом результате (`COMPLETED`) — повторный NORMAL + настоящий FINISH без автоматического DESULF. Никакой общей химической функции и SOC при этом не изобретается.

Оба D08 FINISH исполняются **существующими** original Step + ExecutionPort + edge watchdog owners и без второго START; у каждого отдельные основное отключение, endpoint и терминальное отключение, а также watchdog ARM/CLEAR. Проверено 6 различных OFF-witness на два заводских FINISH и 2 независимых watchdog ARM/CLEAR. Между ними работает штатный paired BW600/XH физический канал и оригинальный исходный D18 журнал. Прежняя модельная методика остаётся неизменной.

## Модульные изменения

- `runtime/charge/programs/research_postload_function_recharge.py`: вместо выдачи ошибочно безусловного плоского списка описывает `PostloadFunctionReturn` — именно исходные независимые Native, optional model FINISH, REST, D18 LOAD_TEST, оценку функции, одну условную бюджетированную специализацию, второй Native и optional factory FINISH. Пара исходных FINISH разрешается только одновременно и при одинаковом методовом профиле/источнике производителя; никакой FINISH не добавляется автоматически, если его нет в методе.
- `runtime/charge/programs/research_step_retirement.py`: исходный Step identity первого FINISH прекращается **только** при source-qualified переходе оригинального FINISH → опубликованный REST в валидированной D18 программе, а также перед вторым отдельным Native при доказанном физическом предыдущем FINISH. Все прежние CAS, физический terminal Step, три разные OFF и edge watchdog обязательны.
- `application/research_program_tick.py`: один original FINISH → D18 REST после LOAD_TEST-допущенной конструкции, удаление использованного Step identity через исходную каноническую CAS и Step проектор. Не создан новый управляющий исполнитель.
- `application/research_native_reentry.py`: учитывает, что предыдущий FINISH мог быть правильно снят ещё на пути к D18 LOAD_TEST. Перед новым NORMAL всё равно требует source-qualified D18 load, результат анализа, current independent method review, original MAIN guard, физическую подготовку XH и новый отдельный D08 FINISH plan.
- `application/research_post_normal_function.py`: устранён источник cross-session подмены: результат оригинального manufacturer FINISH теперь обязан относиться к **той же конкретной D18-сессии**, а не просто содержать непустой session ID. Обнаружено отдельным adversarial replay-тестом.
- `tests/test_d34_postload_function_manufacturer_finishes.py`: полный оригинальный virtual owner маршрут GOAL/NO_EFFECT/UNKNOWN, реальные manufacturer D08 owner и Kelvin BW/XH paired owner, 6 OFF witnesses и 2 ARM/CLEAR, отрицательные фальсификации отсутствующего FINISH, неверного terminal OFF, reused OFF, несовместимого source, повторённой чужой сессии, подмены периода отдыха и несовместимой опубликованной схемы.
- Сохранены прежние исходные D34.27/30/31 FULL, C20 и postload/D11 собственники.

## Границы интерпретации

Снятие D11-обязательства на повторный штатный заряд означает **только** подтверждённое завершение MODEL NORMAL и предусмотренного производителем FINISH после испытательного разряда. Это не доказательство 100% SOC, C20/CCA, исправности каждой банки, химического восстановления или готовности возвращать АКБ в автомобиль. Для физических испытаний требуются обычная аппаратура, проверенные каналы и физическая приёмка A1–A7. Никакой новый watchdog, второй контроллер, default уставка или искусственный handoff не внесены.

Методологическая база: `E:/CODEX/Pb-Research/PRACTICAL_ACTIVE_DIAGNOSTICS.md`, `PRACTICAL_CHARGE_DECISIONS.md`, `PRACTICAL_WORKFLOW.md`, `PRACTICAL_SERVICE_DECISIONS.md`. Следующий пользовательский шаг по приоритету: реальные опубликованные модели приложений в Telegram и автоматическая публикация типовых составных программ из оригинального набора проверенных методик, не ручная JSON-редактура.
