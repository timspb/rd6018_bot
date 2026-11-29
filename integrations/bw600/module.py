"""Explicit optional BW600 A1 protocol reader, never installed by default.

To compose in a controlled test, pass
ModuleSpec("bw600", "integrations.bw600", "integrations.bw600.module")
to the existing ModuleManager. This module provides no transport or driver,
no physical I/O, no polling loop and no command dispatch. There is no
automatic production registration until A1-A7 acceptance.
"""
from __future__ import annotations

from runtime.discharge.bw600_candidate_reader import (
    BW600CandidateReader, CandidateTransport,
)


def install(app) -> None:
    if getattr(app, "bw600_candidate_reader", None) is not None:
        raise RuntimeError("BW600 candidate reader already installed")
    transport = getattr(app, "bw600_candidate_transport", None)
    identity = getattr(app, "bw600_candidate_device_reference", None)
    app.bw600_candidate_reader = BW600CandidateReader(transport, identity)


def shutdown(app) -> None:
    if getattr(app, "bw600_candidate_reader", None) is None:
        return
    # No driver, physical output, or lifecycle owner exists here.
    del app.bw600_candidate_reader
