"""Install one immutable Ca/Ca 72Ah 1A acceptance recipe (data only)."""
from __future__ import annotations
import argparse
import os
from pathlib import Path
from pb_domain import ChargeIntent
from runtime.charge.programs.native_recipe_draft_library import NativeRecipeDraftLibrary
from runtime.charge.programs.native_recipe_session import select_native_recipe_version
from physical_test_control_main_smoke import RECIPE_NAME, RECIPE_VERSION, RECIPE_SHA256

STATE = Path("/opt/services/rd6018-bot/state/native_recipe_drafts")


def install_fixed_native_recipe(root: Path = STATE) -> str:
    catalog = NativeRecipeDraftLibrary(root)
    draft = {
        "schema": 1, "execution_kind": "native_authority",
        "base_recipe_id": "native_ca_ca_normal",
        "overrides": {
            "charge.main.current_c_rate": 1.0 / 72.0,
            "charge.main.ca_voltage_v": 14.4,
        },
    }
    versions = catalog.versions(RECIPE_NAME)
    if versions:
        if versions != (RECIPE_VERSION,):
            raise RuntimeError("untrusted fixed MAIN smoke recipe versions")
        existing = catalog.load(RECIPE_NAME, RECIPE_VERSION)
        if existing.as_document() != draft:
            raise RuntimeError("existing fixed MAIN smoke recipe differs")
    else:
        catalog.save(RECIPE_NAME, RECIPE_VERSION, draft)
    selected = select_native_recipe_version(
        catalog, RECIPE_NAME, RECIPE_VERSION,
        profile="Ca/Ca", intent=ChargeIntent.NORMAL,
    )
    if selected.content_sha256 != RECIPE_SHA256:
        raise RuntimeError("fixed MAIN smoke recipe fingerprint mismatch")
    return selected.content_sha256


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--install", action="store_true")
    args = parser.parse_args(argv)
    if not args.install or os.geteuid() != 0:
        raise SystemExit("requires explicit root-only --install")
    print("MAIN_SMOKE_NATIVE_DRAFT_INSTALLED", install_fixed_native_recipe())


if __name__ == "__main__":
    main()
