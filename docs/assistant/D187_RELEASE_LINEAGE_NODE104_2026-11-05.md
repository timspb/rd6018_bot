# D187 — verified node104 release lineage (2026-11-05)

## Read-only evidence
- D090_TRANSACTION.json: historical STARTED, source 930239c670899e14ccb09154d99baf77df90da10, missing candidate_inventory. Do not forge COMMITTED and do not invoke old rollback just to tidy ledger.
- D144_TRANSACTION.json: COMMITTED, source 9a1f5ea4784dc37b19156c462e36c3b4a3de81c9.
- D162_TRANSACTION.json: COMMITTED, source f8727588a39628811d0bbd058b7f967d92289f44.
- D166_TRANSACTION.json: COMMITTED, source 48bae75219a586f2d3a91b530dadbfeadcb9eb2a.
- In all three later transactions, installed release identity and transaction ID match their journal; all reference the exact current SHA256 of unchanged D090. D090 is an immutable historical chain anchor, NOT the newest deployment.
- D166 candidate venv inventory: 10191 expected objects, 10191 actual, zero missing/changed/extra. D166 app inventory: 1415 expected objects all match, 104 extra objects all Python cache/bytecode, zero unexpected source changes. A future preimage inventory MUST include the actual runtime cache objects, not pretend the directory is exact to the original candidate.
- Old global .deploy_sha=58321a866dd68195bf8264d1d9ebe7c18a60748f is not the authoritative release identity after successor transactions. Preserve it as historical evidence.
- Existing service: active PID 204216, zero restarts; persistent mode hands_off, D061 observer state off_pending. Recent HA Output OFF/0V/0A checked in D186. Read-only throughout.

## Production transition plan
The existing state-preserving OwnerTransition and D090-locked execute_under_owner(transaction_slot=...) support a new unoccupied successor slot, such as d187, with no new orchestrator. Never overwrite already COMMITTED d144/d162/d166 or mutate historic D090 to force an installation. Historical node104_d145_entrypoint.py pins old D146 source d351c208..., so it is NOT suitable unchanged to activate D186. Review an updated exact candidate/source profile and the verified D166 full preimage, and use existing owner, physical OFF proof and recovery semantics.

## Tests
New regression in existing test_d162_successor_transaction_slot.py performs d144 -> d162 -> d166 -> d187 and asserts unchanged past journals/installed identities and state directory throughout. Linux focus: 17 PASS, 12 subtests PASS. No live installation or state manipulation.

## Boundaries
D186 exact 8ebbab3 candidate passed 2980 tests + 1677 subtests, 10 skipped, 0 failures. It is NOT installed. A source change requires rebuilding/testing a new exact candidate; production activation remains HOLD pending full app+venv successor preflight with fresh physical proof. The dirty main checkout is preserved.
