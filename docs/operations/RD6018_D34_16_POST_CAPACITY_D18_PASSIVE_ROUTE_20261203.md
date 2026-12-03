# D34.16 — настоящая составная NORMAL-программа после CAPACITY с отдыхом и анализом

03.12.2026. Только source/virtual. Исходная база main b9cb36f4 (D34.15/PR206, Python3.10/3.11/3.12 CI success). Действующая CASE-002 на node104, ESP и safety lease 900s не тронуты; BW600/XH A1–A7 OPEN.

## Закрытый положительный функциональный пробел

D34.12 впервые исполнил штатную модельную зарядку (с реальным оригинальным manufacturer FINISH), D063 REST, оригинальный D18 CAPACITY FULL, оригинальный bounded Step физический SET/terminal OFF и второй независимый штатный заряд. Однако повторный заряд допускался только по *жёсткой последовательности CAPACITY → Step* → Native*: если программа предусматривала необходимый отдых или аналитическую проверку после воздействия и перед повторным штатным зарядом, выполнение преждевременно отвергалось. Это искусственная граница, не требование химии или D18.

D34.16 расширяет оригинальную композицию на CAPACITY FULL → [Step/REST/ANALYSIS/MANUAL в моделируемой конечной последовательности] → Native NORMAL (с прежним D08 FINISH при модели), включая ограниченный оригинальным max_visits повтор пассивных стадий. Штатный D18 stage evaluator может при отдельном исходном scientific condition выбрать следующий полный модельный заряд, а при невыполнении условия непосредственно завершить обслуживание через оригинальную DISPOSITION, не включая зарядник повторно.

Происходит не обход START, а **положительное подтверждение источников уже завершённого D18 маршрута**, до нового оригинального физического Native ON:

- исходный CAPACITY D18 FULL, исходный discharge_session, paired verified RD OFF + BW OFF + load through-OFF и прочие доказательства незаменимы;
- каждый фактически исполненный Step: exact pinned Step recipe, оригинальный подтверждённый ExecutionPort native R18 OFF, допустимое COMPLETED/GOAL_REACHED/PLANNED_DOSE, строгая монотонная visit в max_visits;
- каждый промежуточный REST/ANALYSIS: собственный positive original D18 outcome, собственное Native R18 OFF с реальной квалификацией телеметрии в том же original outer session / stage / visit;
- MANUAL: фактический новый после начала этого этапа battery-specific операторский замер SG из штатного SQLite diagnostic store плюс **одновременный отдельно сохранённый qualified original Native R18 OFF**, с теми же session/stage/visit и battery_id; данные ареометра никогда не заменяют подтверждение выхода RD; чужой/source-stale/ON результат недопустим;
- каждый actual next_stage должен точно соответствовать исходному D18, а не только расположению стадий в списке. Предусмотренные ANALYSIS альтернативы допускают DISPOSITION, но не обход обязательных Step/OFF/REST;
- возвращение в модельный NORMAL под тем же original START, новая модельная эпоха MAIN Current Guard с исходным допустимым Iset только после D18 FULL, предыдущий original FINISH Step/watchdog удаляется лишь после положительного оригинального физического terminal OFF/clear. Состояние исполнения хранится прежним каноническим writer; физическое включение и SET только через original ExecutionPort, нет нового executor, watchdog, scheduler, сенсора или «повтора START».

Никакой Step сам по себе не становится доказательством устранения сульфатации. Вся postcharge научная сопоставимость основана на оригинальной независимой D14 review и D18 real paired protocol; дополнительный пассивный REST после Step не равен автоматически D063 postcharge REST для CAPACITY.

## Модульность

Переиспользован runtime.charge.programs.research_postload_step, расширен только его точный original D18 static route/positive boundary (старое имя функции сохранено для клиентов). Отдельно вынесен новый pure runtime.charge.programs.research_postload_passive, проверяющий собственный qualified Native R18 OFF для пассивного stage/visit; не reader, не recorder, не физический порт. application.research_program_start теперь направляет на специализированную Step preflight только электрические Step, не REST/ANALYSIS/MANUAL. Остальные аппаратные владельцы и оригинальная FINISH схема неизменны.

## Воспроизводимая виртуальная приёмка

tests/test_d34_post_capacity_passive_recharge.py:
1. Один оригинальный START, diagnosis → manufacturer MAIN+FINISH → D063 REST → paired D18 CAPACITY FULL → actual original bounded Step with physical OFF → D18 post-step REST → original ANALYSIS MATCH → original independent Native MAIN, same original review/session ID, MAIN Current Guard epoch reset only by positive D18 proof.
2. Продолжение до полного оригинального второго MAIN+manufacturer FINISH/watchdog cleared, D063 REST и повторного настоящего оригинального CAPACITY FULL/paired OFF; original independent scientifically comparable Qout review с явной uncertainty и оригинальный следующий final Native MAIN. Extra REST/ANALYSIS остаются в оригинальном D18 visit-history, оригинальная D14 функция не утверждает причинность восстановления.
3. D18 ANALYSIS NO_MATCH → original DISPOSITION, без дополнительного Native ON; не навязывать повторное воздействие.
4. Ограниченный оригинальным D18 max_visits повтор REST два раза, Step не повторяется, все actual Native R18 OFF visits сохраняются.
5. Настоящий виртуальный операторский MANUAL SG после Step/REST: оригинальный battery-specific SQLite замер новой пробы отдельной банки, независимо квалифицированное Native R18 OFF именно текущего MANUAL посещения, последующий оригинальный ANALYSIS и Native MAIN в той же сессии. Отрицательные проверки для другой АКБ, отсутствующего OFF, чужого session, R18 ON и неподтверждённой банки.
6. Негативные мутации исходного реального canonical checkpoint: потерянный physical Step OFF, устаревший passive source, неожиданное ON, чужая original session, перескок visit, неверное D18 next_stage, partial CAPACITY → original independent MAIN epoch недоступен.

Отдельно уже принятый D34.14/15 специализированный RECOVERY DESULF→Native MIX не менялся. **Единая NORMAL→RECOVERY→NORMAL методика с аппаратным высоковольтным DESULF/MIX остаётся OPEN** из-за исходной единственной immutable SessionServiceReview.intent/scope: обойти её с помощью NORMAL Step или изменить intent под активным оборудованием запрещено. Также реальные A1–A7 физически не приняты. Из виртуального прогона не следуют реальная эффективность химического восстановления, SOH или пригодность.

D34.16 FINISH acceptance: original D18 one START virtual programme now closes after THIRD complete original manufacturer MAIN+FINISH with original independent watchdog ARM/CLEAR and physically witnessed terminal OFF; TWO original paired D18 CAPACITY FULL, bounded Step and REST/ANALYSIS, then original final D11 DISPOSITION. No extra START; no chemical effect proof or physical BW600/XH acceptance.
