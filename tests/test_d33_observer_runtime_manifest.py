"""D33 accepted runtime file selection for the EXISTING observer service."""
import json
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[1]
PACKAGE=ROOT/"integrations"/"rd6018-wake-connector"


class D33RuntimeManifestTests(unittest.TestCase):
    def test_existing_service_manifest_includes_all_observer_runtime_modules(self):
        manifest=json.loads((PACKAGE/"observer-runtime-manifest.json").read_text(
            encoding="utf-8"))
        self.assertEqual(manifest["component"],"rd6018-wake-observer")
        self.assertEqual(manifest["owner"],"existing rd6018-wake-observer.service")
        self.assertFalse(manifest["deployment_allowed"])
        selected=manifest["runtime_files"]
        self.assertEqual(len(selected),len(set(selected)))
        self.assertTrue({"observer.py","connector.py","incremental_history.py",
                         "history_query.py","rd_history.py","d063_history.py",
                         "bw600_observation.py","research_events.py"}.issubset(selected))
        for name in selected:
            self.assertEqual(Path(name).name,name)
            self.assertTrue(name.endswith(".py") and not name.startswith("test_"))
            self.assertTrue((PACKAGE/name).is_file(),name)
        self.assertTrue((PACKAGE/manifest["service_unit_source"]).is_file())
        self.assertTrue((PACKAGE/manifest["config_example"]).is_file())


if __name__ == "__main__":
    unittest.main()
