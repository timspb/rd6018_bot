"""PR00 characterization: RuntimeApp namespace contract.

This test freezes WHICH production modules write WHICH attributes onto the
application namespace object (the current "module-as-app" surface: ``app.X = ...``).

It exists so that any hidden ownership change (a new attribute written from a new
location, or an attribute silently moving owner) fails loudly during the runtime
ownership extraction migration. Updating the golden inventory is an explicit,
reviewed architecture decision.

READ-ONLY characterization: no production module is imported or modified; the
inventory is derived by parsing source with ``ast``.
"""

from __future__ import annotations

import ast
import os
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

# Directories that are not part of the production runtime module graph.
SKIP_DIRS = {
    ".git",
    ".recipe-studio-local",  # archived candidate clones, not production sources
    ".worktrees",
    ".venv",
    ".runtime",  # candidate-local Windows interpreter overlay, not production source
    "tests",
    "esphome",
    "docs",
    "assets",
    "tools",
    "__pycache__",
    ".pytest_cache",
}

# Frozen inventory: every app.<attr> written anywhere in production modules.
APP_ATTRS_WRITTEN = frozenset(
    {
        "_battery_add_route_installed",
        # Optional modules are read-only UI/device adapters; each has exactly
        # one named installer and never owns charge/physical execution.
        "_functional_pair_route_installed",
        "_initial_service_assessment_route_installed",
        "_service_program_route_installed",  # service goal UI, no actuator
        "_p11_review_route_installed",  # already existing P11 operator review
        "bw600_candidate_reader",
        "handle_battery_add_input",
        "_build_and_send_dashboard",
        "_build_charge_modes_keyboard",
        "_build_dashboard_keyboard",
        "_charge_modes_text",
        "_charge_notify",
        "_compact_dashboard_caption",
        "_format_stage_progress_line",
        "_hands_off_background_isolation_installed",
        "_hard_stop_charge",
        "_has_manual_off_condition",
        "_mix_action_eligibility_installed",
        "_operator_destructive_guard",
        "_operator_graph_dashboard_installed",
        "_render_graph_workspace",
        "_render_operator_panel",
        "_graph_cache_keys",
        "_recipe_buttons_installed",
        "_recipe_catalog_commands_installed",
        "_recovery_quarantine_journal_configured",
        "_recovery_clearance_service_installed",
        "_recovery_clearance_route_installed",
        "_refresh_graph_message",
        "_restore_dashboard_to_bottom",
        "_retire_graph_workspace_for_user",
        "_operator_hmi_installed",
        "_operator_home_handler",
        "_operator_managed_stop_confirmations",
        "_operator_managed_stop_installed",
        "_operator_navigation_recovery_installed",
        "_operator_output_truth_installed",
        "_operator_pause_active",
        "_optional_modules",  # B1040 app-scoped composition read model
        "_rd_autonomous_final_hmi_installed",
        "_rd_ownership_recovery_installed",
        "_refresh_operator_panel",
        "_selected_program_for_user",
        "_send_notify_safe",
        "_batteries_handler",
        "_battery_add_handler",
        "_manual_choose_handler",
        "_manual_interrupted_handler",
        "_select_quick_profile",
        "_managed_charge_monitor_guard_installed",
        "_manual_context_ui_installed",
        "_manual_text_middleware",
        "_v3_charge_profile_handler",
        "_v3_charge_program_handler",
        "_v3_charge_program_installed",
        "_v3_custom_cancel_handler",
        "_v3_custom_cancel_installed",
        "_v3_home_command_handler",
        "_v3_home_command_installed",
        "_v3_modes_command_handler",
        "_v3_off_command_handler",
        "_v3_off_conditions_handler",
        "_v3_off_conditions_installed",
        "_v3_off_preset_handler",
        "_v3_analysis_handler",
        "_v3_analysis_screen_installed",
        "_v3_home_handler",
        "_v3_home_navigation_installed",
        "_v3_help_handler",
        "_v3_help_screen_installed",
        "_v3_stats_handler",
        "_v3_stats_screen_installed",
        "_v3_journal_handler",
        "_v3_journal_screen_installed",
        "_v3_entities_handler",
        "_v3_entities_screen_installed",
        "_v3_operator_details_handler",
        "_v3_operator_details_installed",
        "_v3_service_details_handler",
        "_v3_service_details_installed",
        "_v3_production_start_route",
        "charge_controller",
        "chat_graph_dashboard",
        "charge_monitor",
        "controlled_diagnostic_probe",
        "diagnostic_action_journal",
        "edge_safety_lease",
        "handle_ah_input",
        "handle_dialog_mode",
        "last_charge_alert_at",
        "last_chat_id",
        "last_checkpoint_time",
        "last_idle_alert_at",
        "last_user_id",
        "log_event",
        "manual_session_manager",
        "manual_ui_route",
        "operator_interface",
        "physical_main_smoke",
        "physical_test_control",
        "physical_test_control_d062",
        "physical_test_control_d062_delta",
        "physical_test_control_diagnostic",
        "physical_test_control_pb_mode",
        "physical_test_control_programmed_readback",
        "physical_test_control_source_faults",
        "rd_autonomous_mode",
        "rd_control_mode_manager",
        "rd_live_mix_observer",
        "rd_managed_live_adoption",
        "rd_managed_mix_adoption",
        "_user_recipe_catalog",
        "recovery_quarantine_journal",
        "operator_recovery_clearance",
        "rd_startup_authority_gate",
        "session_recovery_guard",
        "runtime_safety_guard",
        "terminal_panel_manager",
        "user_graph_dashboard",
        "zero_current_since",
    }
)

