# D192 - node104 APT archive cleanup and capacity recheck (2026-11-05)

## Pre-check
The existing D191 pre-staging projection indicated a negative 26,959,872-byte margin under its two-copy conservative model. The host-key-pinned SSH session verified that node104 APT archive cache contained 113,376,348 bytes in /var/cache/apt/archives and that no apt/dpkg, D138 or deployment transaction was running. Historical staging paths under /tmp were enumerated; committed transaction journals did not show those paths in the grep check. Those old stages and all rollback copies were deliberately preserved.

## Actual operation
Executed sudo -n apt-get clean via the existing pinned SSH channel; exit code 0.
Only downloaded APT archive cache was targeted, not installed packages, user state, RD6018 venv, service, firmware, battery or charging history.

## Post-action evidence
- APT archive cache: 16,384 bytes versus 113,376,348 before.
- Root filesystem available: 1,317,892,096 bytes versus 1,122,443,264 before (delta +195,448,832 bytes). Allocated filesystem changes need not equal the apparent size of the cleaned cache directory.
- Root filesystem utilization: 84 percent versus 86 percent.
- Service remained active, MainPID 204216, NRestarts 0. No service or hardware command.

Read-only re-evaluation using the installed existing D140 allocated_bytes and constants:
- App allocated: 12,169,216 bytes.
- Venv allocated: 275,894,272 bytes.
- Existing total: 288,063,488 bytes.
- D140 minimum free immediately before rollback backup: 573,276,160 bytes.
- Under unchanged estimate of separate stage + candidate each 288,063,488 bytes, projected remaining free at the final D140 guard: 741,765,120 bytes.
- **Projected margin +168,488,960 bytes**, formerly -26,959,872.
- Advisory only. Actual target Python 3.11 venv size, future disk use and real D140 immediately before any service stop must be checked. This is not a release authorization.

## Preserved boundaries
No old /tmp staging directories, original rollback backups, D090/D144/D162/D166 ledgers or installed release identity were removed; state/SQLite charging records, D061 off_pending, firmware and service remain unchanged. No new target venv, software upload, installation, restart, owner transition or physical Output actuation occurred.

The current installed release is D166. D190 profile targets source-only D189 fe5b2a3; later D191 4e7f65b passed 2,998 full Linux tests and must have a separately updated target profile before production. Local GitHub credentials remain invalid at last check; the local feature branch is authoritative for work not published to the user's GitHub remote.
