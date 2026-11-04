# D194 — owner-locked D191 successor preparation, 2026-11-05

## Context
The predecessor installed release is D166 source 48bae75219a586f2d3a91b530dadbfeadcb9eb2a. The target candidate is the D191 source 4e7f65bd025f4857708cc2af7d4875655cd1c0b2, previously accepted by full Linux suite 2998 PASS and 1680 subtests PASS. Actual source and Python 3.11 venv were staged and checked in D193. D142 prior observations are not reusable authorization.

## Implemented
Created tools/node104_d194_successor_entrypoint.py, a narrow exact-pin entrypoint reusing D090Transaction, SystemdService, D144 owner binding, D140/D142 preflight and D149 phase-aware D147/D148 observers. It does not create a new owner, authorization or installer. Original D145 remains unchanged and pinned to obsolete D146.
- D193 profile SHA256: 4d103125e79ad356c1a07ed4c18a9801cd6ed765d753dd868b09e064ee833201
- Target D191 source: 4e7f65bd025f4857708cc2af7d4875655cd1c0b2
- Previous D166 source: 48bae75219a586f2d3a91b530dadbfeadcb9eb2a
- Observed D137 preimage: 9fd5a4aa445dd626bc6b8d6c105cfc6273252b8f0f344a834f40627a4aaf4347
- Candidate identity: 385660efa94ccd94f4733fb197bb6ddea3b72c281103a55b795b5e8d0a704391
- Unoccupied transaction slot: d194
- Existing D147/D148 observers remain frozen; 900s lease and firmware unchanged.

Source module initially used package-qualified D090 imports which risked differing classes from the D144 module's top-level imports. Fixed to the established D145 top-level import pattern and verified owner SystemdService identity.

## Testing
33 PASS and 12 subtests PASS in Linux for new D194 exact entrypoint, old D145, D162 successor and D144 transition. New regression tests cover exact SHA, one existing owner, tampering, symlinks, prepare routing, successor slot selection, and recovered candidate identity.

## Live node104 result
Using host-key-pinned SSH checked service active PID 204216, NRestarts 0, absent D194 transaction journal/identity/backup/candidate paths. Uploaded only an auxiliary entrypoint and matching profile under the existing isolated /tmp/rd6018_stage_d193_4e7f65bd025f4857708cc2af7d4875655cd1c0b2 (outside stage/tree). Actual upload SHA256: entrypoint 918df3d321e50b4c74564f273c12cff5bb14ebde7ca2a0f7d920df5d88f1213c; profile 4d103125e79ad356c1a07ed4c18a9801cd6ed765d753dd868b09e064ee833201.

Called only the existing D090-locked prepare phase. Actual result:
- status PREPARE_ONLY_PASS, schema D144_OWNER_PREPARE_ONLY_V1
- service_pid 204216
- fresh_d091_off true; capacity_pass true
- observed_preimage_sha256 9fd5a4aa445dd626bc6b8d6c105cfc6273252b8f0f344a834f40627a4aaf4347
- candidate_identity_sha256 385660efa94ccd94f4733fb197bb6ddea3b72c281103a55b795b5e8d0a704391
- activation_authorized false

## Next
The successor execute phase has NOT been started. If proceeding to live cutover, the same D090-locked transaction will re-observe D137, D142, physical D091, D140 after full candidate copy, D149 PRE_STOP, STOPPED and POST_START, and require genuine restarted polling. Historical D090 and D061 pending state must not be forged, and all D144/D162/D166 committed release backups/identities must remain intact. No physical Output ON/OFF or service restart was performed in D194. GitHub remote is not synchronized; original dirty main checkout is intentionally preserved.
