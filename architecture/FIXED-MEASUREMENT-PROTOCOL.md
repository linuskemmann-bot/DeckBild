# DeckBild / DeckBild Lab — architecture and fixed measurement contract

Decision 2026-12-02, explicitly approved by the owner. This is the normative architecture for future work, not a claim that every target is implemented. It supersedes the earlier requirement to close a running game before starting a measurement.

## 1. Ownership and dependency boundaries

| Component | Owns | Must not own |
|---|---|---|
| DeckBild | Productive game profiles, upscaling, FG, qualified rendering/Realism, update and reversible installation; internal render observation producer and narrow local IPC | Measurement UI, experimental benchmark scheduling, measurement start/stop, new report assembly, new report upload |
| DeckBild Lab | Sole measurement controller, hardware/FSR workloads, game telemetry, data reduction, quality and failure status, persistent outbox, private transfer and measurement status | Active rendering decisions, arbitrary DLL injection, forced game termination, permanent modification of user profiles without explicit authorization |
| DeckBild-Lab-Data | Existing private repository for immutable structured receipts | Production code, raw user logs, screenshots, credentials |
| Research/CI | Model experiments, deterministic fixtures, comparison, tests, package verification | Claims of physical/game qualification from synthetic results |

DeckBild exports a small versioned local interface; Lab consumes it. No reverse dependency on the Lab UI, no duplicate scheduler or duplicate new-report uploader. Legacy already-persisted reports may drain during migration; never create a new standalone DeckBild report. A failure of Lab, network or observation must not break normal rendering. DeckBild retains a normal product Apply action, but no FSR-diagnosis toggle or report send/copy button. Keep existing product functions.

## 2. One action and lifecycle

One primary action in Lab: **Messung starten** when idle, **Messung stoppen** when active. Game running or not, the same action starts a uniquely identified run. No separate FSR/hardware test controls in normal operation. Existing authorization management is separate from measurement.

State machine: idle -> preparing -> active (environment, isolated hardware, FSR, waiting game, gameplay) -> stopping/finalizing -> saved -> delivery pending -> remotely confirmed. A failed stage does not make the entire report disappear. Stop is an idempotent finalization request, never destructive cancellation of already collected data. Game exit may also finalize. A second start cannot overwrite a pending run or prior receipt.

- Before launch: automatic preparation of the qualified passive observer, with compatible existing product profile and verified Steam options; run isolated workloads only with positive evidence of an idle game environment. Gameplay collection begins automatically. Do not start a game or close it for the user.
- During gameplay: immediately begin available live collection. Never replace a loaded DLL, inject into an arbitrary live process, or run synthetic benchmarks concurrently. A previously loaded compatible observer can attach to this measurement's fresh interval; otherwise mark the missing data with the exact reason. No promise of retroactive capture. For full live start/stop, the future qualified passive producer must already be present in supported game launches and respond to a local session signal at safe render boundaries, with negligible idle overhead. It is not yet a delivered capability for arbitrary games.
- Stop: freeze the run's observed interval, collect a bounded snapshot of complete valid samples, retain every completed and partial stage, write a durable report, then arrange automatic delivery. Do not require game exit to save currently available data. If a safe profile restoration needs the game closed, defer and track it; do not silently claim restoration. Never overwrite user edits made since the original profile snapshot. No automatic relaunch.
- Restart: recover durable state and queued reports, finalize interrupted work explicitly, and reconcile any owned temporary profile/cleanup obligation before a new incompatible run. No silent rerun, no duplicate delivery.

### Selected game-native upscaling (owner decision, 2026-12-02)

Witcher 3's native FSR with DeckBild set to Spielstandard is the preferred real-game test route because the owner reports better visual quality than the forced OptiScaler FSR 3.1 path. This is a subjective user observation, not an objective benchmark or evidence of the game's exact FSR provider version. Never replace the native upscaler, modify DLLs/INI/Steam launch options, or silently disable FG in stock sessions. Preserve all selected profiles; the qualified adapter may only instrument an already explicitly applied compatible FSR 3.1/FG-off profile. All other profiles use non-invasive performance observation and explicitly report unavailable internal render telemetry. Isolated FSR hardware tests are independent synthetic evidence and must not be attributed to the native game renderer. Full native FSR motion/depth/dispatch access remains a distinct research integration gate.

