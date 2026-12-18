# BW600 CC discharge — optional module (M1 source-only)

Single RD6018 production composition root; `ModuleManager` loads this UI plugin when explicitly enabled. **Default: disabled.** Never add a second bot/DB/ExecutionPort/hardware writer.

## Architecture / exact owners

- `runtime/discharge/cc_profiles.py`: typed PACK/CELL × STANDARD/CUSTOM resolver; C20 rated Ah unchanged for series elements. No START admission.
- `runtime/discharge/cc_measurements.py`: immutable timestamped samples and measured U·I trapezoid integrals; broken telemetry epochs or gaps are not interpolated.
- `runtime/discharge/cc_session.py`: offline policy tick and sticky STOP using existing `runtime/discharge/stop_policy.py`. Neither commands OFF nor authorizes ON.
- `runtime/discharge/cc_evidence.py`: raw evidence JSON/CSV formatting for later connection to the existing journal (no new database).
- `runtime/ui/telegram/discharge_cc.py`: selected-battery read-only menu on the original Telegram router/dashboard. The existing `battery_registry` does **not** yet store qualified C20 method, nominal pack V or series cell count; any standard preview using 12V/6 is labeled provisional. No START button.
- `runtime/ui/telegram/discharge_cc_chart.py`: adapter to the **existing** `graphing.generate_chart`, not another chart engine; refuses to hide data gaps.
- `integrations/bw600_cc/module.py`: optional installer. Different from legacy `integrations/bw600` protocol-reader candidate; no physical action.
- Existing `ExecutionPort`, D18, safety, production chart and database owners remain unchanged.

## Operator flag / gate

`RD6018_MODULE_BW600_CC=1` enables **read-only UI preview** on next production restart, subject to normal UI availability. Missing flag means disabled. **Never enables BW600 physical START, programming or local cutoff.**

Live CC requires a separately accepted BW600 Native provider, readback, qualified local cutoff, independent OFF evidence, one-writer ownership and M2 physical acceptance. XH charge/discharge interlock is separate. The installed charging runtime has not been redeployed.

## Execution

`python -m pytest tests/test_bw600_cc_mvp_profiles.py tests/test_bw600_cc_modularity.py -q`

Next: remove assumptions from registry by adding reviewed C20/series_cells/nominal voltage metadata via existing owner; connect physical BW provider only after acceptance, wire existing D18 session owner and shared recorder. No new monolithic BOT.

## M1 custom-input increment

- `runtime/discharge/cc_custom_input.py`: pure PACK/CELL custom CC parser + immutable draft; finite time/Ah/Wh budgets required.
- `runtime/ui/telegram/discharge_cc_custom.py`: `/bwcc_set PACK|CELL I Ucut minutes Ah Wh` command, read-only.
- `runtime/ui/telegram/discharge_cc_wizard.py`: expiring five-value conversational form on the **existing sole text ingress**, behind the opt-in module. No parallel catch-all; charge capacity and OFF retain priority. Forms are in-memory only, reset on restart or battery change, and never represent admission to hardware START.

## M1.3 — D18 callback-to-owner bridge (source-only)

- `application/bw600_native_cc_bridge.py` accepts **already delivered** original Native Live/Settings callbacks into one `NativeFrameStream` and delegates complete pairs to the **existing** `application.bw600_existing_discharge_tick.advance_existing_bw600_discharge` D18 reducer. No second active CC session or START authority.
- Partial callbacks are not a synthetic zero-current sample. The original owner calls `expire_unobserved()` at its qualified deadline: sticky DATA_INVALID -> original-owner STOP request. Malformed Native frame/epoch mismatch also fail-closed. An operator cancellation requests STOP immediately, even before the settings frame arrives.
- Physical stopping delegates only to `application.research_discharge_handoff.stop_original_paired_owner`. This is a request to the already-existing owner, not a local GPIO/DP104 writer or proof of independent OFF.
- `runtime/discharge/cc_d18_journal.py` formats the **authoritative D18** tick into the existing `JournalRecorder`; `cc_session.py` remains an **offline policy/integration test helper** and is **not** to be activated as another production execution engine. No new persistence.
- Historical real MCU original-frame fixtures were recorded with BW physically OFF. Their successful replay tests source parsing, not CC current polarity, metrology, physical OFF or A1–A7 acceptance.


## M1.4 — front-panel compatibility (hard requirement, 18.12.2026)

**Owner requirement:** BW600 front-panel/manual discharge must continue to work even when its optional CC bot integration is installed or observing MCU frames.

