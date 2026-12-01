# Waiver data recovery — observed Nov 30, 2026 ET

## Causal finding

Safe native Firefox inspection of the already open `http://127.0.0.1:5173/fantasy?fantasyTab=waiver` succeeded. The browser automation host was unavailable, but native accessibility exposed the current page. No credential store, cookie export, session response, authentication change or ESPN transaction was accessed. The user's existing dev processes were not started or restarted; the primary checkout was not modified.

The live lineup-day menu identified **Nov 30–Dec 6**, not an earlier example week. The connected page showed a selected team and actual opponent, current official-scoring basis, 895 sampled candidates / 89 qualified, and `search.evaluations=0`, `stop_reason=required_inputs_unknown`, `phase=finished`, `complete=true`. Here “complete” means the local search stopped, not that projection inputs were complete. This is a required projection-input block, not evidence of expired continuation, authentication loss or insufficient candidate search time.

Expanded notes named nine opponent players with unknown remaining schedules. The source reason was **“NBA Cup dates/opponents are not yet fully assigned”**; NBA schedule enrichment was unavailable and ESPN fallback was used. The current page's official-scoring basis was complete for both teams, while NBA reconstruction was explicitly partial. A normal **Refresh league** reproduced the same blocker with new source timestamps: official scoring fetched at `2026-12-01T03:50:17.084695+00:00`, market fetched at `03:50:15.252502+00:00`. Saved output remained visible/read-only during the refresh and returned afterward. This rules out a stale saved UI alone as the explanation at that observation.

The display said “7 adds left”; that display alone is **not** independent verification of the current period's usage source. No real `used=0` is inferred or supplied. The regression's `used=2`, cap 7 and remaining 5 are explicitly synthetic. No acquisition declarations or settings were changed in the live page.

The same retained public feed verifies **Nov 23–29**, but fails **Nov 30–Dec 6** as the Cup holes enter the requested horizon. That reproduces the date-dependent trigger for “why now.” The earlier private UI was not observed; attributing the user’s historical transition to the weekly rollover is an inference supported by this same-input comparison, not a captured prior account session.

## Public source proof and demonstrated defect

`public-schedule.json` is the original public, unauthenticated ESPN season schedule response, fetched once at `2026-12-01T03:49:42.605014+00:00` from:

`https://lm-api-reads.fantasy.espn.com/apis/v3/games/fba/seasons/2027?view=proTeamSchedules_wl`

Its SHA-256 and the exact before/after outputs are in [coverage-comparison.json](coverage-comparison.json). There are eight teams with 81 assigned regular-season games and 22 with 82. The existing coverage algorithm identifies unresolved Cup holes intersecting this matchup. The holes remain unknown; a missing game is never treated as zero games.

The demonstrated defect is narrower: the Cup-hole loop ran against **every** team whenever **any** team had fewer than 82 games. Consequently GSW (ESPN team 9), with all 82 reciprocal assignments, lost its schedule because of a six-day break Dec 1–7. Base `f8419cb8cfe7b843c9ebd6ddb69f71dd34f37810` verifies only 21 teams on this unchanged public input; the fix verifies all 22 fully assigned teams. It does not certify the eight incomplete inventories. A test also corrupts a reciprocal observation to prove an 82-game count cannot bypass structural checks.

This public source independently corroborates the live reason. It does not export or reproduce the private account snapshot, and does not prove every private roster's exact field values or a complete private plan after this patch.

## Implementation and verification

- Limit the Cup-gap heuristic to the team's own incomplete inventory. All season bounds, counts, reciprocal observations, calendar anchors, post-Cup assignment safeguards and true missing schedules retain their checks.
- Use the accepted plan's failed `projection_metadata.schedule_coverage` to show a compact Cup explanation beside Retry and in the empty ordered-plan area. Other missing inputs retain their existing state; reconnect and stale-result messages retain priority. Retry keeps the existing bounded refresh behavior.
- No optimizer math, dated starts, ten-slot legality, tipoff locks, official/banked scoring, weighted percentages, lower TO, pickup qualification, core protection, all-nine/five-category outcome policy, opponent capacity, acquisition verification, search lifetime, caching, provider I/O or connection lifecycle is changed.

`tests/test_waiver_schedule_recovery.py` uses the original public schedule plus explicitly synthetic league/roster/counters through real ASGI routes, normalization, adapter and progressive search. It verifies retained complete-team schedules, withheld incomplete opponent schedules, current dates, verified synthetic counters, no ordered actions across a normal refresh, and a connected session. Existing backend and lifecycle suites cover the unchanged guards and saved-result behavior.

`LeagueFantasy.test.tsx` and `e2e/waiver-schedule-recovery.spec.ts` verify the compact cause outside collapsed analysis, honest unknown forecasts/no moves, retry and no false Cup diagnosis for other missing data. [Desktop](desktop.png) and [mobile](mobile.png) images are **synthetic UI proofs**, not captures of a recovered private plan. They were visually inspected.

Checks:

- `uv run ruff check .` passed.
- `uv run coverage run -m pytest` / `uv run coverage report`: **558 passed**, 97% combined; `webapp` 100%, `game_center` 96%, both above their separate 93% floor. One existing NBA deprecated endpoint warning. Full log: [python-tests.txt](python-tests.txt).
- `bun run lint`, `bun run format:check`, `bun run typecheck` passed.
- `bun run coverage`: **155 tests / 25 files passed**. `bun run build` passed. Log (trailing whitespace trimmed): [web-tests.txt](web-tests.txt). Exact original retained at `/Users/kash/.local/share/multplx/.multplx-homes-2bf4cbefadc55a81/NBA_WAIVER_DATA_RECOVERY/data/evidence/web-tests.raw.txt`.
- `E2E_PORT=4297 bun run e2e -- e2e/waiver-schedule-recovery.spec.ts e2e/waiver-workspace.spec.ts e2e/waiver-plan-diagnosis.spec.ts`: **4 passed**, isolated test server. Full log: [browser-tests.txt](browser-tests.txt). Pre-existing screenshot outputs regenerated by those suites were restored; only new scoped images are retained.

## Limits and delivery

The live account still had genuine missing schedules after normal read-only refresh. This patch recovers the demonstrated fully assigned-team data defect and explains the continuing source blocker; it does not manufacture a plan or prove a private-account recovery. Exact source SHA, canonical PR and check state are recorded in the task-bound delivery evidence. Publication is separate from human merge and deployment. `CODE_REVIEW_GUIDE.md` is absent in this revision; the scoped self-review is retained at `code_review/waiver-data-recovery.md`.
