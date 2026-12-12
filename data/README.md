# Data directory

Phase 1: empty on purpose — no market data has been collected yet and none
may be fabricated.

Planned layout (Phase 2+):

- `raw/` — original provider files, never overwritten
- `interim/` — cleaned/normalised intermediate files
- `processed/` — validated research datasets (Parquet)
- `features/`, `labels/` — versioned feature/label datasets
- `external/` — benchmark/index inputs
- `sample/` — tiny fixtures for tests only

All contents except this README and `.gitkeep` files are git-ignored.
Timestamps: exchange in `Asia/Kolkata`, canonical storage in UTC.
