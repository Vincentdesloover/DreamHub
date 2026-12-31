#!/usr/bin/env bash
# Qualification build only: no production release key is supplied or published.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT=$PWD
TOOL=$ROOT/.toolchain
export RUSTUP_HOME=$ROOT/../motion-project-rootbuild/.rustup PATH=$TOOL/llvm-mingw-20261215-ucrt-ubuntu-22.04-x86_64/bin:$TOOL:$TOOL/nsis/usr/bin:$ROOT/../motion-project-rootbuild/.cargo/bin:$PATH
export CARGO_HOME=$ROOT/../photolab-v001/.build-home XWIN_CACHE_DIR=$TOOL/xwin-cache XWIN_ARCH=x86_64 CARGO_BUILD_JOBS=1 CARGO_PROFILE_RELEASE_LTO=false CARGO_PROFILE_RELEASE_CODEGEN_UNITS=8 CARGO_PROFILE_RELEASE_OPT_LEVEL=s MALLOC_ARENA_MAX=1 RAYON_NUM_THREADS=1
export ALL_PROXY="$HTTPS_PROXY" all_proxy="$https_proxy" NSISDIR=$TOOL/nsis/usr/share/nsis XDG_CACHE_HOME=$TOOL/cache XDG_CONFIG_HOME=$TOOL/config
# Wait only for the already-running official Microsoft SDK preparation; no duplicate download.
for attempt in $(seq 1 480); do
 if grep -Fq 'xwin cache setup completed successfully!' "$ROOT/xwin-cache-proxy.log"; then break; fi
 if grep -Fq 'Error:' "$ROOT/xwin-cache-proxy.log"; then echo 'SDK setup failed; see xwin-cache-proxy.log';exit 1;fi
 sleep 15
done
grep -Fq 'xwin cache setup completed successfully!' "$ROOT/xwin-cache-proxy.log"
python3 "$ROOT/tools/sync-frontend.py"
cd "$ROOT/native"
node "$TOOL/npm/node_modules/@tauri-apps/cli/tauri.js" build --runner cargo-xwin --target x86_64-pc-windows-msvc --no-bundle --ci > "$ROOT/native-build.log" 2>&1
# The actual x64 PE binary is verified separately before invoking NSIS.
file target/x86_64-pc-windows-msvc/release/DreamHub.exe
sha256sum target/x86_64-pc-windows-msvc/release/DreamHub.exe
