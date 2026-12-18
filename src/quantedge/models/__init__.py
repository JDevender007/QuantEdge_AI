"""Model training/evaluation (Phase 5).

Models are trained on train split only, gated on validation, and only
then measured on the untouched test split. No model can place orders;
artifacts start as `experimental` in the registry.
"""