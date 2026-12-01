# Visual Preview 0.1 — next release milestone

Target DeckBild 0.3.68, default off. Prioritize a visible, reversible Witcher 3
DX12 A/B, initially stock renderer, all FG off. Use existing independently
quality-checked axial SDR / direct HDR frozen models, not the failed experimental
multiscale candidates. This is presentation correction, not original DLSS 5,
not semantic relighting, and not the Vulkan 640x400 chain.

Pin actual startup-tested proxy artifact 15516810400, CI 46699095040
(commit 36caedd28fc90737f3a7c08919f3b551bc1f2b1c).
New host requires explicit native stage=effect, otherwise proxy-only.
Keep launcher bypass, warmup and timing stop intact. Package with existing
profile transactions and verify actual rollback, menu, hashes and source.
CI package only until evidence reviewed; a user-installable update must then
be a regular GitHub release (not prerelease), with no effect enabled by default.
No game start on actual Deck validated yet. No promise of 2–4 ms in D3D12.
