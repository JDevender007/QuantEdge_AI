# P4 - Liquidity Features & Capacity

Pre-registration: `experiments\2.0_phase1\configs\p4_liquidity.yaml`. Symbols: 50. Selection is validation-only; test can veto, never promote.

## 1. Feature ablation

| Model | Feature set | #Feat | Val bal-acc | Val PF | Val net | Test bal-acc | Test PF | Test net | Approved | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| logistic_regression | baseline | 77 | 0.3700 | 1.0430 | 10.30% | 0.3625 | 1.0011 | -0.53% | False | baseline |
| logistic_regression | liquidity | 81 | 0.3702 | 1.0254 | 3.20% | 0.3597 | 0.9592 | -5.11% | False | KILL |
| lightgbm | baseline | 77 | 0.3718 | 1.1264 | 61.29% | 0.3584 | 1.0578 | 6.30% | False | baseline |
| lightgbm | liquidity | 81 | 0.3687 | 1.0483 | 15.61% | 0.3539 | 0.9346 | -8.77% | False | KILL |

## 2. Capacity at the participation cap (descriptive)

Days to fill one position at 5% of the trailing median bar volume.

| Notional | Symbols | Median days | P90 days | Share > 1 bar | Share > 5 bars | Worst symbols |
|---|---|---|---|---|---|---|
| Rs 100,000 | 50 | 0.001 | 0.001 | 0% | 0% | TATACONSUM 0.0d, SBILIFE 0.0d, HDFCLIFE 0.0d, NESTLEIND 0.0d, BAJAJFINSV 0.0d |
| Rs 500,000 | 50 | 0.003 | 0.005 | 0% | 0% | TATACONSUM 0.0d, SBILIFE 0.0d, HDFCLIFE 0.0d, NESTLEIND 0.0d, BAJAJFINSV 0.0d |
| Rs 1,000,000 | 50 | 0.005 | 0.011 | 0% | 0% | TATACONSUM 0.0d, SBILIFE 0.0d, HDFCLIFE 0.0d, NESTLEIND 0.0d, BAJAJFINSV 0.0d |

## 3. Notes

- Delivery-volume features are out of scope: the free bar feed has no delivery data.
- `compute_position_size` gained an OPTIONAL liquidity cap (`max_bar_volume`, `max_participation_pct`); existing callers are unchanged.
- Capacity is a single-bar view; real execution splits across bars, so days-to-fill is the relevant scale, not a hard rejection.
