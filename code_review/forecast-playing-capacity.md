# Forecast playing-capacity correction

Self-review against AGENTS.md correctness, API resilience, responsiveness, data honesty and structure priorities. The referenced CODE_REVIEW_GUIDE.md is absent from this repository.

## Finding and correction

The user's end-of-matchup forecast could omit eligible playing players with open legal slots whenever their marginal selected-category score was negative. Shooting and turnover focus made this especially pronounced. Opponents already filled maximum legal playing capacity, producing an asymmetric volume comparison.

A deterministic reproduction used identical two-player rosters over two dates and the selected five STL/BLK/TO/FG%/FT%. Before the fix the user received two starts and 30 PTS while the opponent received four starts and 90 PTS. New regressions failed before the fix for this focus and another shooting/turnover focus, with both empty and already-banked totals.

Both sides now fill maximum legally matchable playing capacity. User focus still ranks players for contested slots; the opponent retains its independent all-nine objective and frozen start ledger. The same policy drives baseline forecasts, pickup counterfactuals, displayed daily decisions and move arithmetic. Help and search-policy metadata disclose this assumption. The UI retains the legacy bench-reason label so older saved results remain interpretable.

The weighted-shooting regression now compares the actual current roster's 41/90 FG with the replacement's 44/85, and the replacement reduces TO by three. Previously the test assumed the current player was benched and incorrectly described the replacement as adding one turnover relative to that scenario.

## Boundaries and risks

Schedules, actuals, provider normalization, rates, out/IR filtering, started-game reservations, positional eligibility, transaction guards and missing-data gates are unchanged. No NBA requests or extra search passes were introduced. Matching remains bounded and greedy by category rank; it does not claim a global weekly optimum. A real manager can deliberately bench players to protect ratios/TO, but that behavior is no longer silently presumed by the default forecast. More projected starts can lower shooting percentages and raise TO as well as increasing counting stats.

The supplied clipboard screenshot establishes the reported display, not private roster correctness. Firefox access was denied and the configured league rejected an unauthenticated public read. Exact corrected private-team totals therefore remain unverified. The local development server was restarted to load the Python change; HTTP checks confirm the frontend proxy and backend are available on port 5173. The restart cleared its in-memory ESPN session; a fresh connection and forecast are required.

## Validation

- New identical-roster tests reconcile every primitive, start count and weighted shooting result in both baseline and projected scenarios across four focus choices and two actuals states.
- Existing lineup tests retain position/capacity, out/IR, started-game, schedule and crowded-focus behavior; the negative-focus test now requires the available legal start.
- Frontend: 168 tests, lint, format, typecheck and production build passed.
- Real HTTP browser integration: four tests passed across Vite proxy and production build, including desktop/mobile rendering, daily decision arithmetic, changing publications and late cancellation.
- Full Python suite: 576 passed; Ruff passed. Coverage: game_center 96%, webapp 100%, combined 97%, above the configured 93% gate. One existing BoxScoreTraditionalV2 deprecation warning remains.
- CI follow-up: the opponent HTTP suite still asserted the previous help text. Updated it to verify both teams fill legal slots, user focus ranks crowded slots, and the opponent ranks all nine categories. Both opponent HTTP cases and all six progressive-search HTTP cases pass locally; frontend lint, formatting and types pass. Forecast code is unchanged by this follow-up.
