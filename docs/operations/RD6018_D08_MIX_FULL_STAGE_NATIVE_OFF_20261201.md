# D08 flooded MIX: existing MAIN -> MIX -> delta hold -> SAFE_WAIT -> Native physical OFF

Date: 2026-12-01; source base `4928ebf1`; no live node104/ESP/RD6018 or BW600 changes.

## Production integration

The existing read-bound `MixObjective` already validates the current typed battery service review (manufacturer/chemistry/battery, reviewed purpose MIXING and independent flooded-electrolyte and physical-domain evidence) and the existing `decide_main_transition` admits MIX only for Ca/Ca/EFB Recovery/Conditioning. The actual `run_charge_session_tick` now has a full source-to-stage integration test that passes two consecutive, same-producer fresh Native cohorts with documented Iset headroom and 3-hour qualified MAIN tail; proves production `MAIN -> MIX`, unmodified native delta signal `START_FINISH_HOLD`, and finite sticky hold `COMPLETE_TO_SAFE_WAIT`. Purpose EQUALIZATION or FINISH and superseded/wrong service reviews cannot be treated as MIXING. There is NO inferred electrolyte mixing from charging signals.

## Correct physical completion boundary

Previous `runtime.charge.runtime.final_safe_wait_entry.apply_mix_completion_to_safe_wait` persisted the logical SAFE_WAIT transition and returned an unqualified `turn_off` action; the ordinary `ExecutionPort.execute_controller_actions` route used a boolean Output OFF ACK/readback, and the dispatcher could report a successful finish without fresh post-command Native R18 physical proof.

Now the existing MIX completion effect attaches `mix_final_off_proof_required=True` to exactly the existing SAFE_WAIT `turn_off` intent. The SAME production `ExecutionPort.execute_controller_actions`, not a new output writer, requires the existing `request_verified_off_evidence()` to observe a NEW valid ESP Native R18=OFF after physical OFF command. It denies mixed SET/ON/verified enable/P09/P11 or spoofed terminal event, requests guarded emergency OFF, and latches existing recovery quarantine on unverified OFF. The SAME `application.controller_action_execution.execute_controller_action_batch` logs `MIX_FINAL_SAFE_WAIT_OFF_CONFIRMED` only when the verified Physical Output OFF receipt is present, including its observed response duration (empirical only). All real electrical outcomes/electrolyte uniformity remain independently unestablished. MAIN NORMAL and P11 use their own unchanged strict OFF paths; ordinary OFF unaffected.

## Acceptance

`tests/test_d08_mix_objective_binding.py`: ephemeral actual SQLite source service review with MIXING/EQUALIZATION/FINISH purpose, actual charge controller stage owner, two fresh ordered Native cohorts, positive MAIN->MIX->delta-hold->SAFE_WAIT route, non-MIX purposes stop instead of numerical HV. `tests/test_d08_mix_final_safe_wait_off.py`: real application action dispatcher + `ExecutionPort` + VirtualESP/R18 FC06, post-command Native successful OFF, missing callback or spoofed event quarantines, five mixed energizing variants cannot set parameters or ON. `tests/test_d123_p3_final_safe_wait_entry_effect.py` distinguishes actual MIX strict marker from normal MAIN->SAFE_WAIT. Broader charging/safety/NIR/recovery/virtual suites: **115 tests PASS, 51 subtests PASS**; `git diff --check` PASS.

## Readiness

Purpose/read-model: YES. Full existing production MAIN/MIX stage **software** call path: YES. Virtual physical terminal OFF: YES. Real MIX hazard/voltage/charge review admission and long-running physical witness: NOT ACCEPTED. Real node104/ESP hardware: NOT DEPLOYED. Only verified MIXING purpose is considered, not EQUALIZATION or separate manufacturer FINISH. Does not authorize a new HV recipe or add any optimizer. All numeric test facts synthetic.
