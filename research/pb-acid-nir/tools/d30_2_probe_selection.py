"""Advisory selection among already reviewed diagnostic probes, not admission.
No default current/duration, no automatic amplitude increase or device I/O.
"""
from dataclasses import dataclass
from math import isfinite,nextafter,inf
from d30_2_pulse_features import required_delta_i

@dataclass(frozen=True)
class Probe:
    reference:str
    current_a:float
    duration_s:float
    through_off_s:float
    current_upper_a:float
    voltage_upper_v:float
    relaxation_s:float
    qualified:bool

def choose(probes,*,needed,safe,identity_known,preparation_known,
           remaining_ah,remaining_wh,remaining_wall_s,remaining_attempts,
           r_min_ohm,u_error_v,relative_u_error,allowed_span_v,
           min_observable_duration_s):
    """Lowest booked dose among explicit qualified alternatives.
    External review supplies actual envelope, local protection, timing and
    metrology; this cannot make an unqualified candidate eligible.
    """
    if not all(x is True for x in (needed,safe,identity_known,preparation_known)):return None
    if type(remaining_attempts) is not int or remaining_attempts<1:return None
    if not all(type(x) in (int,float) and isfinite(x) and x>0 for x in
            (remaining_ah,remaining_wh,remaining_wall_s,min_observable_duration_s)):return None
    minimum=required_delta_i(r_min_ohm=r_min_ohm,u_error_v=u_error_v,
                              relative_u_error=relative_u_error,allowed_span_v=allowed_span_v)
    eligible=[]
    for p in probes:
        if not isinstance(p,Probe) or p.qualified is not True or not isinstance(p.reference,str) or not p.reference:continue
        if not all(type(x) in (int,float) and isfinite(x) and x>0 for x in
                   (p.current_a,p.duration_s,p.through_off_s,p.current_upper_a,p.voltage_upper_v,p.relaxation_s)):continue
        if not minimum<=p.current_a<=p.current_upper_a or p.duration_s<min_observable_duration_s or p.through_off_s<=p.duration_s:continue
        q=nextafter(nextafter(p.through_off_s*p.current_upper_a,inf)/3600,inf)
        w=nextafter(nextafter(nextafter(p.through_off_s*p.current_upper_a,inf)*p.voltage_upper_v,inf)/3600,inf)
        wall=nextafter(p.through_off_s+p.relaxation_s,inf)
        if q<remaining_ah and w<remaining_wh and wall<remaining_wall_s:
            eligible.append((q,w,wall,p.current_a,p.reference,p))
    return min(eligible,key=lambda x:x[:-1])[-1] if eligible else None
