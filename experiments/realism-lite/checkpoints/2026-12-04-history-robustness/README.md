# Phase 11 — missing temporal history: completed research, no promotion

Date: 2026-12-04. [Training run 47351479538](https://github.com/linuskemmann-bot/DeckBild/actions/runs/47351479538), exact source 01646b2d5dd2e8427e7fcb3c8bcbfe683fb73697. Two 1107-parameter candidates, 200 steps each. The run completed successfully; neither candidate passed the predeclared promotion gate. Keep the phase10 blend-0.125 baseline (SHA256 02037681689532012d4ccd9a0f5d1679b1bf4630834335c6243a236cffdc289e). No runtime approval or new release.

| Moving-light historical regression | Baseline | Robust-light | Robust-preserve |
|---|---:|---:|---:|
| Clean relative MAE gain (%) | 3.286081 | 2.700625 | 3.025901 |
| Periodic missing history relative MAE gain (%) | 1.605069 | 1.335281 | 1.517577 |
| All history absent relative MAE gain (%) | 0.438457 | 0.341546 | 0.436885 |
| Periodic max temporal excess | 0.001096487 | 0.000742795 | 0.000884965 |

Interpretation: the selected phase10 model depends materially on useful history. Training with history dropout and a stronger trust-region penalty improves some temporal stress metrics, but sacrifices useful clean-frame correction. The original per-mode 2% aggregate gain and temporal/material/identity requirements were not loosened. Historical holdouts are not new independent blind evidence. Actual frame contents, temporal failure frequency, actual game integration and physical runtime performance remain unknown.

Next priority: use real render-resource evidence, not further blind width growth. Keep existing alpha weights; investigate a separately evaluated, source-only recovery/fallback policy for missing or unreliable history rather than silently promoting a weaker model. Keep any future training/selection distinct from archived regression tests; measure per-mode error and temporal excess before considering deployment.

The machine-readable summary is extracted from the successful CI log. Full training/regression receipts and both research weights remain in the CI artifact; this checkpoint does not claim that their binary weights are archived in Git.
