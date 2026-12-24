#!/bin/bash
set -euo pipefail
umask 077
: "${MACOS_CERT_P12:?Missing release certificate}" "${MACOS_CERT_PASSWORD:?Missing password}"
identity=4BEE994EAF0DDC4F640D2F709B8F034A59C7C6A3
app=Tackhammer.app
tmp=$(mktemp -d "$RUNNER_TEMP/sign.XXXXXXXX")
kc="$tmp/release.keychain-db"
# codesign resolves identities through the user search list on macOS.
original=()
while IFS= read -r entry; do
  original+=("$entry")
done < <(security list-keychains -d user | sed -E 's/^[[:space:]]*"//;s/"$//')
[[ ${#original[@]} -gt 0 ]]
cleanup() {
  security list-keychains -d user -s "${original[@]}" || true
  security delete-keychain "$kc" >/dev/null 2>&1 || true
  rm -f "$tmp/identity.p12"
  rmdir "$tmp" || true
}
trap cleanup EXIT
password=$(openssl rand -hex 32)
security create-keychain -p "$password" "$kc"
security list-keychains -d user -s "$kc" "${original[@]}"
security set-keychain-settings -lut 3600 "$kc"
security unlock-keychain -p "$password" "$kc"
printf '%s' "$MACOS_CERT_P12" | base64 -D > "$tmp/identity.p12"
security import "$tmp/identity.p12" -k "$kc" -P "$MACOS_CERT_PASSWORD" -T /usr/bin/codesign
unset MACOS_CERT_P12 MACOS_CERT_PASSWORD
rm "$tmp/identity.p12"
security set-key-partition-list -S apple-tool:,apple:,codesign: -s -k "$password" "$kc" >/dev/null
security find-identity -v -p codesigning | grep -F "$identity" | grep -F 'Developer ID Application: Derek Anderson (2GTL2L66E7)'
sign=(/usr/bin/codesign --force --options runtime --timestamp --sign "$identity")
# Detect native executables by content, including extensionless Python binaries.
python3 - "$app/Contents/Resources/Runtime" "${sign[@]}" <<'PY'
import pathlib, subprocess, sys
root = pathlib.Path(sys.argv[1])
for item in sorted(root.rglob('*')):
    if item.is_symlink():
        if not item.resolve(strict=True).is_relative_to(root.resolve()):
            raise ValueError(f'External runtime link: {item}')
        continue
    if not item.is_file():
        continue
    with item.open('rb') as f:
        magic = f.read(4).hex()
    if magic in {'cffaedfe','cefaedfe','cafebabe','cafebabf','bebafeca','bfbafeca'}:
        if 'Mach-O' in subprocess.check_output(['/usr/bin/file','-b',item],text=True):
            subprocess.run([*sys.argv[2:],item],check=True)
            subprocess.run(['codesign','--verify','--strict',item],check=True)
PY
for helper in TackhammerWhisper TackhammerHTMLCheck TackhammerImage; do
    "${sign[@]}" "$app/Contents/MacOS/$helper"
done
"${sign[@]}" --entitlements workbench/virtualization.entitlements "$app/Contents/MacOS/ImpulseGuest"
"${sign[@]}" "$app"
codesign --verify --deep --strict --verbose=2 "$app"
codesign -dv --verbose=4 "$app" 2>&1 | grep -Fx 'TeamIdentifier=2GTL2L66E7'
codesign -d --xml --entitlements - "$app/Contents/MacOS/ImpulseGuest" | python3 -c 'import plistlib,sys; sys.exit(plistlib.loads(sys.stdin.buffer.read()).get("com.apple.security.virtualization") is not True)'
