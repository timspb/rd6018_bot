# D199 — production successor D194 -> D197, 2026-11-05

## Exact deployment
Used the single existing D090 locked owner with existing D144 state-preserving transaction. Target source is the fully tested D197 commit 2699cdac2dd4894d5432ed055f4bc879094b905f; predecessor was the D194-installed D191 commit 4e7f65bd025f4857708cc2af7d4875655cd1c0b2. No firmware, battery program or 900-second safety lease change.

Target stage: /tmp/rd6018_stage_d198_2699cdac2dd4894d5432ed055f4bc879094b905f. Its Python 3.11 venv had pip check PASS. Real D138 verified 1405 source files and candidate identity SHA256 3aad54b7e12404d875846de7d5d6214e7964b345d640e943c2638f7c4bfdd6dc. D137 predecessor composite fa4ce93607a1628d30afbcf7425a05b76820b2f57fc5e6d97295bfd6e5872047. D142 produced PASS_AT_OBSERVATION_ONLY and fresh independent physical OFF, 991682560 free bytes vs 572948480 required.

Created tools/node104_d199_successor_entrypoint.py, an exact-pin successor of existing D194 entrypoint; unoccupied slot d199, source/profile hashes and D091 collectors pinned. It routes exclusively through existing prepare_only, execute_under_owner and recover_under_owner. New/related Linux tests: 21 PASS, 5 subtests. Node104 auxiliary controller and D198 profile uploaded outside verified stage/tree with hashes entrypoint ce4612ec52600e77a1d030f718062285b1bcb2b8139e9d5d4960aee3a7b054db and profile bce735a5568ad91b986472af8cf2a83175a612e16144dafb15a76aaf81c20f65.

Existing owner-locked prepare: PREPARE_ONLY_PASS, fresh D091 OFF, D140 capacity true, activation_authorized false. Subsequently D199 execute rechecked service active PID 209663, NRestarts 0, hands_off, SHA pins, free transaction slot and ran existing owner acceptance. Command exit 0 and D199_TRANSACTION.json COMMITTED, transaction 9692d57c00ed4a89889eeb3c00848dca. D199_INSTALLED_RELEASE.json matches recorded source/candidate identity. Original D090 historical journal SHA unchanged. D199 durable backup is d199-backup.

## Independent postdeploy acceptance
- New service active MainPID 210586, NRestarts=0; exactly one bot.py process, Telegram Start polling and Run polling observed, no inspected startup traceback.
- Installed app 1466/1466 exact bytes/modes, zero extras. Installed venv 10191/10191 exact. Backup predecessor app/venv match committed before inventories exactly.
- Python 3.11 pip check PASS. Durable mode remains hands_off; D061 observer remains completed, Output verified OFF.
- HA independent readback fresh (about 0.1–1.3s): Output state 0.0 OFF, voltage 0.0V, current 0.0A, battery ~12.89V, protection 0.0, regulation 0.0, Modbus age 5.43s.
- Unified journal contains a genuine lifecycle / managed_startup_recovery_outcome / startup_recovery event seq 219 with payload outcome=completed, owner=managed_startup. D196 fix is proven live. Journal had 222 rows at inspection, including 221 telemetry events.
- After backup/staging consumption root free approx 403677184 bytes. Do not start another release without restoring capacity and a fresh D140.

## Historical-retention finding
After D199 restart sensor_history contained 81540 rows while a prior D196 read showed 81574. The installed database.cleanup_old_records() explicitly deletes sensor_history and charge_log older than 30 days and all but 100 charge_sessions; startup log reported Database cleanup completed. A first-row read showed oldest retained sample 2026-10-05T22:51:53Z, consistent with 30-day pruning. This establishes destructive retention code, but the exact count of rows deleted during D199 cannot be proven from row totals alone because writes were concurrent. Do not claim those lost rows were recovered.

## Preservation
No manual Output ON/OFF or setpoint commands. D194 and earlier committed ledgers, historical D090, existing charge SQLite, d194-backup, d199-backup and D198 stage preserved. No rollback triggered; execution remains COMMITTED. The newly discovered retention issue is addressed in D200 source, not yet deployed.

## Git state
The running production source is the immutable D197 SHA, regardless of newer local branch commits. Original dirty main worktree is intentionally untouched. HOME-PC GitHub authentication had failed earlier; remote sync remains unverified.
