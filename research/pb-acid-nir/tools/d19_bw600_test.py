"""D19 synthetic protocol and control contract tests, no physical transport."""
import struct
from dataclasses import replace
from itertools import product
from math import isclose
from d19_bw600_codec import *
from d19_bw600_emulator import Fake, State, ReviewedLoad, validate_profile, settings_match
from d13_discharge_policy_offline import Limits, Exposure, Facts, decide, finalize, Reason, Result

def frame(kind):
    b=bytearray(64); b[:4]=bytes((170,5,1,kind)); b[-2:]=bytes((238,255))
    return b

def usb_fixture():
    b=frame(5)
    for offset,value in ((8,12600),(12,3600),(16,45360),(24,50000),(28,3600000),
                         (32,30000),(36,25000),(40,40000)):
        struct.pack_into("<I",b,offset,value)
    b[52]=1; b[60]=128
    return b

def tests():
    b=usb_fixture(); u=usb_live(bytes(b))
    # Capacity field is in mAh at wire /1000; raw 3,600,000 => 3.6Ah.
    assert (u.voltage_v,u.signed_current_a,u.power_w,u.energy_wh,u.charge_ah)==(12.6,-3.6,45.36,50,3.6)
    assert (u.cpu_c,u.probe_c,u.mos_c,u.running)==(30,25,40,True)
    for flags in (128,192,224,240):
        b[60]=flags; q=usb_live(bytes(b))
        assert q.signed_current_a==-3.6 and (q.cpu_c<0)==bool(flags&64)
        assert (q.probe_c<0)==bool(flags&32) and (q.mos_c<0)==bool(flags&16)
    b[52]=2; assert usb_live(bytes(b)).running is None
    struct.pack_into("<I",b,12,0xffffffff); assert usb_live(bytes(b)).signed_current_a is None
    for bad in (bytes(b[:-1]),bytes(b)+b"\x00",b"\x00"+bytes(b[1:]),bytes(b[:2])+b"\x02"+bytes(b[3:]),bytes(b[:-2])+b"\x00\x00"):
        try: usb_live(bad)
        except ValueError: pass
        else: raise AssertionError("malformed USB frame accepted")
    b=frame(3); struct.pack_into(">11f",b,4,3.6,1,1,1,10.5,14.7,.3,5,80,40,70)
    b[48]=0;b[53]=24;b[54]=0
    s=usb_settings(bytes(b)); assert s.mode is Mode.CC and isclose(s.target,3.6,abs_tol=1e-6)
    assert s.time_s==86400 and s.cutoff_v==10.5 and s.ocp_a==5 and s.opp_w==80
    b[48]=1; assert usb_settings(bytes(b)).mode is None
    b[54]=60; assert usb_settings(bytes(b)).time_s is None
    struct.pack_into(">f",b,4,float("nan")); assert usb_settings(bytes(b)).target is None
    d={"101":1260,"102":3600,"103":4536,"104":True,"105":3600,"106":5000,"113":300,"114":400,"118":250}
    w=wifi_live(d); assert (w.voltage_v,w.power_w,w.energy_wh,w.charge_ah,w.running)==(12.6,45.36,50,3.6,True)
    assert w.signed_current_a is None and not w.direction_known and magnitude_from_wifi(w)==3.6
    w=wifi_live({"101":1260}); assert w.running is None and w.signed_current_a is None and magnitude_from_wifi(w) is None
    assert wifi_live({"104":1,"101":True}).running is None and wifi_live({"101":True}).voltage_v is None
    assert wifi_live({"118":-50}).probe_c==-5
    sw=wifi_settings({"108":"CC","109":360,"112":1050,"110":2400,"117":40,"121":70})
    assert sw.mode is Mode.CC and sw.target==3.6 and sw.time_s==86400 and sw.ocp_a is None
    assert wifi_settings({"108":"CV"}).mode is None
    assert "ocp" in capabilities("USB") and "ocp" not in capabilities("WIFI")
    assert usb_read_request(3)[:9]==bytes.fromhex("55050103000000eeff")
    assert usb_read_request(5)[:9]==bytes.fromhex("550501050b008ceeff")
    for x in (2,0x21,0x25):
        try: usb_read_request(x)
        except ValueError: pass
        else: raise AssertionError("write command exposed")
    # Artificial profile and proof flags: not operational setpoints.
    p=ReviewedLoad(Mode.CC,3.6,10.5,13.2,5,80,86400,40,70)
    assert validate_profile(p,"USB") and validate_profile(p,"WIFI")
    assert not validate_profile(replace(p,target=12),"USB")
    assert not validate_profile(replace(p,target=3.601),"WIFI")
    assert not validate_profile(replace(p,mode=Mode.CP,target=60),"USB") # 60/10.5>5
    assert not validate_profile(replace(p,mode=Mode.CR,target=2),"USB") # 13.2/2>5
    assert not validate_profile(replace(p,mode="CV"),"USB")
    assert settings_match(p,s,bounds_verified=True,target_tolerance=.001,voltage_tolerance=.001)
    assert not settings_match(p,sw,bounds_verified=False,target_tolerance=.001,voltage_tolerance=.001)
    assert settings_match(p,sw,bounds_verified=True,target_tolerance=.001,voltage_tolerance=.001)
    assert not settings_match(p,replace(s,cutoff_v=None),bounds_verified=True,target_tolerance=.001,voltage_tolerance=.001)
    assert not settings_match(p,replace(s,time_s=0),bounds_verified=True,target_tolerance=.001,voltage_tolerance=.001)
    assert not settings_match(p,replace(s,cutoff_v=10.49),bounds_verified=True,target_tolerance=.1,voltage_tolerance=.1)
    assert not settings_match(replace(p,i_upper=3.6),replace(s,target=3.61),bounds_verified=True,target_tolerance=.1,voltage_tolerance=.1)
    # Every combination of independent fake admission conditions.
    cases=0
    for rd,bw,connected,setup,latch,admit,epoch_ok,attempt_ok in product(State,State,*[(False,True)]*6):
        f=Fake(rd,bw,connected,setup,1,0,latch)
        out=f.start(admission=admit,epoch=1 if epoch_ok else 0,attempt=1 if attempt_ok else 0)
        allow=(rd is State.OFF and bw is State.OFF and connected and setup and not latch and admit and epoch_ok and attempt_ok)
        assert (out.attempt==1)==allow
        assert f.charge_allowed(admit)==(rd is State.OFF and bw is State.OFF and connected and admit)
        cases+=1
    # Connect simulated device lifecycle to existing offline discharge policy.
    f=Fake().configure(True).start(admission=True,epoch=1,attempt=1)
    assert f.bw is State.ON and not f.charge_allowed(True)
    l=Limits(3600,1800,3,40,6,80,10); e=Exposure(500,400,.5,6,True)
    end=decide(l,e,Facts(endpoint=True))
    assert end.reason is Reason.ENDPOINT and end.result is Result.CANDIDATE
    unknown=f.stop(False); assert unknown.bw is State.UNKNOWN and not unknown.charge_allowed(True)
    assert finalize(end,off_proven=False,coverage_valid=True,post_stop_bounds_proven=True) is Result.PENDING
    stopped=f.stop(True); assert stopped.charge_allowed(True)
    assert finalize(end,off_proven=True,coverage_valid=True,post_stop_bounds_proven=True) is Result.FULL
    assert stopped.configure(True).start(admission=True,epoch=1,attempt=2).bw is State.OFF
    r=f.disconnect().reconnect()
    assert r.bw is State.UNKNOWN and r.epoch==2 and not r.charge_allowed(True)
    assert r.observe_both_off(False).bw is State.UNKNOWN
    r=r.observe_both_off(True).new_attempt(True).configure(True)
    assert r.start(admission=True,epoch=1,attempt=2).bw is State.OFF
    assert r.start(admission=True,epoch=2,attempt=2).bw is State.ON
    invalid=decide(l,e,Facts(required_valid=False))
    assert invalid.reason is Reason.DATA and invalid.request_off
    assert decide(l,e,Facts(),latched=invalid)==invalid
    print("D19_PASS protocol fixtures, malformed/absent fields, settings and envelope,",
          cases,"interlock combinations, lifecycle/reconnect/OFF finalization",flush=True)
if __name__=="__main__": tests()
