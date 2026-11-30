# DeckBild Realism 0.9.0 — Steam Deck hardware benchmark

Standalone synthetic Vulkan test only. Does not install a Decky plugin, modify SteamOS, change any game settings, or inject into a game. No sudo needed. Exit if no compatible physical AMD Vulkan device. Linux x86_64, system Vulkan loader and AMD driver required; not yet tested on Steam Deck.

1. Extract the ZIP to a writable folder in Desktop Mode (e.g. Downloads).
2. Open that folder in Dolphin, then open a terminal there.
3. Run `bash run-deck-benchmark.sh`.
4. Return the resulting DeckBild-Hardware-*.log file.

Close games before the initial run. Leave power/TDP settings unchanged; note whether connected to charger. The benchmark allocates its own synthetic resources at 1280x800. It tests 320x200 and 640x400 internal resolution, 5 warmup and 30 measured frames each. Report stage/total median/P95. It does NOT test actual gameplay FPS, HDR, game material inputs or frame generation. Stop with Ctrl+C if needed. No persistent changes except log and executable permission within extracted folder. Delete folder to remove.

Built on Ubuntu 22.04 x86_64, statically linked C++ runtime, dynamic system Vulkan loader and glibc. SteamOS compatibility must be verified; if a loader/library error occurs, send the error rather than installing packages or changing system settings. SHA256SUMS detects damaged payload files, not a cryptographic signature. GitHub commit and CI provide provenance.
