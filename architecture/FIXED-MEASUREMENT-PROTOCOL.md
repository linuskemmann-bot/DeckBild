# DeckBild / DeckBild Lab — fixed measurement protocol

Status: agreed design, not an installed implementation. Protocol v1 must be
implemented and qualified before a new user-facing release.

## Product contract

- DeckBild configures the game, upscaler, and frame generation. The future
  optional neural rendering switch is a rendering setting, not a test.
- DeckBild Lab has exactly one primary measurement action: "Messung starten".
  No normal-mode hardware/FSR/adapter/copy/report-specific test buttons.
- A protocol version has a fixed ordered set of stages and fixed workload
  parameters. Never omit or substitute a stage because an adaptive selector
  thinks it unnecessary. Extend the protocol explicitly when development
  requires new data. No implicit experiment/profile changes.
- A run is identified by an immutable run ID, protocol revision, plugin
  versions and backend/model revisions. Each expected stage emits a result
  slot even on failure. Preserve raw unit definitions, units and status
  codes, so repeated results are comparable within a revision.
- Existing private Lab authorization is reused. No secrets, screenshots,
  raw logs, user paths or process environments in the unified upload.
  Local persistent outbox; automatic confirmed upload and idempotent retry.
  Do not call a queued report uploaded until remote confirmation.

## Fixed sequence, v1 implementation target

| Stage | Required output |
| --- | --- |
| 01 environment | Hardware/adapter identity, driver/runtime and versions; exact game/profile, output and render geometry, FG state |
| 02 hardware | Existing fixed Realism hardware workload, variants, repetitions and latency metrics |
| 03 FSR | Existing fixed FSR hardware compatibility/parity/temporal workloads at the three requested resolutions; provider, correctness and timing |
| 04 gameplay | Fixed observation schema: five passive FSR streams, binding and lifecycle metadata; frametime, FPS, GPU/CPU load and memory where supported |
| 05 summary | Same schema and stage slots, measurements and quality/coverage flags; explicit unsupported/blocked/failed/cancelled status and reason |
| 06 delivery | Persist a complete envelope (including unsuccessful stages); upload privately with content-hash receipt |

Hardware benchmarks run with the game closed, sequentially, not in parallel
with gameplay. The primary button begins the session; if the game is open,
require closing it before the fixed benchmark phase. Do not terminate it
automatically. After hardware phases the user can launch the game normally;
capture begins in the same session and ends at game exit. Show the current
phase and a cancellation option, not per-test start buttons. Cancelled or
blocked measurements are explicit in the envelope. New runs must not overwrite
previous unsent results.

The existing 0.3.76 passive FSR report is an input to the future envelope, not
evidence of a completed v1 session. No active renderer admission is inferred
from telemetry. Do not claim comparable gameplay timing across differing
gameplay scenes or resolution/configuration without marking the difference.

## Acceptance

1. Same stage IDs and workloads for every run of a given revision.
2. Partial failures retain all expected result slots with a reason; no
   silently skipped test and no auto-selection of a shorter protocol.
3. No synthetic GPU benchmark while a game is running. No forced game close.
4. Existing upscaling/FG settings remain reversible; no active neural
   execution without the separate qualified integration gate.
5. One local report per run, persisted through restart; private upload
   validated against an explicit allowlist and acknowledged remotely.
6. Regression tests cover stable plan, failure/cancel states, restart,
   duplicate delivery and the exact installed UI/RPC wiring.
7. Actual device run still required. Publish installable versions through
   the regular Gaming Mode updater and verify discovery and package identity.