## 3. Fixed investigations and required evidence

Each protocol revision has stable stage IDs, fixed workload definitions and units. Availability can block a stage, not erase it or silently substitute a different workload. Keep separate synthetic and real gameplay evidence. A stage can be passed, partial, failed, blocked or cancelled; explicit reason and coverage accompany its data. Every run includes the same slots.

| Stage | Investigation and evidence |
|---|---|
| environment | Device, adapter, driver/runtime, plugin/model/backend revisions, game/API, actual provider, render and output geometry, FG state, supported sensors and profile provenance |
| hardware | Existing fixed model workloads and hardware variants; measured GPU latency distribution, memory/allocation and supported capabilities; original hardware fixtures and repetitions remain pinned |
| fsr | Actual official FSR compatibility and provider, parity/model-off reference, model-on response, temporal/reset behavior, separate GPU timing; fixed supported output cases 1280x800, 1120x1080 and 1600x900; no live FPS inference from synthetic workload |
| gameplay | Frametime and FPS distribution, CPU/GPU utilization, clocks, power, temperatures, memory where supported; actual FSR dispatch/context/provider, render/output size, depth and motion-vector metadata, exposure/jitter, resource formats/state declarations, host bindings, queue/submission/lifecycle metadata; report coverage, resets and unsupported fields explicitly |
| summary (derived) | Per-stage outcomes and reasons, provenance, completeness, limitations; distinguish measurement from renderer qualification; no invented metrics or claims of visual improvement |
| delivery (transport) | One durable canonical report per run, bounded validated structured payload and content hash; confirmed remote receipt; retry without creating duplicates |

Image quality research is separate from telemetry: reproducible source/reference/model-off/model-on comparisons, temporal stability, disocclusion, ghosting, artifacts, exposure and HUD protection, model performance and budget. Never equate numerical difference with improved visual quality. Active neural execution requires independent owner/state/lifetime/restore/fence evidence, performance and actual game qualification.

## 4. Data and safety contract

Only the existing explicitly authorized private Lab repository is eligible. No credentials, paths, raw logs, screenshots, process environments or raw frame buffers in the transfer. Canonical JSON is sufficient; compression is optional and must preserve validated content and compatibility. Use bounded sampling, stable units and a versioned schema. Record unavailable or rejected streams and reason codes rather than fabricating zeroes. A failed upload preserves the local receipt; success only after content-bound confirmation. No shared writable log or unauthenticated remote service. Narrow same-UID local IPC with peer check, bounded input, run ownership, explicit operation allowlist and no shell.

## 5. Release gates

- One primary Start/Stop in Lab; no diagnosis/report controls in DeckBild; normal product functionality unchanged.
- Start before launch and while a game runs; stop during preparation, benchmarks, waiting and gameplay; rapid repeat clicks and duplicate stop; short/failed/no-data sessions all yield explicit terminal outcomes.
- Preserve collected samples, validate log ownership and freshness, reject stale samples and malformed or incomplete tails, handle rotation/truncation safely. Distinguish missing observer, missing file, no backend samples, unsafe file and unavailable IPC.
- Game remains running on stop; never perform synthetic work concurrently with gameplay, never hot-replace a loaded DLL; test safe rollback and recovery separately.
- Persist report before delivery; offline, invalid credentials, network failure, restart and retry; no duplicate, secret leak or public transfer.
- Pin exact compatible pair, verify package contents, unchanged binaries unless intentionally qualified, regression suite and actual updater validation; only publish tested packages and verify their availability through regular update routes.
- Real Steam Deck verification still required for physical and in-game claims. UI, CI simulation and WARP evidence are not device qualification.

Current development target: DeckBild 0.3.78 / Lab 0.4.31. Live snapshots for already instrumented sessions, explicit blocked isolated workloads and preservation on stop are development work; universal always-ready passive observer and safe automatic profile rollback remain open unless proven by tests. No active Realism effect is authorized by this protocol.
