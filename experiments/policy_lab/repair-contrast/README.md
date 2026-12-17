# Qwen3 repair experiment

The selected development candidate is in residual-0.125. No app defaults changed. The 230 examples include 40 boundary checks with eight observation variants across five contexts. These frequently examined suites were used for model selection. Scores do not estimate independent SWE-bench accuracy.

| Configuration | Main | Boundary | Separate |
|---|---:|---:|---:|
| Earlier LoRA with observation gate |197/230|40/40|12/20|
| Refreshed LoRA with observation gate |196/230|40/40|14/20|
| Equal blend of sibling LoRA tensors |198/230|40/40|13/20|
| Full 66-step rehearsal from blend |196/230|40/40|13/20|
| Blend with full new head adjustment |190/230|38/40|14/20|
| Blend with one eighth of the adjustment |198/230|40/40|14/20|

The Astra Medium teacher contributed 120 balanced synthetic reports across 12 scenarios. The two prior packages and selected candidate all scored 34/40 on four additional scenarios and 13/16 on the earlier observation probe. Each scenario repeats across multiple prompts. No SWE case identifiers, gold patches, or grading tests entered training. The selected adjustment strength was chosen after comparing the development suites, then rerun through clean_eval. All model calls were local. ImpulseAI contributed the existing pinned classifier from repair-evidence-next. Its hosted job lacked the metrics file required for certification. No new hosted training is claimed.

## Rebuild

Use the bundled MLX interpreter with workbench/swe, workbench, runtime and runtime/MCP on PYTHONPATH. Run build_contrast.py with the runtime, repair-evidence-next and an unused destination as arguments. This rebuilds from the two existing sibling checkpoints. The original and rebuilt candidate matched tensor for tensor on this host. Run clean_eval.py with the runtime, rebuilt candidate directory and compact. The optional separate train_focus.py --repair --counterfactuals experiment started from the equal blend and was rejected. The chosen package uses the synthetic reports to adjust the five decision logits, with no additional inference pass. The feature cache is unnecessary at runtime.

## SWE checks

Use feedback_batch.py repair with --source-retry, --size 1, the chosen adapter and the recovery offsets recorded by the final directories. After freezing predictions, run grade on the same directories. The optional SWE_PY37=1 profile supports older SymPy. SWE_NUMPY118=1 and SWE_PYTEST71=1 build old Astropy against Python 3.8 with NumPy 1.18.4 and pytest 7.1.3. Only use these pinned legacy dependencies in the isolated verification guest. No test edits, warning exemptions or score relaxations were made. Both fixes had previously passed target tests but failed full suites. Compare sealed patches before attributing gains to training.

Run contrast_report.py with this directory, residual-0.125 and the five final directory names to check candidate hashes and grade receipts. The source retry sends bounded implementation excerpts and the issue to the local 4B coding model after the structural pass stalls. Classification is advisory. Incomplete or ambiguous model output can still yield no patch.

The final five retries verified SymPy 14817 and Astropy 6938. Both patches matched prior submissions byte for byte. Django 11630 exceeded the edit bound, xarray 4248 referenced lines outside its selected excerpt and SymPy 14024 returned an incomplete proposal followed by SKIP. Combined with the earlier 13 verified cases this gives 15/18 cumulatively, without rerunning those 13. The local regression suite passed 120 tests.
