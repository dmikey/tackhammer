#!/bin/zsh
set -eu
cd "${0:A:h}"
tmp=$(mktemp -d "${TMPDIR:-/private/tmp}/tackhammer-resize.XXXXXX")
trap 'rm -rf "$tmp"' EXIT
# Substitute the test entry point and ephemeral stores in a private copy.
# Exercise the real layout without starting workers or loading saved sessions.
sed -e '/^@main$/d' -e 's/@StateObject private var browsers = SessionBrowsers()/@StateObject private var browsers = ResizeSmoke.pages/' -e 's/@StateObject private var state = WorkbenchState()/@StateObject private var state = ResizeSmoke.state/' -e 's/^        workspace$/        workspaceLayout/' EditLab.swift > "$tmp/EditLab.swift"
grep -q 'ResizeSmoke.pages' "$tmp/EditLab.swift"
grep -q '^        workspace$' EditLab.swift
grep -q 'ResizeSmoke.state' "$tmp/EditLab.swift"
swiftc -parse-as-library -module-cache-path "$tmp/cache" "$tmp/EditLab.swift" CodingTasks.swift Transcript.swift Browser.swift Extensions.swift WorkspacePane.swift ScheduledTasks.swift Bots.swift LocalMedia.swift Recordings.swift Artifacts.swift SandboxCleanup.swift ResizeSmoke.swift -o "$tmp/resize"
"$tmp/resize"
