# Improvement Cycle 11 (2026-12-13): filing-PDF quarterly history — feasibility probe (deferred)

## Question

Screener quarterly history starts Sep 2023 (13 quarters), so quarterly
fundamental features exist only from ~Nov 2023 announcements. Could
pre-2023 quarterly results be recovered from the original NSE filing
PDFs (which also carry as-first-filed values, avoiding Screener's
restatement channel)?

## Probe (RELIANCE, TCS; quarters Jun/Sep/Dec 2019, Mar 2020)

- Attachments are **ZIP archives** (1.7–17 MB each) containing one
  results PDF (20–36 pages: cover letter, auditor reports, results
  statements, segment results, press release).
- PDFs are text-extractable with `pypdf` (probe-only dependency in the
  shared env; not used by project code). SEBI's standardized Reg-33
  format gives consistent statement columns (current quarter, prior
  quarter, same quarter last year, YTD, prior YTD).
- BUT extraction quality varies by filer: TCS tables extract row-wise
  yet with OCR-style digit corruption ("40,672. 40,338 38, SOl",
  "PROFlr", "cax"); RELIANCE segment/EPS pages scramble column order in
  extracted text; standalone and consolidated statements are bundled
  together; some filers' PDFs are scanned images (no text layer).
- Scale: ~28 quarters × 77 symbols × ~5 MB average attachment ≈
  **10 GB+** of downloads, plus per-company layout validation.

## Decision: defer indefinitely

A reliable parser would need layout-aware table extraction, OCR for
scanned filings, and per-company/per-era validation — with silent
wrong-column errors posing a data-integrity risk (the project's
non-negotiable is no bad data). Expected research gain is low:
fundamentals with clean data (cycles 3/6/7) produced no tradable edge,
so extending quarterly coverage to 2016–2023 is unlikely to change
verdicts. Revisit only if a fundamentals edge emerges from current
coverage. The +60d fallback for the residual unmatched periods and
Screener's bounded restatement channel remain as documented.
