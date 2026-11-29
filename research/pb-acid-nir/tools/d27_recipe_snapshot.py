"""Build temporary source snapshot and test small candidate hooks.
Never edit RD checkout, never publish recipe, never execute device command.
This is not a production patch/merge or alternate application.
"""
import argparse, os, subprocess, sys, tempfile, zipfile
from pathlib import Path
BASELINE="2c57a5d183c17ea6acf71ecf1daed1ab54ccd76b"
HERE=Path(__file__).resolve().parent

def change(path,old,new):
    s=path.read_text(encoding="utf-8")
    assert s.count(old)==1,(path,old)
    path.write_text(s.replace(old,new),encoding="utf-8")

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("repo",type=Path)
    parser.add_argument("--mixed-budget",action="store_true")
    parser.add_argument("--persisted-mixed",action="store_true")
    parser.add_argument("--service-scenarios",action="store_true")
    args=parser.parse_args()
    if args.service_scenarios: args.persisted_mixed=True
    if args.persisted_mixed:
        args.mixed_budget=True
    baseline="345035a2cc9ca046f8180603b87b0e9a07049293" if args.persisted_mixed else BASELINE
    with tempfile.TemporaryDirectory(prefix="rd-d27-") as folder:
        root=Path(folder); archive=root/"rd.zip"
        subprocess.run(["git","-C",str(args.repo),"archive","--format=zip","-o",str(archive),baseline],check=True,stdin=subprocess.DEVNULL)
        with zipfile.ZipFile(archive) as z:z.extractall(root)
        archive.unlink()
        base=root/"runtime/charge/programs"
        p=base/"recipe_schema.py"
        change(p,"max_voltage_v: float, max_current_a: float) -> Recipe:",
            "max_voltage_v: float, max_current_a: float, allow_load_draft: bool = False) -> Recipe:")
        change(p,"    normalized = []","    from d27_load_recipe_schema import LOAD_ACTIONS, LOAD_CONDITIONS, normalize_load, validate_load_step, inspect_mixed_steps\n    normalized = []")
        change(p,"        if action not in ACTIONS or not isinstance(params, Mapping):",
            "        if (action not in ACTIONS and not (allow_load_draft is True and action in LOAD_ACTIONS)) or not isinstance(params, Mapping):")
        change(p,'        elif action == "wait":',
            '        elif action in LOAD_ACTIONS:\n            clean_params = normalize_load(action, params, _number)\n        elif action == "wait":')
        change(p,'        if predicate != "after_seconds" and predicate not in CONDITIONS:',
            '        allowed_conditions = LOAD_CONDITIONS if action in LOAD_ACTIONS else CONDITIONS\n        if predicate != "after_seconds" and predicate not in allowed_conditions:')
        change(p,"        normalized.append(step)",
            "        if action in LOAD_ACTIONS: validate_load_step(step)\n        normalized.append(step)\n    errors = inspect_mixed_steps(normalized)\n    if errors: raise ValueError('; '.join(errors))")
        # Existing runner/engine/store unchanged; dispatcher recognizes new
        # pure proposals in this test snapshot only, no executor accepts them.
        change(base/"recipe_dispatch.py",'if operation not in {"set", "off", "wait"}:',
            'if operation not in {"set", "off", "wait", "load_cc", "load_cp", "load_cr"}:')
        # Add explicit production preflight rejection: existing application
        # and Studio cannot start even manually constructed draft Recipe.
        change(base/"recipe_preflight.py","    # WAIT must never unintentionally inherit an energized output.",
            '    if any(s["action"] not in {"set", "off", "wait"} for s in recipe.steps):\n        errors.append("load draft is not executable by charge-only session")\n    # WAIT must never unintentionally inherit an energized output.')
        if args.persisted_mixed:
            from d29_snapshot_hooks import apply
            apply(root,change)
        env=dict(os.environ)
        env["PYTHONPATH"]=str(HERE)+os.pathsep+str(root)
        env["PYTHONDONTWRITEBYTECODE"]="1"
        cmd=[sys.executable,"-m","pytest","-q","--basetemp",str(root/".pytest-d27-tmp"),str(HERE/"d27_load_recipe_test.py"),
             "tests/test_user_recipe_engine.py","tests/test_user_recipe_runner.py",
             "tests/test_user_recipe_dispatch.py","tests/test_user_recipe_runner_store.py",
             "tests/test_user_recipe_preflight.py","tests/test_recipe_studio_offline_import.py",
             "tests/test_user_recipe_execution_adapter.py","tests/test_user_recipe_session_lifecycle.py"]
        if args.mixed_budget:
            # Avoid unrelated installed tests package shadowing local namespace.
            (root/"tests"/"__init__.py").touch(exist_ok=True)
            cmd.extend([str(HERE/"d28_mixed_budget_test.py"),"tests/test_d08_recovery_budget_ledger.py","tests/test_d08_reviewed_budget_plan.py"])
        if args.persisted_mixed:
            cmd.extend([str(HERE/"d29_mixed_plan_test.py"),"tests/test_d08_recipe_budget_identity.py"])
        if args.service_scenarios:
            cmd.extend([str(HERE/"d31_service_scenarios.py"),str(HERE/"d30_analytics_test.py"),str(HERE/"d30_2_pulse_test.py"),str(HERE/"d26_paired_dryrun.py")])
        subprocess.run(cmd,cwd=root,env=env,stdin=subprocess.DEVNULL,check=True)
        print("D27_SNAPSHOT_PASS",baseline,flush=True)
if __name__=="__main__":main()
