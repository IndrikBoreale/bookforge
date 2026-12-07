# M22: Automatic style-model retraining

- Status: done
- Spec: [retrain](../features/retrain.md)

Automatic style-model retraining: detects enough new approved text per language/genre, trains incrementally in WSL2 when the GPU is free, evaluates against the active adapter on a fixed held-out set and swaps only if better, with versions and rollback.

## Decisions

- Default mode `propose` (automatic is opt-in), automatic runs 01:00-06:00 after 30 min idle with a 2 USD cap for neutral versions, local deterministic evaluation (held-out loss and style-score AUC) decides the swap, no Claude judging in M22, training never runs during an autopilot run.
