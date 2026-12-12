"""Ensemble layer (Phase 8): validation-selected blending, calibration,
regime-aware selection, and uncertainty rejection.

Discipline: base probabilities are produced by models fitted on train;
ensemble weights/meta/thresholds are fitted on validation; test is
evaluated exactly once at the end of the runner.
"""
