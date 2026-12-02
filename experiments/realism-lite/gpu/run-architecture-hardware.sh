#!/usr/bin/env bash
# Standalone opt-in hardware measurement, no root, installs, game access or uploads.
set -euo pipefail
cd "$(dirname "$0")"
sha256sum -c SHA256SUMS
export DECKBILD_REQUIRE_AMD_GPU=1
unset DECKBILD_DOT4_INFER DECKBILD_MIXED_INFER DECKBILD_TILED_INFER
log="DeckBild-Architecture-$(date -u +%Y%m%dT%H%M%SZ).log"
{
  printf 'standalone_hardware_only=1\n'
  cat COMMIT.txt
  for entry in "original388 12 1 2" "w12_f2 12 1 2" "w32_f4 32 2 4" "w64_f4 64 2 4" "w128_f4 128 2 4"; do
    read -r name width depth factor <<< "$entry"
    printf 'model=%s\n' "$name"
    timeout --signal=TERM --kill-after=5s 90s ./architecture-bench . "$name.f32" "$width" "$depth" "$factor" hardware on unused
  done
  printf 'complete=1\n'
} 2>&1 | tee "$log"
printf 'Report: %s\n' "$log"
