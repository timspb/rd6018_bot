"""D34 immutable actual parameters using existing Native/D18/FINISH owners."""
from __future__ import annotations

from dataclasses import asdict,replace
import tempfile
from pathlib import Path
import unittest

from runtime.charge.programs.recipe_library import RecipeLibrary
from runtime.charge.programs.native_recipe_draft_library import NativeRecipeDraftLibrary
from runtime.charge.programs.research_program_library import ResearchProgramLibrary
from runtime.charge.programs.research_program_schema import (
    pin_program_dependencies,validate_research_program,
)
from runtime.charge.programs.research_method_bindings import (
    deserialize_reviewed_d18,
)
from application.research_program_sequence import bind_research_sequence
from tests.test_d34_composite_research import spec
from tests.test_d18_discharge_offline import program as discharge_program
from runtime.discharge.program import DischargeProgram
from runtime.charge.strategy.manufacturer_finish_program import FinishProgram


def synthetic():
    return {
        "source_reference":"method:synthetic:manufacturer",
        "voltage_setpoint_v":14.4,"current_setpoint_a":1.5,
        "voltage_upper_v":14.6,"current_upper_a":2.,
        "battery_temp_upper_c":40.,"max_wall_s":800.,
        "max_possible_on_s":700.,"max_charge_ah":1.,
        "max_charge_wh":15.,"endpoint_current_upper_a":.5,
        "endpoint_hold_s":30.,"endpoint_voltage_lower_v":13.6,
    }


class MethodProfileBindings(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root=Path(temp.name)/"user_recipes"
        root.mkdir()
        self.steps=RecipeLibrary(root,max_voltage_v=17.5,max_current_a=12.)
        self.native=NativeRecipeDraftLibrary(root.parent/"native_recipe_drafts")
        self.lib=ResearchProgramLibrary(self.steps,self.native)
        self.steps.save({"id":"nir_charge","version":1,"steps":[
            {"action":"set","params":{"voltage_v":14.4,"current_a":1.5},
             "until":{"after_seconds":3}},
            {"action":"off","params":{},"until":{"after_seconds":1}}]})
        self.native.save("nir_native",1,
                         {"schema":1,"base_recipe_id":"native_efb_normal",
                          "execution_kind":"native_authority","overrides":{}})

    def test_composite_v1_v2_pin_NIR_numerical_methods_without_source_edits(self):
        d18=replace(discharge_program(DischargeProgram.PARTIAL),
                    battery_id="synthetic:lab",
                    method_reference="D18:test-review")
        d18_doc={**asdict(d18),"mode":d18.mode.value,
                 "regulation":d18.regulation.value}
        selected=spec()
        selected["stages"][3]["method_profile"]={"kind":"d18","document":d18_doc}
        selected["stages"][5]["operation"]="finish"
        selected["stages"][5].pop("recipe")
        selected["stages"][5]["method_reference"]="method:synthetic:manufacturer"
        selected["stages"][5]["method_profile"]={
            "kind":"finish","document":synthetic()}
        selected["stages"].append({
            "id":"disposition","operation":"disposition",
            "limits":{"max_s":60}})
        first=self.lib.save(selected)
        self.assertEqual(first["bindings"]["load"]["kind"],"d18")
        self.assertEqual(first["bindings"]["finish"]["kind"],"finish")
        self.assertEqual(first["bindings"]["load"]["document"]["mode"],"PARTIAL")
        self.assertEqual(deserialize_reviewed_d18(
            first["bindings"]["load"]["document"]),d18)
        plan=bind_research_sequence(first,reviewed_discharge_profiles={})
        self.assertEqual(plan.steps[3].program,d18)
        self.assertEqual(self.lib.load(first["id"],1),first)
        second=spec(2)
        second["stages"][3]["method_profile"]={"kind":"d18","document":d18_doc}
        second["stages"][5]["operation"]="finish"
        second["stages"][5].pop("recipe")
        second["stages"][5]["method_reference"]="method:synthetic:manufacturer"
        shifted={**synthetic(),"endpoint_current_upper_a":.45}
        second["stages"][5]["method_profile"]={"kind":"finish","document":shifted}
        second["stages"].append({
            "id":"disposition","operation":"disposition",
            "limits":{"max_s":60}})
        saved=self.lib.save(second)
        self.assertEqual(self.lib.load(saved["id"],2),saved)
        self.assertEqual(self.lib.load(first["id"],1)["bindings"]["finish"]["document"],
                         synthetic())
        self.assertNotEqual(first["bindings"]["finish"],saved["bindings"]["finish"])

    def test_nir_native_override_method_versions_are_pinned_to_existing_algorithm(self):
        profile=spec()
        profile["stages"][5]["operation"]="main"
        profile["stages"][5].pop("recipe")
        profile["stages"][5]["method_reference"]="research:main:efb"
        profile["stages"][5]["method_profile"]={
            "kind":"native","document":{"name":"nir_native","version":1}}
        pinned=pin_program_dependencies(profile,self.steps,self.native)
        self.assertEqual(pinned["bindings"]["finish"]["source_recipe"],
                         "native_efb_normal")
        self.assertEqual(pinned["bindings"]["finish"]["version"],1)
        self.assertFalse(pinned["bindings"]["finish"].get("physical_start_authorized",False))

    def test_invalid_load_or_finish_method_cannot_publish(self):
        profile=spec()
        d18=replace(discharge_program(DischargeProgram.CAPACITY),
                    battery_id="synthetic:lab",
                    method_reference="D18:test-review")
        doc={**asdict(d18),"mode":d18.mode.value,
             "regulation":d18.regulation.value}
        profile["stages"][3]["method_profile"]={"kind":"d18","document":doc}
        with self.assertRaises(ValueError):
            pin_program_dependencies(profile,self.steps,self.native)
        profile=spec()
        profile["stages"][3]["method_profile"]={"kind":"finish","document":synthetic()}
        with self.assertRaises(ValueError):
            pin_program_dependencies(profile,self.steps,self.native)
        profile=spec()
        profile["stages"][5]["operation"]="finish"
        profile["stages"][5].pop("recipe")
        profile["stages"][5]["method_reference"]="method:synthetic:manufacturer"
        profile["stages"][5]["method_profile"]={"kind":"finish",
            "document":{**synthetic(),"endpoint_hold_s":1000}}
        with self.assertRaises(ValueError):
            pin_program_dependencies(profile,self.steps,self.native)


if __name__=="__main__":
    unittest.main()
