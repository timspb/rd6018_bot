"""D20 offline BW600 DK command codec; no USB/network/real execution.
Wire encodings from sq6emm/bw600 protocol.py and tuya.py as audited in D19.
Only load operations, no arbitrary command entry, firmware/cal/reset/CDC.
"""
from dataclasses import dataclass
from math import isclose
import struct
from d19_bw600_codec import Mode, number
from d19_bw600_emulator import ReviewedLoad, validate_profile

@dataclass(frozen=True)
class Command:
    field:str
    expected:object
    wire:bytes|tuple

def _usb(cmd, payload=bytes(4)):
    return (bytes((0x55,5,1,cmd))+payload+bytes((0xee,0xff))).ljust(64,b"\x00")

def _float(field,cmd,value,*,upper=False,lower=False):
    payload=struct.pack(">f",value)
    actual=struct.unpack(">f",payload)[0]
    # No silent weakening of protective limits by float32 quantization.
    if (upper and actual>value) or (lower and actual<value):
        raise ValueError(field+" requires explicitly reviewed wire value")
    return Command(field,actual,_usb(cmd,payload))

def _grid(value,scale,lo,hi):
    n=round(value*scale)
    if not lo<=n<=hi or not isclose(value*scale,n,rel_tol=0,abs_tol=1e-7):
        raise ValueError("value not representable in reviewed wire range")
    return n

def configure(p:ReviewedLoad,transport:str):
    """Return immutable typed plan for OFF-only configuration, NOT an execution grant.
    Subsequent readback must cover the entire final configuration.
    WiFi cannot set OCP/OPP; independently qualified existing limits required.
    """
    if not validate_profile(p,transport):
        raise ValueError("invalid load envelope")
    if transport=="USB":
        minute=int(round(p.time_s/60))
        h,m=divmod(minute,60)
        return (
            Command("mode",p.mode,_usb({Mode.CC:0x47,Mode.CR:0x49,Mode.CP:0x4a}[p.mode])),
            _float("target",0x21,p.target),
            _float("cutoff_v",0x29,p.cutoff_v,lower=True),
            _float("ocp_a",0x2c,p.i_upper,upper=True),
            _float("opp_w",0x2d,p.p_upper,upper=True),
            _float("probe_limit_c",0x2e,p.probe_limit_c,upper=True),
            _float("mos_limit_c",0x2f,p.mos_limit_c,upper=True),
            Command("time_hours",h,_usb(0x31,bytes((h,0,0,1)))),
            Command("time_minutes",m,_usb(0x31,bytes((m,0,0,2)))),
        )
    # Published DP limits are protocol bounds, not safe operating limits.
    return (
        Command("mode",p.mode,(108,p.mode.value)),
        Command("target",p.target,(109,_grid(p.target,100,1,10_000_000))),
        Command("cutoff_v",p.cutoff_v,(112,_grid(p.cutoff_v,100,80,25000))),
        Command("probe_limit_c",p.probe_limit_c,(117,_grid(p.probe_limit_c,1,1,150))),
        Command("mos_limit_c",p.mos_limit_c,(121,_grid(p.mos_limit_c,1,40,150))),
        Command("time_s",p.time_s,(110,_grid(p.time_s,1/36,1,9959))),
    )

def run_command(transport,on):
    """Pure encoding only; no authority to send ON. STOP can always be encoded."""
    if type(on) is not bool: raise ValueError("bool required")
    if transport=="USB": return Command("run",on,_usb(0x25,bytes((int(on),0,0,0))))
    if transport=="WIFI": return Command("run",on,(104,on))
    raise ValueError("unknown transport")

def live_refresh(on):
    if type(on) is not bool: raise ValueError("bool required")
    return Command("live_refresh",on,(122,on))
