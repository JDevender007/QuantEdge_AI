"""Label generation (Phase 4): future returns, direction, volatility,
triple-barrier targets, overlap checks, and purged/embargoed splits.

Invariant: a label at bar t may use bars > t (that is its target), but a
feature at bar t may never use bars > t. Evaluation splits purge any
training label whose future window reaches into validation/test.
"""
