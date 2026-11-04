# D197 — node104 stage reclaim and successor classification repair (2026-11-05)

## Protected production baseline
Pinned-host SSH established D194 COMMITTED, active D191 source, service PID 209663 / NRestarts 0 and hands_off. D194 rollback and current D193 staging are preserved. No physical Output, firmware, lease, database, battery or service-control command was issued.

## Selective retired-stage cleanup
Confirmed the following three legacy stages had no full-path references in any D090/D144/D162/D166/D194 transaction or installed-release JSON and no process references via file descriptors, cwd or command-line:
- /tmp/rd6018_stage_532dcc5dba6558d08e525ba158f0d7511891f452
- /tmp/rd6018_stage_5c763312f4d024a3c9db3b27576caecd7153142e
- /tmp/rd6018_stage_daa6bff2d8b2997884dbd7102c44a1d266950ba9

Only those three paths were removed after rechecking D194 COMMITTED, d194-backup, service active, hands_off, file type and filesystem. Free space grew from 427757568 bytes to 1302147072 bytes: reclaimed 874389504 bytes. Service remained PID 209663, no restarts. D193 staging, rollback, historical transaction records, app/venv and charge history remain untouched.

## Observed successor preimage
Fresh read-only D137 composite SHA256 on the active D194 source: fa4ce93607a1628d30afbcf7425a05b76820b2f57fc5e6d97295bfd6e5872047. Installed environment SHA256 374d4b0decee7d04d0f4358bdcb30a58737c5edd2d3f743cc65d10e56dabc6b3, unit SHA256 74146a925d8c80a6a240f78877e76e060e674f6928f748db43891e7ff1b0e068, existing D091 collector SHA256 1127e9e3ba52a43ca97ddd8501ea4ac9a52887e708d725fd1299fd22d15a2398.

## D124 classifier defect discovered and corrected
The frozen D196 candidate 60b395df2938052aaa0f677d7646d6382f6acc67 differs from the D191 predecessor in 13 Git paths including runtime/startup_recovery.py and tools/node104_d194_successor_entrypoint.py. D124 incorrectly returned python_noncontrol_change because it did not list either path; the existing schema2 profile loader properly rejected the resulting record.

Updated existing D124 control prefixes to include runtime/startup_recovery.py and tools/node104_d (deployment entrypoint family). This preserves the firmware-change distinction, fresh independent OFF, D090 rollback and existing physical gating. No fake change inventory or alternative authorization was introduced.

Regression added to test_d124_release_admission.py: both paths classified as control and retain targeted, OFF and rollback requirements. Focused Linux D124/profile, startup recovery, D194: 32 PASS.

## Next release boundary
The D196 archive remains exact and fully source-tested (3009 PASS) for its original SHA but is superseded as a candidate for the updated classifier. The intermediate old-source D197 profile was not committed, because it would refer to an incorrect target. Build and test a new immutable source commit and generate a successor profile pinned to that exact source, D194 installed D191, and fresh D137, then follow the same D090-locked successor path. No production D196 staging, installation or service restart was undertaken in this step. Prior GitHub auth failure prevents claiming remote sync.
