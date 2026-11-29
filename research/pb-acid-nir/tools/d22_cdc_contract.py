"""Offline contract for the purchased XH-CDC-MK. No actual driver or pin assignments.
Fixture observations are independent inputs, never inferred from a command/ACK.
"""
from dataclasses import dataclass, replace
from enum import Enum
from itertools import product
from math import isfinite
from d19_bw600_emulator import State

class Path(str,Enum):
    OPEN="OPEN"
    CLOSED="CLOSED"
    UNKNOWN="UNKNOWN"

class Action(str,Enum):
    STOP_ALL="STOP_ALL"
    RD_OFF="RD_OFF"
    BW_OFF="BW_OFF"
    OPEN_PATH="OPEN_PATH"
    CLOSE_PATH="CLOSE_PATH"
    RD_ON="RD_ON"
    BW_ON="BW_ON"
    WAIT="WAIT"
    HOLD="HOLD"

@dataclass(frozen=True)
class Facts:
    rd:State=State.UNKNOWN
    bw:State=State.UNKNOWN
    path:Path=Path.UNKNOWN
    fresh:bool=False
    independent_control:bool=False
    safety_ok:bool=False
    admitted:bool=False
    # This is a qualified physical nonconduction observation, not the gate state.
    nonconducting:bool=False
    # Closed-path readiness may be established by an appropriate bounded test;
    # zero current at RD OFF alone does not prove it.
    charge_path_ready:bool=False

def next_action(goal,f):
    """One next request for the existing executor, not a second state machine.
    STOP requests are allowed even when communication/evidence is invalid.
    Unknown switch control remains HOLD; no invented hardware command.
    """
    if goal not in ("CHARGE","DISCHARGE","REST","STOP"): return Action.HOLD
    if not (f.fresh is True and f.safety_ok is True):
        return Action.STOP_ALL
    if goal=="STOP":
        if f.rd is not State.OFF and f.bw is not State.OFF: return Action.STOP_ALL
        if f.rd is not State.OFF: return Action.RD_OFF
        if f.bw is not State.OFF: return Action.BW_OFF
        if f.independent_control is True and f.path is not Path.OPEN: return Action.OPEN_PATH
        return Action.HOLD
    if f.rd is not State.OFF and f.bw is not State.OFF: return Action.STOP_ALL
    # Break-before-make. Never move switch while either output is active.
    if goal=="CHARGE":
        if f.bw is not State.OFF: return Action.BW_OFF
        if f.rd is State.ON:
            return Action.WAIT if f.path is Path.CLOSED and f.charge_path_ready is True and f.admitted is True else Action.RD_OFF
        if f.rd is not State.OFF: return Action.RD_OFF
        if f.path is not Path.CLOSED:
            return Action.CLOSE_PATH if f.independent_control is True and f.admitted is True else Action.HOLD
        if f.charge_path_ready is True and f.admitted is True: return Action.RD_ON
        return Action.HOLD
    if f.rd is not State.OFF: return Action.RD_OFF
    if f.bw is State.ON and goal=="DISCHARGE":
        return Action.WAIT if f.path is Path.OPEN and f.nonconducting is True and f.admitted is True else Action.BW_OFF
    if f.bw is not State.OFF: return Action.BW_OFF
    if f.path is not Path.OPEN:
        return Action.OPEN_PATH if f.independent_control is True else Action.HOLD
    if f.nonconducting is not True: return Action.HOLD
    if goal=="REST": return Action.WAIT
    return Action.BW_ON if f.admitted is True else Action.HOLD

def loss(u_rd,u_bat,i,*,valid,uncertainty_v,uncertainty_i):
    """Matched simultaneous observations; includes wiring and contacts.
    NOT a correction setpoint and NOT solely diode dissipation."""
    if valid is not True: return None
    vals=(u_rd,u_bat,i,uncertainty_v,uncertainty_i)
    if not all(type(v) in (int,float) and isfinite(v) and v>=0 for v in vals): return None
    if i<=uncertainty_i: return None
    d=u_rd-u_bat
    # Negative beyond uncertainty contradicts the assumed charge-path model.
    if d+uncertainty_v<0: return None
    return (d,i*d,(max(0,d-uncertainty_v)*max(0,i-uncertainty_i),
                   max(0,d+uncertainty_v)*(i+uncertainty_i)))

def test():
    n=0; hits=set()
    for rd,bw,path,fresh,ctl,safe,admit,noncond,ready,goal in product(
        State,State,Path,*[(False,True)]*6,("CHARGE","DISCHARGE","REST","STOP")):
        f=Facts(rd,bw,path,fresh,ctl,safe,admit,noncond,ready)
        a=next_action(goal,f); hits.add(a); n+=1
        if a in (Action.RD_ON,Action.BW_ON):
            assert rd is State.OFF and bw is State.OFF and fresh and safe and admit
            if a is Action.RD_ON: assert goal=="CHARGE" and path is Path.CLOSED and ready
            else: assert goal=="DISCHARGE" and path is Path.OPEN and noncond
        if a in (Action.OPEN_PATH,Action.CLOSE_PATH):
            assert rd is State.OFF and bw is State.OFF and ctl
        if not fresh or not safe:
            assert a is Action.STOP_ALL
        if not fresh or not safe or goal=="STOP":
            assert a not in (Action.RD_ON,Action.BW_ON,Action.CLOSE_PATH)
    assert hits==set(Action)
    f=Facts(State.ON,State.OFF,Path.CLOSED,True,True,True,True,False,True)
    assert next_action("DISCHARGE",f) is Action.RD_OFF
    f=replace(f,rd=State.OFF); assert next_action("DISCHARGE",f) is Action.OPEN_PATH
    f=replace(f,path=Path.UNKNOWN); assert next_action("DISCHARGE",f) is Action.OPEN_PATH
    f=replace(f,path=Path.OPEN); assert next_action("DISCHARGE",f) is Action.HOLD
    f=replace(f,nonconducting=True); assert next_action("DISCHARGE",f) is Action.BW_ON
    f=replace(f,bw=State.ON); assert next_action("CHARGE",f) is Action.BW_OFF
    f=replace(f,bw=State.OFF); assert next_action("CHARGE",f) is Action.CLOSE_PATH
    f=replace(f,path=Path.CLOSED,charge_path_ready=False); assert next_action("CHARGE",f) is Action.HOLD
    f=replace(f,charge_path_ready=True); assert next_action("CHARGE",f) is Action.RD_ON
    assert next_action("CHARGE",replace(f,path=Path.UNKNOWN,independent_control=False)) is Action.HOLD
    assert next_action("CHARGE",replace(f,fresh=False)) is Action.STOP_ALL
    assert next_action("REST",replace(f,fresh=False,path=Path.OPEN)) is Action.STOP_ALL
    assert next_action("CHARGE",replace(f,rd=State.ON,bw=State.ON)) is Action.STOP_ALL
    a=loss(14.7,14.2,5,valid=True,uncertainty_v=.02,uncertainty_i=.05)
    assert abs(a[1]-2.5)<1e-9 and a[2][0]<2.5<a[2][1]
    assert loss(14,14.5,5,valid=True,uncertainty_v=.02,uncertainty_i=.05) is None
    assert loss(14,14,0,valid=True,uncertainty_v=.02,uncertainty_i=.05) is None
    assert loss(14.7,14.2,5,valid=False,uncertainty_v=.02,uncertainty_i=.05) is None
    print("D22_PASS",n,"CDC decision combinations, transition and loss fixtures")
if __name__=="__main__": test()
