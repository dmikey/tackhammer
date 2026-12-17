# Local policy experiments

Use [the audit](AUDIT.md) for the nine policy areas and the limits of each experiment.
The saved Impulse trees were used locally. No hosted policy was fitted. The MLX LoRA
training below is a separate experiment. The [300-case run](../../workbench/swe/evidence/medium41.md)
was frozen before these adapters were trained.

## Composition

Five compatible rank-8 adapters use the same eight layers of the bundled Qwen3 0.6B 4-bit checkpoint.
Each trained for 64 steps on 128 generated one-line edits across eight operation families.
AdapterBank concatenates the low-rank factors, scaling the output factors by each adapter's weight.
The base weights remain untouched. Each domain was supplied by the test driver. These numbers do
not measure automatic routing. No shell or deployment command was executed.

| Arm | Variant exact /160 | New operation exact /10 | Python VM /34 | Active adapter MiB |
| --- | ---: | ---: | ---: | ---: |
| Base | 0 | 4 | 6 | 0 |
| Single | 113 | 2 | 26 | 1.125 |
| Pair 75/25 | 106 | 3 | 25 | 2.250 |
| Triple 60/20/20 | 99 | 4 | 24 | 3.375 |

The 160 variants use previously seen task families, validation wording and new identifiers.
The ten novel operations were withheld entirely. Their small sample and weak results give no
evidence for general coding gains. A semantically valid alternative can miss an exact string check.
All 34 broken Python controls failed and all reference fixes passed in the offline VM. The two
novel Python checks passed on every arm, including the baseline. Retain the single specialist as
the development comparator. Do not enable blanket mixing.

[Blend receipts](blend_report.json) include weight fingerprints, the proposal digest, timings and
the five per-domain comparisons. The unbundled candidate checkpoints remain on the local experiment
volume under ops-lora-41.noindex. Their training data contains no benchmark examples.

## Independent development replay

The [seven development issues](development.json) were run without target-line labels. Both arms
were sealed before grading. Five baselines were valid. Both arms solved zero. The adaptive arm
submitted two patches versus five for control, took 38.2 versus 40.8 summed prediction seconds,
and reached 2.728 versus 2.730 GB MLX peak. Do not promote this policy based on speed alone.
The isolated replay used the run 41 cache settings and preceded the final alternate-region change.

## Chat checks

[Matched 4B prompts](chat_pair.json) did not elicit a loop in either model across six prompts each.
One Qwen3.5 follow-up hit the 100-token cap. These probes used a fixed system message and separate
model tokenizers. They cannot identify quantization as the cause. [Recovery](chat_recovery.json)
injects a repeated paragraph only on the first attempt of the second test. The replacement and
the ordinary answer were generated locally. Explicit model modes retry on their selected model.

## Reproduction

Run from the m1-decode root on the development Mac with the bundled runtime, packaged Python,
offline guest, and development archives available. Use a new output folder on each run.

```sh
export RT="$HOME/Applications/Tackhammer.app/Contents/Resources/Runtime"
export TACKHAMMER_GUEST="$HOME/Applications/Tackhammer.app/Contents/MacOS/ImpulseGuest"
export PYTHONPATH="$PWD/workbench:$PWD:$PWD/workbench/swe:$PWD/experiments/policy_lab:$RT:$RT/workbench"
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
P="$RT/.venv/bin/python"
LAB="$PWD/experiments/policy_lab"
OUT="$(mktemp -d)/adapters"
"$P" "$LAB/adapter_curriculum.py" "$OUT" "$RT/model-fast"
for name in coding bash docker devops sre; do
    "$P" -m mlx_lm.lora --config "$OUT/$name/run.yaml" || exit 1
done
"$P" "$LAB/evaluate_blends.py" "$RT" "$OUT" > "$OUT/comparison.jsonl"
"$P" "$LAB/verify_python.py" "$OUT"
"$P" "$LAB/chat_pair.py" "$RT"
"$P" "$LAB/chat_recovery.py" "$RT"
```

For paired_dev.py use a packaged runtime snapshot with the workbench/swe scripts, dev.json,
development archives, the guest runtime and router files. Run from that snapshot's workbench/swe
with that directory and its two parent directories first in PYTHONPATH and the lab directory next.
Pass an empty output folder to paired_dev.py. Use only offline VM tests. The production app does
not import the development controller.

## Continued training and embedded coverage

Run 42 resumed the five Qwen3 0.6B adapters on 1,344 synthetic rows (640 retention,
704 additional) across 84 operation families. The CLI supplied the domain. No SWE-bench
examples, grading data or repository code went into training. See [receipts](continued-edits.json).

| Matched checks | Prior | Expanded |
| --- | ---: | ---: |
| Original Python VM /34 | 26 | 19 |
| Additional Python VM /24 | 3 | 24 |
| Original exact variants across five domains /160 | 113 | 109 |
| Additional exact variants /88 | 3 | 73 |
| Entirely withheld operations exact /10 | 2 | 4 |

The additional checks use new phrasing and names for operations now present in training.
All 58 broken controls failed and all reference edits passed. Only Python ran in the guest.
Other domains were assessed as strings. The ten withheld operations are a reused development
set. A gain on the expanded mix is insufficient to replace the earlier specialist.

