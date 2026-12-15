# Exact-edit QLoRA and Impulse routing

The rank-8 adapter targets query, value, and MLP up projections in the last eight layers of the 4-bit Qwen3 0.6B model. The final safetensors file is about 2.36 MB. Training used 200 MLX steps and generated record edits. Two layouts were withheld from LoRA training. The training loss log and YAML sit beside the adapter.

Impulse session 26dd065f-9504-4024-aeff-a66f0bfec715 fit the routing tree on 48 paired local outcomes. The features were counts and instruction types. The training target was 4B exact success minus adapter exact success. Impulse reported two net additional exact successes on 12 validation examples compared with always using the adapter. The held-out comparison here is independent of those router examples. The frozen portable decision tree is route-schema.json.

RESULTS.txt reports 24 held-out generated edits. Routed performance uses the measured result from the model chosen by the frozen tree for each case. Timings are warm latencies and exclude switching and cold weight loads. Memory numbers are active MLX allocation peaks per case, measured with one model loaded. Best-of-two is an oracle accuracy ceiling and uses access to the expected answer. The 24 edits cover four instruction types and six layouts. The benchmark measures exact literal editing and does not estimate general coding accuracy.

The application runs the trained router on recognized record-edit inputs and sends general coding requests to the 4B model. The app’s warm worker caches a single model and releases it after 90 seconds of inactivity.
