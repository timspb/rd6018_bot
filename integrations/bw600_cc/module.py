"""Optional discharge UI composition, without hardware ownership.

The existing ProductionComposition/ModuleManager remains sole application root.
No BW600 START, second bot, DB, polling task, or driver is created here.
"""
from __future__ import annotations

from runtime.ui.telegram.discharge_cc import install_discharge_cc_preview


def install(app) -> None:
    if getattr(app, "_bw600_cc_preview_installed", False):
        raise RuntimeError("BW600 CC preview already installed")
    install_discharge_cc_preview(app)


def shutdown(app) -> None:
    # Restart-scoped feature; no transport, actuator, or session to stop.
    pass
