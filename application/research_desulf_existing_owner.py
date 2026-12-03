"""D34 reviewed DESULF through the ORIGINAL durable Step budget owner.

No new electrical algorithm, hardware driver, clock, ledger or START.
The source is the already-bound ExecutionPort plus its externally established
physical through-OFF bounds. Hardware without such a source remains HOLD.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Any,Callable,Mapping

from pb_domain import ChargeIntent
from runtime.charge.evidence.service_assessment import (
    RecoveryReview,SessionServiceReview,
)
from runtime.charge.strategy.recovery_budget_ledger import (
    BudgetIdentity,BudgetLedger,ElapsedBounds,
)
from application.recovery_budget_runner import ReviewedRecipeBudget


@dataclass(frozen=True)
class OriginalDesulfBudgetBootstrap:
    """Original budget context plus its independently bounded clock origin."""
    budget: ReviewedRecipeBudget
    origin: ElapsedBounds
    initial_off_reference: str
    # Required only when the original hardware owner also requests an ESP
    # nonrenewable command deadline; this is NEVER inferred from the ESP.
    physical_off_upper_s: float | None = None
    physical_containment_reference: str | None = None


@dataclass(frozen=True)
class OriginalDesulfBudgetSource:
    """Adapter to the existing physical owner, NOT an additional executor.

    prepare is provided by an installed, independently qualified
    containment/clock source. D34 cannot invent physical worst-case bounds.
    """
    port: Any
    prepare: Callable[...,OriginalDesulfBudgetBootstrap]
    # Opt-in for an installed edge deadline. An independent physical OFF
    # contract is still mandatory; the ESP timer only requests Modbus OFF.
    edge_deadline_required: bool = False


def reviewed_desulf_stage(program:Mapping)->dict|None:
    stages=program["stages"]
    matches=[s for s in stages if s["operation"]=="desulf"]
    if not matches:
        return None
    if (len(matches)!=1 or program["purpose"] not in ("research","recovery")
            or stages[0]["operation"]!="diagnostics"):
        raise ValueError("reviewed DESULF requires a unique diagnostic-led program")
    stage=matches[0]
    method=stage.get("method_profile")
    bound=program["bindings"].get(stage["id"])
    from application.research_combined_recovery import reviewed_desulf_mix_program
    combined=reviewed_desulf_mix_program(program)
    if (stage.get("completion") is not None
            or stage["max_visits"]!=1
            or (combined is None and any(s["operation"] in
                   ("native","step","main","finish","mix","desulf")
                   for s in stages if s is not stage))
            or (combined is not None and combined[0] is not stage)
            or not isinstance(method,dict)
            or method.get("kind")!="step"
            or not isinstance(method.get("document"),dict)
            or not isinstance(bound,dict) or bound.get("kind")!="step"
            or bound.get("id")!=method["document"].get("name")
            or bound.get("version")!=method["document"].get("version")
            or bound.get("method_reference")!=stage["method_reference"]):
        raise ValueError("DESULF needs a single exact immutable budgeted Step owner")
    return stage


def exact_desulf_review_scope(program:Mapping)->str|None:
    stage=reviewed_desulf_stage(program)
    if stage is None:
        return None
    binding=program["bindings"][stage["id"]]
    return f"step:{binding['id']}:{binding['version']}"


def resolve_desulf_program_scope(app,pending)->str|None:
    if getattr(pending,"research_program_id",None) is None:
        return None
    from runtime.charge.programs.native_recipe_draft_library import (
        NativeRecipeDraftLibrary,
    )
    from runtime.charge.programs.research_program_library import (
        ResearchProgramLibrary,
    )
    catalog=app._user_recipe_catalog.library
    program=ResearchProgramLibrary(
        catalog,NativeRecipeDraftLibrary(
            catalog.root.parent/"native_recipe_drafts")
    ).load(pending.research_program_id,pending.research_program_version)
    if program["battery_id"]!=pending.battery_id:
        raise ValueError("DESULF program battery changed")
    return exact_desulf_review_scope(program)


def scoped_research_desulf_review(host,binding:SessionServiceReview)->bool:
    """Allow review recheck only for this original immutable D34 stage."""
    if (not isinstance(binding,SessionServiceReview)
            or getattr(host,"_research_sequence_cursor",None) is None
            or getattr(host,"_research_session_id",None)!=binding.session_id
            or getattr(host,"_v2_battery_id",None)!=binding.battery_id):
        return False
    import json
    try:
        frozen=json.loads(
            host._research_sequence_cursor.plan.research_document_json)
        stage=reviewed_desulf_stage(frozen)
        if stage is None or exact_desulf_review_scope(frozen)!=binding.scope:
            return False
        return stage["id"] in (
            step.reference for step in host._research_sequence_cursor.plan.steps)
    except (ValueError,TypeError,KeyError,AttributeError):
        return False


async def preflight_original_research_desulf(
        *,app,pending,port,program,service_review,review_scope):
    """Reuse original registry/recipe/plan and execution-port provenance."""
    stage=reviewed_desulf_stage(program)
    if stage is None:
        return None
    if pending.intent not in (ChargeIntent.RECOVERY,ChargeIntent.CONDITIONING):
        raise ValueError("DESULF requires reviewed RECOVERY/CONDITIONING")
    expected=exact_desulf_review_scope(program)
    source=getattr(app,"_research_desulf_budget_source",None)
    if (review_scope!=expected
            or not isinstance(source,OriginalDesulfBudgetSource)
            or source.port is not port or not callable(source.prepare)
            or not service_review.allowed
            or type(service_review.review_id) is not int):
        raise ValueError("DESULF original physical budget source not bound")
    from battery_registry import latest_service_review
    from application.recipe_policy import chemistry_for_profile
    from application.recovery_budget_binding import check_budget_binding
    from runtime.charge.programs.recipe_preflight import inspect_recipe
    record=await latest_service_review(pending.battery_id)
    binding=program["bindings"][stage["id"]]
    recipe=app._user_recipe_catalog.library.load(
        binding["id"],binding["version"])
    reviewed=getattr(getattr(record,"evidence",None),"reviewed_budget",None)
    if (record is None or record.current is not True
            or record.review_id!=service_review.review_id
            or record.recipe_scope!=expected
            or record.intent!=pending.intent
            or record.condition!=pending.condition
            or record.identity.battery_id!=pending.battery_id
            or record.identity.chemistry is not chemistry_for_profile(pending.profile)
            or abs(record.identity.nominal_capacity_ah-pending.capacity_ah)>1e-9
            or record.evidence.assess(record.identity,record.intent)
                is not RecoveryReview.CANDIDATE_REVIEWED
            or record.evidence.method_reference!=stage["method_reference"]
            or reviewed is None or reviewed.mixed is not None
            or reviewed.recipe_digest!=recipe.digest
            or binding["digest"]!=recipe.digest
            or not inspect_recipe(recipe).admissible_structure
            or not recipe.steps or recipe.steps[-1]["action"]!="off"
            or not any(s["action"]=="set" for s in recipe.steps)):
        raise ValueError("DESULF immutable method or current reviewed budget changed")
    # D34 is not an actuator: the original Step budget must cover every SET.
    # A time-limited phase cannot be completed by an advisory D34 goal.
    preview=BudgetIdentity(
        "research-source-preflight",pending.battery_id,
        record.review_id,expected,recipe.digest)
    review=SessionServiceReview(
        record.review_id,preview.session_id,pending.battery_id,
        pending.intent.value,expected)
    result=await check_budget_binding(
        reviewed.bind(preview),session_review=review,
        selected_recipe=recipe,selected_native=None)
    if not result.valid:
        raise ValueError("DESULF original reviewed budget: "+result.reason)
    for step in recipe.steps:
        if step["action"]!="set":
            continue
        limits=stage["limits"]
        if (step["params"]["voltage_v"]>limits.get("voltage_v",float("inf"))
                or step["params"]["current_a"]>limits.get("current_a",float("inf"))):
            raise ValueError("DESULF physical SET exceeds research limits")
    return source


async def initialize_original_desulf_budget(
        *,host,port,stage,visit,binding,qualified):
    """Original SQLite BEGIN before original durable first SET.

    The physical-source provider supplies true conservative clock/containment
    bounds. D34 requires an exact original receipt and cannot choose bounds.
    """
    if (visit!=1 or not isinstance(qualified,Mapping)
            or qualified.get("source")!="native_rd"
            or qualified.get("quality")!="qualified"
            or qualified.get("values",{}).get("output_on")!=0):
        raise ValueError("original DESULF initial Native R18 OFF unqualified")
    source=getattr(host,"_research_desulf_budget_source",None)
    if (not isinstance(source,OriginalDesulfBudgetSource)
            or source.port is not port):
        raise ValueError("original DESULF physical budget source unavailable")
    from battery_registry import latest_service_review
    from application.recovery_budget_store import create_reviewed_budget
    review=getattr(host,"_service_review_binding",None)
    identity=BudgetIdentity(
        host._v2_trace_session_id,host._v2_battery_id,
        review.review_id,review.scope,binding.session.recipe.digest)
    record=await latest_service_review(host._v2_battery_id)
    if (record is None or not record.current or
            record.review_id!=review.review_id or
            record.recipe_scope!=review.scope or
            record.evidence.method_reference!=stage["method_reference"]):
        raise ValueError("original DESULF review superseded before BEGIN")
    reviewed=record.evidence.reviewed_budget
    if reviewed is None or reviewed.recipe_digest!=identity.recipe_digest:
        raise ValueError("original DESULF plan changed")
    result=source.prepare(
        host=host,port=port,stage=stage,
        original_binding=binding,identity=identity,
        session_review=review,reviewed_plan=reviewed,
        initial_native=qualified)
    if (not isinstance(result,OriginalDesulfBudgetBootstrap)
            or not isinstance(result.budget,ReviewedRecipeBudget)
            or result.budget.identity!=identity
            or result.budget.review!=review
            or result.budget.bounds_for is None
            or result.budget.monitor_bounds is None
            or (result.budget.off_clock is None
                and result.budget.observed_off_for is None)
            or not isinstance(result.origin,ElapsedBounds)
            or not isinstance(result.initial_off_reference,str)
            or result.initial_off_reference!=qualified["source_reference"]):
        raise ValueError("original DESULF physical/clock evidence incomplete")
    if source.edge_deadline_required:
        upper=result.physical_off_upper_s
        ref=result.physical_containment_reference
        if (type(upper) not in (int,float) or not isfinite(upper)
                or upper<=0 or not isinstance(ref,str)
                or not ref.startswith("physical-edge:")):
            raise ValueError("DESULF independently bounded physical OFF missing")
        # No claim of physical containment from the ESP watchdog. The actual
        # reviewed source still produces all StepContainmentBounds independently.
        host._research_desulf_edge_off_upper_s=float(upper)
        host._research_desulf_edge_bound_reference=ref
    await create_reviewed_budget(
        BudgetLedger(reviewed.bind(identity),result.origin,
                     result.initial_off_reference),
        session_review=review,selected_recipe=binding.session.recipe,
        selected_native=None)
    binding.reviewed_budget=result.budget
    return binding


async def original_desulf_terminal_review(
        *,host,stage,binding,receipt,current_rd_off):
    """Read the ORIGINAL retired budget, not an advisory D34 dose."""
    from application.recovery_budget_store import read_budget
    from runtime.charge.programs.recipe_dispatch import ActionReceipt
    if (not current_rd_off or binding is None
            or not binding.session.state.completed
            or binding.session.restored_inactive
            or not isinstance(receipt,ActionReceipt)
            or not receipt.accepted or not receipt.verified
            or not receipt.output_off
            or not isinstance(receipt.native_off_witness_reference,str)
            or not receipt.native_off_witness_reference.startswith(
                "execution-port-off:")
            or not isinstance(binding.reviewed_budget,ReviewedRecipeBudget)):
        return None
    identity=binding.reviewed_budget.identity
    if (identity.session_id!=host._v2_trace_session_id
            or identity.battery_id!=host._v2_battery_id
            or identity.recipe_digest!=binding.session.recipe.digest):
        return None
    _,ledger=await read_budget(identity)
    if (not ledger.reviewed or ledger.plan.identity!=identity
            or ledger.pending is not None or ledger.halt is not None
            or ledger.invalid_reason is not None or ledger.retirement is None
            or ledger.retirement.reason!="recipe_completed_verified_terminal_off"
            or not ledger.retirement.verified_off
            or len(ledger.entries)!=len(ledger.plan.phases)
            or any(entry.settlement is None
                   or not entry.settlement.verified_off
                   for entry in ledger.entries)):
        return None
    return {
        "source":"original_reviewed_step_budget",
        "session_id":identity.session_id,
        "battery_id":identity.battery_id,
        "stage_id":stage["id"],
        "method_reference":stage["method_reference"],
        "recipe_id":binding.session.recipe.recipe_id,
        "recipe_version":binding.session.recipe.version,
        "recipe_digest":binding.session.recipe.digest,
        "review_id":identity.review_id,
        "physical_off_witness":receipt.native_off_witness_reference,
        "budget_retirement_reference":ledger.retirement.evidence_reference,
        "completed_phases":[e.reservation.phase_id for e in ledger.entries],
        "chemical_effect_qualified":False,
        "full_model_charge_qualified":False,
        "capacity_preparation_qualified":False,
    }


__all__=[
    "OriginalDesulfBudgetSource","OriginalDesulfBudgetBootstrap",
    "reviewed_desulf_stage","exact_desulf_review_scope",
    "resolve_desulf_program_scope","scoped_research_desulf_review",
    "preflight_original_research_desulf","initialize_original_desulf_budget",
    "original_desulf_terminal_review",
]
