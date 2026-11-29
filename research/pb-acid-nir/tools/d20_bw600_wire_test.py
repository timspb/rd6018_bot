"""D20 synthetic wire roundtrip and transaction order checks. No I/O."""
from dataclasses import dataclass, replace
from itertools import product
import struct
from d19_bw600_codec import Mode, Settings, usb_settings, wifi_settings
from d19_bw600_emulator import ReviewedLoad, Fake, State, settings_match
from d20_bw600_commands import configure, run_command, live_refresh

# Explicit fake-device state; wire is decoded, not trusted from Command.expected.
# Arbitrary test values, not Pb setpoints.
def usb_apply(wires):
    vals=[0.,1.,1.,1.,0.,0.,0.,0.,0.,0.,0.]
    mode=h=m=None
    for w in wires:
        assert len(w)==64 and w[:3]==bytes((85,5,1)) and w[8:10]==bytes((238,255))
        assert w[10:]==bytes(54)
        c=w[3]
        if c in (0x47,0x49,0x4a): mode=c-0x47
        elif c in (0x21,0x29,0x2c,0x2d,0x2e,0x2f):
            k={0x21:0,0x29:4,0x2c:7,0x2d:8,0x2e:9,0x2f:10}[c]
            vals[k]=struct.unpack_from(">f",w,4)[0]
        elif c==0x31:
            if w[7]==1: h=w[4]
            elif w[7]==2: m=w[4]
            else: raise AssertionError("timer format")
        else: raise AssertionError("unknown setup command")
    assert None not in (mode,h,m)
    b=bytearray(64); b[:4]=bytes((170,5,1,3)); b[-2:]=bytes((238,255))
    struct.pack_into(">11f",b,4,*vals); b[48]=mode; b[53]=h; b[54]=m
    return usb_settings(bytes(b))

def wifi_apply(wires):
    d={}
    for k,v in wires:
        assert k in (108,109,110,112,117,121)
        d[str(k)]=v
    return wifi_settings(d)

@dataclass(frozen=True)
class ReceivedSettings:
    settings:Settings
    epoch:int
    sequence:int
    # Fixture: actual transport qualification must prove these properties.
    same_device:bool
    correlated:bool
    complete:bool

def setup_candidate(f,p,observation,*,after_seq,bounds_verified):
    """Fake transaction ordering, no independent production authority.
    Timestamp/sequence alone cannot prove that a device response is fresh."""
    if (not f.connected or f.rd is not State.OFF or f.bw is not State.OFF
            or observation.epoch!=f.epoch or observation.sequence<=after_seq
            or observation.same_device is not True or observation.correlated is not True
            or observation.complete is not True):
        return f.configure(False)
    ok=settings_match(p,observation.settings,bounds_verified=bounds_verified,
                      target_tolerance=.00001,voltage_tolerance=.00001)
    return f.configure(ok)

def reject(fn):
    try: fn()
    except (ValueError,OverflowError,struct.error): return
    raise AssertionError("invalid encoding accepted")

def tests():
    p=ReviewedLoad(Mode.CC,3.6,10.5,13.2,5,80,86400,40,70)
    u=configure(p,"USB"); w=configure(p,"WIFI")
    assert [x.wire[3] for x in u]==[0x47,0x21,0x29,0x2c,0x2d,0x2e,0x2f,0x31,0x31]
    assert u[1].wire[:10]==bytes.fromhex("5505012140666666eeff")
    assert u[2].wire[:10]==bytes.fromhex("5505012941280000eeff")
    assert u[-2].wire[:10]==bytes.fromhex("5505013118000001eeff")
    assert u[-1].wire[:10]==bytes.fromhex("5505013100000002eeff")
    assert tuple(x.wire for x in w)==((108,"CC"),(109,360),(112,1050),(117,40),(121,70),(110,2400))
    assert run_command("USB",True).wire[:10]==bytes.fromhex("5505012501000000eeff")
    assert run_command("USB",False).wire[:10]==bytes.fromhex("5505012500000000eeff")
    assert run_command("WIFI",False).wire==(104,False)
    assert live_refresh(True).wire==(122,True)
    for invalid in (0,1,"true",None): reject(lambda:run_command("USB",invalid))
    reject(lambda: configure(replace(p,mode="CV"),"USB"))
    reject(lambda: configure(replace(p,cutoff_v=10.7),"USB")) # float32 weaker cutoff
    reject(lambda: configure(replace(p,target=3.601),"WIFI"))
    reject(lambda: configure(replace(p,mos_limit_c=39),"WIFI"))
    reject(lambda: configure(replace(p,time_s=61),"USB"))
    reject(lambda: configure(replace(p,time_s=61),"WIFI"))
    # Every supported mode, both wire formats.
    n=0
    for mode,target in ((Mode.CC,3.6),(Mode.CP,40),(Mode.CR,4)):
        for tr,apply in (("USB",usb_apply),("WIFI",wifi_apply)):
            a=replace(p,mode=mode,target=target)
            s=apply([x.wire for x in configure(a,tr)])
            assert settings_match(a,s,bounds_verified=True,target_tolerance=.00001,voltage_tolerance=.00001)
            assert not settings_match(a,s,bounds_verified=False,target_tolerance=.00001,voltage_tolerance=.00001)
            n+=1
    s=usb_apply([x.wire for x in u])
    count=0
    for same,causal,complete,epoch,fresh,bounds,match in product((False,True),repeat=7):
        r=ReceivedSettings(s if match else replace(s,target=1),1 if epoch else 2,
                           11 if fresh else 10,same,causal,complete)
        f=setup_candidate(Fake(),p,r,after_seq=10,bounds_verified=bounds)
        f=f.start(admission=True,epoch=1,attempt=1)
        assert (f.bw is State.ON)==all((same,causal,complete,epoch,fresh,bounds,match))
        count+=1
    # Lost response cannot trigger retry ON; STOP remains possible, then new admission.
    f=Fake().configure(True).start(admission=True,epoch=1,attempt=1)
    assert f.bw is State.ON and f.start(admission=True,epoch=1,attempt=1)==f
    f=f.stop(False)
    assert f.bw is State.UNKNOWN and not f.charge_allowed(True)
    assert f.configure(True).start(admission=True,epoch=1,attempt=2)==f
    f=f.disconnect().reconnect()
    assert f.bw is State.UNKNOWN and not f.charge_allowed(True)
    old=ReceivedSettings(s,1,12,True,True,True)
    assert not setup_candidate(f,p,old,after_seq=10,bounds_verified=True).settings_ok
    f=f.observe_both_off(True).new_attempt(True)
    assert not f.settings_ok
    f=setup_candidate(f,p,replace(old,epoch=2),after_seq=10,bounds_verified=True)
    assert f.start(admission=True,epoch=2,attempt=2).bw is State.ON
    print("D20_PASS",n,"wire profile roundtrips,",count,"setup/readback cases; invalid inputs, stop/restart/latch",flush=True)
if __name__=="__main__": tests()
