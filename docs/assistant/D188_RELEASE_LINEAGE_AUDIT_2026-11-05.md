# D188 — read-only D166 lineage audit (2026-11-05)

## Implementation and evidence
Added tools/d188_release_lineage_audit.py to inspect the existing D090, D144, D162, D166 journals, installed release identities and current app+venv inventories without changing node104. It reuses the existing D090 inventory semantics, tolerates explicitly reported Python bytecode caches but rejects unexpected files, changed bytes/modes, tampered identities, broken historical D090 hash linkage and historical D090 changes. Its output is SHA-256/counts only; safe_to_activate=false. This is not a new orchestrator or physical admission gate.

Ran the new source in-memory on node104 using the pinned read-only SSH profile; no installation, service restart, DB update, mode/lease or actuator action. The actual result was:
- Legacy D090 STARTED unchanged; journal SHA256 030f0b7aae43402f523bb57f5acd606e3ab2fe4f7c7d4efd40258b40bde8014e.
- D144 COMMITTED source 9a1f5ea4784dc37b19156c462e36c3b4a3de81c9.
- D162 COMMITTED source f8727588a39628811d0bbd058b7f967d92289f44.
- D166 COMMITTED source 48bae75219a586f2d3a91b530dadbfeadcb9eb2a.
- App: 1415 expected, 1519 actual, 104 additional cache-only objects, no source drift. Live inventory digest: 5443bda628a040f1bb382700ca9fa33cc4b3c56af94f3f660edf159b567f1288.
- Venv: 10191 expected and actual, no differences. Live inventory digest: 538ce4cf227a7ca41164a99a563a6ac12faf4b69a36fb2219d569dda3f0200b4.

These are historical observation-time inventories, not permanent deployment authorization. Recompute before physical cutover. The original D090 STARTED without candidate_inventory is intentionally not rewritten; existing owner-bound D144 successor slot is the supported lineage mechanism.

## Verification
New tests/test_d188_release_lineage_audit.py includes exact parity, bytecode-only extras, actual source/venv drift, unexpected files, corrupted old journal/identity, invalid slots, and read-only behavior. Combined Linux targeted D188+D162+D144+D143+D145 tests: 47 PASS, 15 subtests PASS.
Earlier D186 full Linux source archive 2980 PASS / 1677 subtests remained accepted for its exact SHA only; D188 changes need a fresh exact candidate for deployment.
GitHub remote user-owned timspb/rd6018_bot; earlier attempted push failed because HOME-PC Git/gh authentication is invalid. Do not claim remote sync.

## Next
Prepare new exact release profile and stage through existing owner and an unoccupied successor slot, preserving all state data and requiring fresh physical OFF evidence, app+venv preimage and pinned candidate. Historical D145 entrypoint is hard-pinned to obsolete D146 SHA and cannot be reused unchanged. No node104 write, release install, hardware command, or manual D061 state cleanup performed.

## D188 sealed full exact-source acceptance
- Committed D188 tool/test/runbook source HEAD: 436d6a6c1816567f093d0da54f50d70f962fc1a1.
- Created standalone Git bundle from clean user-owned local worktree, cloned in WSL and staged with the existing tools/node104_atomic_deploy.py, with full manifest/content verification. Release path: /tmp/rd6018-d188-source-candidates/release-436d6a6c1816567f093d0da54f50d70f962fc1a1-_f3osu07 (HOME-PC WSL ONLY).
- source.tar SHA-256 a47fba595a166e62347d7ba00cad6b7629002c8d9f063d67695637951035eb7b.
- RELEASE_MANIFEST.json SHA-256 e50907e1645395fa2e796168f4a488f838d60b3a7498765f0ea37f5b645d1da7.
- Whole Linux test suite FROM UNPACKED CANDIDATE: 2989 PASS, 10 SKIP, 5 warnings, 1680 subtests PASS, 0 errors, exit=0 in 149.55 seconds. Log /tmp/rd6018-d188-complete-test.log.
- This certifies the exact 436d6a6 candidate and does NOT constitute production activation or approval to edit D090/D061 state. The runbook/checkpoint update is made after this commit; do not mislabel the later docs-only HEAD as fully tested until repackaged.
- User-owned remote feature branch publication was attempted earlier and failed because HOME-PC GitHub credentials are invalid; remote main and other branches were not changed.
