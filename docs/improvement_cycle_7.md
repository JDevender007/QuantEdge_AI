# Improvement Cycle 7 (2026-12-13): wider NSE announcement-date coverage

## Probe findings

Cycle 6 left 115 quarterly / 112 annual periods unmatched, concentrated
in 2025/26. Sampling the worst symbols (NESTLEIND, TRENT, ASIANPAINT,
GRASIM, ETERNAL, HINDUNILVR) showed three missed filing patterns:

1. **Ordinal dates** — "quarter and half year ended 30th September 2026",
   "year ended 31st March 2026" (GRASIM/TRENT outcome-of-board-meeting
   texts). The parser now accepts st/nd/rd/th suffixes and comma variants
   ("31st December, 2025").
2. **Terse texts** — "Results for the quarter and nine months ended
   31st December, 2025 is enclosed" (HINDUNILVR) contains no "financial
   results" phrase. The parser now also accepts `results … ended <date>`
   within 100 chars, and `(period|quarter|year|month(s)) ended`.
3. **Earnings-call intimations** — "Intimation of Earnings Conference
   Call for the quarter and financial year ended 31st March, 2026" is
   filed *before* the submission; texts containing "intimation of" are
   now excluded (the Apr-30 outcome filing correctly wins).

## Spurious-match guard

The wider patterns initially matched one impossible case: ADANIENT's
Dec-2024 quarter bound to a Feb-2024 filing (lag −327d) via a
future/comparative-period mention, shadowing the genuine Jan-2025
submission. `parse_result_announcements` now drops announcements dated
before their period end (IST date), so genuine filings win earliest-wins
selection. The feature-level guard from cycle 6 remains as a second line.

## Coverage after refetch (2026-12-13)

- Announcement rows: 4,325 → **4,577** (77 symbols, zero fetch failures)
- Quarterly matched: 828/943 (87.8%) → **887/943 (94.1%)**, median lag 31d, min 4d
- Annual matched: 581/693 (83.8%) → **600/693 (86.6%)**, median lag 44d, min 0d
- Remaining unmatched concentrate in 2015 annuals (pre-electronic filing
  texts often empty) — those keep the +60d fallback.

## Re-evaluation (PIT universe, v4 features)

| Evaluation | Result |
|---|---|
| ML single-split | LogReg test +0.61%, XGB +3.76%, LGBM −6.37%, CatBoost −8.07%, RF −12.91%; majority +5.86% still best; no gates pass |
| Walk-forward OOF | LogReg bal-acc 0.367, sim −19.4% (PF 0.84); LGBM 0.355, sim −32.7% (PF 0.80) |
| Positional event | 51 trades, PF 1.06, +0.43% — identical to cycle 6 |

Coverage and timing are now close to the information limit of the
public filing text; the remaining gap is empty-text legacy filings.
No evaluation outcome changed materially.