Two independent Qwen3.5 LoRAs trained on the same 48 original dialogues with four validation
conversations. The [0.8B](dialogue-small.json) and [4B](dialogue-large.json) comparisons use
12 different prompts each before and after training. Both improved the location follow-up.
Both echoed the ambiguous prompt. The smaller model invented an office and refused a joke.
The larger model still leaked persona text in an invitation rewrite. None of these 48
generations triggered the repetition monitor or exhausted the budget. These direct model
probes bypass automatic routing and cover only one story prompt. Keep both experimental.

[Runtime checks](stack.json) cover 19 attach and restore paths on four bases. This tests
layer identity and compatibility, separate from quality or automatic specialist selection.
The tools route uses two adapters. Qwen3 0.6B hosts the operations pilots for explicit
resident calls. Qwen3.5 uses distinct conversation weights for each size. Clean and incremental
builds now use the same inventory. To embed candidates in a development build set
`TACKHAMMER_PILOT_ADAPTERS` to the sealed NEXT directory at build time. To try these chat
weights additionally set `TACKHAMMER_DIALOGUE_PILOT=1` in the engine environment.
No deployment, external download or change to released model assets is required for the tests.

With the environment from Reproduction and OUT holding the first trained set, run in LAB.

```sh
set -e
NEXT="$(mktemp -d)/expanded"
"$P" expand.py "$OUT" "$NEXT"
for name in coding bash docker devops sre; do
    "$P" -m mlx_lm.lora --config "$NEXT/$name/run.yaml"
done
"$P" compare_edits.py "$RT" "$OUT" "$NEXT"
"$P" verify_added.py "$NEXT"
"$P" dialogue.py "$NEXT/dialogue" "$RT/model-q35/0.8B"
"$P" dialogue.py "$NEXT/dialogue4" "$RT/model-q35/4B"
for name in dialogue dialogue4; do
    "$P" -m mlx_lm.lora --config "$NEXT/$name/run.yaml"
done
"$P" check_dialogue.py "$RT" "$NEXT/dialogue" small > "$NEXT/small.json"
"$P" check_dialogue.py "$RT" "$NEXT/dialogue4" large > "$NEXT/large.json"
"$P" seal_pilot.py "$NEXT"
"$P" check_stack.py "$RT" "$NEXT"
```

## Local memory and media follow-up evaluation

The [paired results](media-results.json) contain synthetic prompts and local generations.
The first pass used six questions per checkpoint and per arm. Each arm used the same
56-token cap. The second pass used eight new audio questions on Qwen3.5 4B at 72 tokens.
No private project data, conversation histories or SWE-bench cases were included.

| Base | Media factors | Media and voice factors | Repetition stops in 18 responses |
| --- | ---: | ---: | ---: |
| Qwen3 0.6B | 1,152 KiB | 2,304 KiB | 0 |
| Qwen3.5 0.8B | 784 KiB | 1,568 KiB | 1 |
| Qwen3.5 4B | 408 KiB | 816 KiB | 0 |
| Qwen3 4B | 352 KiB | 704 KiB | 0 |

All four bases restored the original modules after each arm. Factor sizes exclude
the model, KV cache and peak training memory. These short probes do not measure
overall accuracy. No candidate qualified for default activation. On 4B the blend
identified phase cancellation on one question but still missed de-essing,
monitor bleed and the limits of duplicating mono audio. The lower-capacity models
also gave weaker answers about missing media. Use the outputs for error analysis.

To reproduce from this directory, set P to the runtime Python, RT to the bundled
runtime, NEXT to the earlier dialogue pilot directory and include the checkout
root and workbench directory in PYTHONPATH. Models must already be present locally.

```sh
OUT="$PWD/media-candidates"
"$P" media_curriculum.py "$OUT" "$RT"
for key in lite medium heavy legacy; do
    "$P" -m mlx_lm.lora --config "$OUT/$key/media/run.yaml"
done
"$P" -m mlx_lm.lora --config "$OUT/legacy/voice/run.yaml"
for key in lite medium heavy legacy; do
    "$P" media_eval.py "$RT" "$OUT" "$NEXT" "$key"
done
"$P" audio_review.py "$RT" "$OUT" "$NEXT"
```

The media curriculum contains 24 training pairs and four validation pairs.
The voice layer comes from the bundled chat adapter on Lite, the previous
dialogue pilots for both Qwen3.5 sizes, and a new legacy Qwen3 4B run.
The blended arm assigns 75% to media and 25% to voice. These experiments
exercise composition directly and bypass live intent classification.

## Local engineering router

The development corpus consists of generated prompts and role labels. It excludes chat history and benchmark solutions. Train offline with the runtime Python and workbench, runtime, and policy_lab on PYTHONPATH. Set roles to the local training directory containing the original role_training.py training split and check_roles.py receipts. Use the candidate runtime first on PYTHONPATH when evaluating.

    python role_corpus.py "$roles/train.jsonl" "$roles/more.jsonl"
    python train_turn_policy.py "$roles/more.jsonl" /path/to/workbench/turn-policy.json
    python evaluate_live_roles.py

The three ridge outputs score implementation, tests and review independently. Scores are uncalibrated. The selector combines those scores with explicit role cues and can consult a compact Qwen3 adapter on uncertain requests. Exclusions are enforced after selection. The trained score file contains no actions, command text, model paths or permissions.

The original 34 requests informed routing thresholds and count as development data. The candidate selected the full correct role set on 32/34 with eight intent adapter calls. The separate 37 requests scored 31/37 with five adapter calls on their first run. These two sets are regression fixtures going forward. A fresh evaluation is needed to measure generalization after changes. Scores measure role selection only. The model is called in project chats with source evidence. These results do not measure retrieval, repair success or SWE-bench.
