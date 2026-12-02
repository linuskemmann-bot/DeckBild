# Phase 15 — Actual host submission and bounded ownership

Status: design and passive observer only. No live model recording permission. The isolated physical FSR and timing receipts, the owner recorder and private history remain separate qualified evidence.

## Source boundary

Pinned OptiScaler: 90d9568d576d93ebb2d6c1c207596d21e9900651.
- FSR31Feature_Dx12.cpp: actual FFX dispatch, after host input setup and before restoration.
- ResTrack_dx12.cpp: two real ExecuteCommandLists call sites; queue selected by the host, not by the model.
- D3D12_Hooks.cpp and ResTrack_dx12.cpp: existing Close detours; duplicated successful Close observations may be nested.
- Queue hook installation is not universal with FG disabled. Passive diagnostic explicitly requests the existing queue hook, not the full HUD tracker.

The passive observer cannot prove generation, future queue, ownership, native frame or GPU completion. Do not feed its matched result to HostRecorder as positive admission evidence.

## Proposed next contract — late-bound actual queue

A prior frame's queue is not proof of the next frame's queue. Investigate binding the retirement receipt to the real submission instead of guessing that queue at recording time:

1. Observe successful Reset and assign a monotonic list generation; require a verified open, non-bundle list and serialized recording. Canonical COM identity must stay alive.
2. Before recording, validate the entire descriptor and host state-restoration contract; reserve bounded scratch/history dependencies, including descriptor heaps, PSOs, and a private fence created on the exact device. Do not require a fictitious queue pointer.
3. At actual ExecuteCommandLists, validate the exact generation occurs once in the original host batch and the real queue is DIRECT on the device. Call original host submission unchanged. Only a successful private queue Signal after that call may produce a retirement receipt; a CPU fence Signal cannot count.
4. Retain all dependencies until actual fence completion **and** successful Reset/other positively established prohibition on resubmission of that generation. Repeated execution of a closed list before reset must retain its dependencies and require a new covering receipt. Do not reset resources merely because one fence completed.
5. For gaps, ambiguous identity, device removal, failed signals, unexpected queues or missing lifecycle events: disable recording for the process. Preserve in-flight references; no blind alternate dispatch, no CPU wait inside a hook. The unchanged FSR path is safe only *before* any model command is recorded. Do not claim a rollback of already-recorded commands.
6. Start with one bounded in-flight slot and permit skips. Prove a safe reset/history restart strategy before enabling frequent correction; real engine scheduling might make one slot too restrictive. A real-game timing budget needs to include history copies, state changes, and allocations, not just the previous isolated 4.75 ms model delta.

## Remaining blockers

- Exact original list generation and actual owner contract, including concurrent/repeated submits, reset and teardown.
- Complete render state restoration, not merely upstream restore methods returning true; verify descriptor heaps, graphics/compute root signatures, root arguments including partial constant updates, and PSO.
- Actual game input semantics (native frame, pre-UI, encoding, depth, motion convention, state, FG off). Passive scalar observations cannot prove all of these.
- Practical typed FP16 color and depth/motion formats as used by the game. Do not silently reinterpret typeless resources.
- Rollback-able first game candidate, offline single-player only, explicit opt-in, no global patching.
