"""Optional discharge UI composition, without hardware ownership.

The existing ProductionComposition/ModuleManager remains sole application root.
No BW600 START, second bot, DB, polling task, or driver is created here.
"""
from __future__ import annotations

from runtime.ui.telegram.discharge_cc import install_discharge_cc_preview
from runtime.ui.telegram.discharge_cc_custom import install_custom_cc_command
from runtime.ui.telegram.discharge_cc_live import install_live_status
from runtime.ui.telegram.discharge_cc_wizard import CustomCCWizard


def install(app) -> None:
    if getattr(app, "_bw600_cc_preview_installed", False):
        raise RuntimeError("BW600 CC preview already installed")
    if getattr(app, "_optional_text_handler", None) is not None:
        raise RuntimeError("canonical optional text ingress already owned")
    wizard = CustomCCWizard()
    app._bw600_cc_wizard = wizard
    app._optional_text_handler = wizard.consume
    install_discharge_cc_preview(app)
    install_custom_cc_command(app)
    install_live_status(app)


def shutdown(app) -> None:
    # Restart-scoped feature; detach only the hook owned by this module.
    wizard = getattr(app, "_bw600_cc_wizard", None)
    if wizard is not None and getattr(app, "_optional_text_handler", None) == wizard.consume:
        app._optional_text_handler = None
    if wizard is not None:
        wizard._pending.clear()
    app._bw600_cc_wizard = None
