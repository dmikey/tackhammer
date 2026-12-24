#!/bin/zsh
# One-time packaging only. The app never downloads speech models.
set -eu
cd "${0:A:h}/.."
out="$PWD/.local-library/Whisper"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cd "$tmp"
curl -fsSL https://codeload.github.com/ggml-org/whisper.cpp/tar.gz/refs/tags/v1.9.6 -o source.tar.gz
curl -fsSL https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-base-q5_1.bin -o base.bin
curl -fsSL https://raw.githubusercontent.com/openai/whisper/main/LICENSE -o MODEL-LICENSE
shasum -a 256 -c - <<'SUM'
7ab15dc88022d2425ad94dcffd8abbf1b6d7018089b4e48d6b40780738e0b445  source.tar.gz
422f1ae452ade6f30a004d7e5c6a43195e4433bc370bf23fac9cc591f01a8898  base.bin
b5d65a59060e68c4ff940e1eddfa6f94b2d68fdf58ed7f4dd57721c997e35e9d  MODEL-LICENSE
SUM
tar -xzf source.tar.gz
cmake -S whisper.cpp-1.9.6 -B build -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=OFF -DGGML_METAL=OFF -DGGML_ACCELERATE=ON -DGGML_NATIVE=OFF -DWHISPER_BUILD_TESTS=OFF -DWHISPER_BUILD_SERVER=OFF
cmake --build build --target whisper-cli -j 3
mkdir -p "$out"
cp whisper.cpp-1.9.6/LICENSE base.bin MODEL-LICENSE "$out/"
cp build/bin/whisper-cli "$out/TackhammerWhisper"
