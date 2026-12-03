# Unified comparison campaign — staged development and acceptance

Status: research/test tooling, not a game integration or release. Extends
[ALPHA-COMPATIBILITY](../ALPHA-COMPATIBILITY.md), [DLSS5 reference protocol](DLSS5-REFERENCE-PROTOCOL.md)
and [physical AMD benchmark](PHYSICAL-AMD-BENCHMARK.md). These remain the
authorities for resource ownership, promotion budgets and provider provenance.

## One common workflow
1. Lab's existing single-button measurement produces the private canonical
   envelope. Bind its run/content hash and exact installed versions to the
   local test record. Unknown formats, state, native frame identity, pre-UI
   access and ownership are OPEN, never inferred from mapped DLLs.
2. Select a verified input route: native scene first; FFX/other managed adapter
   only if qualified; separate explicitly labeled presentation-only color route.
   Keep the model and common frame contract independent of upscaler name.
   Unsupported inputs stay unsupported. No auto-install or forced graphics
   profile changes; any native observer installation requires explicit consent.
3. Freeze candidate, shader hashes, route, model weights, output encoding,
   resolution, reset sequence and original source inputs. Run existing isolated
   shader parity, lifecycle, bypass and model-promotion tests. No quality
   claim from a nonzero output difference alone.
4. First visual alpha: separate default-off reversible build, explicit scope,
   on/off comparison using the same game save/scene, graphics settings,
   resolution, time/weather/camera where controllable. Native frames and FG
   results separated. First focus on stability, clean rollback, real visible
   output and protected UI; scope must match qualified evidence. Capture
   screenshots/short clips only on user authorization, locally, separately
   from the ordinary private metadata report. Matched game frame provenance
   must be established before quantitative pixel metrics; otherwise show a
   qualitative review only.
5. Controlled benchmark: freeze development and holdout scene families before
   selection. Same inputs, warmup/reset, color space and stage. Preserve
   actual rendered target, identity, our baseline, candidate and external
   references as distinct roles. Use previous validated temporal reprojection
   and material metrics on the exact matched dataset; do not treat unwarped
   consecutive-image changes as flicker.
6. Reference adapter: official supported NVIDIA execution, unofficial NVIDIA
   client, community port, and synthetic control have distinct provenance.
   Compare only output lanes that genuinely match. If an official provider
   does not expose a compatible replay, run a separate supported-game study
   or mark unsupported. No vendor binary or weights redistributed, no
   automatic external execution or training on reference output.
7. Physical performance: same actual device/driver, fixed workload/extent,
   timing scope, warmup and repetitions; GPU pass cost distinct from game
   frametimes and native FPS distinct from generated FPS. Compare RTX versus
   Deck quality only where matched; no cross-device speed winner. Existing
   model-promotion policy is still authoritative. Record unavailable metrics.
8. Decide and freeze: regression + blind holdout, hardware budget, route
   evidence and restore test; explicit release approval. If any gate fails,
   preserve stable channel and publish evidence of the failure, not a
   silently weakened threshold.

## Implemented now
- comparison_campaign.py: validated hash-bound plan, explicit missing/failed
  cases, provider provenance, scope/device/workload timing comparability.
- comparison_review.py: bounded local capture reader, per-frame proxy/linear
  metrics, HTML side-by-side previews and JSON; no fake motion metric.
- comparison_replay_adapter.py: existing target-free replay + exact frozen
  blend-0.125 model and independently rendered target. No new model training.
- test_comparison_campaign.py + realism-comparison-campaign.yml: regression
  and existing-corpus actual model execution.

The receipt is operator-declared, not authentication. Static, proxy temporal,
scene-linear and game capture remain separate lanes. The review does not
execute or verify an NVIDIA implementation; timing gate does not produce
physical measurements; matched game capture is intentionally disabled until
its alignment contract is verified.

## Next two bounded passes
A. Add adapters for existing Lab report and raw/temporal replay receipts,
   retaining original checks and evidence IDs. Define alpha candidate
   manifest and non-destructive rollback gate; no new renderer assumptions.
B. Add authorized local capture/import and reproducible device benchmark
   pairing with the existing temporal metrics. Prepare explicit optional
   provider adapters behind the common contract, then qualify actual route
   after the device evidence. Do not invent a DLSS5 runner or API before
   compatible supported software is available.

## Alpha campaign checkpoint (2026-12-03)
- `comparison_lab_adapter.py` imports the exact private canonical Lab envelope
  using the trusted released Lab validator and existing analysis module.
  The original outbox SHA256 is required; blocked stages and missing inputs
  remain distinct. The derived context is local; it does not grant route
  or model execution permission.
