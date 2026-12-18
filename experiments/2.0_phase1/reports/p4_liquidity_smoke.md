# P4 - Liquidity Features & Capacity

Pre-registration: `experiments\2.0_phase1\configs\p4_liquidity.yaml`. Symbols: 5. Selection is validation-only; test can veto, never promote.

## 1. Feature ablation

| Model | Feature set | #Feat | Val bal-acc | Val PF | Val net | Test bal-acc | Test PF | Test net | Approved | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| logistic_regression | baseline | 77 | 0.3718 | 1.0613 | 11.42% | 0.3530 | 0.8921 | -25.37% | False | baseline |
| logistic_regression | liquidity | 81 | 0.3726 | 0.9743 | -11.51% | 0.3602 | 0.8586 | -30.67% | False | KILL |

## 2. Capacity at the participation cap (descriptive)

Days to fill one position at 5% of the trailing median bar volume.

| Notional | Symbols | Median days | P90 days | Share > 1 bar | Share > 5 bars | Worst symbols |
|---|---|---|---|---|---|---|
| Rs 100,000 | 5 | 0.001 | 0.001 | 0% | 0% | ASIANPAINT 0.0d, ADANIENT 0.0d, APOLLOHOSP 0.0d, ADANIPORTS 0.0d, AXISBANK 0.0d |
| Rs 500,000 | 5 | 0.003 | 0.004 | 0% | 0% | ASIANPAINT 0.0d, ADANIENT 0.0d, APOLLOHOSP 0.0d, ADANIPORTS 0.0d, AXISBANK 0.0d |
| Rs 1,000,000 | 5 | 0.006 | 0.009 | 0% | 0% | ASIANPAINT 0.0d, ADANIENT 0.0d, APOLLOHOSP 0.0d, ADANIPORTS 0.0d, AXISBANK 0.0d |

## 3. Notes

- Delivery-volume features are out of scope: the free bar feed has no delivery data.
- `compute_position_size` gained an OPTIONAL liquidity cap (`max_bar_volume`, `max_participation_pct`); existing callers are unchanged.
- Capacity is a single-bar view; real execution splits across bars, so days-to-fill is the relevant scale, not a hard rejection.
