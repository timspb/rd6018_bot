# D201 — production deployment of non-deleting charging history (2026-11-05)

## Baseline and production release
This is the exact D200 source-only release edc3ff84e0bdafcd3a6f9becd0bd9da7a33729db, verified before installation by full Linux suite: 3021 PASS, 1680 subtests PASS, 10 skipped, zero failures. It replaces the D199 installed source 2699cdac2dd4894d5432ed055f4bc879094b905f.

The existing D090 locked single owner and D144 state-preserving successor transaction are reused without a new owner, independent authorizer, or alternative installer. Firmware 2.3-ha-canonical and 900-second safety lease remain unchanged.

## Capacity preparation
Before staging, root free capacity had fallen to about 403578880 bytes after D199. Checked ledger and process references for three obsolete /tmp stages, then removed only:
- /tmp/d138_stage_d351c208
- /tmp/rd6018_stage_9a1f5ea4784dc37b19156c462e36c3b4a3de81c9
- /tmp/rd6018_stage_f8727588a39628811d0bbd058b7f967d92289f44

Free bytes increased to 1279500288. D199 and D194 rollback copies, current D198 staging and all transaction journals, SQLite/state and installed app/venv were preserved. Service remained active with PID 210586 and zero restarts.

## Exact staged candidate
Non-activating profile: docs/operations/evidence/D201_D199_TO_D200_PROFILE_DRAFT.json. Its exact bytes SHA256 23c0ecaff35863838fbea29bb5b5aed92c79e3cfd18bc793bb9b0bc9ee449458; old source D199 2699cdac..., target D200 edc3ff84..., 11 actual Git changed paths, existing D124 classification python_control_change.

Source archive SHA256 0fd09eebcc023dec59a43422e688ad988cf40c627d17c2d0e3109c9b8550539c; manifest SHA256 7a07f93b97fd2369a8c6b08c28790cc76f0bc6e00e87cb5ee4836d09f78dd663. Staged under /tmp/rd6018_stage_d201_edc3ff84e0bdafcd3a6f9becd0bd9da7a33729db. Used existing safe extraction and manifest verification for 1412 source files, prepared isolated Python3.11 venv and installed requirements; pip check PASS.

Current predecessor D137 preimage SHA256 3af4c91a8d4be05f24524a0e6bd06803b1de34a7cf260689704d3ec4ba0825bf. Real D138 returned SOURCE_AND_VENV_PREPARED_NOT_ACTIVATED, candidate identity SHA256 6b117d19dad21b09a68284fe2e1c964146456461f6e15c8b808354461ab7d0c6. D142 returned PASS_AT_OBSERVATION_ONLY, fresh independent D091 OFF, D140 capacity PASS (977657856 bytes free, 572989440 required).

Created tools/node104_d201_successor_entrypoint.py and tests/test_d201_successor_entrypoint.py for exact D199->D200 source/profile/identity and unoccupied d201 transaction slot. Related Linux regression tests: 24 PASS. Auxiliary controller SHA256 6df65edf511a25a045c4f041c7fe5f82ab4deba882d09fccfa1168754a0025b1 and profile SHA256 23c0ecaf... were staged outside source tree. D090-locked owner prepare returned PREPARE_ONLY_PASS, not activation authorization.

## Production transaction
After repeating exact profile/controller SHA and confirming service active PID 210586, NRestarts 0, mode hands_off and d201 slot free, executed the existing D090-locked D144 successor transaction with its own fresh physical OFF and D140 verification.

Execution exit 0. D201_TRANSACTION.json phase COMMITTED, transaction da5dffe260904094afb9222da54fdfe5, source edc3ff84e0bdafcd3a6f9becd0bd9da7a33729db, expected candidate identity 6b117d19dad21b09a68284fe2e1c964146456461f6e15c8b808354461ab7d0c6. D201_INSTALLED_RELEASE.json matches recorded identity and transaction. Durable d201-backup retained and verified. Historical D090 SHA unchanged.

## Independent acceptance
- Service active new MainPID 211236, NRestarts 0, one bot.py process, aiogram Start polling and Run polling. No inspected startup traceback.
- Installed app 1473/1473 expected objects exact, no missing, changed or extra entries. Installed venv 10191/10191 exact, no drift. Both d201-backup app and venv match predecessor snapshots.
- Python3.11 pip check zero. Mode hands_off remains persistent. D061 observer completed/Output verified OFF.
- Independent HA states fresh: Output state 0.0 OFF, voltage 0.0V, current 0.0A, battery ~12.89V, protection and regulation codes 0.0, Modbus age ~0.985s.
- Existing SQLite state preserved: sensor_history 81570 rows at inspection (81540 at earlier post-D199 check), recovery_trace_points 7356; charge_event_journal 253 events, including two genuine lifecycle managed_startup_recovery_outcome and 251 telemetry samples.
- New code contains no DELETE FROM sensor_history or charge_sessions; startup log explicitly confirms Database cleanup skipped: charging history retention is unlimited. Also no DELETE FROM charge_log in cleanup function.
- Historical charge_log and charge_sessions tables had 0 rows at this inspection; cannot claim already purged historical data has been recovered. No synthetic backfill performed.
- Free root space 389570560 bytes after successful release; DO NOT start another full stage/backup before a new capacity review.

## Preservation and next
Keep d201-backup, d199-backup and older committed rollback/transaction ledgers. The historical D090 journal remains unchanged; no manual Output/setpoint control or battery command. Future work should focus on broader operational-event evidence and archival/export of existing charge records, not destructive retention. Further updates require fresh D137/D138/D140/D142 and independent physical OFF.

Local Git feature branch is ahead of the exact production source because of standalone D201 controller and runbook. Previous HOME-PC Git authentication failures prevent claiming remote GitHub synchronization. Original dirty main worktree must not be reset or cleaned.