# Frozen inventory: attributes written from inside an install*() function.
INSTALL_ATTRS_WRITTEN = frozenset(
    {
        "_battery_add_route_installed",
        # Optional modules are read-only UI/device adapters; each has exactly
        # one named installer and never owns charge/physical execution.
        "_functional_pair_route_installed",
        "_initial_service_assessment_route_installed",
        "_service_program_route_installed",  # service goal UI, no actuator
        "_p11_review_route_installed",  # already existing P11 operator review
        "bw600_candidate_reader",
        "handle_battery_add_input",
        "_build_and_send_dashboard",
        "_restore_dashboard_to_bottom",
        "_build_charge_modes_keyboard",
        "_build_dashboard_keyboard",
        "_charge_modes_text",
        "_charge_notify",
        "_compact_dashboard_caption",
        "_format_stage_progress_line",
        "_hands_off_background_isolation_installed",
        "_hard_stop_charge",
        "_has_manual_off_condition",
        "_mix_action_eligibility_installed",
        "_operator_destructive_guard",
        "_operator_graph_dashboard_installed",
        "_render_graph_workspace",
        "_render_operator_panel",
        "_graph_cache_keys",
        "_recipe_buttons_installed",
        "_recipe_catalog_commands_installed",
        "_recovery_quarantine_journal_configured",
        "_recovery_clearance_service_installed",
        "_recovery_clearance_route_installed",
        "operator_recovery_clearance",
        "_refresh_graph_message",
        "_retire_graph_workspace_for_user",
        "_operator_hmi_installed",
        "_operator_home_handler",
        "_operator_managed_stop_confirmations",
        "_operator_managed_stop_installed",
        "_operator_navigation_recovery_installed",
        "_operator_output_truth_installed",
        "_operator_pause_active",
        "_rd_autonomous_final_hmi_installed",
        "_rd_ownership_recovery_installed",
        "_refresh_operator_panel",
        "_selected_program_for_user",
        "_send_notify_safe",
        "_batteries_handler",
        "_battery_add_handler",
        "_manual_choose_handler",
        "_manual_interrupted_handler",
        "_select_quick_profile",
        "_manual_context_ui_installed",
        "_manual_text_middleware",
        "_v3_charge_profile_handler",
        "_v3_charge_program_handler",
        "_v3_charge_program_installed",
        "_v3_custom_cancel_handler",
        "_v3_custom_cancel_installed",
        "_v3_home_command_handler",
        "_v3_home_command_installed",
        "_v3_modes_command_handler",
        "_v3_off_command_handler",
        "_v3_off_conditions_handler",
        "_v3_off_conditions_installed",
        "_v3_off_preset_handler",
        "_v3_analysis_handler",
        "_v3_analysis_screen_installed",
        "_v3_home_handler",
        "_v3_home_navigation_installed",
        "_v3_help_handler",
        "_v3_help_screen_installed",
        "_v3_stats_handler",
        "_v3_stats_screen_installed",
        "_v3_journal_handler",
        "_v3_journal_screen_installed",
        "_v3_entities_handler",
        "_v3_entities_screen_installed",
        "_v3_operator_details_handler",
        "_v3_operator_details_installed",
        "_v3_service_details_handler",
        "_v3_service_details_installed",
        "_v3_production_start_route",
        "charge_controller",
        "chat_graph_dashboard",
        "controlled_diagnostic_probe",
        "diagnostic_action_journal",
        "handle_ah_input",
        "handle_dialog_mode",
        "log_event",
        "manual_session_manager",
        "manual_ui_route",
        "physical_main_smoke",
        "physical_test_control",
        "physical_test_control_d062",
        "physical_test_control_d062_delta",
        "physical_test_control_diagnostic",
        "physical_test_control_pb_mode",
        "physical_test_control_programmed_readback",
        "physical_test_control_source_faults",
        "rd_autonomous_mode",
        "rd_control_mode_manager",
        "rd_live_mix_observer",
        "rd_managed_live_adoption",
        "rd_managed_mix_adoption",
        "recovery_quarantine_journal",
        "rd_startup_authority_gate",
        "session_recovery_guard",
        "runtime_safety_guard",
        "terminal_panel_manager",
        "user_graph_dashboard",
    }
)

