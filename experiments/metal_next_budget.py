"""Estimate draft acceptance needed to break even from saved M1 timings.

The verifier runs once per block. This approximation excludes scheduling overhead,
prefill, memory pressure, and imperfect overlap. It is a calibration gate.
"""

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def costs(name):
    records = map(json.loads, (ROOT.parent / "inference" / name).read_text().splitlines())
    return {
        (row["fp"], row["n"]): {int(width): value for width, value in row["cost"].items()}
        for row in records
        if row["bits"] == 8
    }


def main():
    target, draft = costs("model-cost.jsonl"), costs("model-fast-cost.jsonl")
    with (ROOT / "data" / "metal_next_draft_thresholds.csv").open("w", newline="") as file:
        keys = (
            "floating_format", "context_tokens", "draft_width", "target_serial_ms",
            "draft_serial_ms", "verify_ms", "mean_accept_break_even",
            "min_mean_accept_for_20pct_speedup",
        )
        writer = csv.writer(file)
        writer.writerow(keys)
        for fp, context in sorted(set(target) & set(draft)):
            old = target[fp, context][1]
            draft_step = draft[fp, context][1]
            for width in (1, 3, 7):
                verify = target[fp, context][width + 1]
                loop = verify + width * draft_step
                writer.writerow([
                    ("bf16", "fp16")[fp], context, width, old, draft_step, verify,
                    round(max(0, loop / old - 1), 3),
                    round(max(0, 1.2 * loop / old - 1), 3),
                ])


if __name__ == "__main__":
    main()
