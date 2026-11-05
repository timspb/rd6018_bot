# D213 — HOME-PC RD6018 local hygiene (2026-11-05)

## Mandate
The user requested full cleanup of RD6018 temporary artifacts on HOME-PC after removing old node104 releases. Scope is local E:\\CODEX and WSL /tmp only; no node104 actuator, service, firmware, history, or database changes.

## Measured outcome
- E: drive initial free **140041814016 bytes**, after substantive cleanup **140909133824 bytes** (about 867 MB additional free; final cache removal may increase this slightly).
- Deleted **1244** top-level RD6018/D0xx/D1xx/D2xx scratch files from E:\\CODEX, **380799639 bytes**: one-off scripts, logs, old tar/bundle files, intermediate prompts and local release probes. The durable docs and tests in Git were not removed.
- Removed **13** checked non-Git scratch/historical folders (including rd6018_d210_transport, d185_candidate, old replay/diagnostic archives, D123 release staging); gain **93376512 bytes** on the removing pass.
- Removed 4 CLEAN Git worktrees through proper git worktree remove: rd6018_bot_ci_pub, rd6018_bot_node101_eradication, rd6018_d061_off_fix and detached rd6018_d144_validation. Their parent branches remain in the corresponding Git repositories; the detached HEAD was separately preserved as a verified full Git bundle.
- The old standalone rd6018_audit_clean clone was removed only after its HEAD/ref history was preserved and independently verified in a complete Git bundle.
- Two orphaned directories with missing .git worktree metadata were integrity-archived before removal: rd6018_pr44_clean (1607 archive entries; 3855008 bytes compressed) and rd6018_v3_modular (2185 entries; 5240414 bytes compressed). All archive entries were fully decompressed for CRC validation.

## WSL ephemeral cleanup
- WSL /tmp previously had 99 RD6018-named objects, about 1.4 GiB including two test virtual environments.
- Removed **46 unreferenced** RD6018 staging/test copies and logs, reclaiming **695857152 bytes** of Linux filesystem space. This does not necessarily shrink the Windows WSL VHDX immediately and must not be double-counted as E: free bytes.
- Deliberately retained 52 RD6018-named objects referenced by active Linux ps command lines or Git worktree registration; also kept one named test venv. Long-lived pytest and shell sessions existed, so automated termination was NOT authorized or performed.

## Evidence folder pruning
In E:\\CODEX\\RD6018_V3_SAFE_ACCEPTANCE_LUNA_EVIDENCE, removed 20 old release archives, wheelhouse tarballs, candidate/overlay directories and caches; **339505152 bytes** reclaimed. Preserved SSH host-key-pinned read-only helper, existing physical observation records, any remaining firmware/evidence files, verified historical Git bundles, and node104 archived state. Root E:\\CODEX pytest and Python bytecode caches also removed.

## Preserved resources and non-destructive boundaries
- **Primary main** E:\\CODEX\\rd6018_bot: untouched, existing four dirty/untracked items retained; no git clean/reset.
- **Active feature** E:\\CODEX\\rd6018_dryrun_virtual: original code/tests preserved, cleanup runbook committed separately.
- **Dirty integration** E:\\CODEX\\rd6018_bot_v3_integration: retained exactly because it has a local uncommitted file.
- **Parent PR44 Git repository** E:\\CODEX\\rd6018_bot_pr44 retained: the dirty integration checkout remains its attached worktree; deleting the parent would break that Git relationship.
- Private historical Git bundles: rd6018_audit_clean.bundle, rd6018_bot_pr44.bundle, rd6018_d144_validation.bundle, plus the two orphan worktree archives.
- Private retired node104 snapshots: old freeze archive with historical secrets and separately verified D090 state-only tarball (do NOT publish to GitHub).
- Other user projects and credentials under E:\\CODEX (e.g. My_Local/.env.secrets) completely untouched. Only user-owned RD6018 paths were cleaned.

## Future maintenance
Before removing any remaining WSL test files, ensure no active process/cwd/file descriptor or linked Git worktree uses them. Do not destroy dirty main or integration workspace to achieve an artificial 'everything clean'. Github synchronization remains unconfirmed; no push was attempted, especially not to external upstream repos. node104 continues its independent charging session: this HOME-PC cleanup made no remote call to change it.

## Final independent audit
After deleting temporary cleanup scripts, E: free space was **140909260800 bytes**, up from initial **140041814016 bytes**: measured gain **867446784 bytes** (~827 MiB). The original two main worktrees remain intact; feature branch was clean at verification, main still had its exact previous three modified files plus one untracked mix-authority JSON, and the integration worktree retained one previously untracked Stage4 result. Exactly five RD6018-named root directories remain: rd6018_bot, rd6018_bot_pr44, rd6018_bot_v3_integration, rd6018_dryrun_virtual and the private evidence vault. The two off-host node104 snapshot archives remain present.
