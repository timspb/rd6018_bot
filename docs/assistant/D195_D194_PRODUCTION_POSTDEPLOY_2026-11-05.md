# D195 — D194 production cutover and independent post-deployment acceptance (2026-11-05)

## Execution and identity
Via the original D090 lock and existing D144 state-preserving transaction, deployed staged D191 source 4e7f65bd025f4857708cc2af7d4875655cd1c0b2 over installed D166 48bae75219a586f2d3a91b530dadbfeadcb9eb2a in free slot d194. D194 execute returned process exit 0 after 125.26 seconds. D194_TRANSACTION.json is COMMITTED; transaction bf470eceffef4ee4b8419bdc704071c1. D194_INSTALLED_RELEASE.json matches the transaction and source identity. Expected candidate identity 385660efa94ccd94f4733fb197bb6ddea3b72c281103a55b795b5e8d0a704391.

Immediately before executing: service active PID 204216, NRestarts 0, control hands_off, free D194 journal/identity/backup/candidate slots; entrypoint digest 918df3d321e50b4c74564f273c12cff5bb14ebde7ca2a0f7d920df5d88f1213c, profile digest 4d103125e79ad356c1a07ed4c18a9801cd6ed765d753dd868b09e064ee833201. The owner repeated its own D137/D138/D140/D142/D149 checks, durable backups, service stop, phase proofs, replacement and startup acceptance. Historical D090 SHA unchanged.

## Service and physical safety after cutover
- systemd active, new MainPID 209663, NRestarts 0, start 2026-11-04 20:59:29 UTC.
- Exactly one bot.py process, PID 209663. aiogram logs show Start polling and Run polling for RD6018. No traceback in the inspected startup journal; startup recovery and edge safety lease disarm confirmed.
- Python 3.11; sys.prefix /opt/services/rd6018-bot/venv; pip check zero, no broken requirements.
- state/rd_control_mode_v2.json remains hands_off.
- state/rd_live_mix_observer_v2.json now completed, last_status fresh Delta + 2h hold complete; Output verified OFF. This was observed after managed startup recovery, not manually edited; it does not prove the historic Nov 4 command sender.
- Independent HA readback with ages around 0.3–3.5 seconds: output_state_code_v2=0.0 (OFF), voltage=0.0 V, current=0.0 A, battery_voltage=12.90 V, protection_code=0.0, regulation_code=0.0, safety_modbus_age=3.24 s. No manual hardware Output or setpoint operation was sent.

## Data and rollback audit
- Existing state/rd6018.db size at first read: 19,968,000 bytes. Original sensor_history 81,543 rows; recovery_trace_points 7,356 rows.
- New charge_event_journal advanced after deployment from 5 to 7 to 10 records, seq 10 last observed. The inspected entries were measurement/telemetry_sample from sensor_history. This proves a growing journal but not complete coverage of every possible event; broader D180 journal coverage remains a follow-up.
- D194 committed candidate app: 1,457 expected objects all match, zero missing/changed; 1,470 actual including 13 extra runtime Python bytecode/cache objects, no other extras.
- D194 committed candidate venv: 10,191 expected and actual, zero missing/changed/extra.
- D194 durable backup d194-backup matches exact recorded predecessor D166 app inventory (1,523 objects) and venv inventory (10,191 objects). Historical D090 bytes still match the committed legacy SHA linkage.
- Root filesystem available after acceptance: 427,835,392 bytes (~408 MiB); no deletion of backups, temporary stages or historic ledgers.

## Status and preservation
D194 production transaction COMMITTED; D195 independent acceptance PASS for identity, single polling process, physical OFF, existing charge data, backup, and basic live unified telemetry journal. Preserve D194 backup and original staging auxiliary CLI/profile for possible recovery. Before additional releases, recheck real capacity and physical OFF. Do not rewrite historical D090, D061, or any charge journal entries; do not delete rollback snapshots merely for disk space.

The user-owned local feature checkout has newer D194 controller and this D195 documentation, whereas installed source is the exact older D191 Git SHA. HOME-PC GitHub authentication previously failed; remote main has not been claimed updated. Original dirty main checkout remains untouched.
