# Phase 0.5.0 — paired 3D teacher
Original synthetic scene generator (Node.js, no dependencies). No NVIDIA model weights or images.
```sh
node render-pairs.mjs --self-test
node render-pairs.mjs --generate ./dataset
```
The generator creates 12 training scenes (seeds 10–21) and 4 validation scenes (22–25), at 96×60. The two images share exact camera, surfaces, geometry, and base material. Output data is JSON, row-major, RGB normalized sRGB. Depth is distance along the camera ray, not conventional clip-space depth. Normals are world-space unit vectors. Invalid background is explicitly masked.

Input: simple diffuse lighting and a hard-shadow visibility term.
Target: nine fixed area-light samples, material-dependent diffuse/specular response, eight short-range occlusion rays, and directional ambient fill. Not full path tracing, physically calibrated materials, realistic skin, or human geometry. Sphere material IDs are illustrative proxies only. The target is a controlled shading teacher, not a reconstruction of DLSS 5 output.

Self-test (16 scenes at 64×40) passed: 40,960 pixels, 36,992 valid geometry pixels, all 36,992 with teacher differences, 1,651 geometry pixels with partial area-light visibility. Checks array sizes, color bounds, valid depth and normals, background passthrough, nontrivial changes and determinism. No student training yet, no gameplay data, no GPU performance.

Next: train small convolutional student with RGB residual output; evaluate held-out scenes versus identity, include depth/normal model only as privileged-input upper bound (real game availability not assumed); render previews and test edge bleed. Scene generator must expand beyond spheres (faces, cloth, terrain, complex geometry) before visual quality conclusions. The 12/4 split is only a smoke-test dataset, not sufficient for generalization.

## Phase 0.5.1 — first trained spatial RGB student
Files: train-student.mjs and student-v051.json. Original CPU JavaScript training (Adam, 2,200 batches of 48 samples, fixed RNG seed 90317). 12 training scenes (10–21), 4 validation scenes (22–25), 8 independent test scenes (101–108), each 96×60. Fixed 3×3 RGB neighborhood centered at 0.5, 8 ReLU features and 1×1 RGB residual output. 251 trainable scalars, 240 MACs/pixel. Inference clamps residual to +/-0.35 and RGB to [0,1]. No depth or normals required for this first RGB-only model. 
Results normalized sRGB channel MAE (identity / per-channel affine fit on training set / student):
- validation: 0.02226358 / 0.02413900 / 0.01176475
- independent test: 0.02199618 / 0.02383795 / 0.01131432
- test geometry only: 0.02394142 / 0.02497227 / 0.01167057
- test background: 0 / 0.01101133 / 0.00728599
Student improves mean error on all 8 test seeds compared with identity. Background error is a failure: teacher sky is exactly unchanged. Models are trained on the same limited sphere/plane scene family; no human geometry, real games, physical relighting, or cross-family generalization demonstrated.
Compute estimates for network only: 15.36M MACs at 320×200; 61.44M at 640×400; 245.76M at 1280×800. Excludes downsample/upsample, edge-aware reconstruction, GPU data movement, dispatch overhead and other passes. No compiled shader, measured latency or compatibility claim.
Reproduce with node train-student.mjs new-output.json (refuses overwrite). Frozen weights saved in student-v051.json. Next gate: protect unchanged regions and edges using independently evaluated confidence/geometry gating, diversify scene geometry and lighting (including faces), validate low-resolution residual reconstruction on full-resolution pairs. Do not select or tune using the fixed test seeds. No runtime or main branch modifications.

## Phase 0.5.2 — resolution-reduced residual reconstruction
Files reconstruct-v052.mjs and reconstruction-v052.json. Frozen v0.5.1 weights, no retraining. Render at 192x120; area-average RGB into full/half/quarter linear-resolution grids, infer bounded RGB residuals, reconstruct via bilinear or color-guided 4-neighbor weighting, add to original full-resolution RGB. Guided weights use squared sRGB distance and a low-weight confidence gate. No geometry input required for guided path. Oracle masks known background and is diagnostic only.
Independent scene seeds 201–204 (validation) and 301–306 (test), disjoint from v0.5.1. Same limited synthetic scene family. Test mean scene MAE (off/native/half bilinear/half guided/quarter bilinear/quarter guided): 0.02539745 / 0.01478110 / 0.01355367 / 0.01339065 / 0.01726805 / 0.01687278. Edge MAE off/native/half guided/quarter guided: 0.05920136 / 0.04623843 / 0.04214892 / 0.03953780. Background error remains 0.00647275 at half guided; unchanged baseline is zero. Half guided best overall in both splits; quarter guided best edge MAE among tested non-oracle variants but higher overall error. Native inference uses smaller relative receptive field than training (96x60), so half beating native is not evidence that lower resolution is intrinsically superior. No tuning on test seeds. 
For 1280x800, half resolution 640x400 requires 61.44M model MACs vs 245.76M native; quarter 320x200 requires 15.36M. Reconstruction overhead and actual GPU timings excluded. Tests on small CPU images only; no full 800p or game quality claim. Next: diversify scene family (including face-like geometry), implement confidence/background preservation and actual GPU pipeline. No runtime, HDR, temporal, or main-branch change.

