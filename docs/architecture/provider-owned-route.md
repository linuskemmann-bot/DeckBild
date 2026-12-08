# Provider-owned FSR scheduling candidate (research only)

The normal OptiScaler FFX API route still calls the original provider with no
OwnerCall. A foreign command list cannot become owned by observing it. This
alternative investigates the SDK's own job queue, not a hook into the signed DLL.

At SDK commit 7539ae8b6568ad29ed78a753404351daf3b5cca7 the FSR effect registers
input resources before scheduling jobs; the scheduleDispatch function maps
logical SRV role identifiers to registered resource indices. The DX12 backend
sets its own root signature and descriptor heap per compute job. Its job array
executes before dynamic resources are unregistered.

The prototype implements an all-or-nothing CPU queue splice against the actual
SDK FfxGpuJobDescription/FfxPipelineState types. It prepends explicitly owned
compute jobs and rewrites only the declared INPUT_COLOR SRV consumers. Original
FSR job order, outputs and unrelated bindings remain unchanged. Failed checks
leave the original array/count byte-identical. Unknown job types, indirect/static
descriptors, alias indices, stale generations, uninitialized intermediate reads,
missing retirement assertions and capacity exhaustion deny.

This is not a GPU execution or a real ownership producer. An SDK integration
must provide actual same-effect registration, physical-resource identity and
nonalias proof, safe descriptor/constant-buffer storage, exact view/plane states,
full output coverage, resource ring/fence retirement and validated model pipelines.
In particular an input color barrier in the original queue currently denies,
rather than moving or inventing a transition. The prototype does not implement
private recurrent history writes. The source checkout lacks at least one generated
shader-permutation header used by the provider's shader-blob translation unit;
a supported, reproducible provider build recipe is not yet demonstrated.
The source is not proof of the internals or equivalence of the signed 3.1.6 binary.

Next gate: compile an isolated provider build with a verified shader generation
recipe, add a simple identity-copy job through its own backend, compare exact
unmodified/bypass output and lifetime on synthetic D3D12 fixtures before adding
the trained model. No signed DLL patching, no release replacement, no game install,
no weakening of the existing 2 ms budget or owner gate. Preserve the current
qualified V11 and original provider route.
