"""D27 tests: actual existing recipe runner/store, source-only draft extension."""
import pytest
from runtime.charge.programs.recipe_schema import parse_recipe
from runtime.charge.programs.recipe_engine import RecipeStepStop
from runtime.charge.programs.recipe_dispatch import ActionReceipt
from runtime.charge.programs.recipe_runner import RunnerState,tick,confirm
from runtime.charge.programs.recipe_runner_store import save_runner,load_runner
from runtime.charge.programs.recipe_preflight import inspect_recipe
from runtime.charge.programs.recipe_studio_import import inspect_step_document

LIMITS=dict(max_voltage_v=15.5,max_current_a=7.2)
def off():
    return {"action":"off","params":{},"until":{"after_seconds":1}}
def load(mode="cc"):
    key,target={"cc":("target_a",3.6),"cp":("target_w",40),"cr":("target_ohm",4)}[mode]
    return {"action":"load_"+mode,"params":{key:target,"cutoff_v":10.5,"upper_v":13.2,
        "current_upper_a":5,"power_upper_w":80,"local_time_s":3600,
        "probe_limit_c":40,"mos_limit_c":70},"until":{"battery_voltage_lte":10.5},
        "timeout_seconds":3500}
def draft(mode="cc"):
    return {"id":"synthetic_load","version":1,"steps":[off(),load(mode),off()]}
def parse(d):
    return parse_recipe(d,allow_load_draft=True,**LIMITS)

@pytest.mark.parametrize("mode",["cc","cp","cr"])
def test_existing_runner_and_store(mode,tmp_path):
    recipe=parse(draft(mode))
    assert not inspect_recipe(recipe).admissible_structure
    first=tick(recipe,RunnerState(),now_s=0,measurements={})
    assert first.command.operation=="off"
    state=confirm(first.state,ActionReceipt(first.command.action_id,True,True,False),confirmed_at_s=1)
    assert state==first.state
    state=confirm(state,ActionReceipt(first.command.action_id,True,True,True),confirmed_at_s=1)
    proposal=tick(recipe,state,now_s=2,measurements={})
    assert proposal.command.operation=="load_"+mode
    path=tmp_path/"runner.json"
    save_runner(path,recipe,proposal.state)
    assert load_runner(path,recipe)==proposal.state
    stalled=tick(recipe,load_runner(path,recipe),now_s=3,measurements={})
    assert stalled.command==proposal.command and stalled.blocked
    with pytest.raises(ValueError):
        confirm(proposal.state,ActionReceipt("wrong",True,True,False),confirmed_at_s=3)
    assert confirm(proposal.state,ActionReceipt(proposal.command.action_id,True,False,False),confirmed_at_s=3)==proposal.state
    active=confirm(proposal.state,ActionReceipt(proposal.command.action_id,True,True,False),confirmed_at_s=3)
    assert tick(recipe,active,now_s=4,measurements={"battery_voltage":11}).command is None
    stopped=tick(recipe,active,now_s=5,measurements={"battery_voltage":10.5})
    assert stopped.command.operation=="off"
    assert confirm(stopped.state,ActionReceipt(stopped.command.action_id,True,True,False),confirmed_at_s=6)==stopped.state
    state=confirm(stopped.state,ActionReceipt(stopped.command.action_id,True,True,True),confirmed_at_s=6)
    end=tick(recipe,state,now_s=7,measurements={})
    assert end.state.terminal_pending and end.command.operation=="off"
    state=confirm(end.state,ActionReceipt(end.command.action_id,True,True,True),confirmed_at_s=8)
    assert state.completed

def test_production_import_rejected():
    d=draft()
    with pytest.raises(ValueError):parse_recipe(d,**LIMITS)
    with pytest.raises(ValueError):inspect_step_document(d,**LIMITS)
    assert not inspect_recipe(parse(d)).admissible_structure

@pytest.mark.parametrize("kind",["missing","excess","negative","nan","generic","wrong_cutoff",
    "no_timeout","direct","no_final_off","no_first_off","zero_ah","unrepresentable","bad_mode"])
def test_bad_drafts(kind):
    d=draft(); s=d["steps"][1]
    if kind=="missing":del s["params"]["power_upper_w"]
    if kind=="excess":s["params"]["target_a"]=20
    if kind=="negative":s["params"]["target_a"]=-1
    if kind=="nan":s["params"]["target_a"]=float("nan")
    if kind=="generic":s["until"]={"voltage_lte":10.5}
    if kind=="wrong_cutoff":s["until"]={"battery_voltage_lte":10.4}
    if kind=="no_timeout":del s["timeout_seconds"]
    if kind=="direct":d["steps"].insert(2,load())
    if kind=="no_final_off":d["steps"].pop()
    if kind=="no_first_off":d["steps"].pop(0)
    if kind=="zero_ah":s["until"]={"discharge_ah_gte":0}
    if kind=="unrepresentable":s["params"]["local_time_s"]=1
    if kind=="bad_mode":s["action"]="load_cv"
    with pytest.raises(ValueError):parse(d)

@pytest.mark.parametrize("condition,measurement",[("discharge_ah_gte","discharge_ah"),("discharge_wh_gte","discharge_wh"),("battery_voltage_lte","battery_voltage")])
def test_sensor_invalid_and_deadline(condition,measurement):
    d=draft();d["steps"][1]["until"]={condition:10.5}
    r=parse(d)
    first=tick(r,RunnerState(),now_s=0,measurements={})
    offstate=confirm(first.state,ActionReceipt(first.command.action_id,True,True,True),confirmed_at_s=0)
    active=tick(r,offstate,now_s=1,measurements={})
    state=confirm(active.state,ActionReceipt(active.command.action_id,True,True,False),confirmed_at_s=1)
    with pytest.raises(RecipeStepStop,match="DATA_INVALID"):tick(r,state,now_s=2,measurements={})
    with pytest.raises(RecipeStepStop,match="LIMIT_STOP"):tick(r,state,now_s=3501,measurements={measurement:10.5})

def test_mixed_structure_and_legacy_digest():
    d=draft()
    d["steps"] += [{"action":"set","params":{"voltage_v":14.4,"current_a":2},"until":{"after_seconds":60}},off()]
    assert len(parse(d).steps)==5
    legacy={"id":"legacy","version":1,"steps":d["steps"][3:]}
    assert parse(legacy)==parse_recipe(legacy,**LIMITS)
    d["steps"].pop(2)
    with pytest.raises(ValueError):parse(d)
