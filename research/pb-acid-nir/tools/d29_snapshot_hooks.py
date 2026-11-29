"""Apply bounded D29 test-only hooks to the disposable D27 archive.
No live repo or service. Existing journal remains sole transactional owner.
"""
def apply(root,change):
    ledger=root/"runtime/charge/strategy/recovery_budget_ledger.py"
    change(ledger,"    phases: tuple[PhaseLimits,...]\n\n    def __post_init__(self):",
           "    phases: tuple[PhaseLimits,...]\n    mixed: object | None = None\n    def __post_init__(self):")
    change(ledger,"    request_started_elapsed_s: float | None = None\n",
           "    request_started_elapsed_s: float | None = None\n    dual: object | None = None\n")
    review=root/"runtime/charge/evidence/reviewed_budget_plan.py"
    change(review,"    review_reference: str\n","    review_reference: str\n    mixed: object | None = None\n")
    change(review,"return BudgetPlan(identity,self.program,self.phases)",
           "return BudgetPlan(identity,self.program,self.phases,self.mixed)")
    change(review,'if not isinstance(data,dict) or set(data)!={"recipe_digest","program","phases",\n                                               "desulfation_phase_ids","review_reference"}:',
           'if not isinstance(data,dict) or set(data) not in ({"recipe_digest","program","phases","desulfation_phase_ids","review_reference"},{"recipe_digest","program","phases","desulfation_phase_ids","review_reference","mixed"}):')
    change(review,'    return ReviewedBudgetPlan(data["recipe_digest"],scope_limits_from_document(data["program"]),',
           '    from d29_mixed_plan import decode_mixed\n    return ReviewedBudgetPlan(data["recipe_digest"],scope_limits_from_document(data["program"]),')
    change(review,'tuple(data["desulfation_phase_ids"]),data["review_reference"])',
           'tuple(data["desulfation_phase_ids"]),data["review_reference"],decode_mixed(data.get("mixed")))')
    store=root/"application/recovery_budget_store.py"
    change(store,'_TABLE="recovery_budget_revisions"',
           'from d29_mixed_plan import decode_mixed,check_plan,DualOff,reserve_persisted,settle_persisted\n\n_TABLE="recovery_budget_revisions"')
    change(store,'    return BudgetLedger(\n        BudgetPlan(', '    if set(plan) not in ({"identity","program","phases"},{"identity","program","phases","mixed"}):\n        raise ValueError("invalid budget plan")\n    ledger=BudgetLedger(\n        BudgetPlan(')
    change(store,'tuple(phase_limits_from_document(p) for p in plan["phases"])),',
           'tuple(phase_limits_from_document(p) for p in plan["phases"]),decode_mixed(plan.get("mixed"))),')
    change(store,'        ElapsedBounds(**d["origin"]),d["initial_off_reference"],reviewed=d.get("reviewed",False))',
           '        ElapsedBounds(**d["origin"]),d["initial_off_reference"],reviewed=d.get("reviewed",False))\n    if ledger.plan.mixed is not None: check_plan(ledger)\n    return ledger')
    change(store,'    return OffSettlement(**d)',
           '    if d.get("dual") is not None: d["dual"]=DualOff(**d["dual"])\n    return OffSettlement(**d)')
    change(store,'ledger=reserve_exposure(ledger,_reservation(payload))','ledger=reserve_persisted(ledger,_reservation(payload))')
    change(store,'ledger=settle_exposure(ledger,_settlement(payload))','ledger=settle_persisted(ledger,_settlement(payload))')
    change(store,'    identity=ledger.plan.identity\n    async with db.execute',
           '    if ledger.plan.mixed is not None: check_plan(ledger)\n    identity=ledger.plan.identity\n    async with db.execute')
    change(store,'    checked=await check_budget_binding(plan,session_review=session_review,',
           '    if plan.mixed is not None: raise ValueError("mixed registry admission not implemented")\n    checked=await check_budget_binding(plan,session_review=session_review,')
    change(store,'updated=reserve_exposure(ledger,value)','updated=reserve_persisted(ledger,value)')
    change(store,'updated=settle_exposure(ledger,value)','updated=settle_persisted(ledger,value)')
    change(store,'updated=retire_program(ledger,value)',
           'if ledger.plan.mixed is not None: raise ValueError("mixed retirement proof not implemented")\n            updated=retire_program(ledger,value)')
    change(store,'ledger=retire_program(ledger,ProgramRetirement(**json.loads(payload)))',
           'if ledger.plan.mixed is not None: raise ValueError("mixed retirement proof not implemented")\n            ledger=retire_program(ledger,ProgramRetirement(**json.loads(payload)))')