## Phase 0.5.3 — cross-family character transfer test (failed)
New files render-faces.mjs, evaluate-faces.mjs, face-transfer-v053.json. Original stylized ellipsoid busts with labeled facial regions, hair, eyes, iris, brow, cheeks, nose, jaw, lips, neck and clothing. Seeded camera, geometry proportions, skin-color proxy and light variation; same analytic teacher lighting as earlier. These are geometric test fixtures, not realistic humans, skin scattering, or DLSS 5 reference images.
Ran frozen v0.5.1 RGB model without retraining on 8 new bust scenes (501–508, 96x80), 61,440 pixels, including 9,067 partial-light-visibility pixels. Shape/range/normal/depth assertions passed. Overall normalized channel MAE: unchanged 0.01684551; student 0.02237404 (+32.8%). Region metrics:
- eye (211 pixels): 0.05703554 -> 0.18066561
- iris (64): 0.01668774 -> 0.17191557
- hair (1974): 0.00847068 -> 0.06364860
- face (1327): 0.04581676 -> 0.06531590
- cheek (1122): 0.03452472 -> 0.02233570
- nose (416): 0.03104693 -> 0.02801821
- jaw (1003): 0.04779147 -> 0.03060818
- clothing (5080+ pixels; exact count in JSON): 0.02864978 -> 0.01911401
- background (24469): 0 -> 0.01050033
These are numerical errors, not perceptual ratings. Some facial regions have very few pixels (lips only 14), so do not generalize. The old model fails the cross-family test and must not be presented as a character enhancement. Geometry is unchanged by the render generator, but that is not proof of perceptual identity preservation after inference.
Next: train on diverse paired scenes with protected-region losses, more varied materials and independent fresh scene seeds; include eye/iris and background regressions as release gates. Use these observed failures as development diagnostics, not untouched future test data. Consider higher-quality licensed character meshes for subsequent reference rendering. No new student weights trained, no GPU execution, no runtime or main-branch changes.

## Phase 0.5.4 — mixed-scene RGB student with protected-region training
Files train-mixed-v054.mjs, student-v054.json. Original 3x3 RGB convolution 3->12, ReLU, 1x1 12->3 RGB residual, 375 parameters, 360 MACs/pixel. Inference uses only RGB, residual clipped to +/-0.15; region labels used for training only. 12 sphere and 16 stylized bust training scenes; 8 validation and 12 test scenes, disjoint fresh seeds (stored in JSON). 5,200 Adam updates, batch 64, balanced scene-family draws, half of face draws stratified by region; correction penalty 5 for background and 2 for eyes/iris/hair/brows/lips. Model chosen before test evaluation; no test-seed tuning.
Held-out test normalized RGB-channel MAE (identity / old v0.5.1 / new v0.5.4):
- Sphere family: 0.02223620 / 0.01167057 / 0.01594055. New model improves on identity but is worse than specialist old model.
- Bust family: 0.01611941 / 0.02302999 / 0.01519786. New model improves on both baselines.
- Bust eye (159 pixels): 0.05580581 / 0.17706607 / 0.04379060.
- Iris (48): 0.01497286 / 0.17783765 / 0.01289304.
- Face (975): 0.04426941 / 0.06410097 / 0.02832319.
- Cheek (832): 0.03506726 / 0.02334812 / 0.01839389.
- Hair (1457): 0.00832256 / 0.06492775 / 0.01687764. Still worse than identity.
- Background (18580): 0 / 0.01049640 / 0.00060868. Greatly reduced, not eliminated.
- Ground (18502): 0.02555619 / 0.02740550 / 0.02827842. Worse than both.
Rare-region sample counts are small, and only synthetic ellipsoid scenes are used. No perceptual or identity-preservation claim. These are development results, not release acceptance. Do not tune on these test seeds.
Network-only cost at 640x400: 92.16M MACs per image; at 320x200: 23.04M. 50% more model MACs than v0.5.1, excludes all reconstruction/dispatch costs. Low-resolution reconstruction for the new model not yet validated. No shader compile, hardware test or runtime/main-branch change. Next: diversify beyond analytic primitives, use licensed realistic character meshes and richer scene/material/lighting references; validate protection and GPU execution before claiming a DLSS5-like appearance.

