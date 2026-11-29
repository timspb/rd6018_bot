"""Optional operator assessment UI plugin.

Only registers diagnostic commands. The core pre-START service decision,
independent Safety and existing execution owner are not optional.
"""
from __future__ import annotations

from typing import Any


def install(app: Any) -> None:
    from runtime.ui.telegram.initial_service_assessment_route import install_initial_service_assessment_route
    from runtime.ui.telegram.functional_pair_route import install_functional_pair_route
    install_initial_service_assessment_route(app)
    install_functional_pair_route(app)
