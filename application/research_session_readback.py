"""D34 read-only Native / composite results from the ORIGINAL session.

Uses runtime.charge.persistence.read_canonical_session and the canonical
Native selection data, not a second result store. A stale historical document
never claims present physical OFF, energization authority or battery fitness.
"""
from __future__ import annotations

from pathlib import Path

from runtime.charge.persistence import read_canonical_session
from runtime.charge.programs.native_recipe_session import (
    SESSION_KEY as NATIVE_SESSION_KEY,NativeRecipeSessionSelection,
)
from application.research_program_checkpoint import inspect_research_checkpoint


def inspect_existing_research_session(*, path:Path, kind:str,
                                      session_id:str, program=None)->dict:
    if type(session_id) is not str or not session_id:
        raise ValueError("exact original session required")
    document=read_canonical_session(path)
    if document is None:
        return {"session":session_id,"status":"NOT_FOUND","events":[]}
    if document.get("v2_trace_session_id")!=session_id:
        # Never disclose a different user's/current battery session.
        return {"session":session_id,"status":"NOT_FOUND","events":[]}
    if kind=="composite":
        return inspect_research_checkpoint(
            document,session_id=session_id,expected_program=program)
    if kind!="native":
        raise ValueError("only native or composite original owner supported")
    raw=document.get(NATIVE_SESSION_KEY)
    if raw is None:
        return {"session":session_id,"status":"NOT_FOUND","events":[]}
    selection=NativeRecipeSessionSelection.from_document(raw)
    if selection.profile!=document.get("profile"):
        raise ValueError("native selection differs from original charge profile")
    stage_history=document.get("stage_history")
    if type(stage_history) is not list:
        stage_history=[]
    return {
        "session":session_id,"status":"NATIVE_SESSION_HISTORICAL_SNAPSHOT",
        "battery_id":document.get("v2_battery_id"),
        "kind":"native","name":selection.name,
        "version":selection.version,
        "profile":selection.profile,
        "intent":selection.intent,
        "pinned_native_selection":selection.to_document(),
        "current_stage":document.get("stage"),
        "last_transition_reason":document.get("last_transition_reason"),
        "events":stage_history,"event_count":len(stage_history),
        "persisted_at":document.get("saved_at"),
        "physical_output_off_confirmed_now":False,
        "physical_start_authorized":False,
        "chemical_goal_qualified":False,
    }


__all__=["inspect_existing_research_session"]
