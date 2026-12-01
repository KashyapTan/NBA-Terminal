# Waiver schedule data recovery self-review

Scope: five-line schedule coverage fix plus compact UI cause selection. Original public evidence and live read-only observations are in `docs/evidence/waiver-data-recovery/README.md`.

Finding fixed: a global `any(count < 82)` guard caused the Cup-hole loop to invalidate a structurally complete 82-game team. The retained public response reproduces GSW being incorrectly removed. Skip only that heuristic for teams whose own count is at least 82; counts >82 are already invalid, and structural invalidations remain intact. A reciprocal-corruption test demonstrates fail-closed handling of malformed complete inventories.

Finding fixed: both prominent UI messages hid a known schedule source reason behind “Plan needs updated data.” The label now derives from the accepted plan's failed schedule proof, so successful schedule evidence or unrelated missing inputs cannot cause a false Cup label. Reconnect/stale precedence is unchanged. Real refresh routes and synthetic UI retry are tested separately; neither is claimed to reproduce the account's exact acquisition state.

Reviewed unchanged boundaries: no provider call added; search remains frozen and bounded; no auth/session payload inspected or logged; no changes to cached-result retention, acquisition declarations, lineup or optimizer policies, outcome guards, opponent focus independence, rates/percentages, tipoff timing, protected players or qualification thresholds. Existing 558 Python / 155 web tests pass, including lifecycle and optimizer regressions. Four focused browser tests pass; screenshots reviewed at desktop and mobile sizes.

Remaining risk: the pre-existing >5-day November/December Cup-hole heuristic is intentionally conservative for 80/81-game teams. The response alone cannot locate an unassigned game precisely within a hole. This patch does not infer new Cup dates or certify a zero-game day. At live verification the remaining source gaps genuinely persisted; no fully recovered private plan is claimed. A future explicit dated assignment/source contract can refine this separately with evidence. Diagnostic copy recognizes the existing canonical “NBA Cup” reason text; other schedule failures get the general unverified-schedule label.

`CODE_REVIEW_GUIDE.md` was requested by AGENTS.md but is absent in the starting revision. Self-review used AGENTS.md correctness, API resilience, responsiveness, honesty and maintainability expectations. No independent review or human merge is claimed.
