"""Single-session MAIN -> reviewed FINISH handoff under the original port.

Opt-in only when the original START owner binds a current exact-model method
AND the physical execution owner supplies a separate genuinely enforced
through-OFF envelope. No new operation owner, START, polling loop or lease.
The ordinary MAIN completion path remains unchanged when no plan is bound.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from pathlib import Path

from pb_domain import BatteryIdentity, ChargeIntent
from runtime.charge.evidence.manufacturer_finish_review import (
    ManufacturerFinishReview,FinishRequirement,
)
from runtime.charge.strategy.manufacturer_finish_program import FinishProgram
from runtime.charge.programs.recipe_schema import Recipe
from runtime.charge.programs.step_session_identity import bind_step_session
from application.manufacturer_finish_existing_owner import (
    FinishExistingOwner,make_reviewed_finish_recipe,
)
from application.recipe_existing_session import ExistingRecipeBinding
from application.recipe_session_lifecycle import RecipeSession
from application.recipe_execution_adapter import RecipeExecutionIdentity
from application.execution_intent.models import SafetyContext


@dataclass(frozen=True)
class ModelFinishContinuation:
    """Preselected immutable method and original START/physical scope."""

    battery: BatteryIdentity
    review: ManufacturerFinishReview
    trace_session_id: str
    started_at_s: float
    recipe: Recipe
    voltage_ceiling_v: float
    physical_off_upper_s: float
    physical_containment_reference: str
    state_path: Path
    journal_path: Path
    safety_context: SafetyContext

    def _exact_research_native_owner(self,host)->bool:
        # Only the already-admitted same-session D34 Native NORMAL may
        # coexist with a pinned manufacturer FINISH continuation.
        # Ordinary standalone selected Native behavior is unchanged.
        from application.research_finish_existing_owner import (
            scoped_research_model_finish,
        )
        try:
            return scoped_research_model_finish(host,self)
        except (ValueError,TypeError,KeyError,AttributeError):
            return False

    def valid_for(self,host)->bool:
        return (
            self.review.for_battery(self.battery)
            and self.review.requirement is FinishRequirement.SEPARATE_FINISH_REQUIRED
            and isinstance(self.review.program,FinishProgram)
            and self.review.program.source_reference==self.review.evidence_reference
            and self.review.program.endpoint_voltage_lower_v is not None
            and getattr(host,"_v2_trace_session_id",None)==self.trace_session_id
            and getattr(host,"_v2_battery_id",None)==self.battery.battery_id
            and getattr(host,"_v2_trace_started_at",None)==self.started_at_s
            and getattr(getattr(host,"_v2_intent",None),"value",
                        getattr(host,"_v2_intent",None))==ChargeIntent.NORMAL.value
            and getattr(host,"_step_recipe_session_identity",None) is None
            and (
                getattr(host,"_native_recipe_session_selection",None) is None
                or self._exact_research_native_owner(host)
            )
        )


def prepare_main_finish_continuation(
    *,battery:BatteryIdentity,review:ManufacturerFinishReview,
    trace_session_id:str,started_at_s:float,
    safety_context:SafetyContext, voltage_ceiling_v:float,
    current_ceiling_a:float, physical_off_upper_s:float,
    physical_containment_reference:str,
    state_path:str|Path,journal_path:str|Path,
) -> ModelFinishContinuation:
    """START preflight; never creates a command or runtime state.

    The caller is the original serialized START owner; the bound physical
    limit must come from its independent enforced hardware contract, not a
    measured prior OFF response or user-entered arbitrary number.
    """
    fields=(started_at_s,voltage_ceiling_v,current_ceiling_a,
            physical_off_upper_s)
    if (not isinstance(battery,BatteryIdentity)
            or not isinstance(review,ManufacturerFinishReview)
            or not isinstance(safety_context,SafetyContext)
            or not isinstance(trace_session_id,str) or not trace_session_id.strip()
            or any(type(x) not in (int,float) or not isfinite(x) or x<=0
                   for x in fields)
            or not isinstance(physical_containment_reference,str)
            or not physical_containment_reference.startswith("physical-edge:")
            or not Path(state_path).name or not Path(journal_path).name
            or Path(state_path)==Path(journal_path)
            or Path(state_path).exists() or Path(journal_path).exists()
            or review.requirement is not FinishRequirement.SEPARATE_FINISH_REQUIRED
            or not review.for_battery(battery)
            or not isinstance(review.program,FinishProgram)
            or review.program.voltage_upper_v>voltage_ceiling_v
            or review.program.current_upper_a>current_ceiling_a):
        raise ValueError("model_finish_start_or_physical_contract_invalid")
    recipe=make_reviewed_finish_recipe(
        review,battery=battery,recipe_id="finish_"+trace_session_id[:32],
        version=1,max_voltage_v=voltage_ceiling_v,
        max_current_a=current_ceiling_a)
    return ModelFinishContinuation(
        battery,review,trace_session_id,float(started_at_s),
        recipe,float(voltage_ceiling_v),float(physical_off_upper_s),
        physical_containment_reference,Path(state_path),Path(journal_path),
        safety_context,
    )


async def prepare_start_main_finish(
    *,port,app,pending,started_at_s,trace_session_id,
    safety_context,voltage_ceiling_v,
    selected_recipe,selected_native,
    method_review_id: int | None = None,
) -> ModelFinishContinuation | None:
    """Optional preflight inside the already serialized START transaction.

    A real physically enforced bound must come from the original ExecutionPort.
    No such provider is currently installed on the production node. Without
    it the original NORMAL START remains operational and unchanged.
    """
    from collections.abc import Mapping
    from battery_registry import latest_service_review
    from runtime.charge.start_pending import SESSION_FILE
    from application.recipe_policy import chemistry_for_profile

    physical=getattr(port,"review_model_finish_physical_envelope",None)
    if (not callable(physical)
            or selected_recipe is not None or selected_native is not None
            or getattr(pending,"intent",None) is not ChargeIntent.NORMAL):
        return None
    record=await latest_service_review(
        pending.battery_id,
        intent=ChargeIntent.NORMAL if method_review_id is not None else None,
        recipe_scope="default" if method_review_id is not None else None)
    if (record is None
            or (method_review_id is not None and record.review_id!=method_review_id)
            or record.current is not True
            or record.intent is not ChargeIntent.NORMAL
            or record.recipe_scope!="default"
            or record.reviewed_at>started_at_s
            or record.identity.battery_id!=pending.battery_id
            or record.identity.chemistry is not chemistry_for_profile(pending.profile)
            or abs(record.identity.nominal_capacity_ah-pending.capacity_ah)>1e-9):
        return None
    method=record.evidence.manufacturer_finish_review
    if (not isinstance(method,ManufacturerFinishReview)
            or not method.for_battery(record.identity)
            or method.requirement is not FinishRequirement.SEPARATE_FINISH_REQUIRED
            or not isinstance(method.program,FinishProgram)
            or method.program.endpoint_voltage_lower_v is None):
        return None
    envelope=await physical(method.program,record.identity)
    if (not isinstance(envelope,Mapping)
            or envelope.get("physical_containment_proven") is not True):
        return None
    allowed_current=float(app._cap_current(method.program.current_upper_a))
    if allowed_current<method.program.current_upper_a:
        return None
    catalog=getattr(app,"_user_recipe_catalog",None)
    root=(Path(catalog.library.root) if catalog is not None
          else Path(SESSION_FILE).parent)
    runner=root/"_runs"/trace_session_id/"finish_runner.json"
    journal=root/"_runs"/trace_session_id/"finish_events.jsonl"
    return prepare_main_finish_continuation(
        battery=record.identity,review=method,
        trace_session_id=trace_session_id,started_at_s=started_at_s,
        safety_context=safety_context,
        voltage_ceiling_v=voltage_ceiling_v,
        current_ceiling_a=allowed_current,
        physical_off_upper_s=envelope.get("through_off_upper_s"),
        physical_containment_reference=envelope.get("evidence_reference"),
        state_path=runner,journal_path=journal,
    )


async def revalidate_existing_finish_physical_contract(port,plan):
    """Recheck the original hardware-enforced OFF bound before phase enable."""
    from collections.abc import Mapping
    if not isinstance(plan,ModelFinishContinuation):
        return None
    physical=getattr(port,"review_model_finish_physical_envelope",None)
    if not callable(physical):
        return None
    latest=await physical(plan.review.program,plan.battery)
    if not isinstance(latest,Mapping):
        return None
    upper=latest.get("through_off_upper_s")
    source=latest.get("evidence_reference")
    if (latest.get("physical_containment_proven") is not True
            or type(upper) not in (int,float) or not isfinite(upper)
            or not 0<upper<=plan.physical_off_upper_s
            or not isinstance(source,str)
            or not source.startswith("physical-edge:")):
        return None
    return (float(upper),source)


def request_main_finish_off(host,*,actions,now,voltage,current,ah)->bool:
    """Replace ordinary MAIN terminal only for an already prepared plan."""
    plan=getattr(host,"_model_finish_continuation",None)
    if not isinstance(plan,ModelFinishContinuation) or not plan.valid_for(host):
        return False
    if (getattr(host,"current_stage",None)!=getattr(host,"STAGE_MAIN",object())
            or getattr(host,"_model_finish_off_pending",False)
            or getattr(host,"_existing_recipe_execution_binding",None) is not None):
        return False
    if (type(now) not in (int,float) or not isfinite(now) or now<=plan.started_at_s):
        return False
    # Stage remains MAIN so the same START session retains its ownership.
    # No Done/terminal marker is permitted until after reviewed FINISH OFF.
    host._model_finish_off_pending=True
    actions.update({
        "turn_off":True,
        "model_main_finish_off_proof_required":True,
        "log_event":"NORMAL_MAIN_TO_FINISH_OFF_REQUESTED",
    })
    host._save_session(voltage,current,ah)
    return True


def commit_verified_main_off_to_finish(
    host,*,port,main_off_witness:str,observed_at_s:float
)->ExistingRecipeBinding:
    """Attach the original durable runner only AFTER exact Native R18 OFF.

    Called by original application execution owner; never writes/sets/ON.
    Runner initial SET is emitted later by the existing recipe stage owner.
    """
    plan=getattr(host,"_model_finish_continuation",None)
    if (not isinstance(plan,ModelFinishContinuation)
            or not plan.valid_for(host)
            or getattr(host,"_model_finish_off_pending",False) is not True
            or not isinstance(main_off_witness,str)
            or not main_off_witness.startswith("execution-port-off:")
            or type(observed_at_s) not in (int,float)
            or not isfinite(observed_at_s)
            or observed_at_s<plan.started_at_s
            or plan.state_path.exists() or plan.journal_path.exists()
            or getattr(host,"_model_finish_watchdog_attempted",False)
            or getattr(host,"_model_finish_watchdog_armed",False)
            or getattr(host,"_existing_recipe_execution_binding",None) is not None):
        raise ValueError("main_to_finish_verified_off_handoff_invalid")
    owner=FinishExistingOwner(
        plan.review,plan.trace_session_id,plan.battery.battery_id,
        plan.recipe.digest,observation_from_owner=None,
        physical_off_upper_s=plan.physical_off_upper_s,
        physical_guard_proven=True,
        physical_guard_source_reference=plan.physical_containment_reference,
        energization_lower_bound_s=float(observed_at_s),
    )
    binding=ExistingRecipeBinding(
        RecipeSession(plan.recipe,RecipeExecutionIdentity(
            plan.trace_session_id,plan.trace_session_id)),port,
        plan.safety_context,plan.voltage_ceiling_v,plan.state_path,
        journal_path=plan.journal_path,
        manufacturer_finish_owner=owner,
    )
    step=bind_step_session(host,plan.recipe)
    if getattr(host,"_research_model_finish_plan",None) is plan:
        # The original Native MAIN now ended with independently verified OFF.
        # Its setpoint selection cannot coexist with an original Step FINISH
        # identity in the ONE canonical document. This is a phase handoff,
        # not deletion of immutable research method bindings or a new START.
        host._native_recipe_session_selection=None
    # No initial ON. The original charge-session tick will serialize first
    # SET with a write-ahead durable pending record and current Native OFF.
    host._step_recipe_session_identity=step
    host._existing_recipe_execution_binding=binding
    host._model_finish_continuation=None
    host._model_finish_bound_plan=plan
    host._model_finish_off_pending=False
    host._model_finish_watchdog_attempted=False
    host._model_finish_watchdog_armed=False
    host._model_finish_watchdog_request=None
    host._model_finish_continuation_active=True
    host._model_finish_main_off_witness=main_off_witness
    return binding


def finish_model_normal_terminal(
    host,*,binding:ExistingRecipeBinding,
    native_terminal_off_witness:str,observed_at_s:float,
    voltage:float,current:float,ah:float,
) -> bool:
    """Save ONE original NORMAL terminal after real FINISH physical R18 OFF.

    This reuses the accepted normal terminal persistence/Native receipt CAS.
    An OFF ACK or a software complete flag alone cannot write the receipt.
    If storage fails hardware remains OFF and no REST/capacity is qualified.
    """
    from runtime.charge.terminal_intent import (
        DONE_COMPLETION_TERMINAL,DONE_OUTPUT_OFF,TerminalPersistenceRequest,
    )
    from application.main_post_off_rest_receipt import (
        persist_normal_terminal_off_observation,
    )
    owner=binding.manufacturer_finish_owner
    if (getattr(host,"_model_finish_continuation_active",False) is not True
            or getattr(host,"_existing_recipe_execution_binding",None) is not binding
            or getattr(host,"current_stage",None)!=getattr(host,"STAGE_MAIN",object())
            or not isinstance(owner,FinishExistingOwner)
            or owner.endpoint_off_verified is not True
            or owner.terminal_off_witness_reference!=native_terminal_off_witness
            or not isinstance(native_terminal_off_witness,str)
            or not native_terminal_off_witness.startswith("execution-port-off:")
            or getattr(host,"_model_finish_main_off_witness",None)
                 == native_terminal_off_witness
            or binding.session.state.completed is not True
            or binding.session.state.pending is not None
            or binding.session.identity.session_id != getattr(
                host,"_v2_trace_session_id",None)
            or owner.battery_id!=getattr(host,"_v2_battery_id",None)
            or type(observed_at_s) not in (int,float)
            or not isfinite(observed_at_s) or observed_at_s<=0):
        return False

    host.current_stage=host.STAGE_DONE
    host._save_session(
        voltage,current,ah,
        terminal_request=TerminalPersistenceRequest(
            DONE_COMPLETION_TERMINAL,DONE_OUTPUT_OFF,voltage,current,ah,
        ),
    )
    # The original terminal document must now have been saved by the
    # canonical session owner. This is the SAME R18 post-OFF proof CAS.
    return persist_normal_terminal_off_observation(
        host,witness=native_terminal_off_witness,
        observed_at_s=observed_at_s,
    )


async def arm_existing_finish_watchdog(host, binding:ExistingRecipeBinding)->None:
    """ARM original ESP edge timer exactly once before the FIRST FINISH SET/ON.

    The same original ExecutionPort owns dispatch. An ambiguous timeout never
    retries ARM or permits Output ON. Not a physical hard power disconnect.
    """
    from uuid import uuid4
    from runtime.charge.programs.recipe_engine import RecipeStepStop
    from runtime.safety.finish_watchdog_budget import (
        reserve_finish_watchdog_ms, finish_watchdog_covers_endpoint_hold,
    )
    if (getattr(host,"_model_finish_continuation_active",False) is not True
            or getattr(host,"_existing_recipe_execution_binding",None) is not binding
            or getattr(host,"_model_finish_watchdog_attempted",False)
            or binding.session.state.step is not None
            or binding.session.state.pending is not None
            or binding.session.restored_inactive):
        raise RecipeStepStop("SAFETY_STOP")
    owner=binding.manufacturer_finish_owner
    plan=getattr(host,"_model_finish_bound_plan",None)
    program=getattr(getattr(owner,"review",None),"program",None)
    latency=getattr(owner,"physical_off_upper_s",None)
    if (not isinstance(plan,ModelFinishContinuation)
            or owner.session_id!=plan.trace_session_id
            or program!=plan.review.program
            or not finish_watchdog_covers_endpoint_hold(
                program,qualified_through_off_upper_s=latency)):
        raise RecipeStepStop("LIMIT_STOP")
    budget=reserve_finish_watchdog_ms(
        program,qualified_through_off_upper_s=latency)
    operation=getattr(binding.port,"execute_model_finish_watchdog_action",None)
    if not callable(operation) or budget is None:
        raise RecipeStepStop("SAFETY_STOP")
    request_id="finish-"+uuid4().hex
    # Mark attempted BEFORE any awaited I/O. No blind resend after uncertainty.
    host._model_finish_watchdog_attempted=True
    host._model_finish_watchdog_request=request_id
    receipt=await operation(action="arm",request_id=request_id,budget_ms=budget)
    if (not isinstance(receipt,dict)
            or receipt.get("armed") is not True
            or receipt.get("tripped") is not False
            or receipt.get("request_id")!=request_id
            or type(receipt.get("remaining_s")) not in (int,float)
            or not 0<receipt["remaining_s"]<=budget/1000):
        raise RecipeStepStop("SAFETY_STOP")
    host._model_finish_watchdog_armed=True


async def clear_existing_finish_watchdog_after_off(host,binding:ExistingRecipeBinding)->bool:
    """Clear once only after the SAME session has both verified terminal OFFs.

    If CLEAR is uncertain, finished charging remains physically OFF and the
    edge may keep its ON inhibition; never re-arm or retry the command.
    """
    if (getattr(host,"_model_finish_watchdog_armed",False) is not True
            or getattr(host,"_existing_recipe_execution_binding",None) is not binding
            or not binding.session.state.completed
            or binding.session.state.pending is not None):
        return False
    owner=binding.manufacturer_finish_owner
    request_id=getattr(host,"_model_finish_watchdog_request",None)
    if (not isinstance(request_id,str) or not request_id.startswith("finish-")
            or getattr(owner,"endpoint_off_verified",False) is not True
            or not isinstance(getattr(owner,"endpoint_off_witness_reference",None),str)
            or not isinstance(getattr(owner,"terminal_off_witness_reference",None),str)
            or owner.endpoint_off_witness_reference==owner.terminal_off_witness_reference):
        return False
    operation=getattr(binding.port,"execute_model_finish_watchdog_action",None)
    if not callable(operation):
        return False
    # No retry if ambiguous or reconnect. Hardware's latch remains its owner.
    receipt=await operation(action="clear",request_id=request_id)
    cleared=(isinstance(receipt,dict) and receipt.get("armed") is False
             and receipt.get("tripped") is False
             and receipt.get("request_id")==request_id
             and receipt.get("remaining_s")==0)
    if cleared:
        host._model_finish_watchdog_armed=False
        host._model_finish_watchdog_attempted=False
    return cleared


__all__=[
    "arm_existing_finish_watchdog",
    "clear_existing_finish_watchdog_after_off",
    "ModelFinishContinuation","prepare_main_finish_continuation",
    "prepare_start_main_finish","request_main_finish_off",
    "commit_verified_main_off_to_finish","finish_model_normal_terminal",
]
