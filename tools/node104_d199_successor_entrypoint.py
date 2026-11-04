#!/usr/bin/env python3
"""D199 exact D194->D197 successor through the existing D090 owner (no new owner).

This is a pinned entrypoint for the pre-existing D145/D144 transition.
Prepare remains observation-only. Execute still requires fresh owner-locked D142,
D140, D149 proofs and the unoccupied D199 transaction slot.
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

PROFILE_SHA256 = "bce735a5568ad91b986472af8cf2a83175a612e16144dafb15a76aaf81c20f65"
SOURCE_SHA = "2699cdac2dd4894d5432ed055f4bc879094b905f"
OLD_SOURCE_SHA = "4e7f65bd025f4857708cc2af7d4875655cd1c0b2"
PREIMAGE_SHA256 = "fa4ce93607a1628d30afbcf7425a05b76820b2f57fc5e6d97295bfd6e5872047"
CANDIDATE_SHA256 = "3aad54b7e12404d875846de7d5d6214e7964b345d640e943c2638f7c4bfdd6dc"
TRANSACTION_SLOT = "d199"
STAGE = Path("/tmp/rd6018_stage_d198_" + SOURCE_SHA)


def default_profile() -> Path:
    return Path(__file__).resolve().parents[1] / "docs/operations/evidence/D198_D194_TO_D197_PROFILE_DRAFT.json"


def load_pinned_profile(path: Path):
    if path.is_symlink() or not path.is_file():
        raise d090.TransactionError("D199 profile missing/unsafe")
    if hashlib.sha256(path.read_bytes()).hexdigest() != PROFILE_SHA256:
        raise d090.TransactionError("D199 profile digest drift")
    pin, preimage, record = load_software_release_profile(path)
    if (pin.source_sha != SOURCE_SHA or pin.old_source_sha != OLD_SOURCE_SHA
            or preimage != PREIMAGE_SHA256
            or record["proof_collector_sha256"] != D147_SHA
            or pin.edge_lease_ttl_s != 900 or pin.edge_renewal_s != 300):
        raise d090.TransactionError("D199 release identity/physical proof drift")
    return pin, preimage


def build_owner(path: Path):
    pinned, preimage = load_pinned_profile(path)

    def admission():
        current, current_preimage = load_pinned_profile(path)
        if current != pinned or current_preimage != preimage:
            raise d090.TransactionError("D199 profile changed during owner lifecycle")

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