# Frozen ownership of critical runtime components: attribute -> writing modules.
CRITICAL_OWNERSHIP = {
    # D08/BW optional integration markers are single-writer composition
    # surfaces; this characterization forbids accidental second ownership.
    "_functional_pair_route_installed": {"runtime/ui/telegram/functional_pair_route.py"},
    "_initial_service_assessment_route_installed": {"runtime/ui/telegram/initial_service_assessment_route.py"},
    "bw600_candidate_reader": {"integrations/bw600/module.py"},
    "charge_controller": {"production_bootstrap.py"},
    "manual_session_manager": {"production_bootstrap.py"},
    "charge_monitor": {"production_bootstrap.py"},
    "runtime_safety_guard": {
        "runtime/safety/runtime_guard.py",
        "runtime/safety/strict_guard.py",
        "runtime/safety/managed_guard.py",
    },
    "edge_safety_lease": {"runtime/safety/strict_guard.py"},
    "rd_control_mode_manager": {"rd_control_mode.py"},
    "rd_startup_authority_gate": {"rd_startup_authority.py"},
    "rd_autonomous_mode": {"rd_autonomous_mode.py"},
    "rd_managed_live_adoption": {"rd_managed_adoption.py"},
    "rd_managed_mix_adoption": {"rd_managed_mix_adoption.py"},
    "rd_live_mix_observer": {"rd_live_adoption.py"},
    "diagnostic_action_journal": {"diagnostic_persistence.py"},
    "controlled_diagnostic_probe": {"diagnostic_persistence.py"},
    "terminal_panel_manager": {"telegram_panel.py"},
    "physical_test_control": {"physical_test_control.py"},
    "_send_notify_safe": {"telegram_panel.py"},
    "_build_dashboard_keyboard": {
        "operator_hmi.py",
        "rd_control_mode.py",
        "rd_hands_off_release.py",
        "rd_live_adoption.py",
        "production_bootstrap.py",
        "production_bot_ui.py",
    },
}


