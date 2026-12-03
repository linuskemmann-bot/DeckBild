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
