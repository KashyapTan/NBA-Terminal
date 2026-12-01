import { mkdirSync } from "node:fs";
import { resolve } from "node:path";
import { expect, test } from "@playwright/test";
import type { WaiverPlan } from "../src/league-fantasy-model";
import { testSnapshot } from "../src/league-fantasy.test-fixtures";

// Synthetic UI reproduction; no private session or live acquisition values.
test("Cup blocker stays explicit across retry on desktop and mobile", async ({ page }) => {
  const snapshot = testSnapshot();
  let plans = 0;
  const plan: WaiverPlan = {
    status: "incomplete",
    evaluation_state: "required_inputs_unknown",
    projection_metadata: {
      schedule_coverage: {
        complete: false,
        reason: "NBA Cup dates/opponents are not yet fully assigned",
      },
    },
    reasons: ["Required projection inputs are incomplete"],
    remaining_adds: null,
    baseline: null,
    projected: null,
    actions: [],
    assumptions: [],
    limitations: [],
    data_gaps: ["Opponent remaining schedules are unknown"],
    search: {
      evaluations: 0,
      evaluation_limit_reached: false,
      stop_reason: "required_inputs_unknown",
      phase: "finished",
      complete: true,
    },
  };
  await page.route("**/api/**", (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/plan")) plans++;
    const json = path.endsWith("/meta")
      ? { current_season: "2026-27", seasons: ["2026-27"], supported_from: "1996-97" }
      : path.endsWith("/bridge/status")
        ? { enabled: false }
        : path.endsWith("/status")
          ? { connected: true, team_id: 1 }
          : path.endsWith("/plan")
            ? plan
            : path.endsWith("/snapshot")
              ? snapshot
              : { season: "2026-27", supported: true, players: [] };
    return route.fulfill({ json });
  });
  await page.goto("/fantasy?fantasyTab=waiver");
  const workspace = page.getByRole("region", { name: "Waiver workspace" });
  const message =
    "NBA Cup schedule incomplete · some roster games are unassigned. Refresh after schedule updates.";
  await expect(workspace.getByText(message, { exact: true })).toHaveCount(2);
  await expect(workspace.locator(".ww-analysis")).not.toHaveAttribute("open");
  await expect(workspace.getByText("Adds unverified", { exact: false })).toBeVisible();
  await workspace.getByRole("button", { name: "Retry", exact: true }).click();
  await expect.poll(() => plans).toBeGreaterThanOrEqual(2);
  await expect(workspace.getByText(message, { exact: true })).toHaveCount(2);
  const evidence = resolve(process.cwd(), "../../docs/evidence/waiver-data-recovery");
  mkdirSync(evidence, { recursive: true });
  for (const [name, width, height] of [
    ["desktop", 1440, 1000],
    ["mobile", 390, 844],
  ] as const) {
    await page.setViewportSize({ width, height });
    await expect
      .poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
      .toBe(true);
    await expect(workspace.getByText(message, { exact: true }).first()).toBeVisible();
    await page.screenshot({ fullPage: true, path: resolve(evidence, `${name}.png`) });
  }
});