def _iter_production_files():
    # Prune excluded trees BEFORE descent. Path.rglob enumerates the whole
    # Python virtualenv and abandoned worktrees before the old post-filter,
    # which is not bounded and may exhaust memory.
    for directory, subdirs, files in os.walk(REPO_ROOT):
        subdirs[:] = sorted(name for name in subdirs if name not in SKIP_DIRS)
        for name in sorted(files):
            if name.endswith(".py"):
                path = Path(directory) / name
                yield path.relative_to(REPO_ROOT).as_posix(), path


class _NamespaceWriterVisitor(ast.NodeVisitor):
    """Collect ``app.<attr> = ...`` writes and their enclosing function/module."""

    def __init__(self, module: str):
        self.module = module
        self.func_name = "<module>"
        self.writes = []  # (attr, module, func_name)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._visit_function(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._visit_function(node)

    def _visit_function(self, node) -> None:
        previous = self.func_name
        self.func_name = node.name
        self.generic_visit(node)
        self.func_name = previous

    def visit_Assign(self, node: ast.Assign) -> None:
        for target in node.targets:
            if (
                isinstance(target, ast.Attribute)
                and isinstance(target.value, ast.Name)
                and target.value.id == "app"
            ):
                self.writes.append((target.attr, self.module, self.func_name))
        self.generic_visit(node)


def scan_namespace_writes():
    """Return (all_app_attrs, install_written_attrs, ownership_map)."""
    app_attrs = set()
    install_attrs = set()
    ownership: dict[str, set[str]] = {}

    for module, path in _iter_production_files():
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except SyntaxError:
            continue
        visitor = _NamespaceWriterVisitor(module)
        visitor.visit(tree)
        for attr, owner_module, func_name in visitor.writes:
            app_attrs.add(attr)
            ownership.setdefault(attr, set()).add(owner_module)
            if func_name.startswith("install"):
                install_attrs.add(attr)

    return app_attrs, install_attrs, ownership


class RuntimeAppNamespaceContractTests(unittest.TestCase):
    def test_archived_candidate_clones_are_not_production_owners(self):
        paths = [module for module, _ in _iter_production_files()]
        self.assertTrue(paths)
        self.assertFalse(any(module.startswith(".recipe-studio-local/") for module in paths))

    def test_app_namespace_attribute_set_is_frozen(self):
        actual, _, _ = scan_namespace_writes()
        self.assertEqual(
            sorted(actual),
            sorted(APP_ATTRS_WRITTEN),
            "The set of app.<attr> namespace writes changed. This is an explicit "
            "runtime-ownership change: update APP_ATTRS_WRITTEN deliberately.",
        )

    def test_installer_written_attribute_set_is_frozen(self):
        _, actual_install, _ = scan_namespace_writes()
        self.assertEqual(
            sorted(actual_install),
            sorted(INSTALL_ATTRS_WRITTEN),
            "The set of attributes written from inside install*() changed. "
            "Update INSTALL_ATTRS_WRITTEN deliberately.",
        )

    def test_critical_component_ownership_is_frozen(self):
        _, _, ownership = scan_namespace_writes()
        for attr, expected_owners in CRITICAL_OWNERSHIP.items():
            with self.subTest(attr=attr):
                self.assertIn(
                    attr, ownership, f"app.{attr} is no longer written anywhere"
                )
                self.assertEqual(
                    ownership[attr],
                    set(expected_owners),
                    f"Ownership of app.{attr} changed: expected "
                    f"{sorted(expected_owners)}, got "
                    f"{sorted(ownership.get(attr, set()))}",
                )


if __name__ == "__main__":
    unittest.main()
