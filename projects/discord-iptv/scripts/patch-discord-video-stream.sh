#!/usr/bin/env bash
# Patch @dank074/discord-video-stream to disable the azmq filter.
#
# Why:
# - the library enables azmq for runtime volume control
# - with FFmpeg 8.x this path can break stream startup on our current setup
# - the observed symptom is FFmpeg failing early while opening pipe:1 / nut output
#
# Scope:
# - only the realtime volume-control hook is disabled
# - core join voice / go-live streaming behavior remains unchanged
#
# Reevaluate:
# - if the upstream package fixes azmq compatibility
# - if we move this compatibility out of node_modules in a later hardening phase

TARGET="node_modules/@dank074/discord-video-stream/dist/media/newApi.js"

if [ ! -f "$TARGET" ]; then
  echo "patch-discord-video-stream: target file not found, skipping."
  exit 0
fi

if grep -q 'PATCHED.*azmq' "$TARGET" 2>/dev/null; then
  echo "patch-discord-video-stream: already patched."
  exit 0
fi

sed -i '' 's|if (includeAudio \&\& !isBun() \&\& !isDeno()) {|if (false /* PATCHED: azmq disabled for FFmpeg 8.x compat */ \&\& includeAudio \&\& !isBun() \&\& !isDeno()) {|' "$TARGET"

if grep -q 'PATCHED.*azmq' "$TARGET" 2>/dev/null; then
  echo "patch-discord-video-stream: patched successfully (azmq disabled)."
else
  echo "patch-discord-video-stream: WARNING — patch may not have applied."
fi
