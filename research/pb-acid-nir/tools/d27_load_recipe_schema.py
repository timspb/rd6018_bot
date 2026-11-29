"""D27 draft-only extension for canonical RD recipe parser.
Pure validation, no hardware grants. No new runner or storage.
Candidate uses existing D19 paper envelope and transport representability.
"""
from d19_bw600_codec import Mode
from d19_bw600_emulator import ReviewedLoad, validate_profile

LOAD_ACTIONS={"load_cc":(Mode.CC,"target_a"),"load_cp":(Mode.CP,"target_w"),
              "load_cr":(Mode.CR,"target_ohm")}
LOAD_CONDITIONS=frozenset({"battery_voltage_lte","discharge_ah_gte","discharge_wh_gte"})
COMMON=("cutoff_v","upper_v","current_upper_a","power_upper_w","local_time_s",
        "probe_limit_c","mos_limit_c")

def normalize_load(action,params,number):
    mode,key=LOAD_ACTIONS[action]
    if set(params)!=set(COMMON)|{key}: raise ValueError("explicit load profile required")
    p={k:number(v,k,positive=True) for k,v in params.items()}
    profile=ReviewedLoad(mode,p[key],p["cutoff_v"],p["upper_v"],
        p["current_upper_a"],p["power_upper_w"],p["local_time_s"],
        p["probe_limit_c"],p["mos_limit_c"])
    if not any(validate_profile(profile,t) for t in ("USB","WIFI")):
        raise ValueError("no supported paper load envelope/representation")
    return p

def validate_load_step(step):
    condition,value=next(iter(step["until"].items()))
    if condition not in LOAD_CONDITIONS|{"after_seconds"}:
        raise ValueError("load condition must use explicit battery/discharge channel")
    if value<=0: raise ValueError("positive load endpoint required")
    if condition=="battery_voltage_lte" and value!=step["params"]["cutoff_v"]:
        raise ValueError("battery endpoint and local cutoff must agree in candidate")
    if condition!="after_seconds" and "timeout_seconds" not in step:
        raise ValueError("finite sensor phase timeout required")
    # No implicit protection or duration authority: local timer finite, separate
    # from host duration; actual through-OFF bound belongs to existing D08 owner.

def inspect_mixed_steps(steps):
    if not any(s["action"] in LOAD_ACTIONS for s in steps): return ()
    errors=[]
    # Explicit OFF means both branches in the proposed mixed schema, not
    # legacy RD-only OFF. No direct active->active transition.
    for i,s in enumerate(steps):
        a=s["action"]
        if a in LOAD_ACTIONS or a=="set":
            if i==0 or steps[i-1]["action"] not in ("off","wait"):
                errors.append(f"step {i+1}: explicit preceding both-OFF phase required")
            if i+1==len(steps) or steps[i+1]["action"]!="off":
                errors.append(f"step {i+1}: explicit following both-OFF phase required")
        if a=="wait" and (i==0 or steps[i-1]["action"]!="off"):
            errors.append(f"step {i+1}: WAIT requires both OFF")
    return tuple(errors)
