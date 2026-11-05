# D203 — Production D202 text-history retention (2026-11-05)

## Deployment
User authorized installation. Source D202 SHA 9242ac228f3074bb3e24d9f5736e7e47d972a06c, full offline suite 3031 PASS and 1680 subtests, deployed over D201 source edc3ff84e0bdafcd3a6f9becd0bd9da7a33729db using the existing single D090/D144 state-preserving owner and free successor slot d203. No firmware or 900-second safety lease changes.

To prepare capacity, removed only three old unreferenced temporary staging directories (48bae752, d193_4e7f65b and d198_2699cda) after checking transaction journals, process descriptors/cwd and current backups. Free root 388595712 -> 1283571712 bytes; installed app, state, all durable backups/charge data and D201 stage preserved.

Source archive SHA256 735fcb5f6b0de817625ea05d6db3d820c5bc663460eb2e408b5e845ee1b944b6; source manifest SHA256 1c1ab8c73cee3fce41b6cd39fc63ff900d577933ec70f1799de50cad9cf42db8. Isolated source/venv stage at /tmp/rd6018_stage_d203_9242ac228f3074bb3e24d9f5736e7e47d972a06c. Safe extraction of 1417 files, Python 3.11 venv and pip check PASS.

Profile docs/operations/evidence/D203_D201_TO_D202_PROFILE_DRAFT.json SHA256 582059404f08823a2275fa8a0fbb611bba1d931d1e953b37be0a07792638526e, observed D137 preimage c9438ea4190cee1c11966548994c83facb2f058914db98118d03ac2226179927. Real D138 accepted candidate identity 323ac9ba042426e3544ec5bd780c8a303a1f779c9e1ce64909104a226b5b4c94. D142 fresh independent physical OFF and D140 capacity PASS (981626880 free vs 573063168 required). Successor controller tests 28 PASS / 7 subtests. Auxiliary controller SHA256 ce54c724e36b3d5f12b7f010a91bcb0668138294d543e2c98c259a2af53f93be.

D090-locked prepare returned PREPARE_ONLY_PASS. Execute rechecked active service PID 211236, NRestarts 0, hands_off, exact profile/controller SHA and vacant d203 slot. It finished exit 0; D203 transaction 3d54eb2b9dc24bb3824b892b32bdb5d2 COMMITTED, installed source 9242ac228f3074bb3e24d9f5736e7e47d972a06c, durable d203-backup. Historical D090 SHA unchanged.

## Independent post-deployment acceptance
Systemd active new PID 211939, NRestarts 0, exactly one bot.py Telegram polling process, no inspected startup traceback. Python 3.11 and pip check PASS. Installed app 1478/1478 and venv 10191/10191 bytes/modes exact with zero extras; d203-backup app and venv exactly match prior inventories.

Control stays hands_off. Independent HA current evidence: Output OFF, 0.0V, 0.0A, battery ~12.89V, protection and regulation codes 0, Modbus age ~2.98s. SQLite at observation: sensor_history 82010 rows, recovery_trace_points 7356, unified charge_event_journal 694 records (691 telemetry + 3 genuine startup recovery lifecycle outcomes).

Installed text-history trim is a non-deleting compatibility function. Rotation does not remove old archives and protects against same-second overwrite. Already-lost records were not reconstructed. Free root space after deployment 393420800 bytes. Do not initiate another full release without capacity review. No manual charger Output or setpoint action performed.

## Durability and scope
Retain d203-backup and earlier committed backups/identities, installed D203 stage, history and historical D090. Live node104 runs exact D202 code, while local feature branch includes the later D203 controller and runbooks. GitHub remote publication remains unconfirmed due to previous invalid HOME-PC gh token. Original dirty main checkout remains untouched.
