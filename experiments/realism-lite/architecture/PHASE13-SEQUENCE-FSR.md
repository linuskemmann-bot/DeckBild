# Phase 13.5 — persistent FSR context sequence

This experiment uses six synthetic 96x64 input frames with two scenes, two resets (frames 0 and 3), motion in the other frames, two depth regions and explicit protected black/HDR stripes. It uses the immutable qualified model blend-0.125 (SHA256 02037681689532012d4ccd9a0f5d1679b1bf4630834335c6243a236cffdc289e) and signed official FSR 3.1.6 (provider ID 17700776140660019206).

Each direct on/off experiment creates exactly one FSR context, records separate model and FSR command lists on the same owned DIRECT queue, and keeps each frame's lease alive until the exact consumer fence completes. The sequence uses producer/consumer fences 1/2, 3/4, 5/6, 7/8, 9/10, 11/12; allocator reuse is after completion. The independent re-upload reference creates exactly one context and uses matching frames, resets and FSR parameters. The independent NumPy model checks cover each frame, including history validity and bounded linear composition. The direct-vs-reference threshold remains 2e-5; exactness is recorded. No FSR context recreated mid-sequence.

The current fixture deliberately waits after each consumer submission, uploads the synthetic previous raw scene/depth from CPU, allocates fresh frame resources, and uses an existing fixed CNN motion/jitter convention distinct from the FSR fixture's zero jitter. This is a persistent **FSR history** test, not yet a persistent zero-copy scene-history or live game resource ring. No latency or visual-quality claims from this test. No production runtime approval.

## Fastest route to a user-testable build
1. Confirm this sequence and existing regressions.
2. Build an owner-controlled, bounded real frame route with actual native IDs, pre-UI and state/ownership proof, persistent raw history, practical formats, an actual bypass with no CNN dispatch, and a single-slot fail-closed admission policy. No arbitrary insertion into a game list; do not activate from descriptor shape alone.
3. Validate a signed/pinned experimental OptiScaler build on a single title and supported backend, FG off initially, with automatic rollback and hardware timing/memory receipts. Reuse the already packaged offline AMD benchmark to avoid repeated manual tests. This is a separate alpha channel, never an update to installed DeckBild automatically.
4. Only after a stable playable route, expand coverage to FG/HDR and measured image quality. A first playable alpha is not a DLSS 5 equivalence claim; the current model has only 1,107 parameters and its quality gates were synthetic.

The lack of real host frame evidence, device compatibility and hardware performance cannot be replaced by more software fixture tests. No release date or percentage is justified yet.
