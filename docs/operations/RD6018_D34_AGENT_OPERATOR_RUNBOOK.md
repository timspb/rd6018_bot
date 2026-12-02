# D34 — research agent → existing RD6018 recipe owner

Updated 2026-12-02. Scope: normal charging research recipes after a **single** safe
software release. No experiment-specific code edits, Git commits, service restart
or custom DSL. No physical commands are exposed by this exchange.

## Stable ownership

* NIR generates an immutable canonical Recipe Studio document (`id/version/steps`
  or existing native `name/version/draft`). Research hypotheses, battery identity
  and operator observations remain separate from the machine executable document.
* The existing bot checkout's `tools/research_recipe_exchange.py` invokes the
  **existing** Recipe Studio validators, atomic versioned libraries, source readback
  and original execution owner. It accepts a bounded UTF-8 JSON document from
  standard input (`--stdin`) so remote handoff requires **no temporary live file**.
* The operator/agent uses an already-authorized **SSH command execution session**
  to run the installed bot's CLI; no new web listener, daemon, Gateway route,
  queue, API token, second charger executor or direct DB write. The SSH account
  needs only the already-established filesystem access to the bot's recipe library.
* In the installed bot code `bot.py` resolves the step library relative to
  the bot distribution to `state/user_recipes`. For an installation using
  `/opt/services/rd6018-bot/app/bot.py`, that is
  `/opt/services/rd6018-bot/state/user_recipes`. Confirm the actual installed
  path and permissions before using it. Native versions reside in sibling
  `state/native_recipe_drafts`.

## Contract: one implementation, multiple versions

1. **Capabilities:** `python tools/research_recipe_exchange.py capabilities`.
   Inspect action/condition catalog, revision support, Native recipe metadata,
   actual charge limits, available recipe measurements, and unsupported features.
2. **Validate:** NIR produces `recipe.json` using its
   `prepare_recipe_submission.py` or `recipe_readback.py`, with explicit prior
   revision. On the operator-owned checkout:

   ```bash
   python tools/research_recipe_exchange.py validate \
     --library-root /path/to/isolated/user_recipes --stdin < recipe.json
   ```

3. **Publish:** once code is installed and CASE-002 is over, the operator-side
   agent may use the existing authenticated SSH command channel with JSON stdin.
   Replace `<authorized-node104-ssh-host>` with the configured host alias;
   **no** credentials or secrets are in recipe JSON or command arguments.

   ```bash
   cat recipe.json | ssh -T <authorized-node104-ssh-host> \
     '/opt/services/rd6018-bot/venv/bin/python \
      /opt/services/rd6018-bot/app/tools/research_recipe_exchange.py publish \
      --library-root /opt/services/rd6018-bot/state/user_recipes \
      --kind step --stdin --expected-previous 0'
   ```

   Use `--expected-previous 1` for v2, etc. Publication is atomic and never
   overwrites an earlier version. Exact duplicate submission is idempotent.
   Different content with the same version, missing predecessor, source policy
   violation or concurrent revision changes are rejected.
   This step **does not enable Output**.
4. **Readback:** same owner-side CLI, `readback --id <recipe_id> --version N`.
   Compare the canonical `document` and existing recipe `digest` with NIR's
   original receipt. For native drafts use `--kind native` and compare the
   canonical normalized draft, not an invented second digest.
5. **Prepare:** `prepare --id <recipe_id> --version N` provides immutable
   version/digest, initial SET, model-independent planned dose/time, and named
   remaining admission gates. It does NOT replace battery/method/temperature or
   current-source qualification.
6. **START:** select the battery, intention/profile, and exact published recipe
   version using the **existing bot Telegram/operator START** transaction.
   Operator confirmation, existing lease/physical limits and currently installed
   safety owner remain authoritative. Import, Validate, Readback, and Prepare
   cannot energize Output. Do not start CASE-002 or try to resume a stale run.
7. **Status/History/Result:** read the existing
   `state/user_recipes/_runs/<session_id>/runner.json` and `events.jsonl` via
   `status/history/result --session-id <ID>`. Only the original execution owner
   emits `PENDING/VERIFIED/COMPLETE/UNVERIFIED/INTERRUPTED/STOP_REQUESTED`.
   `COMPLETE` means terminal **recipe** OFF receipt, not full SOC or current
   R18 state. Status requires matching durable runner plus exact immutable
   document; a journal-only COMPLETE cannot grant a positive result.
   STOP_REQUESTED remains a request, never evidence of actual OFF. Research
   outcome / battery fitness is a distinct D33+operator analysis.

## Actual executable content

Canonical step recipe: 1–128 steps, `set`, `off`, `wait`; each transition uses
one bounded `after_seconds` or `voltage/current/temperature` comparison with
`timeout_seconds`. Explicit bounded cycles already work by expanding each
iteration into `SET → OFF → WAIT` (the same as `/recipe_cycle`), not by
introducing a run-time loop. Unknown sensor data stops, not falsely completes.
The `planned_exposure` view sums nominal step time, SET exposure, charge Ah and
Wh at *setpoints*; it excludes command/physical OFF latency and is not an
independent dose regulator. Model envelope/charge method still decides if those
setpoints are applicable to a particular battery.

Conditional branches, composite/trend/plateau predicates, arbitrary scripts,
manual SG as an automatic live sensor, and cyclic discharge are NOT active
step-runner capabilities. For actual model-specific MIX, DESULF, and FINISH
continue to use their existing native owners rather than forcing those methods
into generic SET/OFF timed loops. BW600 is a separate optional owner after
physical A1–A7 acceptance. Do not pretend CAPACITY from arbitrary initial SOC.

## Current acceptance

**Source:** two distinct NIR-compatible v1/v2 immutable step revisions
were published through stdin, read back and executed by
`application.recipe_existing_session.advance_in_existing_session` with the
existing durable journal and an isolated FakePort. Real ledger terminal
`COMPLETE`, history, readback and status have positive tests; changed duplicate
fails, identical duplicate does not overwrite; STOP without OFF is not marked
completed. Normal main/finish regressions remain checked.

**Installed:** not deployed; GitHub source alone does not replace the installed
bot or enable this new CLI on node104. **Hardware:** none. CASE-002, ESP, bot,
observer/D063, R7, and 900-second lease unchanged.

Next physical acceptance after CASE-002: confirm exact installed source and
recipe root, authorized one-shot SSH CLI handoff, selected version visible in
bot UI, one explicit owner START on a safe approved battery, durable journal/
current hardware verification, and operator result classification. Do not
silently activate a source-only staged release.
