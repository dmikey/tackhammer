# Clean repair context on the M1

Three previously failing development cases passed the local Lite harness. Each was sealed and graded individually. This experiment used known issues to design source analysis rules, so these results measure development progress. There was no full run or independent benchmark estimate.

| Case | First improved attempt | Final result | Existing checks preserved |
|---|---|---|---:|
| Pylint 5859 | Passed | Matched punctuation tags while rejecting longer words | 10 |
| Sphinx 10325 | Passed | Used a neighboring set parser and updated scalar comparisons | 5 |
| SymPy 13437 | Failed | Supported the scalar limit and checked the numeric domain | 15 |

The original path with the prior adapter generated zero proposals. The new fallback searches the checkout using identifiers, syntax, matching contracts in sibling code and the saved Impulse ranker. It excludes the rejected line and numeric ranking score from repair advice. A single viable candidate can proceed unless the model abstains. Multiple candidates require a unique match to its chosen strategy. In these cases there was only one candidate each. The old and new adapters produced identical final diffs. Only one copy of each identical diff needed grading.

The SymPy result required two human-guided iterations after inspecting evaluation errors for additional arguments and invalid indices. Both failures are retained in new17 and retry17. The final patch is in domain17. No benchmark tests, IDs or reference patches were used for LoRA training. The source rules were designed with these issue descriptions in view.

## Training and verification

Astra Medium provided 60 synthetic training examples, 10 development examples and 20 separate checks. All runs started from the same previous Qwen3 0.6B dispatch weights, with batches of four and unchanged base weights. The first run used 260 compact examples, the second 200 mixed-format examples the third 100 causal and rehearsal examples, and the fourth 40 examples with a reduced learning rate. Impulse returned HTTP 503 during the service update. No new hosted training ran.

The original 230 reports are a repeated development suite. The 20 new examples are reported separately. Compact inputs remove the previous attempt, which can include useful human observations as well as irrelevant code. The old full-report baseline comes from the previous verified comparison. The diagnostic scores measure strategy classification. They do not measure solved repositories.

The regression suite passed 108 tests. Run verify.py with Python to validate the local batch seals, adapter hashes, original failures and matched patch evidence. No production model was changed.

The fifth run balanced 80 reports across four training sources and five strategies. Results below use identical example order and expected labels for every run.

| Adapter | Context | Development /230 | Separate /20 |
|---|---|---:|---:|
| Previous | Full | 186 | 12 |
| Previous | Compact | 173 | 12 |
| Clean | Full | 158 | 13 |
| Clean | Compact | 163 | 13 |
| Mixed | Full | 180 | 13 |
| Mixed | Compact | 176 | 13 |
| Causal | Full | 179 | 12 |
| Low rate | Full | 186 | 12 |
| Balanced | Full | 176 | 12 |

The mixed adapter gained three cases on compact reports. The best full-context challenger tied the previous adapter. Two operator-based routing variants scored 185/230 and a word and character similarity selector scored 186/230 in cached prediction replay. A majority vote over previous, mixed and causal predictions tied at 186. These exploratory policies were evaluated after looking at development outcomes. The previous adapter remains the default.

For the three actual repairs, the same tokenizer and chat template counted 286 tokens in reconstructed reports using the earlier format and 155 with the shorter format. This comparison covers only strategy prompts. No end-to-end throughput gain is established. The experimental dispatch option also replayed the previous Astropy case and produced the identical previously verified patch.
