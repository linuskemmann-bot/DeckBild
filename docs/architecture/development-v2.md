# Development architecture V2 — migration decision, 2026-12-08

Status: accepted direction, isolated shadow implementation. Existing production releases
DeckBild 0.3.95 and LAB 0.4.63 remain unchanged. No game activation, permissions
expansion, raw game-data capture, deletion of historical branches or automatic public
publication is authorized by this decision. A passing shadow receipt is not a release.

## Audit and objective

The inspected research branches contained 256 host, 71 LAB and 21 private workflow files
(348 in those three snapshots, not concurrently running workflows or a count of all
branches). Public main branches contained 5 and 1 workflows. The released LAB code was
assembled by overlaying the previous verified ZIP; root source was not a reliable
complete release checkout. Many pipeline transitions required a new chat/tool call.
Actual isolated Steam Deck GPU model probes improved 7.07984 -> 5.08424 -> 3.91764 ms
(44.66% reduction against the earlier original probe, not a simultaneous sustained
benchmark). This is progress, not the 2 ms complete runtime P95 goal. Actual safe
game owner/resource/descriptor/fence contract remains unproven.

The target is a shorter critical path to a playable fail-closed alpha, not the
largest number of commits, workflows, model variants, or synthetic test frames.

## Repository responsibilities

- DeckBild: native runtime, resource/owner contract, shader recipes, model factory,
  numerical validation and small source-controlled experiment plans.
- DeckBild-Lab: measurement, deployment/updater, receipts and UI; one coherent
  released source tree and stable package builder rather than per-version overlay scripts.
- DeckBild-Lab-Data (private): append-only measurement ledger on main; immutable
  content-pinned model and fixture registry and qualification evidence on separate
  controlled branches. Keep private assets private. Never treat a manifest from
  device telemetry as executable code or automatically grant a new binary execution.

Create integration candidates in one identifiable development branch per repository.
Keep experimental code and old published tags readable; do not merge all historical
branches or delete old evidence just to reduce file count. Consolidate only after
reconstruction and replay prove the new base. V2 work starts on
`experimental/pipeline-v2-2026-12-08` in each repository.

## Desired dependency graph

1. A versioned candidate plan names source revisions, model ABI and weight hashes,
   baseline, feature contracts, change classes, profiles, test requirements.
2. Fast compile/contract/unit checks; matrix for independently evaluated candidates
   and supported profiles. Native build once per eligible configuration, promote
   the exact tested bytes, not a rebuild with a different identity.
3. Software-native output/lifetime/restore/bypass checks and package qualification
   according to change class. Independent jobs execute in parallel; dependent jobs
   use needs and immutable artifacts, not chat polling.
4. Private suite prepares one authenticated bundle, checks actual packaged native
   transport and privilege handoff independently, and aggregates machine-readable
   receipts bound to candidate, manifests, CI run and revision. No raw image
   export, tokens or local paths in receipts.
5. LAB package review and release are distinct from model qualification and from
   game activation. Reuse unchanged package/protocol only under exact input keys.
   Future automatic release requires a trustworthy cross-repository gate handoff;
   do not grant new credentials, repo visibility, signing authority or write
   permissions broadly to achieve it. Existing verified release mechanism remains
   the fallback.
6. One deliberate on-device measurement for a meaningful batch of candidates,
   with automatic report return. Never demand a game start solely to measure an
   isolated model. A failed gate returns a structured reason; no unbounded retry.

## Change-aware test policy

| Change | Necessary evidence |
|---|---|
| Documentation only | syntax/link checks, no native rebuild |
| Same model, FP32 shader/layout | all relevant bit-exact controls and full-frame parity, edge/odd extents, resource lifetime, native ABI; real performance before declaring a speedup |
| New weights, quantization or architecture | weight/ABI validation, independent synthetic quality and temporal/guard regressions, CPU/GPU numerical equivalence within predeclared tolerances, device budget; never call a lossy change bit-exact |
| Runtime owner/bridge | full owner, list, queue, descriptor, resource state, restore, retirement and safe fallback qualification; actual in-game evidence before activation |
| LAB/updater/protocol/privileges | compatibility and old receipts, source/package integrity, real updater, non-root handoff and appropriate full packaged integration |
| Release | complete required gate set for the exact candidate, private payload checks, exact hashes and released-byte verification |

