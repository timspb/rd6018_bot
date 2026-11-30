import ast
import unittest
from dataclasses import FrozenInstanceError
from pathlib import Path

from charge_controller import ManagedChargeController
from production_controller import (
    configure_production_charge_host,
    create_production_charge_host,
)
from runtime.charge.host_configuration import PRODUCTION_CHARGE_HOST_CONFIGURATION

ROOT = Path(__file__).resolve().parents[1]


class Sprint55CArchitectureTests(unittest.TestCase):
    def test_no_production_controller_classes_or_active_subclasses_remain(self):
        self.assertFalse((ROOT / "auto_strategy.py").exists())
        self.assertFalse((ROOT / "diagnostic_controller.py").exists())
        for relative in ("production_controller.py",):
            tree = ast.parse((ROOT / relative).read_text(encoding='utf-8'))
            self.assertFalse(any(isinstance(node, ast.ClassDef) for node in tree.body), relative)
        forbidden_writers = {
            "safe_enable_output", "turn_on", "turn_off", "set_voltage", "set_current",
            "set_ovp", "set_ocp", "execute_controller_actions",
        }
        for relative in ("production_controller.py", "runtime/production_runtime.py"):
            tree = ast.parse((ROOT / relative).read_text(encoding='utf-8'))
            calls = {
                node.func.attr for node in ast.walk(tree)
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            }
            self.assertTrue(forbidden_writers.isdisjoint(calls), relative)
        for path in (ROOT / "runtime").rglob("*.py"):
            tree = ast.parse(path.read_text(encoding='utf-8'))
            self.assertFalse(any(
                isinstance(node, ast.ClassDef) and any(
                    (isinstance(base, ast.Name) and base.id == "ManagedChargeController")
                    or (isinstance(base, ast.Attribute) and base.attr == "ManagedChargeController")
                    for base in node.bases
                ) for node in tree.body
            ), str(path))

    def test_runtime_constructs_exactly_one_canonical_host(self):
        tree = ast.parse((ROOT / "runtime/production_runtime.py").read_text(encoding='utf-8'))
        constructors = [node for node in ast.walk(tree) if isinstance(node, ast.Call)
                        and isinstance(node.func, ast.Name)
                        and node.func.id in {"ManagedChargeController", "create_production_charge_host"}]
        self.assertEqual(len(constructors), 1)
        self.assertEqual(constructors[0].func.id, "create_production_charge_host")
        runtime = (ROOT / "runtime/production_runtime.py").read_text(encoding='utf-8')
        self.assertIn("from production_controller import create_production_charge_host", runtime)

    def test_configuration_is_frozen_and_contains_no_runtime_state(self):
        self.assertEqual(PRODUCTION_CHARGE_HOST_CONFIGURATION.__dataclass_params__.frozen, True)
        for name in ("_current_stage", "session_id", "stage_start_time", "fsm", "session"):
            self.assertNotIn(name, PRODUCTION_CHARGE_HOST_CONFIGURATION.__dataclass_fields__)
        with self.assertRaises(FrozenInstanceError):
            PRODUCTION_CHARGE_HOST_CONFIGURATION.production_extensions_enabled = False

    def test_factory_and_bootstrap_preserve_one_canonical_host_identity(self):
        host = create_production_charge_host(None)
        self.assertIs(type(host), ManagedChargeController)
        self.assertIs(configure_production_charge_host(host), host)
        source = (ROOT / "production_bootstrap.py").read_text(encoding='utf-8')
        self.assertNotIn("isinstance(app.charge_controller, ProductionChargeController)", source)
        self.assertIn("configure_production_charge_host(app.charge_controller)", source)

    def test_restore_and_writer_owners_remain_single_and_ordered(self):
        source = (ROOT / "runtime/charge/session_continuation_restore.py").read_text(encoding='utf-8')
        persistence = (ROOT / "runtime/charge/persistence.py").read_text(encoding='utf-8')
        restore_owner = (ROOT / "runtime/charge/session_restore.py").read_text(encoding='utf-8')
        finalization = (ROOT / "runtime/charge/restore_finalization.py").read_text(encoding='utf-8')
        from runtime.charge import persistence as persistence_api, session_restore
        self.assertIn("from runtime.charge.session_restore import (", persistence)
        self.assertIs(persistence_api.restore_session, session_restore.restore_session)
        restore = restore_owner.split("def restore_session(", 1)[1]
        guard = restore.index("if GUARD_KEY in data:")
        extension = source.index("restore_production_session_state(")
        self.assertIn("return False", restore[guard:restore.index("saved_at =", guard)])
        self.assertGreater(extension, 0)
        controller = (ROOT / "charge_controller.py").read_text(encoding='utf-8')
        self.assertIn("RestoredSessionDocument.capture(document)", finalization)
        self.assertNotIn("_session_restore_document",
                         persistence + restore_owner + controller + source + finalization)
        self.assertNotIn("safe_enable_output(", source)
        self.assertNotIn("turn_on(", source)
        atomic = ast.parse((ROOT / "runtime/charge/session_atomic.py").read_text(encoding='utf-8'))
        self.assertEqual(sum(isinstance(node, ast.FunctionDef) and node.name == "atomic_session_write"
                             for node in ast.walk(atomic)), 1)
        for relative in ("application/production_session_extensions.py", "runtime/charge/host_configuration.py"):
            text = (ROOT / relative).read_text(encoding='utf-8')
            self.assertNotIn("safe_enable_output(", text)
            self.assertNotIn("turn_on(", text)


if __name__ == "__main__":
    unittest.main()
