# D34.2 — execution-bound research conditions and canonical session readback

Date: 2026-12-02, started at accepted main `499d20db`. Owner request:
functional composition locally, one original START, no duplicate executor or
history store, no repeated human confirmation for an admissible stage, actual
RD/BW source readings and model parameters, CASE-002 physically untouched.

## What this source sprint implemented

1. **Active-endpoint contract**, separate from hardware envelope and routing:
   `runtime/charge/analytics/research_active_stage.py` pure
   `inspect_active_stage`, with `completion.goal`, `completion.dose`,
   `completion.no_effect_after_s`, stage/program time budgets and bounds,
   using existing local samples on *each invoking owner tick*. Returns
   `GOAL_REACHED|PLANNED_DOSE|NO_EFFECT|RUNNING|DATA_INVALID|AWAIT_DATA|LIMIT`
   plus `request_existing_owner_off`. It NEVER operates the port.
   Original owner must issue OFF and verify its physical receipt before D18
   permits next stage. No inference of complete manufacturer MAIN or FINISH
   from an arbitrary experimental current threshold.
2. **RD telemetry from actual existing Native projection**:
   `application/research_program_observation.py` reuses
   `runtime.telemetry.native_observation.qualify_native_fields` and
   `runtime.telemetry.accumulator.recovery_exposure_sample`, giving
   `battery_voltage_v` vs `output_voltage_v`, actual `current_a`,
   `output_power_w`, `set_voltage_v`, `set_current_a`, `is_cv/is_cc`,
   `regulation_code`, Output R18 and raw protection code, `temperature_c`.
   Qualify RD lifetime Ah/Wh counters separately; never mistake them for
   program-specific dose. SG carries battery, bank, sample temperature,
   timestamp, original manual database reference. D18 BW observation remains
   separate and inherits real D18 integrator/quality.
3. **Analytic improvements**: `research_conditions.py` retains AND/OR,
   continuously-held thresholds, irregular asynchronous windows, endpoint
   secant slopes; adds ordinary least squares regressions, explicit
   `rate_unit=per_s|per_h`, per-condition local source, sample freshness, exact
   `session/stage/visit` scope and a single Native/source epoch in windows.
   No cross-treatment merging and no universal CASE-002 chemistry values.
4. **Typed method params**: `runtime/charge/programs/research_method_bindings.py`
   resolves existing `NativeRecipeDraftLibrary`, typed `FinishProgram` and
   `D18 ReviewedProgram/Limits`, stores all exact selected numeric params
   under the already immutable composite version. String `method_reference`
   is no longer sufficient for *positively pinned typed method*; current
   legacy source documents remain readable but still require independently
   supplied reviewed owner. The module does not add a new charge algorithm.
5. **D18 outcome history and experimental transitions**:
   `runtime.discharge.sequence.SequenceCursor` retains per-visit historical
   outcomes for research plans only. A `GOAL_REACHED/PLANNED_DOSE/NO_EFFECT`
   for a Step/charge requires actual `ActionReceipt` from existing port with
   positive verified R18 OFF and original witness; no early "full model
   charge" when CAPACITY preparation requires it.
   `research_program_routing.py` supports explicit normal
   `on_repeat_exhausted` alternative, not universal safety fault.
   LIMIT/DATA_INVALID/OPERATOR_STOP/SAFETY_STOP do not select a new energized
   method.
6. **Actual dose projection, no second integrator**:
   `research_exposure_summary.py` derives per-(original session, stage,
   visit) and program totals from existing
   `summarize_recovery_exposure` and original D18 DischargeTick. Charge/
   discharge Ah/Wh are separately reported; rejected intervals are not
   silently treated as full exposure coverage. It explicitly never grants
   physical dose containment or a CAPACITY claim from unknown SOC.
