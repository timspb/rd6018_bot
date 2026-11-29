"""D19 device contract and deterministic fake, not production integration.
No sockets, USB handles, network, sleeps, storage or hardware commands.
No battery electrochemistry or physical timing claimed. Fixture values only.
"""
from dataclasses import dataclass, replace
from math import isfinite, isclose
from enum import Enum
from d19_bw600_codec import Mode, Settings, number, capabilities

@dataclass(frozen=True)
class ReviewedLoad:
    mode:Mode
    target:float
    cutoff_v:float
    upper_v:float
    i_upper:float
    p_upper:float
    time_s:float
    probe_limit_c:float
    mos_limit_c:float

def validate_profile(p,transport):
    """Conservative paper envelope, not actual FX admission."""
    capabilities(transport)
    if not isinstance(p.mode,Mode): return False
    vals=(p.target,p.cutoff_v,p.upper_v,p.i_upper,p.p_upper,p.time_s,p.probe_limit_c,p.mos_limit_c)
    if not all(number(x,1e-12) for x in vals): return False
    if not 1<=p.cutoff_v<p.upper_v<=200 or p.i_upper>30 or p.p_upper>150: return False
    if p.mode is Mode.CC: worst_i,worst_p=p.target,p.upper_v*p.target
    elif p.mode is Mode.CP: worst_i,worst_p=p.target/p.cutoff_v,p.target
    else: worst_i,worst_p=p.upper_v/p.target,p.upper_v**2/p.target
    if not (worst_i<=p.i_upper and worst_p<=p.p_upper): return False
    # Do not silently round a reviewed target or cutoff. Time must be
    # representable on wire; finer actual timer behavior still unqualified.
    def on_grid(x,unit): return isclose(x/unit,round(x/unit),rel_tol=0,abs_tol=1e-7)
    if transport=="WIFI":
        if not (on_grid(p.target,.01) and on_grid(p.cutoff_v,.01) and
                on_grid(p.time_s,36) and on_grid(p.probe_limit_c,1) and
                on_grid(p.mos_limit_c,1) and p.time_s<=9959*36):
            return False
    else:
        if not on_grid(p.time_s,60) or p.time_s>(255*60+59)*60: return False
    return True

def settings_match(p,s,*,bounds_verified,target_tolerance,voltage_tolerance):
    """Device settings match candidate, not proof of enforced bounds.
    WiFi OCP/OPP absent; independent supplied evidence must cover them.
    """
    if not isinstance(s,Settings) or bounds_verified is not True: return False
    if not number(target_tolerance) or not number(voltage_tolerance): return False
    if s.mode is not p.mode or not number(s.target,1e-12) or not number(s.cutoff_v,1e-12): return False
    if abs(s.target-p.target)>target_tolerance or abs(s.cutoff_v-p.cutoff_v)>voltage_tolerance: return False
    # Matching tolerance is not permission to weaken the reviewed lower bound.
    if s.cutoff_v<p.cutoff_v or s.cutoff_v>=p.upper_v: return False
    if p.mode is Mode.CC: worst_i,worst_p=s.target,p.upper_v*s.target
    elif p.mode is Mode.CP: worst_i,worst_p=s.target/s.cutoff_v,s.target
    else: worst_i,worst_p=p.upper_v/s.target,p.upper_v**2/s.target
    if worst_i>p.i_upper or worst_p>p.p_upper: return False
    if not number(s.time_s,1e-12) or s.time_s>p.time_s: return False
    for actual,limit in ((s.probe_limit_c,p.probe_limit_c),(s.mos_limit_c,p.mos_limit_c)):
        if not number(actual,1e-12) or actual>limit: return False
    for actual,limit in ((s.ocp_a,p.i_upper),(s.opp_w,p.p_upper)):
        if actual is not None and (not number(actual,1e-12) or actual>limit): return False
    return True

class State(str,Enum):
    OFF="OFF"
    ON="ON"
    UNKNOWN="UNKNOWN"

@dataclass(frozen=True)
class Fake:
    rd:State=State.OFF
    bw:State=State.OFF
    connected:bool=True
    settings_ok:bool=False
    epoch:int=1
    attempt:int=0
    off_latched:bool=False

    def configure(self,accepted):
        if not self.connected or self.bw is not State.OFF or self.rd is not State.OFF: return self
        return replace(self,settings_ok=accepted is True)

    def start(self,*,admission,epoch,attempt):
        if (not self.connected or self.rd is not State.OFF or self.bw is not State.OFF
                or self.off_latched or not self.settings_ok or admission is not True
                or epoch!=self.epoch or attempt!=self.attempt+1):
            return self
        return replace(self,bw=State.ON,attempt=attempt)

    def stop(self,physical_result):
        # Fake independent result injected; no ACK converted to physical OFF.
        return replace(self,bw=State.OFF if physical_result is True else State.UNKNOWN,
                       off_latched=True,settings_ok=False)

    def disconnect(self):
        return replace(self,connected=False,bw=State.UNKNOWN,off_latched=True,settings_ok=False)

    def reconnect(self):
        return replace(self,connected=True,epoch=self.epoch+1,bw=State.UNKNOWN,
                       settings_ok=False,off_latched=True)

    def observe_both_off(self,qualified):
        # Fake proof must be supplied by harness, never by codec or ACK.
        if qualified is not True or not self.connected: return self
        return replace(self,rd=State.OFF,bw=State.OFF)

    def new_attempt(self,admission):
        if admission is not True or not self.connected or self.rd is not State.OFF or self.bw is not State.OFF: return self
        return replace(self,off_latched=False,settings_ok=False)

    def charge_allowed(self,admission):
        return (admission is True and self.connected and self.rd is State.OFF and self.bw is State.OFF)
