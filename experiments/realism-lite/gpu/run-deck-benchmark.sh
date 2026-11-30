#!/usr/bin/env bash
# Standalone benchmark, no install, root, game hook, or Decky changes.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
if [[ "$(uname -m)" != x86_64 ]]; then echo "x86_64 Linux required" >&2; exit 1; fi
sha256sum -c SHA256SUMS
test -x ./chain-bench || chmod u+x ./chain-bench
if ldd ./chain-bench | grep -q 'not found'; then ldd ./chain-bench >&2; exit 1; fi
unset VK_ICD_FILENAMES VK_DRIVER_FILES VK_ADD_DRIVER_FILES VK_INSTANCE_LAYERS VK_LAYER_PATH VK_ADD_LAYER_PATH VK_LOADER_LAYERS_ENABLE
export DECKBILD_REQUIRE_AMD_GPU=1
log="DeckBild-Hardware-$(date +%Y%m%d-%H%M%S).log"
{
  echo "DeckBild Realism hardware benchmark 0.9.0"
  echo "Standalone synthetic workload; no game performance claims."
  uname -srmo
  grep -E '^(NAME|VERSION_ID|BUILD_ID)=' /etc/os-release || true
  for factor in 4 2; do
    echo "factor=$factor"
    ./chain-bench . "$factor"
  done
  echo "BENCHMARK_COMPLETE"
} 2>&1 | tee "$log"
echo "Report: $log"
