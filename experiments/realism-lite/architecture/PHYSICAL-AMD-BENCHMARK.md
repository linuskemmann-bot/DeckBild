# Standalone physical AMD benchmark (Phase 12 entry gate)

The phase-11 frozen model remains unchanged: blend-0.125, SHA256 02037681689532012d4ccd9a0f5d1679b1bf4630834335c6243a236cffdc289e. See [verified software receipts](PHASE11-OPTIMIZATION-RECEIPTS.json). The benchmark is deliberately **not an installable DeckBild update** and does not hook a game, change launch options, load a proxy, or write plugin configuration.

## Build and run

The experimental branch's [compact Vulkan workflow](https://github.com/linuskemmann-bot/DeckBild/actions/workflows/realism-compact-vulkan.yml) builds a Linux x86-64 executable, validates SPIR-V, checks the pinned model and six-shape parity, and smoke-tests the package in software Vulkan before uploading the `deckbild-offline-amd-benchmark` artifact. A completed successful job and an actual downloadable artifact are required. The package includes a tar.gz and SHA256 text file. It requires a working Vulkan loader/AMD driver and Python 3; no root, package-manager changes, PyTorch or network access on the Deck. Linux ABI compatibility on SteamOS is not yet demonstrated.

In SteamOS Desktop Mode, extract the GitHub artifact ZIP into a user-owned directory; in Konsole at that directory:

```sh
sha256sum -c deckbild-hardware-bench.sha256
# Continue only on OK.
tar -xzf deckbild-hardware-bench.tar.gz
cd hardware-bench
python3 deck_hardware_bench.py --out deck-report.json
```

The runner validates packaged file hashes, requires physical AMD Vulkan (vendor 0x1002, integrated/discrete device type), rejects software fallback and device changes, verifies outputs against the independently checked software reference within 2e-5, and checks exact off/guarded pixels. Two counterordered cycles x 20 measured samples per mode at 800p (160 total), with warmup and no input uploads or output readback in the timestamp interval. It writes one new JSON file; intermediate data are temporary. Report includes GPU identity/driver, raw samples, medians, nearest-rank P95, and parity checks. No automatic upload. The user can provide the JSON for analysis. Test with games closed, normal power profile, no competing GPU workload; report whether plugged in and any TDP limit separately. An AMD identity is not proof of a Steam Deck; record actual device and operating conditions.

The 2 ms P95 target refers to the intended **complete** real correction chain. Isolated CNN passing 2 ms is necessary but insufficient: real texture conversion, history, synchronization, scene-linear output, resource handoff, GPU contention and memory reserve still require separate evidence. A failed gate does not authorize threshold relaxation or installing the experiment. No runtime approval.
