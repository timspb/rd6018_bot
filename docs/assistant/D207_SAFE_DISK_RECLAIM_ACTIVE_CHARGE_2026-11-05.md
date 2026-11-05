# D207 — Safe disk cleanup during active charge (2026-11-05)

## Scope and safety
User requested free disk space while node104 was actively charging. This maintenance was constrained to unused temporary staging; no charger commands, Output/setpoint or stage changes, service restart, history/SQLite deletion, firmware edit or rollback deletion. Used existing SSH host-key fingerprint and known_hosts pins.

## Before
- node104 service ActiveState=active, MainPID=211939, NRestarts=0; charge control mode pb_managed.
- Root filesystem available 308187136 bytes at initial read-only inventory, 97% utilization.
- /tmp contained old D201 staging about 288 MiB and current D203 staging about 288 MiB. /opt/services/rd6018-bot stores all historical state-preserving backups and older installed app/venv copies, explicitly preserved.
- APT archive cache was approximately 2606068 bytes; /var/log journal about 194 MiB, charging evidence must not be discarded for disk pressure.

## Exact cleanup
Targeted only the superseded /tmp/rd6018_stage_d201_edc3ff84e0bdafcd3a6f9becd0bd9da7a33729db.

Before deletion a single guarded remote Python operation re-verified:
- path is an ordinary directory directly under /tmp, not a symlink;
- current D203 stage exists; d203-backup and d201-backup exist;
- D203_TRANSACTION phase COMMITTED;
- durable control mode pb_managed and active bot service with NRestarts=0;
- no full-path references to the target in any D*_TRANSACTION.json or D*_INSTALLED_RELEASE.json;
- no process command-line, cwd, exe, or open fd referencing the target.

Only the exact old D201 directory was removed. Guarded command exited 0:
- filesystem free bytes immediately before 308166656;
- after 610004992;
- recovered 301838336 bytes.
- Follow-up df reported 609992704 free, root utilization 93% (previously 97%).
- D203 stage and d203-backup retained, obsolete D201 stage absent; service remained active MainPID=211939, NRestarts=0, mode pb_managed.

## Deferred APT cache maintenance
An attempted apt-get clean was *not run*: the guard detected active unattended-upgr and exited before mutating APT files. Do not clean package-manager cache while apt/dpkg/unattended upgrades is active.

## Remaining boundaries
No production source update or new transaction. Disk capacity is improved but still not sufficient to assume a future full staging and rollback will pass D140; actual D140 must be run before another release. Do not delete d203/d201 or prior rollback backups, user charge-history archives, SQLite, systemd journal or current staging merely for more space while charging. The existing D204 source-only UI corrections remain uninstalled until safe charge completion.

## Git and continuity
Keep local feature branch and RD6018_CURRENT_CHECKPOINT.md current. The separate pre-existing dirty main checkout is preserved. Remote GitHub sync remains unconfirmed due to prior HOME-PC authentication failure.
