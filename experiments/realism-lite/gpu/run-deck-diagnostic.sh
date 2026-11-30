#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
[[ "$(uname -m)" == x86_64 ]] || { echo "x86_64 Linux required" >&2; exit 1; }
sha256sum -c SHA256SUMS
chmod u+x chain-diagnostic
if ldd ./chain-diagnostic | grep -q 'not found'; then ldd ./chain-diagnostic >&2; exit 1; fi
unset VK_ICD_FILENAMES VK_DRIVER_FILES VK_ADD_DRIVER_FILES VK_INSTANCE_LAYERS VK_LAYER_PATH VK_ADD_LAYER_PATH VK_LOADER_LAYERS_ENABLE
export DECKBILD_REQUIRE_AMD_GPU=1
log="DeckBild-Diagnostic-$(date +%Y%m%d-%H%M%S).log"
{
 echo "DeckBild Realism hardware diagnostic 0.9.2"
 uname -srmo
 # Balanced run order: each variant and factor twice, reverse the second block.
 for spec in "4 baseline" "4 fixed" "2 fixed" "2 baseline" "2 baseline" "2 fixed" "4 fixed" "4 baseline"; do
   read -r factor variant <<< "$spec"
   echo "factor=$factor variant=$variant"
   ./chain-diagnostic . "$factor" "$variant"
 done
 echo "BENCHMARK_COMPLETE"
} 2>&1 | tee "$log"
echo "Report: $log"
