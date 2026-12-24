#!/bin/zsh
set -eu
cd "${0:A:h}/.."
if [[ ${1:-} == --stage && $# == 2 ]]; then
    app="$2"
elif [[ ${GITHUB_ACTIONS:-} == true ]]; then
    app="$PWD/Tackhammer.app"
else
    exec .venv/bin/python workbench/update_local.py
fi
.venv/bin/python workbench/guest_shell.py
if [[ ! -d .mcp-sdk/mcp ]]; then
    echo 'Install the MCP SDK once as described in README.md before building.' >&2
    exit 1
fi
mkdir -p "$app/Contents/MacOS"
cat > "$app/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleIdentifier</key><string>com.radninja.editlab</string>
<key>CFBundleName</key><string>Tackhammer</string>
<key>CFBundleIconFile</key><string>StudioIcon</string>
<key>CFBundleExecutable</key><string>Tackhammer</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>NSHighResolutionCapable</key><true/>
<key>NSMicrophoneUsageDescription</key><string>Record a short voice draft for on-device transcription when you press the microphone.</string>
</dict></plist>
PLIST
swiftc -parse-as-library -O -module-cache-path /private/tmp/editlab-swift-modules $(<workbench/app-sources.txt) -o "$app/Contents/MacOS/Tackhammer"
swiftc -parse-as-library -O -module-cache-path /private/tmp/editlab-swift-modules workbench/LocalMedia.swift workbench/ImageWorker.swift -o "$app/Contents/MacOS/TackhammerImage"
codesign --force --sign - "$app/Contents/MacOS/TackhammerImage"
mkdir -p "$app/Contents/Resources/Mermaid"
[[ -f .local-library/Mermaid/mermaid.min.js ]] || { echo "Run zsh workbench/setup_mermaid.sh first."; exit 1; }
cp .local-library/Mermaid/{mermaid.min.js,LICENSE} "$app/Contents/Resources/Mermaid/"
icon_work="$(mktemp -d "${app:h}/.tackhammer-stage.XXXXXXXX")"
trap 'rm -rf "$icon_work"' EXIT
mkdir "$icon_work/StudioIcon.iconset"
for points in 16 32 128 256 512; do
    pixels=$((points * 2))
    sips -z "$points" "$points" workbench/assets/StudioIcon.png --out "$icon_work/StudioIcon.iconset/icon_${points}x${points}.png" >/dev/null
    sips -z "$pixels" "$pixels" workbench/assets/StudioIcon.png --out "$icon_work/StudioIcon.iconset/icon_${points}x${points}@2x.png" >/dev/null
done
.venv/bin/python workbench/icon_pack.py "$icon_work/StudioIcon.iconset" "$app/Contents/Resources/StudioIcon.icns"
swiftc -O -module-cache-path /private/tmp/editlab-swift-modules workbench/HTMLCheck.swift -o "$app/Contents/MacOS/TackhammerHTMLCheck"
codesign --force --sign - "$app/Contents/MacOS/TackhammerHTMLCheck"
swiftc -parse-as-library -O -module-cache-path /private/tmp/editlab-swift-modules workbench/VM.swift -o "$app/Contents/MacOS/ImpulseGuest"
codesign --force --sign - --entitlements workbench/virtualization.entitlements "$app/Contents/MacOS/ImpulseGuest"
# Keep a complete portable runtime even when rebuilding just the Swift shell.
if [[ ! -d "$app/Contents/Resources/Runtime" ]]; then
    portable="$icon_work/Tackhammer.app"
    .venv/bin/python workbench/install_local.py "$portable" "$app"
    mv "$portable/Contents/Resources/"{Licenses.txt,Runtime} "$app/Contents/Resources/"
else
    .venv/bin/python workbench/sync_runtime.py "$app/Contents/Resources/Runtime"
    cp workbench/guest/{fuse,virtiofs}.ko workbench/guest/{zsh-5.9.2-r0,libcap2-2.78-r1}.apk "$app/Contents/Resources/Runtime/workbench/guest/"
    cp -R workbench/web-runtime "$app/Contents/Resources/Runtime/workbench/"
    if [[ ! -f "$app/Contents/Resources/Runtime/model-packs.json" ]]; then
        .venv/bin/python workbench/model_bundle.py "$app/Contents/Resources/Runtime"
    fi
    .venv/bin/python workbench/adapter_bundle.py "$app/Contents/Resources/Runtime"
    .venv/bin/python workbench/notices.py "$app"
fi
wh=.local-library/Whisper
[[ -x "$wh/TackhammerWhisper" ]] || { echo "Run zsh workbench/setup_whisper.sh first." >&2; exit 1; }
mkdir -p "$app/Contents/Resources/Whisper"
cp "$wh"/{base.bin,LICENSE,MODEL-LICENSE} "$app/Contents/Resources/Whisper/"
cp "$wh/TackhammerWhisper" "$app/Contents/MacOS/"
codesign --force --sign - "$app/Contents/MacOS/TackhammerWhisper"
cp experiments/policy_lab/policies.py "$app/Contents/Resources/Runtime/workbench/impulse_media_plan.py"
.venv/bin/python workbench/sync_runtime.py --verify "$app/Contents/Resources/Runtime"

.venv/bin/python -B -c 'from pathlib import Path; import sys; from workbench.specialist_releases import seal; seal(Path(sys.argv[1]))' "$app/Contents/Resources/Runtime"