- Manual operation is **not owned by the bot**. Startup, subscription, Native reconnect, malformed frame, missing telemetry, D18 stale deadline and shutdown are **read-only** when no accepted managed-load binding exists. Never send STOP, SET, mode/CDC command, DP122 write, button lock, reboot, OTA or autostart for a manual operation.
- `runtime/discharge/cc_operation_ownership.py`: explicit `PASSIVE/MANUAL/MANAGED/UNKNOWN` ownership and a session/device/native-generation-bound reference from the existing accepted operation owner. Observed MCU RUN=ON without this binding reports `MANUAL`; it cannot manufacture control authority. This is a software-routing identity guard, **not** independent physical evidence.
- `application/bw600_native_cc_bridge.py` defaults PASSIVE and never runs D18 STOP or credits Ah for foreign/manual RUN. Only a genuinely previously admitted, explicitly bound D18 attempt can enter the qualified reducer. Its STOP delegates only to the original accepted owner, never a new DP104 writer. New generation does not reattach silently.
- `application/bw600_cc_owner_route.py` is an optional LOAD-only route through `advance_paired_existing_owner` and its **single original execution lock**. For a manual, unknown, passive or mismatched session/device/generation, it returns HOLD **without calling even the fact reader**, preventing a safety interlock proposal such as STOP_ALL from being mistakenly applied to a manual session. Existing native/physical safety of BW600 itself is untouched.
- `integrations/bw600_cc/native_observer.py` projects panel operation passively from original frame callbacks, never grants OFF or START. User-facing preview states that panel RUN remains independent.
- **Physical START still HOLD** until current ESPHome CC-command surface supports the intended ranges, and independent local cutoff/physical OFF/XH acceptance is established. ESPHome 0.17 manual compatibility must not be regressed; previously archived 0.15 contained an unconditional external RUN→STOP behavior that is explicitly forbidden in future builds.
- Source-only acceptance: fake original interlock and Native frame playback, including manual panel RUN and manual STOP/unknown/reconnect, no unexpected mutating dispatch. This does **not** qualify the actual manual front-panel hardware until real A1–A7 tests, and is not an OTA permission.


## M1.5 — полезный живой экран BW600 (18.12.2026)

- Дополнительный пункт общего Telegram-меню **«📡 BW600 сейчас»** и команда `/bwcc_live` показывают непосредственно из ESPHome Native: RUN (только если актуален), U, I, P, аппаратные счётчики Ah/Wh, отсечку, возраст MCU-показаний. Отдельная подписка кратковременная, **только чтение**, не подменяет штатный ExecutionPort и не отправляет MCU команды. Панель не блокируется.
- Конфигурация при включении опционального модуля: `RD6018_MODULE_BW600_CC=1`, `BW600_NATIVE_HOST=<адрес BW600>`, `BW600_NATIVE_API_KEY=<ключ из env.secrets>`. Не записывать API key в git или чат. Без ключа экран сообщает недоступность; charging bot продолжает работу.
- **Физически найдено устройство**: Windows mDNS `bw600-t1-bench.local` разрешился в `192.168.1.23` (прежний .26 устарел). В WSL аутентифицированный ESPHome Native 0.17-manual-compatible, MAC D0:32:E7:6A:DC:47, список сущностей PASS. Оригинальный read-only коннектор `integrations.bw600_cc.native_live.read_bw600_native_once` выполнен против реального устройства из research smoke tool, без команды управления.
- Реальный snapshot Native: **показание U=5.12 В, I=0 А, Ucut=1.7 В, но MCU report-age ~4623 секунд**. Следовательно RUN **UNKNOWN**, последнее показание **НЕ считать свежим**. Статус-экран явно показывает предупреждение. Возможно подключение одной банки, но по устаревшему U нельзя делать физические выводы. Автоматический START не разрешён.
- Следующий положительный шаг без информационной бюрократии: вернуть непрерывную свежесть MCU telemetry без вмешательства в ручной RUN и провести принятый точный hardware managed START/STOP под единственным D18. До этого `/bwcc_live` — реальный монитор, но **не** полноценная управляемая разрядная программа.


## M1.6 — positive D18 START → monitor → STOP code path (18 Dec 2026)

