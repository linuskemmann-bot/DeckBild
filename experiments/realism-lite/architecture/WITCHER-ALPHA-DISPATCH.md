# Witcher alpha: qualify the actual rendering entry

Goal: first playable native pre-FSR neural alpha, not universal runtime coverage.

The pinned OptiScaler FSR31FeatureDx12 seam is already compiled, but the live
caller passes a null owner. The existing actual FSR recorder fixture uses
a separate direct recording/provider/replay sequence. This workflow exercises
the exact same RealismGameDispatch::Invoke wrapper used in the OptiScaler seam
with the real pinned AMD SDK, model weights, owner list and actual consumer
dispatch, not just a compile check. It requires the existing 24-frame bit-exact
comparison, 12 actual owner lifecycle receipts, exact fallback pointer/status,
exactly one provider invocation and no second manual restore. The fixture
provides owner evidence only for resources and commands it owns.

Scope: WARP/fixture, no game runtime or physical AMD GPU execution, no release.
The real game path still requires actual input metadata/semantics, host owner
and generation/queue lifetime evidence. Do not construct an owner from passive
metadata. Do not activate the game seam or change game files.
