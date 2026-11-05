#!/usr/bin/env python3
"""D203 exact D201->D202 successor through the existing D090 owner (no new owner).

This is a pinned entrypoint for the pre-existing D145/D144 transition.
Prepare remains observation-only. Execute still requires fresh owner-locked D142,
D140, D149 proofs and the unoccupied D203 transaction slot.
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

PROFILE_SHA256 = "582059404f08823a2275fa8a0fbb611bba1d931d1e953b37be0a07792638526e"
SOURCE_SHA = "9242ac228f3074bb3e24d9f5736e7e47d972a06c"
OLD_SOURCE_SHA = "edc3ff84e0bdafcd3a6f9becd0bd9da7a33729db"
PREIMAGE_SHA256 = "c9438ea4190cee1c11966548994c83facb2f058914db98118d03ac2226179927"
CANDIDATE_SHA256 = "323ac9ba042426e3544ec5bd780c8a303a1f779c9e1ce64909104a226b5b4c94"
TRANSACTION_SLOT = "d203"
STAGE = Path("/tmp/rd6018_stage_d203_" + SOURCE_SHA)


def default_profile() -> Path:
    return Path(__file__).resolve().parents[1] / "docs/operations/evidence/D203_D201_TO_D202_PROFILE_DRAFT.json"


def load_pinned_profile(path: Path):
    if path.is_symlink() or not path.is_file():
        raise d090.TransactionError("D203 profile missing/unsafe")
    if hashlib.sha256(path.read_bytes()).hexdigest() != PROFILE_SHA256:
        raise d090.TransactionError("D203 profile digest drift")
    pin, preimage, record = load_software_release_profile(path)
    if (pin.source_sha != SOURCE_SHA or pin.old_source_sha != OLD_SOURCE_SHA
            or preimage != PREIMAGE_SHA256
            or record["proof_collector_sha256"] != D147_SHA
            or pin.edge_lease_ttl_s != 900 or pin.edge_renewal_s != 300):
        raise d090.TransactionError("D203 release identity/physical proof drift")
    return pin, preimage


def build_owner(path: Path):
    pinned, preimage = load_pinned_profile(path)

    def admission():
        current, current_preimage = load_pinned_profile(path)
        if current != pinned or current_preimage != preimage:
            raise d090.TransactionError("D203 profile changed during owner lifecycle")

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