- Added `application/bw600_cc_cycle.py`: a **single original-session** `BW600ManagedCCCycle`, using the existing D18 attempt, existing ExecutionPort lock, original `advance_managed_cc_once` physical interlock, existing Native-to-D18 reducer, and original D18 STOP terminal validation. There is **no** second CC production session/DB/task/driver. Stages READY → START_REQUESTED → MONITORING → STOP_REQUESTED → FINALIZED; physical completion is accepted only from original independent D18 terminal, NEVER from MCU RUN/ACK alone.
- START is single-shot. The stage is latched **before** dispatching BW_ON. Network timeout or any ambiguous BW_ON exception latches STOP_REQUESTED, preventing replay on a later bot tick.
- Original-owner independent facts and `before_bw_on` admission are mandatory for BW_ON; manual/foreign BW RUN cannot create a managed cycle. Current measured cell 2.6 V under charge MUST NOT be used as a trial load setup.
- `integrations/bw600_cc/native_trial_dispatch.py` is a narrow **installed 0.17** API service provider with injected existing authenticated client; does not open another connection. Read-only authenticated service inventory confirmed actual `configure_cc_trial(dp,raw)`, `start_cc_trial(centiamp)`, `stop_cc_trial()`, `configure_uart_dp(dp,raw)`. Explicit trial is limited to 0.5 or 1.0 A on 12.2–14.5 V source with CC setpoint and 12 V cutoff, existing original acceptance and <2.5s physical snapshot. It does NOT expand firmware capability or authorize C20 3.6 A or 2 V single-bank discharge. It delegates **only** BW_ON/BW_OFF requested by the original owner. The service call does NOT establish physical OFF.
- The provider and cycle are exercised by synthetically qualified original D18 interlock tests. Neither is attached to Telegram START, node104, or real BW600 control yet; live actuation still requires A1–A7/XH and a properly isolated physical load test. Manual panel and active RD charging remain untouched. Tests cover no automatic replay after ambiguous START, disabled preflight, manual ownership and rejection of cell-voltage trial.


## M1.7 — offline-built 0.18 full CC source candidate + D18 Native service driver (18.12.2026)

- **Experimental firmware generator** maintained separately in the BW bench/research workspace: `E:\\CODEX\\Pb-Research\\tools\\bw600_make_managed_cc_candidate_20261218.py`. It copies the currently installed verified `0.17-manual-compatible` source and adds **only managed** actions `start_cc_managed`, `renew_cc_managed`, `stop_cc_managed`; 0.17 manual panel behavior, pins, UART 115200, and existing trial retained.
- Source-only 0.18 candidate was compiled on HOME-PC WSL with ESPHome 2026.11.2 for BK7238 T1-2S: **CONFIG PASS, C++ COMPILE PASS, RAM 55,692 / 262,144, flash 740,716 / 1,083,136 bytes**. Generated source and private (secret-bearing) local binaries are held in `~/bw600-t1-preflight`, **not deployed, OTA NOT invoked**.
- Candidate firmware local managed branch accepts CC 0.1–5.0 A, 12V PACK source 12.2–15.5V / cut 9–12V or 2V CELL source 1.8–3V / cut 1.5–2.2V, max 60W and 10–86,400 sec. Requires matching readback, MCU fresh OFF and CC, 30s renewable *managed-only* lease, short RUN-on confirmation, and local current/voltage/temperature/telemetry STOP rules. Device current report DP102 is **milliamps**, CC setpoint DP109 is **centiamps** (factor x10 was fixed before successful compile).
- `integrations/bw600_cc/native_managed_dispatch.py` is the corresponding production-candidate Python service adapter, with no own client/loop, accepting only the ORIGINAL D18 managed session/port and fresh independent RD OFF, XH nonconduction, matching MCU setpoint/cutoff and voltage envelope. C20 72 Ah => 3.6A, cutoff 10.5V PACK or 1.75V CELL. Reconnect/stale source, manual RUN and source voltage 2.6 V misclassified as PACK are rejected. Only original D18-qualified ticks may renew the firmware's local lease, under the same port owner lock.
- **No physical validation yet**. This 0.18 firmware is a *SOURCE CANDIDATE*, not accepted for flashing. Its MCU STOP command over UART cannot prove power interruption when UART is broken; the MCU's independent native cutoff/timer and physical XH isolation MUST be verified on a safely disconnected test rig. ESP reboot during active load may lose the volatile managed marker, so hardware timeout/cutoff is essential. Do NOT equate successful compilation with runtime safety.
- Tests: standalone new 0.18 adapter positive C20 (PACK/CELL) through original D18 guard and stop, refusal of stale/manual sources, lease renewal from original qualified D18 sample. No physical load START on currently charging single cell.

## M1.8 — ERRATUM: no artificial 5 A / 60 W limit (18 Dec 2026)

Owner rejected the 0.18 source-only prototype's made-up upper limits. **Previous 0.1–5 A, 60 W, PACK 12.2–15.5 V / CELL 1.8–3 V are SUPERSEDED. Do not deploy previous candidate.**

