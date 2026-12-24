#!/bin/zsh
# Packaging only. No fetching from the running studio.
set -eu
cd "${0:A:h}/.."
out="$PWD/.local-library/Mermaid"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cd "$tmp"
npm pack mermaid@11.17.2 --ignore-scripts --silent
echo '6ad2f42c3fc26bbf9e45cbb6d11898972573ea52b33a5f4ff51952899f950ffd  mermaid-11.17.2.tgz' | shasum -a 256 -c -
tar -xf mermaid-11.17.2.tgz package/dist/mermaid.min.js package/LICENSE
mkdir -p "$out"
cp package/dist/mermaid.min.js package/LICENSE "$out/"
