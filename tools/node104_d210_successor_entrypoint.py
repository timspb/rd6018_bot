#!/usr/bin/env python3
"""D210 exact D203->D209 successor through the existing D090 owner (no new owner).

This is a pinned entrypoint for the pre-existing D145/D144 transition.
Prepare remains observation-only. Execute still requires fresh owner-locked D142,
D140, D149 proofs and the unoccupied D210 transaction slot.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

TOOLS = str(Path(__file__).resolve().parent)
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import node104_d090_release as release
import node104_d090_transaction as d090
from tools.node104_d124_release_profile import load_software_release_profile
from tools.d144_owner_binding import prepare_only, execute_under_owner, recover_under_owner
from tools.d149_observer_router import D147_SHA, D148_SHA, ReadOnlyObserverRouter
from tools.node104_d145_entrypoint import verify_pinned_observer

PROFILE_SHA256 = "04fad46c818001b1b49b229bb3cf63d4765f0f54abde2d096bb2b26fac6e3d3c"
SOURCE_SHA = "601f119bbcfc0e431fa3667b71d241c42f2c1239"
OLD_SOURCE_SHA = "9242ac228f3074bb3e24d9f5736e7e47d972a06c"
PREIMAGE_SHA256 = "923ad3e12043d2d407d1a30dad53e414a17e2d9779c863a80718849cce481586"
CANDIDATE_SHA256 = "5897eb5a56e23aae7877fab6d48a013af314564b0bcbd8c137e55d115f513f3a"
TRANSACTION_SLOT = "d210"
STAGE = Path("/tmp/rd6018_stage_d210_" + SOURCE_SHA)


def default_profile() -> Path:
    return Path(__file__).resolve().parents[1] / "docs/operations/evidence/D210_D203_TO_D209_PROFILE_DRAFT.json"


def load_pinned_profile(path: Path):
    if path.is_symlink() or not path.is_file():
        raise d090.TransactionError("D210 profile missing/unsafe")
    if hashlib.sha256(path.read_bytes()).hexdigest() != PROFILE_SHA256:
        raise d090.TransactionError("D210 profile digest drift")
    pin, preimage, record = load_software_release_profile(path)
    if (pin.source_sha != SOURCE_SHA or pin.old_source_sha != OLD_SOURCE_SHA
            or preimage != PREIMAGE_SHA256
            or record["proof_collector_sha256"] != D147_SHA
            or pin.edge_lease_ttl_s != 900 or pin.edge_renewal_s != 300):
        raise d090.TransactionError("D210 release identity/physical proof drift")
    return pin, preimage


def build_owner(path: Path):
    pinned, preimage = load_pinned_profile(path)

    def admission():
        current, current_preimage = load_pinned_profile(path)
        if current != pinned or current_preimage != preimage:
            raise d090.TransactionError("D210 profile changed during owner lifecycle")

    return d090.D090Transaction(
        Path(release.ROOT),
        service=d090.SystemdService(pinned),
        proof=ReadOnlyObserverRouter(Path(release.ROOT)),
        host_check=d090.production_host_check,
        acceptance=lambda: None,
        venv_builder=d090.production_venv_builder,
        pinned=pinned,
        software_release=True,
        preimage_inventory_sha256=preimage,
        release_admission=admission,
    )


def make_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("prepare", "execute", "recover"))
    parser.add_argument("--profile", type=Path, default=default_profile())
    parser.add_argument("--stage", type=Path, default=STAGE)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = make_parser().parse_args(argv)
    d090.production_host_check()
    owner = build_owner(args.profile)
    root = Path(release.ROOT)
    observer = verify_pinned_observer(root, "d147-proof/node104_d091_physical_proof_collector.py", D147_SHA)
    if args.phase == "prepare":
        result = prepare_only(owner, stage=args.stage, source_sha=SOURCE_SHA,
                              preimage_sha256=PREIMAGE_SHA256, collector=observer)
    elif args.phase == "execute":
        verify_pinned_observer(root, "d147-proof/d150_poststart_d091_collector.py", D148_SHA)
        result = execute_under_owner(owner, stage=args.stage, preimage_sha256=PREIMAGE_SHA256,
                                     collector=observer, transaction_slot=TRANSACTION_SLOT)
    else:
        verify_pinned_observer(root, "d147-proof/d150_poststart_d091_collector.py", D148_SHA)
        result = recover_under_owner(owner,
                                     expected_candidate_identity_sha256=CANDIDATE_SHA256,
                                     transaction_slot=TRANSACTION_SLOT)
    print(json.dumps(result, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
