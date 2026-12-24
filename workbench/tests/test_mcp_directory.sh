#!/bin/bash
# No sign-in. Set --live to include the public registry and provider challenges.
set -euo pipefail
cd "$(dirname "$0")/.."
job=$(mktemp -d "${TMPDIR:-/tmp}/th-directory.XXXXXXXX")
trap 'rm -rf "$job"' EXIT
sed '/^final class ExtensionForm/,$d' Extensions.swift > "$job/Registry.swift"
swiftc -parse-as-library "$job/Registry.swift" tests/MCPDirectorySmoke.swift -o "$job/check"
"$job/check" "$@"
if [[ "${1:-}" == "--live" ]]; then
    python3 tests/mcp_public.py
fi
