#!/bin/bash
# Run the Swift chat worker and the bundled model against an isolated stdio fixture.
set -euo pipefail
cd "$(dirname "$0")"
job=$(mktemp -d /private/tmp/th-mcp.XXXXXX)
trap 'rm -rf "$job"' EXIT
app="$job/Tackhammer.app"
cp -cR "${1:-$HOME/Applications/Tackhammer.app}" "$app"
/usr/libexec/PlistBuddy -c 'Set :CFBundleIdentifier local.tackhammer.mcpSmoke' "$app/Contents/Info.plist"
cp mcp_chat_fixture.py "$job/fixture.py"
python3 sync_runtime.py "$app/Contents/Resources/Runtime"
sed '/^@main$/d' EditLab.swift > "$job/EditLab.swift"
swiftc -parse-as-library -Onone -module-cache-path "$job/modules" "$job/EditLab.swift" CodingTasks.swift Transcript.swift Browser.swift Extensions.swift WorkspacePane.swift ScheduledTasks.swift Bots.swift LocalMedia.swift Recordings.swift Artifacts.swift SandboxCleanup.swift MCPChatSmoke.swift -o "$app/Contents/MacOS/Tackhammer"
codesign --force --sign - --timestamp=none "$app"
codesign --verify --strict "$app"
"$app/Contents/MacOS/Tackhammer"
printf '15 18\n%.0s' 1 2 3 4 5 | diff - "$job/calls"

status=0
"$app/Contents/MacOS/Tackhammer" --restart-test || status=$?
test "$status" = 77
"$app/Contents/MacOS/Tackhammer" --restart-test
printf 'queue\npoll\nverify\n' | diff - "$job/mosaic"
status=0
"$app/Contents/MacOS/Tackhammer" --restart-test --with-report || status=$?
test "$status" = 77
"$app/Contents/MacOS/Tackhammer" --restart-test --with-report
printf 'queue\npoll\nverify\n%.0s' 1 2 | diff - "$job/mosaic"
printf 'write\nreadback\n' | diff - "$job/tracker"
grep -q 'Rendered 12 tiles' "$job/issue.json"
