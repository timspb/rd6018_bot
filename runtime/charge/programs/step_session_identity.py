"""Pinned step-recipe identity in the canonical session; never a resume grant."""
from __future__ import annotations
from dataclasses import dataclass, asdict
from runtime.charge.programs.recipe_schema import Recipe, recipe_content_digest

SESSION_KEY = "step_recipe_selection_v1"


@dataclass(frozen=True)
class StepSessionIdentity:
    session_id: str
    battery_id: str
    recipe_id: str
    version: int
    digest: str

    def __post_init__(self):
        if (any(not isinstance(v,str) or not v.strip() for v in
                (self.session_id,self.battery_id,self.recipe_id))
                or type(self.version) is not int or self.version<1
                or not isinstance(self.digest,str) or len(self.digest)!=64
                or any(c not in "0123456789abcdef" for c in self.digest)):
            raise ValueError("invalid step recipe session identity")

    @property
    def scope(self):
        return f"step:{self.recipe_id}:{self.version}"


def bind_step_session(host,recipe: Recipe) -> StepSessionIdentity:
    if not isinstance(recipe,Recipe):
        raise ValueError("pinned recipe required")
    if recipe_content_digest(recipe.recipe_id,recipe.version,recipe.steps)!=recipe.digest:
        raise ValueError("step recipe content changed")
    return StepSessionIdentity(host._v2_trace_session_id,host._v2_battery_id,
                               recipe.recipe_id,recipe.version,recipe.digest)


def read_step_session(document):
    if SESSION_KEY not in document:
        return None
    raw=document[SESSION_KEY]
    if not isinstance(raw,dict) or set(raw)!={"session_id","battery_id","recipe_id","version","digest"}:
        raise ValueError("invalid step recipe identity document")
    selection=StepSessionIdentity(**raw)
    if (selection.session_id!=document.get("v2_trace_session_id")
            or selection.battery_id!=document.get("v2_battery_id")
            or "native_recipe_selection_v1" in document):
        raise ValueError("step recipe session mismatch")
    review=document.get("service_review_v1")
    if review is not None and (not isinstance(review,dict) or review.get("scope")!=selection.scope):
        raise ValueError("step recipe review mismatch")
    return selection


def project_step_session(host,document,previous):
    selection=getattr(host,"_step_recipe_session_identity",None)
    same=document.get("v2_trace_session_id") and document.get("v2_trace_session_id")==previous.get("v2_trace_session_id")
    if selection is None:
        if same and SESSION_KEY in previous:
            from runtime.charge.programs.research_step_retirement import original_model_finish_step_retired
            if not original_model_finish_step_retired(document,previous):
                raise ValueError("existing step recipe identity lost")
        document.pop(SESSION_KEY,None)
        return
    if not isinstance(selection,StepSessionIdentity):
        raise ValueError("invalid step recipe identity")
    document[SESSION_KEY]=asdict(selection)
    read_step_session(document)
    if same and SESSION_KEY in previous and previous[SESSION_KEY]!=document[SESSION_KEY]:
        raise ValueError("step recipe changed in active session")
