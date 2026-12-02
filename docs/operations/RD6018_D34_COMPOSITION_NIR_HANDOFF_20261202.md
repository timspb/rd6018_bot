# D34 compositional research programs — NIR ↔ RD6018 handoff

Date: 2026-12-02. Exact source branch: `timspb/rd6018_bot main`,
following accepted `c7afd355`. Researcher: inspect this file and the
versioned JSON under `docs/examples`. This is a declared **source interface**,
not permission to touch CASE-002 or launch a currently unqualified BW600 load.

## Why this extension

The earlier `tools/research_recipe_exchange.py` already implements immutable
Step and Native revisions and readback. The existing D18
`SequencePlan/SequenceCursor/complete_reviewed_step` is the canonical owner
of *service stage order and reviewed results*. It is not a hardware executor.
Native/MAIN/FINISH/MIX/DESULF have their existing method owners;
`application.recipe_existing_session` owns user SET/OFF/WAIT;
`runtime.discharge.offline_monitor` and the D27–D32 paired physical owner
hold the load and dual-OFF authority. D33 is observation/delivery only.

New D34 modules **extend those existing owners**:

| Role | Concrete source |
|---|---|
| Immutable composite schema/versions, exact recipe dependencies | `runtime/charge/programs/research_program_schema.py` and `research_program_library.py` |
| Local qualified predicates AND/OR/hold/trend/cumulative fields | `runtime/charge/analytics/research_conditions.py` |
| Stage additional U/I/T/Ah/Wh bounds and freshness | `runtime/charge/analytics/research_stage_limits.py` |
| Pure reviewed transition decisions | `runtime/charge/programs/research_program_routing.py` |
| Existing D18 cursor, repeated visits, unchanged original OFF/discharge proofs | `runtime/discharge/sequence.py` |
| Binding composite snapshot to exact approved D18 discharge methods | `application/research_program_sequence.py` |
| RD Native/BW D18/manual SG as separate original owners | `application/research_program_observation.py` |
| Read-only actual U/I/T/Ah/Wh, route/visit/result projection | `application/research_program_readback.py` |
| SSH agent-side publication, readback and prepare (still no physical START) | existing `tools/research_recipe_exchange.py --kind composite` |

No new scheduler, universal script engine, control channel, history database or
hardware writer was introduced. The new `_programs` directory is an immutable
subcatalog of the existing `state/user_recipes` root, not an experiment journal.

## Program JSON contract (v1 source)

Envelope has exactly `id`, `version` (integer starting at 1),
`battery_id`, `purpose` (`routine|diagnostic|recovery|research`),
`limits:{max_total_s,max_transitions}` and `stages:[...]`.

Stages (1–64) have `id`, `operation`, `limits:{max_s,...}`, optional
`max_visits` (1–20), optional `transitions`. Stage operations:
`diagnostics`, `step`, `native`, `main`, `finish`, `mix`,
`desulf`, `rest`, `manual`, `analysis`, `bw_discharge`,
`capacity`, `disposition`. This is a composition of named existing
algorithms, not a way to redefine their physical logic.

* `step`/`native` include `recipe:{name,version}`; publication pins the
  actual canonical Step digest or exact Native `as_document()`. Running
  session must recheck same pinned dependency before activation.
* `main`/`finish`/`mix`/`desulf`/`bw_discharge`/`capacity`
  require `method_reference`. A string alone is not model admission:
  the original owner must independently resolve an applicable reviewed
  method. `application.research_program_sequence.bind_research_sequence`
  rejects missing, mismatched battery/method or wrong D18 CAPACITY type.
* `manual` uses `observation_field:sg_cell_1..sg_cell_6`, sourced from
  existing battery-specific manual SG records. A missing measurement waits,
  not a fabricated completed action.
* `limits` always contains `max_s`, and may contain
  `voltage_v,current_a,temperature_c,charge_ah,charge_wh,discharge_ah,
  discharge_wh`. Whenever a numeric measurement ceiling is present,
  `max_sample_gap_s` is mandatory and belongs to the method, never a
  universal chemistry constant. `max_transitions` and `max_visits`
  limit program loops.
* `transitions` are ordered `{to,when}` condition candidates, followed
  by one required fallback `{to}`; defaults to next stage for linear
  programs. `when` accepts recursive `{all:[...]}`, `{any:[...]}`,
  `{stage:<id>,status:<known result>}`, or
  `{field,source,op,value,max_gap_s}`, optionally `window_s` and
  `hold_s`. `op`: `gte/lte/slope_gte/slope_lte/span_lte`.
  `source`: `native_rd/bw600/operator`. Rates are per second;
  charge/discharge Ah and Wh are *direction-specific*. Manual SG is not
  automatically a fully charged determination. Historical samples must be
  qualified and locally available; UNKNOWN never selects a route.