- `alpha_campaign_gate.py` binds the candidate package, stable rollback package,
  model and shader hashes, revision, route, extent and default-off/FG-off
  policy. Each receipt is tied to the exact candidate; physical preflight
  records must also match the Lab report hash. Local evidence artifact hashes
  are checked. Artifact content is still an attestation, not automatic proof.
- Isolated build review requires shader parity, exact bypass, lifecycle and
  package rollback. Physical trial checklist additionally requires verified
  actual route/owner/state/lifetime/encoding/native order, route-specific
  geometry and pre-UI proof or explicitly accepted presentation HUD scope,
  owner authorization and rollback preflight. It is not install approval.
- Physical game acceptance and promotion remain separate and subsequent.
  No physical quality/timing proof is required before preparing a build
  review, but none is inferred from that review either.
- The latest recorded device run is still Lab 0.4.36 with stock DX12 mapping,
  blocked hardware/FSR stages and unavailable depth/motion statistics. Its
  metadata can be used to prioritize routes, not to choose one automatically.
  No raw private device report is committed or included in CI.
- Qualification: [run 47083196284](https://github.com/linuskemmann-bot/DeckBild/actions/runs/47083196284)
  validated the earlier comparison campaign. The alpha campaign workflow
  separately tests the actual released Lab 0.4.37 package with synthetic
  legacy/current canonical envelopes. No alpha package published.

## Central evaluation pipeline — 2026-12-03
The existing campaign and alpha modules now share one local evaluation entry
point, `comparison_run.py`. It reads a frozen workspace and produces one new
result directory, never modifies the input captures, and never starts a game,
installs a candidate, executes an external provider or uploads anything.

Example from the architecture directory, with already-qualified original
dataset and frozen weights:
```sh
python comparison_replay_adapter.py dataset weights/blend-0.125.npz workspace
python comparison_run.py workspace result --dataset dataset
```
For a lawfully obtained, locally produced legacy proxy replay output:
```sh
python comparison_reference_adapter.py workspace/plan.json dataset workspace/replay external converted --features color --authorized-reference --binary-sha256 ACTUAL_SHA256
python comparison_run.py workspace result-with-reference --dataset dataset --reference converted --authorized-reference
```
Use actual declared provider input features and hashes; do not copy the example
feature list if the provider uses other inputs. A legacy binary-or-model hash
does not by itself establish the actual executable identity. The synthetic
control is only a pipeline test, never a stand-in for official output.

Optional `--alpha` points to a locally prepared candidate/evidence directory;
`--timing A B A_JSON B_JSON` pairs existing provider indices and scope-validated
timing receipts. These stages remain not_run when data are absent. Visual
review requires full identity coverage and marks missing provider output
partial. Temporal/material evaluation reuses the established corpus visibility
and reprojection checks only after exact replay/hash/settings verification.
Game capture remains a separate lane until alignment is established. Use
local-only, authorized qualitative review for non-aligned screenshots.

Output: summary.json, visual/report.json, visual/review.html and review PNGs,
optional temporal.json and alpha-readiness.json. The HTML images are review
previews, not measurements of HDR pixel values. Every provider retains its
declared provenance; synthetic controls, unsupported cases, actual physical
timings, external reference and runtime approval are never interchangeable.
The integrated regression uses the pinned existing corpus and 1107-parameter
model, plus the old identity reference control. No external provider is run.
Qualification: https://github.com/linuskemmann-bot/DeckBild/actions/runs/47085312521 .

## Visual alpha capture and review checkpoint
`alpha_visual_review.py` freezes an authorized, local SDR screenshot plan
against the exact alpha candidate manifest and common graphics-settings digest.
The first smoke review should use two relevant scene categories (e.g. daylight
and HUD); the full review adds interior, foliage, night and movement.
For each category repeat the same save/position, camera, time/weather and
graphics settings as far as the actual game permits; use OFF, ON, ON, OFF
with identical settling procedure. Record unknown actual mode or unmatched
conditions explicitly. This order helps expose drift; it does not align frames.
The movement category is a qualitative screenshot check only, not a temporal
measurement or a substitute for an authorized matched video/replay.

Example:
```sh
python alpha_visual_review.py prepare alpha/candidate.json SETTINGS_SHA256 game-visual --scenes daylight hud
```
The prepare command creates plan.json and receipt-template.json, not images
or execution approval. After separately authorized capture and explicit mode
confirmation, create receipt.json from the template, fill exact image hashes,
settings identity and observed conditions; keep complete or missing slots.
Store SDR PNGs under captures/ with names like daylight-1-off.png.
No game capture is triggered by this tool. HDR or other color paths need a
separate verified encoding contract.
```sh
python comparison_run.py workspace result --dataset dataset --alpha alpha --game-visual game-visual --authorized-visual
```
The optional game-visual stage has its own HTML review and report. It reuses the
candidate identity, verifies capture hashes and removes image metadata in
review copies. It cannot grant alpha permission, infer quantitative pixel
quality, measure FPS or upload screenshots. Missing/unmatched captures remain
partial. No new Lab button or collection change. The pipeline qualification
uses synthetic screenshots, not actual game images:
https://github.com/linuskemmann-bot/DeckBild/actions/runs/47085893621 .

## Gameplay performance checkpoint
`game_performance_review.py` reuses existing canonical Lab gameplay reports.
No new Lab button, measurement mode, renderer dependency or private upload.
A local plan binds the alpha manifest, device/driver/power/configuration
fingerprint, scene, resolution, nominal capture duration and FG-off condition.
For the first controlled performance study use one reproducible scene, 120s
per capture, OFF/ON/ON/OFF, with the same warmup and settling procedure.
This is a later acceptance benchmark, not a prerequisite for exploratory
visual play. The ±5s duration and ±15% sample-time coverage checks are
initial protocol choices; do not silently relax them after seeing results.
Each capture is one existing Lab run. Record exact outbox digest, actual
mode, native frame identity and matched scene/conditions separately;
these are operator declarations, not independently verified GPU facts.
Freeze common configuration before capture; model ON/OFF is the intended
difference. Keep Lab version and requested graphics profile unchanged.
The optional stage accepts a partial gameplay envelope when its performance
data are complete, but never substitutes zero for missing performance.
No aggregated P95/P99 is inferred from segment histogram upper bins.
Retain segment bounds, frame counts, sample-weighted mean frametime and
FPS, slow-frame percentages, available sensor averages/maxima, equal-weight
run comparisons and repeat-run drift. Host sensor values are not model
allocations or model-only timings. Existing raw timing comparison retains
scope/device/protocol checks and now returns exact sample P99, mean, max
and deltas. Do not compare RTX vs Deck FPS as if hardware were identical.
```sh
python game_performance_review.py prepare alpha/candidate.json SETTINGS_SHA256 DEVICE_SHA256 daylight game-performance
# Populate receipt.json from the template and reports/1.json ... reports/4.json
# with the existing exact canonical Lab outbox bytes. Use actual declarations.
python comparison_run.py workspace result --dataset dataset --alpha alpha --game-performance game-performance --lab-modules TRUSTED_LAB_MODULE_DIR
```
The report remains local. The central output stage is distinct from
visual/replay and model-GPU timing. Synthetic tests exercise the released
Lab validator, not a device measurement or release qualification.

## Consolidated qualification checkpoint
Use `.github/workflows/realism-comparison-pipeline.yml` as the single
automatic campaign qualification workflow. It runs the current Lab/alpha,
visual and performance unit tests once, then the pinned corpus/frozen model
end-to-end comparison. Lab package and corpus/model checksums remain pinned.
The two former campaign-only and alpha-only workflows are retained as
manual-only targeted diagnostics; historical runs and artifacts remain
available. Native GPU and shader qualification workflows are independent
and unchanged. No release or game deployment is triggered.

The local comparison result now includes `index.html`, a single offline
entry page linking the available stages and reference status. Open it after
extraction. `integrity.json` lists SHA256 for the result files (excluding
itself); this detects accidental file changes when compared with a trusted
copy, not authenticity. The existing JSON schemas and optional input
paths are preserved. No new rendering model, measurement stage or plugin
controls were introduced. Next priority is actual input-route qualification
using device evidence; additional speculative tooling is not required.
Qualification: https://github.com/linuskemmann-bot/DeckBild/actions/runs/47087884342 .

## Qualification and device handoff
The optimization audit at run 47089359042 passed exact same-input visual,
material and temporal metric parity. Routine comparison qualification retains
unit and end-to-end gates; the old historical artifact audit is opt-in via
workflow_dispatch (verify_historical_parity). This avoids a perpetual
dependency on an expiring historical artifact and repeated redundant work.
The fused direct FSR research fixture passed 24 output frame comparisons at
run 47090077398, not a physical GPU result or game integration approval.
Next device step: existing Lab 0.4.37 unified measurement, all games closed
before start; wait for both isolated tests and the DX12 launch prompt, then
play stock FSR Quality with FG off for at least 120 seconds, stop, close game,
verify private delivery. A single run is sufficient for the next diagnosis;
no ABBA campaign, screenshot upload or manual observer installation yet.
The later four-run controlled benchmark now defaults to 120 seconds per
capture to match the released UI; explicit historical plans remain valid.
