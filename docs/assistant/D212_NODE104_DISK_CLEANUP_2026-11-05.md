# D212 — Node104 release cleanup during active Pb charge (2026-11-05)

## Authorization and boundaries
User explicitly requested maximum disk reclamation and removal of old installed releases, predecessor app/venv trees, release backups, staging and historical software archives. Current production D209 (D210 COMMITTED) remains installed; the user independently started a new EFB 65 Ah Main Charge session. This cleanup made **no Output, Iset, OCP, stage, service restart or firmware changes**.

## Before and after
- Baseline root free bytes: **556441600** (previous D211 postdeploy 556597248).
- After historical D144–D210 backups and old-app/old-venv removed: **4387524608 bytes**.
- After D203/D210 staging, D090 software predecessor, candidate snapshots and obsolete source directories removed: **5301886976 bytes**.
- After off-host migration and removal of old frozen archive / D090 state-backup: +132255744 bytes.
- After 31 superseded source/wheelhouse/manifest tar files removed from /tmp: +171028480 bytes.
- Final observed root free bytes: **5605076992** (~5.61 GB decimal, 5.22 GiB), filesystem approximately 31% used.
- Total gain versus baseline: **5048635392 bytes** (~5.05 GB).

## Removed from node104
- All d144/d162/d166/d194/d199/d201/d203/d210 predecessor backup directories and remaining old-app/old-venv copies.
- Both 288MB-class historical /tmp stages D203 and D210, candidate-dNNN scratch directories, old UI/patch copies.
- Historical node104 source backups hidden inside state/.node104-old-* and state/.node104-stage-* (not the live state records).
- D090 backup app and venv; the D090 archived state was separately exported off-host and then the retired backup directory removed.
- Old frozen release tar.gz after successful independently SHA256-verified transfer; 31 standalone archived source/wheelhouse/manifest files in /tmp.

## Off-host preservation
A frozen archive containing legacy source, state and an older .env was copied through host-key-pinned SSH to HOME-PC private evidence storage under E:\\CODEX\\RD6018_V3_SAFE_ACCEPTANCE_LUNA_EVIDENCE\\retired_node104_snapshots. Local bytes matched the remote SHA256 **bad55b58f109e60f5086b7679f418de962b989718094ec5c5426fd90e79ffd14** (95245130 bytes). Do not put this file in Git or expose it in chat; it contains historical secrets.

The old D090 state snapshot was independently streamed as a **state-only** tar.gz to the same HOME-PC private evidence directory. Verified 2506 state entries, 6257162 bytes, SHA256 **abbddebee6e36bb7c47e4ca3f4b72c4ae6d97204ee2747ddf434288f2fc8544f**. No state archive was uploaded to the Git repo.

## Preserved on node104
- Production /opt/services/rd6018-bot/app and /venv, current systemd unit, secret environment, all current state and user recipes, state/rd6018.db, charging history, event journal and text logs.
- D090 and D210 transaction / installed-source JSON identities remain for provenance. A later source build is available from HOME-PC, but earlier predecessor backup directories are deliberately absent.
- System journal (~194MB) retained for operational incident forensics.
- APT cache (~81MB) retained because unattended-upgrades was active during inspection; do not modify package-manager state while it is running.

**Important consequence:** Existing D144/D210 local release rollback by extracting their old backup directories is no longer available. Future release workflow must plan a fresh rollback snapshot from the installed running release or reinstall from HOME-PC. This tradeoff was explicitly requested by the user. No release transaction identity was falsified or rewritten.

## Post-cleanup charge acceptance
- Service remained active throughout with one bot PID **213548** and **NRestarts=0**.
- D210 installed D209 source SHA **601f119bbcfc0e431fa3667b71d241c42f2c1239** and D084 retired/not quarantined.
- Live HA at final observation: Output ON, 14.83V, current 0.24A, battery 14.83V, OCP readback ~6.60A, protection/regulation codes 0, Modbus age ~2.05s.
- Durable charge_session.json was in Main Charge, journal continued accumulating; no charge output/setpoint touched by maintenance.
- External temp 24C reported by HA but timestamp old (around 2+ hours); this is stale evidence, not proof of a fresh battery temperature reading.
- Read-only verification: /opt/services/rd6018-bot/backups empty; no actual rd6018_stage_dNNN directories remain in /tmp (two small files containing 'stage_d' in name were detected, not release directories).

## Continuation
Maintain the lean node104 policy: source history and old release artifacts on HOME-PC, current app+venv and durable state only on node104. Do not silently auto-delete current operational data/journal. For new software deployment, account for absence of legacy local rollback directories; keep D090 owner and physical acceptance, never attempt to repair historical ledger pointers by inventing backups.
