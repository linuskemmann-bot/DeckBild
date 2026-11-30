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