7. **Canonical readback**: `research_program_checkpoint.py` returns the
   existing D18 cursor and exact method snapshot as a read-only extension in
   `runtime.charge.session_atomic.complete_session_document`, preserving
   the existing sole writer to `charge_session.json`. This is not a new
   database or journal. If the same owner session loses its research cursor
   or changes the historical program, canonical persistence refuses silent
   erasure. Restored checkpoint is **INACTIVE**, cannot authorize START,
   claim fresh physical OFF or auto-reenergize.
   `application/research_session_readback.py` + `tools/research_recipe_exchange.py`
   extend `status/history/result --kind composite|native` with mandatory
   `--session-file <absolute existing charge_session.json>` and immutable
   composite `--program-id / --program-version`. Per-step existing D34
   commands remain unchanged. The composite results are historical persisted
   stage visits, not current live state, and only exist after the canonical
   owner has actually attached and saved an active composite cursor.

## Exact production gaps — do not report DONE yet

* **One original START is NOT IMPLEMENTED** for composites. The existing
  `application.start_transaction_service.start_profile_transactional_result`
  directly calls `ExecutionPort.enable` before any recipe tick. For a
  composite beginning with diagnosis/REST/manual measurement, reusing that
  path as-is would energize before the program permits it. The correct
  adaptation requires a no-output initial START_PENDING commit with the same
  owner and scoped cursor, then first authorized physical enable at the
  actual selected charge stage; no shadow controller, second scheduler or
  second manual START. This work remains open and must include exact
  candidate/live parity, original rollback and ambiguous command settlement.
* The active-stage scientific evaluator is a callable module with positive
  virtual tests, but it is NOT YET invoked automatically from
  `application.charge_session_tick` / Native active charge policy. It must
  be called on each qualified original owner tick before stage actuation;
  its OFF proposal must pass through the original ExecutionPort, not an
  inferred complete receipt.
* MAIN/FINISH/MIX/DESULF Native and D18 BW per-stage method owners are not
  yet automatically dispatched by the composite cursor. Composite P0
  production result path can read a snapshot **only if** the original host
  already has a verified cursor; there is no such active composite START
  producer yet. The local virtual D18 tests are manually supplied original
  reviewed step results, so DO NOT claim an automated end-to-end single
  production START acceptance based on them.
* BW600 + XH actual connection, local cutoff, CP/CR metrology and CDC
  switching remain A1–A7 physically NOT_ESTABLISHED. RD-only programs must
  not be denied by absence of BW, but actual program START must be wired
  before that can be demonstrated.
* The existing Typed Manufacturer FINISH physical source/firmware and
  independent through-OFF budget remain an explicit unqualified envelope
  where the original owner does not prove it. Do not mix with generic
  current-tail experimental early stopping.

## Practical next bounded implementation sprint (no CI theater)

1. Under original owner start lock, distinguish *nonenergizing* composite
   START from ordinary first-SET AUTO. Bind exactly selected battery and
   complete frozen program to same canonical START_PENDING/commit, no new
   database, preserve parity and physical OFF.
2. Add `_research_sequence_cursor` and active-stage binding only to original
   charge host on proven commit. Extend the existing
   `application.charge_session_tick` dispatch hook (not new task/poller).
   First completed diagnostics/REST must not accidentally enable.
3. Use original `advance_in_existing_session` for Step and current native
   stage machine for MAIN/FINISH/MIX/DESULF; original D18/BW owner after
   actual A1–A7; issue OFF with existing ExecutionPort and verified Native
   witnesses. Repeated stage visit gets a fresh bounded original run scope,
   not a replay of a prior PendingAction.
4. Persist cursor as part of the same original charge-session atomic write
   after every accepted transition, and read it through the now-available
   D34 CLI. Accept two independent v1/v2 virtual runs with actual execution
   and one START command each. Do not inject prerecorded stage-complete
   results into the acceptance.
5. Only when CASE-002 ends and real physical admission is accepted:
   staged install (not a hot patch), verify Native callback edge, owner
   START, STOP and whole result; BW remains separately held.

## Source and actual tests

Isolated source matrix: new active CV regression tests, exact typed method
v1/v2, RD/BW observed-dose integrators, canonical readback Status/History/Result,
prior D18 cursor, Step recipes, independent D18/D32 service workflow,
MAIN/FINISH, old D08 Native/charge exposure; see RUNBOOK timestamp for
precise final passing count. No production service/node104/ESP/HASS actions,
no physical START/OFF, no lease changes, no second executor.
