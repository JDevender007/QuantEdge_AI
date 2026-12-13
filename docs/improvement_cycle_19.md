# Improvement Cycle 19 (2026-12-13): operating runbook consolidation

No code changes. `docs/operating_runbook.md` now consolidates the full
operational surface in one place: environment prerequisites (shared
env, repo-root rule), data/features/labels/fundamentals refresh
commands, model evaluation discipline and promotion gates, event
backtests and research scripts, paper-clock operations (resume
priming, partial-bar guard, audit persistence, SIGTERM finalize,
weekly `paper review`), a one-table evidence summary across all
cycles, and known limitations/open items. Verified against the live
CLI (`--help` surface) and current clock state (7 ok cycles, Sunday,
0 bars processed, snapshot 2026-12-13T14:32Z).

Forward evidence remains the only open evidence channel: the clock
awaits the next completed trading bar (Mon 2026-12-14 close) for its
first fills under the partial-bar guard.