* Service starts at `diagnostics`, without automatically requiring a
  capacity test or REST for every routine charge. An explicit `capacity`
  requires prior reproducibly charged + REST model steps and then original
  D18 postcharge evidence. There is no CAPACITY from unknown initial SOC.
  A discharge programme requires a declared final charge/disposition.

The schema is *validated source composition*. Current installed bot does not
have a complete composite START/physical stage dispatcher. Some operations
are admitted to the document but their runtime owner integration is **still
pending**. This must not be presented as a production capability.

## Tested immutable JSON examples

- `docs/examples/d34_nir_step_v1.json`: synthetic short SET/OFF model fixture
- `docs/examples/d34_nir_native_v1.json`: exact Native EFB draft fixture
- `docs/examples/d34_nir_composite_v1.json`: six-stage
  diagnosis→charge→REST→D18 load→analytical conditional repeat→Native finish
- `docs/examples/d34_nir_composite_v2.json`: changed conditional threshold
  without changing earlier published revisions or the executing bot source

All numbers and battery IDs in these files are **synthetic test values**, not
authoritative charging voltages, load limits or production programs. NIR should
replace them with independent model-specific decisions and actual battery
identity before a real service.

## Reuse the existing authorized D34 operator ingress

On an isolated library root, already present in the checkout:

```bash
PYTHON=/home/home-pc/.venvs/pcp-test/bin/python
ROOT=/path/to/isolated/user_recipes
$PYTHON tools/research_recipe_exchange.py capabilities
$PYTHON tools/research_recipe_exchange.py publish --library-root "$ROOT" --kind step --stdin --expected-previous 0 < docs/examples/d34_nir_step_v1.json
$PYTHON tools/research_recipe_exchange.py publish --library-root "$ROOT" --kind native --stdin --expected-previous 0 < docs/examples/d34_nir_native_v1.json
$PYTHON tools/research_recipe_exchange.py validate --library-root "$ROOT" --kind composite --stdin < docs/examples/d34_nir_composite_v1.json
$PYTHON tools/research_recipe_exchange.py publish --library-root "$ROOT" --kind composite --stdin --expected-previous 0 < docs/examples/d34_nir_composite_v1.json
$PYTHON tools/research_recipe_exchange.py readback --library-root "$ROOT" --kind composite --id nir_coupled_test --version 1
$PYTHON tools/research_recipe_exchange.py prepare --library-root "$ROOT" --kind composite --id nir_coupled_test --version 1
$PYTHON tools/research_recipe_exchange.py publish --library-root "$ROOT" --kind composite --stdin --expected-previous 1 < docs/examples/d34_nir_composite_v2.json
```

All commands above are non-actuating. The full physical route after CASE-002
must reuse existing operator/battery START authorization; no new API, a new
service or SSH bypass. For raw agent submission, use the same previously
approved authorized SSH command channel, not direct writes to the live DB.

## Software acceptance and real gaps

Isolated source test traces run two composite revisions with exactly pinned
dependencies, two actual canonical Step `advance_in_existing_session`
instances, D18 qualified `observe_discharge` terminal reductions, D18
`SequenceCursor` repeated visits and conditional branching, real original
manual SG and Native read model qualification, and read-only D18 result
metadata including decision reasons and condition values. A stale/unknown
higher priority condition never skips to a subsequent route. Source limits
return WITHIN/LIMIT_STOP/UNKNOWN, no physical command.

**No physical or live composite START was claimed or performed.** There is
still an explicit functional gap before “unattended full program” is done:
1. Extend the *existing* operator START transaction to select the pinned
   composite as one execution session beginning at nonactuating diagnostics.
   This must not invoke a second per-stage START. Store the D18 cursor as
   part of the original session's durable state and bind the actual battery.
2. Connect original MAIN/FINISH/MIX/DESULF/Native and D18 BW owners to the
   accepted D18 stage references and recorded real typed completions, without
   requiring repeated operator approvals for already-qualified transitions.
   Enforce declared program limits during the physical stage, not just at
   the source-only review boundary.
3. Publish original session status/history/results from the actual local
   persisted cursor and existing U/I/T/SG/D18 history, including each repeated
   stage and its reason. The current projection is in-process read-only; the
   D34 CLI `status/history/result` remains production-ready for *Step*
   recipes, **not yet for full composites**.
4. Only after BW600 A1–A7, accept real BW/XH connected discharge profiles
   and physical dual-OFF tests. Retain the 900 s lease, existing STOP and
   live Native OFF evidence. CASE-002 must not be interrupted.

## Source/installed/physical

**SOURCE**: schema, immutable program revisions and dependencies, pure local
analytics, original D18 cursor composition/conditional repetitions, original
local observation adapters and results projection tested.

**INSTALLED**: no new composite functionality installed on node104.
Prior D33/D34 source release is still only staged.

**PHYSICAL**: no node104, BW600, ESP or battery commands executed here.
No assertion of physical cutoff under ESP/Modbus failure. No change to
existing model safety admission, electrical finish criteria or functional
assessment.
