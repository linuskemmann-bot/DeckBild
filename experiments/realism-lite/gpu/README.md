# Portable Vulkan reference — 0.6.8
Experimental source only; not a Vulkan layer, Decky plugin, or gameplay-ready implementation.
- local-infer.comp: 8x8 workgroup, 3x3 RGB code-value neighborhood, 12 ReLU hidden features, 3 bounded residual channels. Flat v0.5.4 model (375 FP32 scalars, synthetic training, not the head-view diagnostic). 360 MAC/pixel. Alpha marks valid residual. No vendor-specific matrix extension.
- guided-composite.comp: low-resolution residual reconstruction via four RGB-guided samples, validity-mask gate and optional 3x3 boundary taper. Explicit SDR confirmation, enabled flag and mask mode 1/2 required; bypass otherwise. Mask is not a segmentation system.
- export-reference.py: 4096 independent CPU scalar/vector checks and FP16 storage error check, exports 1500-byte little-endian FP32 weights.
- CI: .github/workflows/realism-vulkan.yml attempts glslang and spirv-val validation plus CPU reference tests. No Vulkan dispatch or GPU timing test yet.

Host integration contract:
1. Full and low color inputs are normalized sRGB code values held in non-sRGB sampled formats (no automatic decode). Low resolution area downsampling supplied by host, not implemented. Source/destination images must be nonaliased. Require supported sampled/storage image formats, including RGBA16F storage support, and validate dimensions and descriptors.
2. Upload finite weights from verified v0.5.4 model, exact 375 float layout. Dispatch ceil(low width/8), ceil(low height/8). Synchronize compute writes to subsequent sampled reads with proper image layout and access transitions.
3. Full-resolution output and validity image must match source dimensions. Validity texture must be confirmed by host; unknown/missing mask or HDR -> skip effect at host, not just shader bypass. Do not equate any nonzero depth with a character mask. Same source alpha preserved modulo output precision.
4. Dispatch full resolution composite; synchronize for downstream read. No game API hook, frame generation integration, temporal processing, HDR conversion, actual GPU dispatch or performance measurement implemented.
5. The half-float output cannot guarantee byte-exact bypass; host must bypass both passes to preserve original image when off. Reject mismatched resources before dispatch. Model v0.5.4 remains research-only; it is not trained on multiple realistic identities.

Verified previous head-gate run 46337142961: identity full MAE .0072417315, ungated .0065069755, hard validity .0050349873, taper .0050286917. Background .0002872522 identity/hard/taper versus .0023356004 ungated. Foreground boundary .0319653628 identity, .0219499902 ungated/hard, .0215695878 taper. Same four held-out views of one identity; privileged Blender mask. No perceptual or GPU performance claim.

## Verified compilation
Run 46337417366 / job 141580862953 succeeded: both shaders compiled to Vulkan 1.1 SPIR-V and passed spirv-val; 4,096 CPU reference patches passed, max scalar/vector difference 9.04438e-8, max residual FP16 storage error 6.05136e-5. Exported 1500-byte model SHA-256 c34c3fb5255f8038b0f018574c0fbd1249ea3c120ed66637ce68d135c3ddd867. Artifact 15340197628 (7,831 bytes, 7-day retention). Compilation and CPU checks are not a GPU execution test. Next: standalone Vulkan dispatch harness, output parity and timings, then real AMD RDNA2 test. No stable release.
