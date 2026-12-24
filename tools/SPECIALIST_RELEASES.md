# Promoting a specialist

Run the release job on the signing Mac using Tackhammer’s Python environment.
Use a fresh output directory and an approved local MLX training configuration.
The candidate directory must match the configuration’s adapter_path.
The signing tool is compiled from sign_specialists.swift and uses the existing Keychain key.

```sh
runtime="$HOME/Applications/Tackhammer.app/Contents/Resources/Runtime"
"$runtime/.venv/bin/python" -B tools/promote_specialists.py \
  --specialist tools-v2 --runtime "$runtime" --signer "$SIGNER" \
  --train-config train.yaml --candidate candidate \
  --training data/train.jsonl data/valid.jsonl --tasks fresh.txt --report comparison.json
```

Omit --train-config to evaluate an existing candidate. Use --evaluate-only to skip signing and publishing. Run the job as the final stage of training on the release host. Arbitrary checkpoints outside this job are never published. Supply all training and validation splits. The local ledger rejects previously reserved normalized prompts. Review paraphrases separately.

The profile inventory must match the signed feed. For tools, tools-v2 and 4b-tools, supply one label|request per line with at least six fresh requests per action. Action generation uses matched shortlists with no dispatch. A malformed action, new shell or web false positive, or loss of a previously correct selection blocks publication.

For the remaining specialists supply independent JSONL conversations. Each line has a specialist matching --specialist and two to eight turns. Supply at least twelve conversations and keep user prompts unique. Each turn has a user string and a checks object. Use exact for a literal target, json for a structured value, or include with two or more required phrases and optional exclude, ending, min_words and max_words. Use the actual specialist input format. For example, a constraint test could look like this.

```json
{"specialist":"mail","turns":[{"user":"Invite the crew to Studio C on Tuesday.","checks":{"include":["Studio C","Tuesday"]}},{"user":"Shift the invitation to Friday and keep the location.","checks":{"include":["Studio C","Friday"],"exclude":["Tuesday"]}}]}
```

Each arm receives its own answer history. Score whole conversations, requiring strict wins over base and the public release and no loss on any previously passing turn. These are model-level checks. They do not establish code execution, creative merit, or successful app actions. Use domain-appropriate independent tasks before releasing.

Only the signed manifest and data archive are uploaded. Concurrent repository changes block the commit. Keep the comparison report locally.
