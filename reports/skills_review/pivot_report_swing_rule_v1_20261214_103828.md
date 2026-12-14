# Pivot Report: swing_rule_v1

**Generated**: 2026-12-14T10:38:28+00:00
**Source Strategy**: draft_swing_rule_v1
**Recommendation**: pivot

---

## Stagnation Diagnosis

**Triggers Fired**: 1
**Score Trajectory**: [62, 72, 65, 70, 76, 75, 68, 75, 66]

- **cost_defeat** [medium]: Edge too thin after costs (expectancy=-0.494, PF=0.81)

---

## Pivot Proposals

### 1. pivot_draft_swing_rule_v1_inv_cost_defeat_earnings_drift_pead

**Technique**: assumption_inversion
**Target Archetype**: earnings_drift_pead
**Entry Family**: gap_up_continuation

**What Changed**:
- signal: Inversion: horizon -> shorten
- horizon: 20d -> 7d
- risk: stop 0.04 -> 0.06

**Why**: Reduce friction exposure

**Scores**: quality=0.60, novelty=0.91, combined=0.72

### 2. pivot_draft_swing_rule_v1_inv_cost_defeat_statistical_pairs

**Technique**: assumption_inversion
**Target Archetype**: statistical_pairs
**Entry Family**: research_only

**What Changed**:
- signal: Inversion: horizon -> shorten
- horizon: 20d -> 7d
- risk: stop 0.04 -> 0.06

**Why**: Reduce friction exposure

**Scores**: quality=0.70, novelty=0.67, combined=0.69

### 3. pivot_draft_swing_rule_v1_reframe_cost_defeat_mean_reversion_pullback

**Technique**: objective_reframe
**Target Archetype**: mean_reversion_pullback
**Entry Family**: research_only

**What Changed**:
- signal: Objective reframe for cost_defeat
- horizon: 20d -> 5d
- risk: Criteria: win_rate > 55, expected_value_after_costs > 0

**Why**: Reframe to win rate maximization with smaller targets

**Scores**: quality=0.80, novelty=0.50, combined=0.68

---

## Summary

| Rank | Proposal | Archetype | Combined | Category |
|------|----------|-----------|----------|----------|
| 1 | pivot_draft_swing_rule_v1_inv_cost_defeat_earnings_drift_pead | earnings_drift_pead | 0.72 | exportable |
| 2 | pivot_draft_swing_rule_v1_inv_cost_defeat_statistical_pairs | statistical_pairs | 0.69 | research_only |
| 3 | pivot_draft_swing_rule_v1_reframe_cost_defeat_mean_reversion_pullback | mean_reversion_pullback | 0.68 | research_only |
