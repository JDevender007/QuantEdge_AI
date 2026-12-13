# Improvement Cycle 14 (2026-12-13): triple-barrier target diagnostic

## Question

All ML targets so far are fixed-horizon direction labels. The label
pipeline also emits path-dependent triple-barrier outcomes
(`barrier_label`: +1 take-profit +5% first, −1 stop −3% first,
0 timeout at 20 bars; RELIANCE mean exit 7.9 bars). Is that target
more learnable — and tradable?

Method: single-split LogReg + LightGBM with `--target barrier_label`,
PIT panel, v4 features, exact-date fundamentals; unchanged
validation-only gates.

## Results

| Model | Val BA | Val PF | Test BA | Test sim | Gate |
|---|---|---|---|---|---|
| LogReg | **0.4045** | 0.933 | **0.4294** | −1.97% (PF 0.98) | fail (PF, net) |
| LightGBM | 0.3653 | 0.848 | 0.3449 | +5.70% (PF 1.07) | fail (PF, net) |

LogReg barrier classification is the strongest yet seen (vs 0.376 best
across direction horizons, cycle 12) and beats the majority baseline
on validation BA — but validation profit factor (0.93) and net return
still fail the gate, and its test sim is negative. LightGBM's positive
test sim pairs with the weaker validation PF, the familiar
val/test divergence.

## Caveat and verdict

The shared simulation is a daily-rebalanced 1-bar-hold sim, which does
not match barrier semantics (hold up to 20 bars to TP/SL/timeout). A
faithful event-style barrier-hold simulation would be required before
any promotion consideration; every rule strategy evaluated faithfully
in the event engine so far (swing PF 0.94, positional 1.06) failed to
clear PF 1.2. **Not adopted.** Recorded as the one classification
bright spot, with economics unproven.
