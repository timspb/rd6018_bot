# D190 — D166 to D189 observed successor profile (2026-11-05)

## Exact candidate and production evidence
The existing D124 profile loader accepts the non-activating draft at docs/operations/evidence/D190_D166_TO_D189_PROFILE_DRAFT.json.
Installed release D166 COMMITTED source SHA 48bae75219a586f2d3a91b530dadbfeadcb9eb2a. Verified source-only candidate D189 SHA fe5b2a399c9d7ca4f45eb5eea21fdf9e1bc5de75.
Archive SHA256 461d82d155133f530038d9e1b1e071aeaa128324822b7e11d8b7aff858b1b2e4; staging manifest SHA256 58d0a3c1655abf51d760c1c3642ff17fcfc21572f92b13dad7740d30c5b2a0a8.
Git D166..D189 changes 54 paths, firmware unchanged; D124 classifier returns python_control_change requiring targeted regression and fresh independent physical OFF.

Read-only pinned-SSH observation on node104:
- Active MainPID 204216; installed interpreter Python 3.11.
- D137 composite preimage SHA256 9fd5a4aa445dd626bc6b8d6c105cfc6273252b8f0f344a834f40627a4aaf4347. It is the D138 expected preimage, pinned in D190.
- Separately installed D090 app inventory SHA256 2f361582c6ed00b9f76d787eb4abde46f72a176750e2269a84650c31f0983061. Do NOT interchange it with composite D137.
- Service environment hash only: 374d4b0decee7d04d0f4358bdcb30a58737c5edd2d3f743cc65d10e56dabc6b3. No secret values were copied or printed.
- Systemd unit digest 74146a925d8c80a6a240f78877e76e060e674f6928f748db43891e7ff1b0e068.
- Existing read-only D091 collector digest 1127e9e3ba52a43ca97ddd8501ea4ac9a52887e708d725fd1299fd22d15a2398.
- D137 observed no managed session and valid retired-session history; historical D090 still STARTED. D144/D162/D166 have previously verified COMMITTED identities.

## Verification
D190 profile passes existing load_software_release_profile. Tests of exact source/old SHA, firmware/lease pins, 54 changed paths, archive/manifest hashes and tampered TTL rejection. Focused Linux D190+D124+D138+D142+D144+D162+D145: 53 PASS, 12 subtests PASS.
Earlier full D189 suite 2992 PASS/1680 subtests applies to exact older fe5b2a3 only. This later draft/test is not inside the frozen D189 source archive.

## Deployment boundary
HOME-PC WSL has Python 3.12 but not Python 3.11. node104 has Python 3.11; candidate venv has NOT been created. Do not fake 3.11 or bypass D138 venv, pip check, size, capacity or physical OFF gates. Existing production_venv_builder uses python3.11 -m venv and pip install and must act only through reviewed existing D090-locked successor staging, not mutate the live venv.
The historical node104_d145_entrypoint is pinned to obsolete D146 and cannot execute D189 unchanged. The existing owner-bound successor slot supports a free slot without a second orchestrator. Refresh D137, app+venv inventory, HANDS_OFF and native/HA physical OFF immediately before cutover; snapshot pins can drift.
node104, systemd, Output, firmware, persistent D061 off_pending, all service data and old D090 journal remain unchanged. SOURCE_PREPARED / PROD_HOLD. GitHub push remains blocked by HOME-PC authentication; user-owned remote main unchanged.
