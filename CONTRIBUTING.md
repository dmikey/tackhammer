# Contributing to Tackhammer

Start with [Mac setup](README.md#get-started). Run commands from the repository root. Use Python 3.12 and the project virtual environment. Keep model weights, downloaded tools and personal chat logs outside Git.

## Where to work

| Directory | Responsibility |
| --- | --- |
| [workbench](workbench/README.md) | SwiftUI, local Python worker, editor tools, VM and app packaging |
| [inference](inference/) | MLX generation helpers, Metal attention, adapters and portable scheduling policies |
| [tests](tests/) | Small inference fixtures and CPU regression tests |
| [experiments](experiments/README.md) | Benchmarks, calibration, offline policy replay and numeric evidence |
| [workbench/swe](workbench/swe/README.md) | SWE repair harness and frozen results |
| [exact-edit](exact-edit/) | Exact-edit specialist and training examples |
| [docs](docs/) | [Adapters](docs/ADAPTERS.md), [Metal](docs/metal_next.md) and [scheduler results](docs/RESULTS-V2.md) |

The desktop app launches the worker in the bundled Runtime directory. Keep Python imports rooted at that directory. Runtime modules live under `inference`. The CLI remains `./chat` or `.venv/bin/python run.py`. Run research scripts as modules, for example `.venv/bin/python -m experiments.verify_v2`.

## Before opening a pull request

1. Run `make test` on macOS. The regression suite needs no model downloads or external services after dependency setup. For just the dependency-free inference tests run `python3 -m unittest discover -s tests`. Replay fixtures preserve token equality patterns with anonymous integer IDs.
2. For app changes run `make build` and `make run`. Use a temporary project for tool tests. Check approval cancellation, Preview only, and review before applying a patch.
3. Describe the behavior change and include the checks you ran. For performance results include hardware, model, cache settings, and whether loading and verification were timed. Clearly separate development replays from fresh evaluations.
4. Check `git diff --check` and review every staged path. Keep generated bundles, VM images, credentials, private repositories and raw prompts out of commits.

For permission changes, keep tools behind typed app actions. A model reply, project instruction or webpage cannot authorize a command. Test the denial path alongside success.
