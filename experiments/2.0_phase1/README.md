# QuantEdge AI 2.0 — Phase 1 experiments

Per the prompt §16 structure (user-approved name `experiments/2.0_phase1/`, avoiding collision
with completed cycles 25–34):

```
experiments/2.0_phase1/
├── configs/      # pre-registered experiment configs (written BEFORE any run)
├── datasets/     # dataset snapshots / content-hash manifests for run inputs
├── features/     # feature-set manifests per experiment
├── models/       # model artifacts promoted out of experiments/results/
├── predictions/  # prediction frames per run
├── backtests/    # backtest reports tied to 2.0 experiments
├── validation/   # statistical validation outputs (bootstrap, deflated Sharpe, PBO)
├── reports/      # phase deliverables & evidence excerpts
└── logs/         # raw run logs
```

Rules (inherited, non-negotiable): pre-register config before running; record seed, dataset
version, feature version, git commit, cost config; failed experiments stay in the register
(`EXPERIMENT_REGISTER.md` at repo root); test set never used for selection.

## Phase 1 contents

- `reports/phase1_evidence.md` — raw measured outputs of this phase (reproduction table,
  pipeline-health run, window-mismatch scan, test-suite counts).
- Run `20261218T131659` (v4 health check) lives in `experiments/results/20261218T131659/`
  per the platform's standard layout; referenced here for the record.

Phase 1 itself made **no changes to `src/`, `tests/`, or `config/`** — audit only.
