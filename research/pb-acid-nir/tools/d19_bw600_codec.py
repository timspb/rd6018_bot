"""D19 offline BW600-DK V2.0.5 protocol candidate. No I/O or device driver.
Sources: sq6emm/bw600 protocol.py aa59b546af6c525a890eb958ab3fdb951e43579c,
tuya.py 85fe8ff23f7f13cb3d7d9a8610c2b80e133c0100. FX not established.
A decoded observation is never physical OFF proof or a fresh ADC conversion.
"""
from dataclasses import dataclass
from enum import Enum
from math import isfinite
import struct

class Mode(str, Enum):
    CC="CC"
    CR="CR"
    CP="CP"

@dataclass(frozen=True)
class Observation:
    voltage_v:float|None
    signed_current_a:float|None
    power_w:float|None
    energy_wh:float|None
    charge_ah:float|None
    cpu_c:float|None
    probe_c:float|None
    mos_c:float|None
    running:bool|None
    # Direction over WiFi not demonstrated by a signed wire field.
    direction_known:bool
    raw:bytes|tuple

@dataclass(frozen=True)
class Settings:
    mode:Mode|None
    target:float|None
    cutoff_v:float|None
    time_s:float|None
    ocp_a:float|None
    opp_w:float|None
    probe_limit_c:float|None
    mos_limit_c:float|None

def number(x,lo=0,hi=float("inf")):
    return type(x) in (int,float) and isfinite(x) and lo<=x<=hi

def _header(b,kind):
    # Strict tail check is an experimental admission rule; validate against
    # actual FX frames. Never retain previous value in a newly decoded frame.
    if type(b) is not bytes or len(b)!=64 or b[:4]!=bytes((0xaa,5,1,kind)) or b[-2:]!=bytes((0xee,0xff)):
        raise ValueError("invalid frame candidate")

def _u32(b,offset,limit,negative=False):
    x=struct.unpack_from("<I",b,offset)[0]
    if x>=limit: return None
    return (-1 if negative else 1)*x/1000

def usb_live(b):
    _header(b,5); f=b[60]; run=b[52]
    return Observation(
        _u32(b,8,500000),_u32(b,12,1500000,bool(f&128)),
        _u32(b,16,420000000),_u32(b,24,1000000000),
        None if (q:=_u32(b,28,1000000000)) is None else q/1000,
        _u32(b,32,300000,bool(f&64)),_u32(b,36,300000,bool(f&32)),
        _u32(b,40,300000,bool(f&16)),bool(run) if run in (0,1) else None,
        True,b)

def usb_settings(b):
    _header(b,3)
    x=struct.unpack_from(">11f",b,4)
    def pos(k): return x[k] if number(x[k]) else None
    m={0:Mode.CC,2:Mode.CR,3:Mode.CP}.get(b[48])
    h,minute=b[53],b[54]
    return Settings(m,pos(0),pos(4),(60*h+minute)*60 if minute<60 else None,
                    pos(7),pos(8),pos(9),pos(10))

def dp_int(d,k,div=1,lo=0,hi=2**31-1):
    x=d.get(str(k))
    return x/div if type(x) is int and lo<=x<=hi else None

def wifi_live(d):
    # Decode a single reported mapping; absent fields remain absent. No merging
    # with older DP cache or fabricated sign. Signed current is unavailable
    # until actual direction/topology is independently qualified.
    raw=tuple(sorted((str(k),v) for k,v in d.items()))
    run=d.get("104")
    # Preserve current magnitude as an unsigned wire fact in raw DP102.
    return Observation(dp_int(d,101,100),None,dp_int(d,103,100),
        dp_int(d,106,100),dp_int(d,105,1000),dp_int(d,113,10,-3000,3000),
        dp_int(d,118,10,-3000,3000),dp_int(d,114,10,-3000,3000),
        run if type(run) is bool else None,False,raw)

def wifi_settings(d):
    m=d.get("108")
    mode=Mode(m) if m in ("CC","CP","CR") else None
    hours=dp_int(d,110,100,0,9959)
    return Settings(mode,dp_int(d,109,100),dp_int(d,112,100),
        None if hours is None else hours*3600,None,None,dp_int(d,117),dp_int(d,121))

def magnitude_from_wifi(o):
    if not isinstance(o.raw,tuple): return None
    return dp_int(dict(o.raw),102,1000)

def capabilities(transport):
    common=frozenset(("mode","target","run","cutoff","time_limit","probe_otp","mos_otp"))
    if transport=="USB": return common|frozenset(("ocp","opp","calibration","cycle_count"))
    if transport=="WIFI": return common
    raise ValueError("unknown transport")

def usb_read_request(kind):
    # Upstream vendor timer uses 9-byte polls, not a generic write frame.
    p={3:bytes((0,0,0)),5:bytes((11,0,140))}
    if type(kind) is not int or kind not in p: raise ValueError("read-only command")
    return (bytes((0x55,5,1,kind))+p[kind]+bytes((0xee,0xff))).ljust(64,b"\x00")
