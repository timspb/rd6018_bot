# D34.27 — заводской FINISH после самостоятельного NORMAL, следующего за MIX

Дата 03.12.2026. Только source/virtual. База: `main 45debdef` (D34.26 PR #217). CASE-002/node104/ESP, активная зарядка, safety lease 900 с не изменяются. Полевая приёмка BW600/XH A1–A7 OPEN.

## Цель и положительный исходный маршрут

Один START, одна исходная D18-сессия, один канонический writer и исходный ExecutionPort:

диагностика → исходный модельный NORMAL/заводской FINISH (фактический оригинальный D08 Step + R18 OFF, edge-watchdog ARM/CLEAR) → независимо утверждённый бюджетированный DESULF с физическим OFF → второй самостоятельно допущенный модельный NORMAL/заводской FINISH (собственная Step-сессия и отдельный edge-watchdog) → независимо утверждённый RECOVERY Native/MIX (действующие MIX SET, readback, HOLD/SAFE_WAIT и физический OFF) → D18 REST → третий отдельно допущенный полноценный NORMAL/заводской FINISH (третья Step-сессия, собственный edge-watchdog ARM/CLEAR и физический terminal OFF) → D11.

Все три штатные программы следуют *одному применимому модельному заводскому требованию* FINISH и не заменяются универсальной выдержкой по времени или простым завершением MAIN. Пять локальных review: NORMAL/default ×3, RECOVERY/DESULF scope, RECOVERY/MIX default. Раздельные идентичности методов, исходный outer intent NORMAL. MIX не автоматически означает необходимость дополнительного заряда; завершающий NORMAL+FINISH включён только потому, что он явно опубликован в данной программе.

## Исправленные реальные стыки в исходных владельцах

- `research_normal_mix_boundary.py`: переход NORMAL + заводской FINISH → независимый MIX принимает только оригинальный D18 Native terminal с непосредственно последовавшим оригинальным FINISH: совпадают exact stage/method, три различных OFF witness, физически подтверждённый последний terminal R18 OFF, завершённый Step и watchdog_clear_confirmed. Простая запись DONE или старый FINISH не годятся.
- `research_step_retirement.py`: исходная проверка отзыва старого FINISH Step расширена на явно опубликованный MIX после полного проверенного NORMAL/FINISH. Никаких новых собственников защиты или аппаратных разрешений.
- `research_program_tick.py`: старый FINISH Step завершается штатной CAS **ещё в исходном NORMAL**, после проверки watchdog+физического OFF, перед записью нового независимого RECOVERY/MIX scope. Это предотвращает конфликт `existing step recipe identity lost` при переходе в MIX. Существующий аппаратный владелец, Original Native MIX и статус единственного START сохраняются.
- `research_native_reentry.py`: новый полный заводской NORMAL/FINISH после MIX допускается через уже существующую original Normal re-entry и новый независимый MainCurrentGuard сегмент только после положительной D18 MIX retirement/REST, с отдельным Step и edge watchdog. Ранее закрытый FINISH может быть погашен после MIX только при совпадении физической истории и отсутствии активного Step.

Виртуальный E2E `tests/test_d34_postmix_manufacturer_finish.py` использует настоящий код исходных Native NORMAL, D08 FINISH, Original Step DESULF, Native MIX, ExecutionPort, R18 off CAS, edge watchdog, D18 и D11. Проверяются самостоятельные три FINISH и три пары ARM/CLEAR в одном trace ID, пять method review. Отрицательные мутации требуют отклонения подмены FINISH watchdog, физического OFF witness, исходной Native terminal и следующей дуги графа до MIX. Синтетическая физика не доказывает C20, текущий SOC, химическую эффективность восстановления, функциональную пригодность или долговременное сохранение результата.

## Дальнейшие задачи

Окончательная приемка CI Python 3.10/3.11/3.12 и совместная регрессия со всеми принятыми маршрутами; аналитический выбор штатной ветви FINISH/MIX без лишнего воздействия; пользовательский подбор и запуск опубликованных программ в GUI; физические программы после самостоятельной приемки оборудования.
