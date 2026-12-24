# Tackhammer task runner

## Native coding tasks

Open a Git project and choose **Coding tasks…** from its project menu.
Describe the change and enter repository-relative tracked files separated
by commas or a folder ending in `/`. Supply an offline Bash check outside
the editable set. Select **Start task**. Repeat to queue
another job. Closing the panel leaves the worker running. Reopen the same
project to inspect its tasks.

Each task starts at the committed HEAD. The scope supports 128 tracked
non-hidden files, up to 1 MiB each and 8 MiB total. Use UTF-8 with LF endings
and paths without commas. Qwen 3.5 4B gets a ranked section of each large
file, the project guidance and peer definitions. Name specific files for
targeted changes. Otherwise larger scopes rank up to eight candidates by path
and symbol overlap. A failure mentioning a filename focuses the next attempt.

Each run permits three rounds. After an interruption inspect the draft and
choose **Resume in worktree**. Tasks overlap while model generation and Node
checks take turns under the same lock. Bash checks see a read-only mount.
Commands beginning with `node` use the cached JavaScript toolchain inside
an offline VM with loopback, in a disposable project copy up to 96 MiB.
Include dependencies in the checkout. The runner does not install missing
packages or run your test code on the host.

## Project work

Switch between **This project** and **All projects** to see active project
chats. Drag cards between lanes or use their menus. Search by task, milestone,
project or chat. **Blocked only** shows tasks waiting for prerequisites.
New cards belong to the active chat. Moving a card never executes its code
or approves a diff. Use **Coding tasks…** for the current project.

## Reviewing changes

A zero exit code enables review. Read the diff and expand **Verification**
for the command and results. **Review and apply…** asks for confirmation.
The approved patch applies all reviewed file edits together without staging them.
A changed draft, local file edit, staged change, or moved HEAD blocks approval.
Closing the panel without applying keeps the original untouched.

## Low-level command queue

The separate command-line runner runs explicit commands in disposable offline
guests. The worktree persists when the guest exits. It does not invoke a model,
start a network listener, install a background service or apply changes to your
original checkout.

~~~mermaid
flowchart LR
    CLI[Local CLI] --> DB[(Private SQLite queue)]
    DB --> A[Worker A]
    DB --> B[Worker B]
    A --> VM1[Offline guest A]
    B --> VM2[Offline guest B]
    VM1 --> T1[Worktree A]
    VM2 --> T2[Worktree B]
    T1 --> Review[Diff and log review]
    T2 --> Review
    Review --> CLI
~~~

Run from the workbench directory with Python 3.11 or later for TOML support.
Use a trusted Git repository with a commit and the installed Tackhammer guest
helper. The VM also needs the local guest image and drivers. For Docker,
choose docker explicitly and provide an existing local alpine:3.21 image.
There is no automatic fallback to the host shell.

~~~sh
python3 studio_tasks.py --config studio.example.toml create /absolute/path/to/repo 'Check the README'
# Use the printed task identifier below. The example uses the default home.
python3 studio_tasks.py queue TASK_ID 'test -s README.md'
python3 studio_tasks.py worker --once
python3 studio_tasks.py status
python3 studio_tasks.py logs TASK_ID
python3 studio_tasks.py diff TASK_ID
~~~

The configuration accepts only home and runner. Explicit CLI arguments take
precedence. Use the same home on every call. The queue records the runner at
submission. A worker without --once polls until stopped. Start multiple workers
to run different tasks concurrently. One task admits one queued or running
command. A new command on the same ID reuses its files.

The schema is in studio_tasks.py. The private home holds tasks.sqlite, per-task
locks and worktrees named by task identifier. Each task pins its repository,
commit, goal, state and Git pointer. Runs retain ordered command receipts,
timestamps, exit codes and bounded output. Exit zero means only that the
command succeeded. A worker interruption pauses the task on the next open.
Inspect changes before queueing an explicit follow-up. Pending commands that
never started remain queued. There is no automatic retry.

Only committed content is checked out. Local drafts stay in the original
working tree. Diff displays tracked edits and lists new filenames. Review new
files inside the task directory. Branches and worktrees remain until explicitly
removed through Git. No automatic cleanup or merge is performed.

## Limits

Use trusted repositories and commands. File guards and redaction cover common
patterns only. Do not put secrets into commands, output, goals or tracked files.
The guest receives the task directory, including the Git pointer file, but no
mount of the original repository or home. The VM uses Tackhammer's existing
12-second command limit. Docker uses a 25-second host timeout, a read-only
root filesystem, one CPU, 384 MB of memory and 64 processes. Neither runner
enables networking. Output is capped at 8 KiB. The CLI runner does not perform automatic model delegation or approval.
The native review applies one complete file at a time.

## Tests

~~~sh
python3 -B worktree_smoke.py
# The agent tests use Python 3.11 or newer.
python3 -B -m unittest -v test_studio_agent
STUDIO_LIVE_VM=1 python3 -B -m unittest -v test_studio_tasks
~~~

The integration test uses a temporary repository and two offline guests.
The crash test kills a real worker with a simulated pending command.
The Docker test checks launch arguments only.
