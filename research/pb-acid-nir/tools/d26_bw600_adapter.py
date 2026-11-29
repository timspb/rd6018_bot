"""Source-only optional adapter candidate; no sockets, USB, GPIO, timer or owner.
Uses existing D19/D20 codecs. Install only in an explicitly composed test app.
"""
from dataclasses import dataclass
from enum import Enum
from d19_bw600_codec import usb_live, usb_settings, wifi_live, wifi_settings, capabilities
from d20_bw600_commands import configure, run_command
from d22_cdc_contract import Path

class Transport(str, Enum):
    USB="USB"
    WIFI="WIFI"

@dataclass(frozen=True)
class PathObservation:
    path:Path
    epoch:int
    revision:int
    qualified:bool
    nonconducting:bool=False
    charge_ready:bool=False

def applicable_path(observation,epoch,revision):
    """Only independently qualified evidence for current topology.
    Host revision invalidates evidence, never makes old measurements fresh."""
    if (not isinstance(observation,PathObservation) or observation.qualified is not True
            or observation.epoch!=epoch or observation.revision!=revision):
        return Path.UNKNOWN,False,False
    if observation.path is Path.OPEN and observation.nonconducting is True:
        return Path.OPEN,True,False
    if observation.path is Path.CLOSED and observation.charge_ready is True:
        return Path.CLOSED,False,True
    return Path.UNKNOWN,False,False

@dataclass(frozen=True)
class Adapter:
    transport:Transport
    def __post_init__(self):
        if not isinstance(self.transport,Transport): raise ValueError("typed transport required")
    def capabilities(self): return capabilities(self.transport.value)
    def live(self,packet):
        return usb_live(packet) if self.transport is Transport.USB else wifi_live(packet)
    def settings(self,packet):
        return usb_settings(packet) if self.transport is Transport.USB else wifi_settings(packet)
    def setup_plan(self,profile): return configure(profile,self.transport.value)
    def run_plan(self,on): return run_command(self.transport.value,on)

def install(app):
    """Composition fixture only. No automatic/default module registration."""
    if getattr(app,"bw600_adapter",None) is not None:
        raise RuntimeError("already bound")
    app.bw600_adapter=Adapter(app.bw600_transport)

def shutdown(app):
    # No hardware owner here. Production must retire active load before module
    # shutdown through existing executor; fixture forbids teardown while active.
    if getattr(app,"bw600_fixture_active",None) is not False:
        raise RuntimeError("fixture retirement not established")
    del app.bw600_adapter
