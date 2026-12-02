# Realism RGB parity and material/HUD qualification — 2026-12-02

Research only, not a Decky release. Current installable release remains v0.3.72; original weights unchanged. No physical Steam Deck test or original NVIDIA output comparison.

- Actual D3D12 RGBA8 copyback: hard cutoff replaced by smooth transition; all four cases max one code error vs CPU, separate FP16 stage readbacks, off/denied/flat/alpha/duplicate-submit gates passed. Quality failed because metal regressions persisted. Commit d5b964726c4193d66aab43f267b765d4a19b33cd, run 46829660985.
- Minimal RGB pipeline and one slot: actual WARP test explicitly confirms 3 needed PSOs only, single slot, route isolated. Repeat parity 4/4; general D3D12, ring, compatibility, proxy startup CIs passed. Commit c0d0630959cc0588c8f54e07b59026535e53a962; run 46829987136. WARP software time at 256x160, not Deck GPU timing.
- Metal training: 3 variants, 2 new layouts, all clean protected region gates passed; preselected metal_guard passed 2/4, overlay regressions remained. Commit ec1dd4abec892524ba945bb816d63a6bb12c2f66, run 46830560677.
- HUD training: 3 more variants, 2 new layouts and 6 clean/overlay/radial cases. Preselected hud_preserve passed 5/6; garden standard overlay still fails. Commit bcd8a1af1a21fa8d682ec6395b09cbbae85b8323, run 46831155158.
- No gate relaxation, no new model shipped. The next priority is verified scene-before-UI routing or explicit bounded UI protection; RGB-only training cannot guarantee HUD identification. Real device stability remains unconfirmed. Keep release channel unchanged.

All images are independent synthetic Blender appearance targets or GPU copybacks, not DLSS 5 screenshots. No proprietary vendor weights or game data.