## Phase 0.6.0 — offline path-traced teacher preparation
New render-blender-pair.py for Blender 4.2+, and validate-dataset.mjs for Node.js. Suitable source assets identified from official publisher pages:
- Blender Studio Human Base Meshes 1.4.1 (CC0): https://www.blender.org/download/demo-files/ — realistic head geometry, not necessarily realistic textured skin.
- Einar (CC-BY): https://studio.blender.org/characters/einar/v1/ — detailed realistic character, required credit "Einar Rig (CC-BY) Blender Foundation | studio.blender.org". Verify the exact CC-BY version and individual dependency licenses before use; no asset downloaded or redistributed.
- Poly Haven (CC0): https://polyhaven.com/license — candidate materials, environment lighting and props.

Prepare a trusted local .blend with one subject, camera, lighting and packed textures. Assign object pass indices manually if needed. Example for the CC0 base mesh:
```sh
blender --disable-autoexec -b prepared-head.blend --python-exit-code 1 --python render-blender-pair.py -- output/head-a head-a train --source-url https://www.blender.org/download/demo-files/ --license CC0-1.0 --credit "Blender Studio and community contributors"
node validate-dataset.mjs --self-test
node validate-dataset.mjs output/*/manifest.json
```
Renderer keeps geometry, camera, materials, lights, samples and random seed fixed, changes path transport bounce limits. Both input and target are scene-linear multilayer EXR, requested depth, normals, diffuse color and object indices; no view-transform conversion, no consumer-ready tensor preprocessing yet. It is an indirect-light teacher, not a perfect DLSS 5 imitation or a raster game renderer. Need additional paired examples of changed material/shadow fidelity and verified EXR geometry alignment. Use distinct subject assets across train/validation/test, not random crops of the same identity. Manifest records source credit/license, scene hash, dimensions, and per-file hashes. Validator rejects duplicate pairs, cross-split asset/scene leakage, invalid metadata, identical file hashes and missing splits. CLI also checks actual file hashes/sizes, but does not inspect EXR pixels or identify duplicates disguised by altered asset IDs. Eight in-memory metadata self-tests passed; file-integrity CLI and Blender render execution not tested. No assets or new trained weights published. Blender and bpy absent locally; pip installation failed because network DNS unavailable. Next gate: run renderer in an actual Blender environment, inspect paired EXR passes/visuals, collect multiple distinct subjects, convert to training tensors and train a new student. Main branch unchanged.

## Phase 0.6.1 — EXR-to-tensor pipeline and external render smoke test
New prepare_tensors.py reads the explicitly selected Blender view layer (default ViewLayer), checks file SHA-256/size against the manifest and requires full, zero-origin image windows. Combined RGB, depth, normals and object indices must be present. Rejects mismatched geometry masks, depth/normals, object IDs, invalid shapes, nonfinite RGB/normal/index, and no useful color difference. A shared, fixed scene-linear shoulder and sRGB transfer produces normalized RGB input/target and RGB residual; this is a research SDR proxy, not Blender AgX or HDR output. Writes compressed NPZ with source metadata, valid-depth mask, depth, normal and object indices. Geometry passes remain privileged training/validation data, not a claim of runtime availability.
```sh
python -m pip install numpy OpenEXR
python -m unittest -v test_prepare_tensors
python prepare_tensors.py output/head-a/manifest.json output/head-a.npz --layer ViewLayer
```
Ten local NumPy unit tests passed (proxy bounds/monotonicity, reconstruction, depth, normals, object ID, invalid background depth, identical colors, nonfinite colors, shape and validity mismatch); Python syntax checked. Actual OpenEXR read/write not tested locally: bpy/Blender and OpenEXR bindings absent, pip could not locate OpenEXR. No real character assets fetched.
Added smoke-blender.py (original synthetic sphere/wall/area-light scene) and branch-only GitHub Actions workflow .github/workflows/realism-teacher.yml. Workflow attempts Python 3.11 / bpy 4.2.0 / OpenEXR install, local tests, paired 96x64 Cycles renders, actual EXR conversion and NPZ assertions, then publishes a short-lived synthetic test artifact. Workflow committed; execution/result not yet confirmed. No new weights, realistic rendering or GPU result claimed. The next acceptance gate is a successful end-to-end render/conversion run and inspection of outputs, then independently licensed realistic character assets. Main branch unchanged.

