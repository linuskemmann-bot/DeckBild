# DLSS-NR 310.9.16.0 alignment — independent DeckBild research

The NVIDIA-signed original is a reference, not a redistributable DeckBild component. The earlier exact PE/provenance audit and new resource identity audit operate on the pinned DLL only as data. No payload export, loading or conversion is performed by CI. Published converter metadata identifies the original and optimized resources; matching hashes verifies identity, not quality or permission.

## Transferable mechanisms
- A multiscale encoder/context/decoder topology with residual links, not a direct recreation of the 31-block graph or attention weights.
- Separate local tone and structure composition controls. Zero intensity is exact identity in our design.
- Frame-context features evaluated at low resolution, higher-resolution edge/detail recovery. No assertion that RGB features reproduce 3D geometry.
- Fused/grouped arithmetic and mixed precision only after parity and actual measured improvement. Keep stable single-slot lifetime, bounded allocation, memory guard and rollback.
- Prefer verified pre-UI/pre-FG metadata when available. Do not equate swapchain-only RGB to true engine geometry.

## Why not ship the original AMD conversion?
Pinned OptiScaler-RDNA2NR docs/model profiles: https://github.com/shakhbazian/OptiScaler-RDNA2NR/tree/6f12bd873f684c97d3a799c79148de16e40326f2
The published optimized 31-block graph, 216 MiB prepared package and mixed balanced 540p result (17.8303 ms, 758440902 bytes owned buffers including weights) are not Deck measurements. The backend is a Windows HIP transport for D3D12, not a SteamOS Vulkan backend. Original weights remain vendor assets. User-provided legitimately obtained reference data and applicable permission are required for any actual model conversion or teacher-output study. No third-party model implementation copied.

NVIDIA first-party description: https://developer.nvidia.com/blog/whats-new-for-game-developers-dlss-5-with-3d-guided-neural-rendering-nvidia-ace-updates-and-new-rtx-kit-capabilities/
October optimized model: https://www.nvidia.com/en-us/geforce/news/dlss-5-faster-ai-model-hogwarts-legacy-rtx-spark-laptops/
