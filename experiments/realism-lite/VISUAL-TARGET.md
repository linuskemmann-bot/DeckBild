# Visual target — DLSS 5-inspired DeckBild Realism
Clarified by user 2026-11-30: the target is conspicuously more lifelike characters, facial contours, shadows, lighting and materials, not merely a sharper picture. Steam Deck OLED real-time viability remains a constraint.

## References (visual guidance, not training data)
- NVIDIA GTC showcase: https://www.nvidia.com/en-us/geforce/news/dlss5-breakthrough-in-visual-fidelity-for-games/ (Resident Evil Requiem, Hogwarts Legacy, Starfield)
- NVIDIA research, 2026-09-01: https://research.nvidia.com/labs/adlr/DLSS5/ (one-step pixel-space diffusion, rendered frame, motion vectors, temporal state, appearance priors)
- NVIDIA developer blog: https://developer.nvidia.com/blog/whats-new-for-game-developers-dlss-5-with-3d-guided-neural-rendering-nvidia-ace-updates-and-new-rtx-kit-capabilities
- Where Winds Meet: https://www.nvidia.com/en-eu/geforce/news/where-winds-meet-dlss-5-3d-guided-neural-rendering-out-now/
No NVIDIA code, weights or reference images copied into this repository.

## Acceptance targets
1. Character identity, expressions and silhouette preserved. Faces show plausible form, skin response and local shading rather than sharpened pores, excessive contrast or invented features.
2. Contact shadows coherent with geometry; preserve light direction, shadow detail and highlights. No halos, crushed blacks or uniform darkening.
3. Distinguish material response where reliable geometry/material information exists. Avoid claiming true material inference from RGB alone.
4. Motion stability and HUD/text preservation, including camera pans, cutscenes, hair and foliage. HDR is a separate gate.
5. Blind A/B screenshot and video comparisons in Witcher 3: dialogue close-up, forest, interior, wet stone, clothing/armor. Compare to baseline and existing Classic/Local Light/Neural Realism. Report visible gains and regressions before claiming success.
6. Existing Lite budget: <=5% native FPS loss and <=1 ms added GPU time at 800p (targets, not measured). More expensive variants must have their own measured costs; no hidden lowering of game quality.

## Architecture correction
Current Classic, Local Light and 49-parameter MLP only approximate luminance adjustments. They are baselines, not a DLSS 5 equivalent. The depth experiment is a contact-shadow heuristic. Keep them separate and disabled by default.
Next research: obtain matched render pairs with known geometry, normals, lighting/materials and a higher-fidelity teacher (e.g. original synthetic scenes rendered with path tracing). Test normal-guided shading and compact spatial residual networks at reduced resolution; validate on independent scenes. Prefer game data when reliably available, fail closed otherwise. A universal final-frame filter cannot reliably infer hidden scene state. Do not copy DLSS weights, promise equivalent appearance, or add an expensive generative model without benchmarking. Temporal and skin-specific changes require real validation before user-facing release.
