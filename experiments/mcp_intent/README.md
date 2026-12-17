# MCP discovery evaluation

The shipping router uses the Impulse discovery tree as one signal alongside on-device retrieval. Local Qwen resolves uncertain questions. Neither selects a connection by itself, grants access or manufactures arguments.

Use the runtime's Python interpreter and set RUNTIME to its Resources/Runtime directory. From this directory run the following.

    python -B expanded.py > v3.csv
    python -B audit.py
    python -B evaluate.py --holdout
    python -B evaluate.py --holdout --large
    python -B evaluate.py
    python -B evaluate.py --large

The generator creates numeric features from synthetic requests. The audit checks overlap and replays the export. The replay includes training data. Only the Impulse test split in training_receipt.json measures the frozen binary model on unseen rows. Similar templates can appear across splits.

The chat checks run real local inference on the ambiguous subset with two synthetic bookmarks and a fixture catalog. Each prompt follows a verified access turn. Neither test module is imported by training or the shipped router. The 60-question set was originally held out, then used for iterative regression testing. Its current scores are development results.

| Setting | 60 cases | 110 cases |
| --- | --- | --- |
| Lite | 60 correct, 4 model decisions | 106 correct, 16 model decisions |
| 4B | 60 correct, 4 model decisions | 106 correct, 16 model decisions |

Both settings missed two follow-ups and misrouted two unrelated prompts on the larger set. The unrelated prompts differed between models. The earlier rejected baseline is retained solely for diagnosis.
