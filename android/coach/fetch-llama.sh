#!/usr/bin/env bash
# Fetch llama.cpp (MIT) at the pinned release for the coach's native build.
# Release v1.2.0 (2026-12-16), commit read from GitHub's releases API that day.
set -euo pipefail
TAG="v1.2.0"
COMMIT="7b923e60af99239b876f33c192b736623ab573cf"
DEST="$(cd "$(dirname "$0")" && pwd)/src/main/cpp/llama.cpp"
if [ -d "$DEST/.git" ] && [ "$(git -C "$DEST" rev-parse HEAD)" = "$COMMIT" ]; then
    echo "llama.cpp $TAG already here"
    exit 0
fi
rm -rf "$DEST"
git clone --quiet --depth 1 --branch "$TAG" https://github.com/ggml-org/llama.cpp.git "$DEST"
got="$(git -C "$DEST" rev-parse HEAD)"
if [ "$got" != "$COMMIT" ]; then
    echo "llama.cpp $TAG is $got, expected $COMMIT: refusing" >&2
    rm -rf "$DEST"
    exit 1
fi
echo "llama.cpp $TAG at $COMMIT"
