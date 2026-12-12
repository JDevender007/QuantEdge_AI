"""Market regime detection (Phase 7): rule-based, clustering, HMM detectors.

All detectors are fitted on the train segment only and predict causally
bar-by-bar. The HMM uses manual forward filtering (never forward-backward
smoothing, which would peek at future observations).
"""