Actual modular BW600 manufacturer ratings: one 150 W Host is 0.02–30 A / max 150 W. Two, three or four installed 150 W boards provide 300, 450 or 600 W total and an advertised ceiling of 50 A, always subject to I×U. **Original terminals are documented for a maximum 40 A**; actual 50 A requires separately qualified suitable wiring. The product name BW600 alone does not demonstrate four installed boards or safe wire/current capability.

- A new immutable physical assembly type in runtime/discharge/bw600_capability.py requires independently reviewed installed board count and computes the genuine nominal current/power envelope. It never assumes the 600 W configuration just from the product name.
- Full CC Native provider uses the actual reviewed hardware assembly. It no longer imposes 5 A / 60 W or fixed 12 V/2 V software voltage windows. Actual MCU support 1–200 V, CC method's own cutoff and original physical admission still apply.
- Research source-only firmware generator accepts required --power-modules {1,2,3,4}; each output is a distinct source candidate, with corresponding real 30 A / 150 W (Host1) or up to 50 A / 600 W (Host4) electrical ratings. Correct fixed-point units: DP101/112 cV, DP109 cA, DP102 mA. Real power limits are W, not fabricated 60 W. Physical assembly/cable/thermal acceptance remains mandatory.
- Local proof: 98 tests PASS plus 6 subtests. Host1 30A / 2.6 V passes nominal board-power calculations; 12A / 12.8 V is rejected because 153.6W > real 150W Host; Host4 nominal 50A / 12.0V fits 600W before the separate wiring gate. No physical load test or OTA was performed.
- TUYA: Tuya Cloud and SmartLife/OEM radio firmware were removed. The installed 0.17 ESPHome still uses a **local UART driver** named tuya solely to decode the original ATORCH MCU's existing 55 AA serial DP protocol 101–122. This is not a cloud connection, application, account or external service. No Tuya cloud control path is added by this branch. Removing the MCU's on-wire format would require changing the MCU firmware, not removing a cloud application.
- Manual BW600 front-panel control remains independent. Existing charging battery and current single-cell voltage monitoring untouched. No production deployment until correct physical assembly and wiring are proven.

## M1.9 — actual D18-owned MCU programming + one START intent (18 Dec 2026)

- Positive firmware-independent preparatory route implemented as `integrations/bw600_cc/native_managed_setup.py`: the existing authenticated ESPHome Native client writes only the necessary original MCU datapoints in order: mode DP108=CC, CC setpoint DP109, cutoff DP112, hardware timer DP110, fast-refresh DP122. It **does not** create another transport, engine, scheduler or DB.
- The **original ExecutionPort task-reentrant guard is held across each write and independent MCU physical readback**. Prior to every write and after every write it requires current MCU report/connection generation, independently observed manual LOAD OFF, independently verified RD OFF and nonconducting XH path. This avoids overwriting settings when the panel has taken ownership. No response ACK substitutes for a newer MCU report: evidence reference must change and raw setting must match. Timeout, stale connection or foreign RUN latches a no-replay configuration failure. This does **not** call BW600 STOP on a foreign panel RUN.
- Real device's DP110 is **0.01 hour per integer count = 36 seconds**; duration 20h translates to raw=2000. A timer longer/shorter than the reviewed duration is never accepted at START. Native protocol maximum DP110=9959 yields 99.59h hardware timer range; this is a genuine MCU protocol restriction, not an invented power/current cap. For sub-36s trial durations hardware resolution is 36s and ESP software timer remains the earlier stop, so independent termination requires physical testing.
- `application/bw600_cc_cycle.py` now exposes one original D18 START transaction: first program and confirm MCU settings via the owner, then D18 guarded BW_ON in the **same original owner lock**; no intermediate operator confirmation and no retry of uncertain START. The 0.18 full-CC driver supports actually rated 30A/150W Host or correctly configured expansions. All START still requires real original A1-A7 acceptance and XH proof; **not deployed**.
- A full positive synthetic test uses 30A CC and 1.75V cutoff for CELL, confirms five settings plus exactly one managed START, and proves manual RUN takeover after a setpoint write aborts before BW_ON. Latest targeted suite: **118 PASS + 6 subtests PASS**.
- Offline 0.18 Host1 and Host4 firmware candidates were both rebuilt and compiled SUCCESS after adding equality of MCU timer DP110 to the requested reviewed duration, so that a remote START cannot silently rely on a hardware timer with a different value. Active real ESPHome remains 0.17; no OTA or physical actuation. 
