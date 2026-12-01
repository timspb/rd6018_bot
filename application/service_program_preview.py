"""User-facing battery-service goal mapped to the existing native recipe owner.

Read-only composition over the existing battery assessment and D18 service
plan. Never create a pretend BW600 load method or turn an experimental program
into an ordinary RD6018 START.
"""
from __future__ import annotations

from dataclasses import dataclass

from pb_domain import BatteryIdentity
from runtime.charge.evidence.service_assessment import ServiceAssessment, ServiceStrategy
from runtime.charge.programs.native_recipe_catalog import get_native_recipe
from runtime.discharge.sequence import SequenceStepKind
from runtime.discharge.service_composition import ServiceModules, compose_service_plan


GOALS = ("diagnostic", "normal", "recovery", "conditioning", "capacity")
GOAL_LABELS = {
    "diagnostic":"Диагностика",
    "normal":"Обычный заряд",
    "recovery":"Восстановление",
    "conditioning":"Обслуживание",
    "capacity":"Ёмкость / разряд",
}


def service_goal_catalog() -> dict:
    """One canonical non-actuating list for Telegram and PC Recipe Studio."""
    from pb_domain import BatteryChemistry
    recipes={}
    for chemistry in (BatteryChemistry.CA_CA,BatteryChemistry.EFB,BatteryChemistry.AGM):
        recipes[chemistry.value]={
            goal:get_native_recipe(
                "native_"+chemistry.value+"_"+goal).recipe_id
            for goal in ("normal","recovery","conditioning")
        }
    return {
        "goals":[{"id":goal,"label":GOAL_LABELS[goal]} for goal in GOALS],
        "native_recipes":recipes,
        "capacity_physical_status":"BW600_XH_HOLD",
        "physical_start_authorized":False,
    }


@dataclass(frozen=True)
class ServiceProgramPreview:
    battery_id: str
    goal: str
    recipe_id: str | None
    stage_names: tuple[str, ...]
    status: str
    next_action: str
    physical_start_authorized: bool = False


def preview_service_program(
    battery: BatteryIdentity, assessment: ServiceAssessment, goal: str,
) -> ServiceProgramPreview:
    if (not isinstance(battery, BatteryIdentity)
            or not isinstance(assessment, ServiceAssessment)
            or goal not in GOALS):
        raise ValueError("selected_battery_assessment_and_supported_goal_required")
    battery_id = battery.battery_id
    plan_options = dict(
        battery_id=battery_id,
        review_reference="service:operator-preview",
        diagnosis_reference="initial-independent-diagnosis",
    )
    unsafe = assessment.strategy is ServiceStrategy.STOP
    # STOP is a diagnosed hazard, not a feature-level BW600 hold. It takes
    # priority over every requested service goal, including capacity.
    if unsafe:
        plan=compose_service_plan(ServiceModules(**plan_options))
        return ServiceProgramPreview(
            battery_id,goal,None,tuple(s.kind.value for s in plan.steps),
            "SAFETY_REVIEW",
            "Independently reviewed safety concern: stop the service workflow "
            "and inspect /battery_assess before selecting any new stage.")
    if goal == "capacity":
        # There is no accepted real BW/XH CC current-method profile to bind.
        # Keeping an executable load out of the preview is intentional.
        return ServiceProgramPreview(
            battery_id,goal,None,
            ("INITIAL_DIAGNOSTICS","MODEL_FULL_CHARGE","POST_CHARGE_REST",
             "OPTIONAL_REVIEWED_CC_CAPACITY","FINAL_CHARGE_OR_RETIREMENT"),
            "PHYSICAL_BW_METHOD_HOLD",
            "Review battery diagnostic and existing capacity history with "
            "/battery_assess and /battery_capacity; no BW600 START until "
            "physical acceptance and a reviewed model-specific CC method.")
    if goal == "diagnostic" or unsafe:
        plan=compose_service_plan(ServiceModules(**plan_options))
        return ServiceProgramPreview(
            battery_id,goal,None,tuple(s.kind.value for s in plan.steps),
            "SAFETY_REVIEW" if unsafe else "DIAGNOSTICS",
            "Review measured voltage/current/temperature and battery history "
            "via /battery_assess before selecting a charging method.")
    profile=battery.chemistry.value
    recipe_id="native_"+profile.lower().replace("/","_")+"_"+goal
    recipe=get_native_recipe(recipe_id)
    if goal == "normal":
        # Unknown SOC/function or absent formal charge-need review is not an
        # independent contraindication for an *ordinary* model charge.
        # It must go through the established registered-battery START
        # wizard and physical safety preflight; don't silently block a
        # reproducible preparatory charge before optional capacity testing.
        if assessment.strategy is ServiceStrategy.USE:
            return ServiceProgramPreview(
                battery_id,goal,None,
                tuple(s.kind.value for s in compose_service_plan(
                    ServiceModules(**plan_options)).steps),
                "CHARGE_NOT_INDICATED",
                "Current independent functional review finds no intervention "
                "needed. Review /battery_assess if circumstances changed.")
        plan_options["ordinary_charge_reference"]=recipe.recipe_id
        plan=compose_service_plan(ServiceModules(**plan_options))
        stages=tuple(s.kind.value for s in plan.steps)
    else:
        # This plan may reference an ACTUAL reviewed method, but never
        # marks selection or treatment as physically complete. Diagnosis
        # from a selected objective alone cannot create a recovery stage.
        method=assessment.recovery_method_reference
        if assessment.strategy is not ServiceStrategy.RECOVERY_REVIEW or not method:
            return ServiceProgramPreview(
                battery_id,goal,None,
                tuple(s.kind.value for s in compose_service_plan(
                    ServiceModules(**plan_options)).steps),
                "RECOVERY_METHOD_REVIEW_REQUIRED",
                "No currently qualified bounded recovery method and "
                "independent diagnostic basis were found. Review the "
                "registered battery and method in /battery_assess.")
        plan_options["treatment_reference"]=method
        plan=compose_service_plan(ServiceModules(**plan_options))
        stages=tuple(s.kind.value for s in plan.steps)
    return ServiceProgramPreview(
        battery_id,goal,recipe.recipe_id,stages,
        ("CHARGE_NEED_REVIEW_REQUIRED"
         if goal == "normal" and assessment.strategy is not ServiceStrategy.ORDINARY_CHARGE
         else "METHOD_REVIEW_REQUIRED"),
        "Existing native RD6018 recipe available in /recipes. "
        "Review model applicability and diagnostic admission before START; "
        "treatment completion remains independent of selection. "
        "Manufacturer FINISH, DESULF and MIX keep their existing owners.")


__all__=["GOALS","GOAL_LABELS","service_goal_catalog",
         "ServiceProgramPreview","preview_service_program"]