A prior receipt can only be reused when the complete relevant input fingerprint
(source, dependencies, toolchain, model, contract, profiles, fixtures and test code)
matches, and the receipt itself is still verifiable. Do not equate unrelated
software timings with AMD timing or skip a necessary gate to shorten the workflow.
Bound dependency/network timeouts with progress markers; a runner infrastructure
failure is distinct from a functional failure. One controlled retry is reasonable.

## Hardware evidence and alpha milestones

The current native probe is one active GPU frame. It is not a sustained benchmark.
Develop a separate fixture-only repeated measurement contract: report cold first
probe, warmup count, at least 20 warmed samples per variant/profile, median and
nearest-rank P95, matched order/alternating reference and candidate, reset/output
parity, adapter, power profile, temperature and clocks during the interval when
available. Report missing values, never infer FPS from isolated model ms. Measure
complete runtime P95 under defined loads separately from CNN-only timing. Do not
relax the production 2 ms or resource/owner guards to permit warm fixture probes.

Two parallel engineering tracks are mandatory:
A. compute/memory/quality Pareto improvement, prioritize measured stage cost;
B. safe real provider ownership, complete resource/descriptor lifetime and
fail-closed fallback. The latter is not proven by reading actual depth/motion
statistics or by a synthetic independent caller. Software/native fixture pass,
physical fixture pass, game review pass and runtime approval are different states.
Alpha acceptance requires stable actual game operation and a stated budget on the
target, not just another synthetic pass.

## Model lifecycle

The V11 original synthetic training is real (1107 float32 parameters, 11 logical
input channels, width 16, two dilated residual blocks, factor 2). The actual
training code freezes validation selection before reading independent test data.
Its limited synthetic quality gate is not proof of game visual quality; observed
metrics differ by region and temporal behavior. Preserve this distinction.

- Dataset manifests: content digests, renderer/source revision, source and target
  semantics, license, split by scene/family/identity, temporal ordering, depth and
  motion conventions, feature ABI, exact reset/visibility policy. Keep a sealed
  independent holdout; a viewed/tuned holdout becomes regression data, not blind.
- Version training configuration (seed, optimizer, loss, hyperparameters,
  dependency versions, data manifests), model topology/ABI and exported
  finite-array weights. No arbitrary pickle. Generate comparable quality and
  latency profiles rather than choosing a model by MAC count alone.
- Reuse already generated immutable data across model experiments; render only
  new/changed scene groups. Compare several controlled variants on validation,
  select on a quality/runtime Pareto frontier, freeze before independent test.
- Registry record includes original training archive, data provenance,
  model/packed-weight hashes, license, frozen selection/quality results,
  export parity and separate runtime/device approval state.
- The V11 model archive is now durably preserved in the private V2 branch;
  the 24 original input artifacts are catalogued (336,793,271 compressed bytes
  in their GitHub artifact metadata), not all archived. Future data storage
  should be deduplicated and content addressed, avoid bulk binary Git history.
  Select a durable storage scheme within existing authorized infrastructure,
  or request approval for new external storage. Raw gameplay capture and
  transmission are not authorized by synthetic dataset preparation. Existing
  live readback evidence is bounded statistics, not a training corpus.

## Migration and acceptance

Shadow replay of existing release is the reference test. Keep active LAB 0.4.63
and host 0.3.95 intact until new flow is proven. Introduce reusable components in
isolated branches, demonstrate exact reconstruction, then run a small next
candidate through the shared workflow rather than adding version-specific scripts.
Migration is incremental, reversible, and no new test is required from the user
just to validate CI organization.

Pilot components: generic LAB package builder, editable release source snapshot,
central gate manifest/receipt verifier, private shared-input suite, model registry,
common native source recipe. The generic full native compile/qualification matrix,
future model training job plan, warmed hardware harness, direct release from
canonical source, cross-repository release gate and game owner integration remain
separate acceptance tasks unless independently demonstrated in actual CI. Do not
describe a shadow pilot as a fully migrated production pipeline.

## Operating discipline

Use concise current-state and decision notes in NEXUS, link detailed machine
receipts and source commits rather than duplicating every log. Checkpoints at
completed work packages or changed decisions. GitHub handles deterministic
multi-step technical execution; chat is not the build scheduler. No unattended
assistant work is implied by a GitHub job continuing to execute.
