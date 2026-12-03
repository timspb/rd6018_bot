"""Original paired RD/BW/XH charge-path ownership around a D34 Step.

Research does not command relays or SET directly. A Step after D18 CAPACITY
uses the same already accepted paired owner and original execution port as
a Native main charge, and never starts until BW is physically OFF and
the charge contacts are positively closed. No A1-A7 substitute.
"""
from __future__ import annotations

from application.research_discharge_handoff import requires_paired_owner
from application.research_native_reentry import (
    prepare_original_charge_path,original_charge_path_still_ready,
)


def check_postload_normal_workpoints(*,recipe,profile,capacity_ah):
    """Reuse the original NORMAL MAIN recipe's model workpoint envelope.

    A generic Step pinned in a NORMAL service programme does NOT inherit
    automatic permission for an experimental recovery/high-voltage method.
    Reviewed DESULF/MIX remain their separate original physical owners.
    """
    from runtime.charge.strategy.main_targets import select_main_target
    from runtime.charge.programs.recipe_schema import Recipe
    if not isinstance(recipe,Recipe):
        raise ValueError("original bounded Step recipe required")
    model=select_main_target(profile=profile,capacity_ah=capacity_ah)
    for command in recipe.steps:
        if command["action"]!="set":
            continue
        voltage=command["params"]["voltage_v"]
        current=command["params"]["current_a"]
        if voltage>model.voltage_v or current>model.current_a:
            raise ValueError(
                "postload normal Step exceeds original accepted model MAIN; "
                "separate recovery method review required")


async def original_step_path_ready(host,port,*,binding,output_is_on):
    if not requires_paired_owner(host):
        return "READY"
    if binding is None:
        return ("READY" if await prepare_original_charge_path(host,port)
                else "PENDING")
    return ("READY" if await original_charge_path_still_ready(
        host,port,output_is_on=output_is_on) else "LOST")


__all__=["original_step_path_ready","check_postload_normal_workpoints"]
