#!/bin/zsh
set -eu
cd "${0:A:h}/.."
app="Tackhammer.app"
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
</dict></plist>
PLIST
swiftc -parse-as-library -O -module-cache-path /private/tmp/editlab-swift-modules workbench/EditLab.swift workbench/Transcript.swift workbench/Browser.swift workbench/Extensions.swift workbench/WorkspacePane.swift workbench/ScheduledTasks.swift -o "$app/Contents/MacOS/Tackhammer"
mkdir -p "$app/Contents/Resources"
icon_work="$(mktemp -d)"
trap 'rm -rf "$icon_work"' EXIT
mkdir "$icon_work/StudioIcon.iconset"
for points in 16 32 128 256 512; do
    pixels=$((points * 2))
    sips -z "$points" "$points" workbench/assets/StudioIcon.png --out "$icon_work/StudioIcon.iconset/icon_${points}x${points}.png" >/dev/null
    sips -z "$pixels" "$pixels" workbench/assets/StudioIcon.png --out "$icon_work/StudioIcon.iconset/icon_${points}x${points}@2x.png" >/dev/null
done
.venv/bin/python workbench/icon_pack.py "$icon_work/StudioIcon.iconset" "$app/Contents/Resources/StudioIcon.icns"
swiftc -parse-as-library -O -module-cache-path /private/tmp/editlab-swift-modules workbench/VM.swift -o "$app/Contents/MacOS/ImpulseGuest"
codesign --force --sign - --entitlements workbench/virtualization.entitlements "$app/Contents/MacOS/ImpulseGuest"
# Keep a complete portable runtime even when rebuilding just the Swift shell.
if [[ ! -d "$app/Contents/Resources/Runtime" ]]; then
    portable="$(mktemp -d)/Tackhammer.app"
    .venv/bin/python workbench/install_local.py "$portable"
    mv "$portable/Contents/Resources/"{Licenses.txt,Runtime} "$app/Contents/Resources/"
else
    mkdir -p "$app/Contents/Resources/Runtime/workbench/swe"
    cp workbench/swe/attached.py workbench/swe/evidence_edits.py workbench/swe/train_repairs.py workbench/swe/{mutations.py,router.json,locate.py} "$app/Contents/Resources/Runtime/workbench/swe/"
    cp workbench/guest/{fuse,virtiofs}.ko "$app/Contents/Resources/Runtime/workbench/guest/"
    cp -R workbench/web-runtime "$app/Contents/Resources/Runtime/workbench/"
    for kind in 4b-web 4b-tools intent line q35-collections q35-bounds; do
        adapter="workbench/lora-$kind/adapter"
        if [[ "$kind" == q35-* && ! -f "$adapter/adapters.safetensors" ]]; then continue; fi
        mkdir -p "$app/Contents/Resources/Runtime/$adapter"
        cp "$adapter"/{adapter_config.json,adapters.safetensors} "$app/Contents/Resources/Runtime/$adapter/"
    done
    .venv/bin/python workbench/model_bundle.py "$app/Contents/Resources/Runtime"
    .venv/bin/python workbench/notices.py "$app"
    cp workbench/*.py "$app/Contents/Resources/Runtime/workbench/"
    mkdir -p "$app/Contents/Resources/Runtime/inference"
    cp inference/*.py inference/*.json inference/*-cost.jsonl "$app/Contents/Resources/Runtime/inference/"
    cp ./*.py "$app/Contents/Resources/Runtime/"
fi
