# D34.42 — автоматический выбор R01 (source-only)

Baseline: main 8905d693b7e87f3d98f16ab9ece42f45ffcccf37; D34.39–41 сохраняются. Issue #234.

## Функциональное изменение
- R01 (ограниченная дополнительная CV) не является R02/DESULF и не является FINISH производителя. Текущий независимый RECOVERY Step review должен явно идентифицировать R01 в method_reference или domain_reference, подтвердить исходную версию, бюджет и физический OFF. Один только профиль снижения тока не переименовывает Step в R01.
- Автопубликация возможна лишь при актуальной S01 с полной модельной NORMAL и, если метод требует, отдельным D08 FINISH. Публикация копирует её *проверенный* Native и maker FINISH, а не назначает числовые U/I и не создаёт исполнителя.
- Конечный критерий R01 — строго штатный finite current_lte исходного Step + оригинальный Native CV признак; физические пределы U/I/wall берутся из реестрового ReviewedBudgetPlan; START повторно выполняет весь original physical binding/preflight.
- D18: diagnose → model NORMAL → (manufacturer FINISH) → independent post-normal function review. GOAL_REACHED/UNKNOWN → disposition; подтверждённая недостаточность (NO_EFFECT) → original reviewed R01 Step/physical OFF → REST → independent D11 matched function. Достаточная функция после R01 → disposition без нового ON; NO_EFFECT после R01 → штатный модельный заряд (и D08 FINISH, если источник требует), REST, disposition. Неопределённость не объявляется восстановлением; ухудшение останавливает оригинальный метод.
- UI — существующий battery-specific Telegram browser, callback и единый pending START. Новые идентичности R01 скрывают исторические версии, если текущие допуски отозваны. R01 выбирает NORMAL intent для первого original model MAIN, последующий RECOVERY Step получает локальную независимую проверку.
- R02 publisher исключает явно маркированные R01; самописные исследовательские программы не переопределяются.

## Проверка
- tests/test_d34_r01_auto_catalog.py: реальная исходная Step/Native/SQLite/ExecutionPort виртуальная проверка auto source → immutable publication → catalog/token → original START → original model NORMAL → R01 OFF/REST → D11 qualified adequacy → D18 disposition. Ревокация, idempotency, полный maker FINISH x2.
- Regression: S01/R02, original R01, D34.40/41 D11, browser.
- Любые числовые значения виртуальных тестов не являются уставками модели для реальной АКБ.

## Границы
Не создавались второй контроллер, реестр, DB, авторизация, опасный метод по химии или запись в Node104/ESP/CASE-002. Safety lease 900 s не менялась. BW600/XH A1–A7 OPEN; физическая приёмка НЕ установлена.
