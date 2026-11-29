# Slot29 activation and operating acceptance - 2026-11-29

## Installed baseline

- User explicitly authorized activation of 181be822. D145/D144 slot29 COMMITTED, transaction 01f20dff7c75401ca63e197d68a76918. Source 181be822c7f51a56deb631a09950b9fc3b9bc085. Previous slot28 ed0317a4 preserved in d144-backup-29.
- Repeated PREPARE_ONLY_PASS with fresh D091 OFF and capacity PASS. D145 execute exit 0; source identity verified independently from installed receipt and transaction ledger.
- Post-activation and repeat read-only check at 2026-11-29T02:17:30Z: service active, MainPID 459232, one instance, NRestarts=0; no charge_session.json or physical-test-control.sock. Free space 2572 MiB; rollback present.
- Direct ESP Native three samples: R18=0, output 0 V/0 A, R16=0; AUTONOMOUS=false, boot quarantine=false, lease armed=false, tripped=false, generation=5; Modbus age 2.01-3.23 s. Boot Power false. No actuation, no ESP OTA. Firmware remains 2.3-ha-canonical.
- Full software CI and unified 16/16 Host evidence already accepted; see HOST_CONSOLIDATED_MATRIX_20261129.json. Activation and OFF-idle operation accepted, not a new energized physical acceptance.

## Remaining acceptance

- Historical slot28 bounded MAIN 1A physical ON/STOP evidence is retained for unchanged charge policy. Slot29 fixes Native generation projection, adopted MIX OFF confirmation and independent smoke watchdog. Targeted energized acceptance of changed control behavior remains open.
- Existing P3/P8 full physical gates (including real lease/OPP and joint power behavior where applicable) are not closed by software or an OFF snapshot. Never deliberately provoke electrical faults without an approved safe method. No repeat of already accepted unchanged firmware behavior merely for a new Python version.
- Main merge remains held by existing P9 wording pending P3/P8 acceptance or an explicit owner decision separating Git source integration from physical release status. PR #189 is mergeable and CI green as of 95771ef0. NIR separate. No Git merge, branch deletion or charge START performed in this step.
- Raw D145 result retained in local staging directory. Do not expose secret contents.