## Phase 0.6.2 — verified render CI and NPZ student
Verified successful GitHub Actions run https://github.com/linuskemmann-bot/DeckBild/actions/runs/46335806762 (commit ff609f2, job 141575752559). All steps succeeded, including 10 tensor unit tests, actual Cycles paired renders, EXR conversion and NPZ assertions. Logs show 96x64 RGB pairs, 5,565 valid geometry pixels, normalized proxy residual MAE 0.0344884. Artifact synthetic-render-pair (776,466 bytes, 7-day retention) uploaded successfully. Synthetic fixture, not a realistic character.
New train-npz-student.py directly loads prepared NPZ pairs, extracts 3x3 RGB features and trains a 375-parameter residual CNN with Adam. Normal mode rejects duplicate pixel pairs, asset/scene cross-split leakage, and missing train/validation/test splits; only train data updates weights. Labels/masks used only for training penalty, not inference. Reports per-pair MAE and changes in teacher-nearly-unchanged regions. One-pair --smoke mode accepts only original synthetic CI fixture, checks training-set fit, and marks output smoke_only; not a generalization test or release candidate. Updated workflow starts a new render-to-training integration run https://github.com/linuskemmann-bot/DeckBild/actions/runs/46336090126 (status in progress at initial check). No realistic asset acquisition or model training claimed; next obtain licensed varied subjects and inspect their matched render pairs. Main unchanged.

## Phase 0.6.3 — verified training integration and first textured head scan experiment
Confirmed run 46336090126 (job 141576639834) succeeded through rendering, EXR conversion and student training. Single synthetic training fixture normalized RGB MAE 0.03448841 identity -> 0.01402153 fitted student; near-unchanged region mean change 0.00255671 (1,359 pixels). This is in-sample smoke fitting, not generalization.
New render-head-scan.py and separate realism-head-scan.yml use Infinite 3D Head Scan by Lee Perry-Smith, CC BY 3.0, conversion by Morgan McGuire and Guedis Cardenas, Unity adjustments by Keijiro Takahashi. Verified upstream License.txt and Git tree at 150b6c46ebb6a011b93ed2e0fee9b612df78281b. Downloads only four pinned source files in CI and validates exact byte length and git blob hash; no source binaries committed. Imports FBX, normalizes mesh bounds, uses original color and bump textures with original DeckBild material/lighting setup, attempts four cardinal camera views (orientation must be visually checked), and renders paired Cycles EXRs at 256x160, 64 samples. CI converts each pair to NPZ and makes side-by-side previews with source attribution/license. All four views share one asset identity and train split; they cannot establish held-out character quality. No automatic training on the scan, no confirmed new render result yet. Distinct subjects required for evaluation; main unchanged.

## Phase 0.6.4 — confirmed head-scan rendering and stronger appearance teacher
Verified head-scan run 46336333526 / job 141577410246: all steps successful; four 256x160 paired views, 43,825 valid geometry pixels total (11,121 / 10,002 / 12,570 / 10,132). Normalized RGB proxy residual MAE per view 0.00221151 / 0.00217646 / 0.00161836 / 0.00184074 (mean 0.00196177). Artifact 15340750144 (12,361,705 bytes, seven-day retention), including comparison PNGs. Images not independently visually inspected in this turn. Low mean signal (including background) motivates a controlled appearance teacher; it is not a perceptual assessment.
Added optional --appearance-teacher in render-blender-pair.py, enabled only in render-head-scan.py. Input uses area light dimensions reduced to 8% (minimum .01 scene units) and zero skin subsurface weight; target restores original dimensions and skin subsurface weight. Existing bounce profiles remain. Geometry, camera, textures, light position and nominal power stay fixed; manifests record appearance settings. This ablation intentionally changes shadow softness and material response, not an actual DLSS 5 output. Default renderer remains unchanged. New CI run requested by branch commit b128ab0; result not yet verified. No new asset identity or trained weights; visual inspection and independent character assets still required. Main branch unchanged.

## Phase 0.6.5 — appearance teacher regression and isolated shadow experiment
Run 46336534656 (job 141578051439) rendered all four views but failed tensor conversion on view-1: strict normal pass mismatch. View-0 passed with 11,121 valid geometry pixels and all-image normalized RGB MAE 0.00896473, versus 0.00221151 previously (about 4.05x signal on that view). Remaining views not validated; no full dataset, no training or quality claim. The combined light-size/subsurface change is a candidate cause, not an established explanation for the mismatch.
Split the experiment: --appearance-teacher now varies light size only, preserving original subsurface weight in both profiles; --skin-ablation explicitly opts into the previous combined change. Normal tolerances unchanged. prepare_tensors.py now reports mismatch pixel count/max component delta and separates geometry/background MAE from whole-image MAE. Updated head-scan CI triggers on renderer/converter changes and retains diagnostic artifacts on failure; failed output is not approved training data. New run pending confirmation. Next acceptance gate: all four pairs pass strict geometry checks, inspect comparison PNGs, compare foreground/background signal, then expand with independent character assets. Main unchanged.
