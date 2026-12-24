#!/bin/bash
# Use a private history and an injected clock. No real user schedule is created.
set -euo pipefail
cd "$(dirname "$0")"
job=$(mktemp -d /private/tmp/th-bot.XXXXXX)
trap 'rm -rf "$job"' EXIT
runtime="${1:-$HOME/Applications/Tackhammer.app}/Contents/Resources/Runtime"
python3 sync_runtime.py --verify "$runtime"
git init -q --template= "$job/repo"
echo fixture > "$job/repo/notes.txt"
sed '/^@main$/d' EditLab.swift > "$job/EditLab.swift"
swiftc -parse-as-library -Onone -module-cache-path "$job/modules" "$job/EditLab.swift" CodingTasks.swift Transcript.swift Browser.swift Extensions.swift WorkspacePane.swift ScheduledTasks.swift Bots.swift LocalMedia.swift Recordings.swift Artifacts.swift SandboxCleanup.swift BotScheduleSmoke.swift -o "$job/bot-smoke"
"$job/bot-smoke" "$runtime" "$job"
