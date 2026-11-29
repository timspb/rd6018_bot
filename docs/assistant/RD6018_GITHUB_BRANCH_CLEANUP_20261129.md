# GitHub branch audit and cleanup — 2026-11-29

Repository: `timspb/rd6018_bot`.

## Result

Before: **121 remote branches**, including `main` and the distinct NIR branch.
After: **13 remote branches**. **108 branches deleted** from GitHub through authenticated `git push origin --delete`; the removal was confirmed by fresh `git ls-remote --heads origin`.

Deletion grounds:
- **44** names whose tips were contained in `origin/main` (strict Git ancestry; never `main` itself).
- **57** remaining heads of GitHub PRs with `merged=true`, verified against the GitHub PR registry.
- **2** closed, not merged, superseded or obsolete: `codex/node104-acceptance-checkpoint` (closed PR #58), `feat/rd6018-v3-source-integration-b987-20261126` (PR #181 explicitly marked DO NOT MERGE and superseded).
- **5** reviewed standalone branches: `docs/normalize-active-architecture` (obsolete), `docs/task-completion-20261126` (11-line autonomous task completion section transplanted into active `AGENTS.md`, commit `3cc4cfbc`), `release/rd6018-b1044-python-only-20261127` (rejected previous release, replaced by B1048/slot28), `fix/d107-native-authority-priority` (legacy D108 trial socket pathway superseded by D145/D144), `fix/d070c-guarded-physical-on-fence-20261016` (unwired, 47-line legacy helper; no callers on its own branch; active source has canonical MAIN Guard state retirement and execution ownership instead).

## All 13 retained remote branches

| Branch | Why retained |
| --- | --- |
| `main` | Default branch |
| `research/pb-acid-nir` | Independent NIR research — never folded into production |
| `feat/rd6018-slot28-physical-acceptance-20261129` | Accepted slot28 source `ed0317a4` and later documentation/AGENTS updates |
| `codex/node101-legacy-eradication` | Open PR #59 head |
| `feat/d111-ha-canonical-esphome-23` | Open PR #137 head |
| `feat/rd6018-rc-full-modularity-20261126` | Open PR #182 head |
| `feature/main-mix-countdown-display` | Open PR #180 head |
| `fix/d061-off-confirmation` | Open PR #179 head |
| `fix/rd6018-b1057-native-output-abi-20261127` | Open PR #188 head |
| `fix/rd6018-start-live-stale-setpoints-20261127` | Open PR #187 head; PR #188 base |
| `fix/rd6018-d151-generation-callback-20261127` | Open PR #185 head; PR #187 base |
| `fix/rd6018-d106-ha-autonomous-advisory-20261127` | Open PR #183 head; PR #185 base |
| `release/rd6018-b1048-python-only-contract-20261127` | Open PR #183 base |

All nine open PRs (#59, #137, #179, #180, #182, #183, #185, #187, #188) and their GitHub heads/base refs were protected throughout. The stored GitHub PR history, merged commits, current production node104 slot28, and rollback slot27 were not changed by deleting remote branch labels.

## Notes

- `main` is intentionally **not** claimed to contain the installed slot28 source; branch ancestry diverges.
- This was branch-label cleanup only; no force-push, rewrite, merge, PR closure, service restart, firmware flash, or physical START.
- The accepted actual production source remains `ed0317a45620ab388d84b7e8be5d8523c0555257`; the published feature branch may have subsequent documentation commits.
- This repository audit replaces the earlier counts (121 total / 118 other branches) in the previous temporary housekeeping reports.


## 2026-11-29 - historical branch ancestry consolidation

Reviewed #180 MAIN Imin hold (signal analyzer, trace and stability tests identical; runtime owner extraction preserved), #182 modularization source (891/926 PR paths identical; 35 differ through later source/contract/document revisions). B1051 evidence restored. Merge 0a4ede35 preserves both complete historical PR tips and prior main ancestry in the active slot28-derived candidate using an explicit current-tree resolution; tree e9ac0032 unchanged. This is history consolidation, not replay of old patches or a production release. Canonical execution plan P9 explicitly holds final main merge until P3/P8; main remains unchanged. NIR independent. Full isolated regression started; no result claimed here. Exact installed source ed0317a4 remains unchanged.


## Final branch-label reconciliation (2026-11-29)

121 -> 3 remote refs, 118 deleted. Only main, independent research/pb-acid-nir, and feat/rd6018-slot28-physical-acceptance-20261129 remain. Draft PR #189 supersedes all historical open PRs. Full CI PASS at da11da15. Main unchanged pending P3/P8.


## 2026-11-29 - main integration completed

Owner-authorized PR #189 MERGED at 06ac73bac49e8f1bd24cbac0d69e234caf61e8d0; merged tree verified identical to 13ce7fa2, complete ancestry retained, no force push. Remote feature ref deleted; remote refs main and research/pb-acid-nir only, zero open PRs. Local active checkout main, fast-forwarded to origin/main. Installed slot29 remains 181be822; no production service, firmware or actuator change. Runtime source unchanged since accepted CI; latest doc-only PR/main CI not yet confirmed at merge. Physical P3/P8 remains open.

## 2026-11-29 - local branch disposition completed to one remaining working branch

Local refs reduced from 10 to 2 (main and feature/dryrun-virtual-devices). Removed eight refs: refactor/v3-modular-legacy-eradication (42 changed paths identical to main ancestor 019a9fdf), modular-legacy-eradication (59 identical to 7065fda6), archive/pr44-20261105 (source equivalent to 19577fca, documentation corrections and final newline differences), rd6018-d150-poststart-integration (ancestor of the retained virtual branch), cleanup-final-bot-bridge (retired alternate runtime, unique historical decision copied into the ledger), feature/main-mix-countdown-display and release/node104-slot22-20261118 (superseded historical candidates; all 200 and 186 added paths exist in main, not byte-identical; do not claim exact merges), wip/communication-edge-lease-20261003 (obsolete September experiment, distinct old grace policy and connector tests superseded by current owner/test architecture). No new archive/tag and no Git GC. Retained virtual dry-run branch at 691532fe: 97 paths absent from main, including standalone virtual devices, scenario replay, Delta comparison, HA Recorder replay, journal and tests. Must review reusable read-only/emulator work against current modular owners, not merge old runtime wholesale. GitHub remains main and NIR, separate research untouched. Across local/remote there are three distinct branch names, only one extra local working branch. Installed slot30 and its immediate rollback unchanged; remote node104 cleanup still blocked and not complete.

## 2026-11-29 - virtual stand branch retirement and repository cleanup

Source commit 29eb6ff8 retains 15 offline tooling/test files; history merge 1250194c preserves the 85 formerly unique virtual-stand commits with identical current tree to the source commit (no historical runtime restored). Published main, fetched and pruned, then safely removed merged feature/dryrun-virtual-devices with git branch -d. Local main is the only branch and registered worktree; GitHub has main and research/pb-acid-nir, zero open PRs. NIR not modified. Old worktree deregistered by Git, then verified its 2417 accessible residual files against historical Git blobs (LF/CRLF normalized where necessary) or identified test caches/fixtures; zero unexpected or mismatched files. Removed 19262875 bytes of duplicate source and test residue. Only inaccessible .pytest_cache remains under the old directory (Windows permission error; not bypassed). No new archive or tag. New source CI 46226841937 queued at observation, focused suites already PASS. No node104 or ESP change. Slot30 be10e99f and immediate slot29 rollback remain installed/retained. Full post-install cleanup still not closed: old node104 staging/backups were blocked by tool, and final cache directory remains.
