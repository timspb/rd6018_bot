"""Actual PC browser editor JS produces the same canonical timed cycles as Telegram.

Node executes checked-in HTML inline script with a DOM shim; there is no
additional recipe DSL, network, device or synthetic backend replacement.
"""
from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import unittest

from runtime.charge.programs.recipe_schema import parse_recipe
from runtime.charge.programs.recipe_preflight import inspect_recipe


HTML = Path(__file__).resolve().parents[1] / "tools" / "recipe_visual_editor_prototype.html"

NODE = r"""
const fs=require("fs"),vm=require("vm");
const html=fs.readFileSync(process.argv[1],"utf8");
const match=html.match(/<script>\s*([\s\S]*?)<\/script>/);
if(!match)throw Error("inline recipe editor script missing");
const input=JSON.parse(process.argv[2]);
const map=Object.create(null);
function elem(id) {
  if(!map[id])map[id]={
    value:"",textContent:"",innerHTML:"",dataset:{},checked:false,
    listeners:{},files:[],disabled:false,
    addEventListener(name,fn){this.listeners[name]=fn;},
    click(){},
  };
  return map[id];
}
const defaults={
  name:"test",recipeId:"pc_cycle",version:"1",repeats:"0",chem:"EFB",
  cap:"72",ceilingV:"15.5",ceilingI:"7.2",
};
for(const [id,value] of Object.entries(defaults))elem(id).value=value;
const document={
  querySelector(id){if(!id.startsWith("#"))throw Error("selector");return elem(id.slice(1));},
  getElementById(id){return elem(id);},
  createElement(id){return elem(id);},
};
const window={RD6018StudioSave:{submit(){throw Error("no HTTP in pure editor test");}}};
const ctx={document,window,URL,Blob,setTimeout};
vm.runInNewContext(match[1],ctx,{timeout:1500});
for(const [id,value] of Object.entries(input))elem(id).value=value;
const before=JSON.stringify(ctx.model());
elem("cycleBuild").listeners.click();
let result={status:elem("cycleBuilderStatus").textContent,
            beforeUnchanged:before===JSON.stringify(ctx.model())};
try{
 const recipe=ctx.canonicalFromVisual(ctx.model(),elem("recipeId").value,
     Number(elem("version").value),Number(elem("ceilingV").value),
     Number(elem("ceilingI").value));
 result.recipe=recipe;
}catch(err){result.error=String(err.message);}
process.stdout.write(JSON.stringify(result));
"""


def run_editor(inputs: dict) -> dict:
    process = subprocess.run(
        ["node", "-e", NODE, str(HTML), json.dumps(inputs)],
        capture_output=True, text=True, encoding="utf-8", check=True, timeout=12,
    )
    return json.loads(process.stdout)


@unittest.skipUnless(shutil.which("node"), "Node unavailable")
class RecipeStudioPCCycleTests(unittest.TestCase):
    def test_operator_fields_expand_into_exact_canonical_three_step_cycles(self):
        output = run_editor({
            "cycleVoltage": "14.2", "cycleCurrent": "1.1",
            "cycleOnMinutes": "0.1", "cycleRestMinutes": "0.2",
            "cycleCount": "2",
        })
        self.assertIn("2 canonical", output["status"])
        recipe = parse_recipe(output["recipe"], max_voltage_v=15.5,
                              max_current_a=7.2)
        self.assertTrue(inspect_recipe(recipe).admissible_structure)
        self.assertEqual([x["action"] for x in recipe.steps],
                         ["set", "off", "wait", "set", "off", "wait"])
        self.assertEqual(recipe.steps[0]["params"],
                         {"voltage_v": 14.2, "current_a": 1.1})
        self.assertEqual(recipe.steps[0]["until"], {"after_seconds": 6})
        self.assertEqual(recipe.steps[2]["until"], {"after_seconds": 12})
        self.assertEqual(len(recipe.steps), 6)

    def test_invalid_operator_input_does_not_replace_existing_stages(self):
        for inputs in (
            {"cycleVoltage": "", "cycleCurrent": "1.1",
             "cycleOnMinutes": "1", "cycleRestMinutes": "1", "cycleCount": "2"},
            {"cycleVoltage": "99", "cycleCurrent": "1.1",
             "cycleOnMinutes": "1", "cycleRestMinutes": "1", "cycleCount": "2"},
            {"cycleVoltage": "14.2", "cycleCurrent": "1.1",
             "cycleOnMinutes": "1", "cycleRestMinutes": "1", "cycleCount": "21"},
            {"cycleVoltage": "14.2", "cycleCurrent": "1.1",
             "cycleOnMinutes": "1", "cycleRestMinutes": "1", "cycleCount": "2.5"},
            {"cycleVoltage": "14.2", "cycleCurrent": "1.1",
             "cycleOnMinutes": "10080", "cycleRestMinutes": "1", "cycleCount": "2"},
        ):
            with self.subTest(inputs=inputs):
                output = run_editor(inputs)
                self.assertIn("Cycle not created", output["status"])
                self.assertTrue(output["beforeUnchanged"])
                self.assertIn("error", output)


if __name__ == "__main__":
    unittest.main()
