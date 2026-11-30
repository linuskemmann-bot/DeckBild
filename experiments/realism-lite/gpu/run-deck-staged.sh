#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
[[ "$(uname -m)" == x86_64 ]] || { echo "x86_64 Linux required" >&2; exit 1; }
sha256sum -c SHA256SUMS
chmod u+x chain-staged-diagnostic
if ldd ./chain-staged-diagnostic | grep -q 'not found'; then ldd ./chain-staged-diagnostic >&2; exit 1; fi
unset VK_ICD_FILENAMES VK_DRIVER_FILES VK_ADD_DRIVER_FILES VK_INSTANCE_LAYERS VK_LAYER_PATH VK_ADD_LAYER_PATH VK_LOADER_LAYERS_ENABLE
export DECKBILD_REQUIRE_AMD_GPU=1
log="DeckBild-Staged-$(date +%Y%m%d-%H%M%S).log"
{
 echo "DeckBild Realism hardware staged diagnostic 0.9.4"
 uname -srmo
 for variant in baseline staged staged baseline; do
   echo "factor=4 variant=$variant"
   ./chain-staged-diagnostic . 4 "$variant"
 done
 echo "BENCHMARK_COMPLETE"
} 2>&1 | tee "$log"
echo "Report: $log"
