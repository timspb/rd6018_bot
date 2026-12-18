"""Native ESPHome original MCU reports (BW600 0.13 raw frame contract).

An envelope identifies a received UART frame, not an ADC conversion or a
physical protection witness. Live and settings reports remain separate.
The stream is owned by the caller's existing connection; it opens no
socket, schedules no task and issues no actuator command.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from types import MappingProxyType
from typing import Mapping
import re

LIVE_ENTITY = "MCU Live Frame"
SETTINGS_ENTITY = "MCU Settings Frame"
_TYPES = {
    **dict.fromkeys((101,102,103,105,106,107,109,110,111,112,113,114,117,118,120,121), 2),
    **dict.fromkeys((104,115,119,122), 1),
    **dict.fromkeys((108,116), 4),
}
_LIVE = frozenset((101,102,103,104,108,109))
_SETTINGS = frozenset((110,112,114))
_ENVELOPE = re.compile(r"([0-9a-f]{8}):([0-9]{1,10}):([0-9]{1,10}):([0-9a-f]{14,400})\Z")


@dataclass(frozen=True)
class NativeFrame:
    epoch: str
    sequence: int
    tick_ms: int
    raw: bytes
    dps: Mapping[int, int | bool]

    @property
    def reference(self) -> str:
        return f"{self.epoch}:{self.sequence}:{self.tick_ms}"

    def codec_mapping(self) -> dict:
        d = {str(k): v for k,v in self.dps.items()}
        if "108" in d:
            d["108"] = {0:"CC",1:"CV",2:"CR",3:"CP"}.get(d["108"])
        return d


def decode_native_frame(value: str) -> NativeFrame:
    if not isinstance(value,str) or not (m := _ENVELOPE.fullmatch(value)):
        raise ValueError("invalid_native_envelope")
    epoch,seq,tick,hex_data=m.groups()
    sequence,tick_ms=int(seq),int(tick)
    if not 0 < sequence <= 0xffffffff or not 0 <= tick_ms <= 0xffffffff:
        raise ValueError("native_counter_out_of_range")
    raw=bytes.fromhex(hex_data)
    if (raw[:4]!=b"\x55\xaa\x03\x07" or len(raw)>200
            or int.from_bytes(raw[4:6],"big")!=len(raw)-7
            or sum(raw[:-1])%256!=raw[-1]):
        raise ValueError("invalid_native_frame")
    pos=6;dps={};seen=set()
    while pos<len(raw)-1:
        if len(raw)-1-pos<4:
            raise ValueError("truncated_dp_header")
        dp,typ=raw[pos:pos+2]
        n=int.from_bytes(raw[pos+2:pos+4],"big")
        end=pos+4+n
        if end>len(raw)-1 or dp in seen:
            raise ValueError("invalid_dp_length_or_duplicate")
        seen.add(dp)
        if dp in _TYPES:
            if typ!=_TYPES[dp] or n!=(4 if typ==2 else 1):
                raise ValueError("invalid_known_dp_type")
            v=int.from_bytes(raw[pos+4:end],"big",signed=typ==2)
            if typ==1 and v not in (0,1):
                raise ValueError("invalid_boolean_dp")
            dps[dp]=bool(v) if typ==1 else v
        pos=end
    if not dps:
        raise ValueError("empty_known_dp_report")
    return NativeFrame(epoch,sequence,tick_ms,raw,MappingProxyType(dps))


@dataclass(frozen=True)
class NativeReportPair:
    live: NativeFrame
    settings: NativeFrame

    def __post_init__(self):
        # Re-decode to avoid trusting arbitrary constructed DP mappings.
        for f in (self.live,self.settings):
            if decode_native_frame(f"{f.reference}:{f.raw.hex()}")!=f:
                raise ValueError("native_frame_mapping_mismatch")
        if (self.live.epoch!=self.settings.epoch
                or abs(self.live.tick_ms-self.settings.tick_ms)>2500
                or not _LIVE.issubset(self.live.dps)
                or not _SETTINGS.issubset(self.settings.dps)):
            raise ValueError("native_pair_incomplete_or_uncorrelated")


class NativeFrameStream:
    """One connection generation. First callback per entity may be cached.

    Only advancing frames after the initial callback are eligible. Consume
    each live/settings pair once. An epoch change invalidates this stream;
    its existing owner must explicitly establish a new connection generation.
    Host receipt freshness is not independent proof of ADC freshness.
    """

    def __init__(self) -> None:
        self._seen:dict[str,NativeFrame]={}
        self._ready:dict[str,tuple[NativeFrame,float]]={}
        self._epoch:str|None=None
        self.invalid=False

    def ingest(self, entity: str, value: str, received_s: float) -> None:
        if entity not in (LIVE_ENTITY,SETTINGS_ENTITY):
            return
        if self.invalid:
            raise ValueError("native_stream_invalid")
        if type(received_s) not in (float,int) or not isfinite(received_s) or received_s<0:
            raise ValueError("invalid_receive_time")
        try:
            frame=decode_native_frame(value)
            if self._epoch is not None and frame.epoch!=self._epoch:
                raise ValueError("native_epoch_changed")
            self._epoch=frame.epoch
            previous=self._seen.get(entity)
            if previous is not None and (frame.sequence<=previous.sequence or frame.tick_ms<previous.tick_ms):
                # Repeated cache is not a new sample. Do not refresh its age.
                return
            self._seen[entity]=frame
            self._ready.pop(entity,None)
            required=_LIVE if entity==LIVE_ENTITY else _SETTINGS
            if previous is not None and required.issubset(frame.dps):
                self._ready[entity]=(frame,received_s)
        except ValueError:
            self.invalid=True
            self._ready.clear()
            raise

    def take(self, now_s: float) -> NativeReportPair|None:
        if self.invalid or type(now_s) not in (float,int) or not isfinite(now_s):
            return None
        if not all(k in self._ready for k in (LIVE_ENTITY,SETTINGS_ENTITY)):
            return None
        live,lt=self._ready[LIVE_ENTITY]
        settings,st=self._ready[SETTINGS_ENTITY]
        if not 0<=now_s-lt<=2.5 or not 0<=now_s-st<=2.5:
            return None
        try:
            pair=NativeReportPair(live,settings)
        except ValueError:
            return None
        self._ready.clear()
        return pair
