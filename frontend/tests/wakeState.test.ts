import { describe, it, expect, vi } from "vitest";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";

vi.mock("next/navigation", () => ({ usePathname: () => "/quarter-car" }));

import {
  MAX_WAKE_PROBE_FAILURES,
  WAKE_HOLD_LIMIT_SECONDS,
  wakeHoldExpired,
  WAKE_SLOW_AFTER_SECONDS,
  WAKE_STALLED_AFTER_SECONDS,
  formatWakeClock,
  isWakeGated,
  probeWake,
  wakeBody,
  wakeHeadline,
  wakeReading,
  wakeServiceDetail,
  wakeShowsStatusLink,
  wakeSlowNote,
  wakeStages,
  wakeGateVisible,
} from "../lib/wake";
import { WakePanel } from "../components/WakeGate";

/** Visible text only, so a wording check is not satisfied by a class name or an attribute. */
function visibleText(html: string): string {
  return html
    .replace(/<[^>]+>/g, " ")
    .replace(/&#x27;/g, "'")
    .replace(/&quot;/g, '"')
    .replace(/&amp;/g, "&")
    .replace(/\s+/g, " ")
    .trim();
}

const renderPanel = (props: Partial<React.ComponentProps<typeof WakePanel>> = {}) =>
  renderToStaticMarkup(
    React.createElement(WakePanel, {
      awake: false,
      elapsedSeconds: 12,
      answeredMs: null,
      onCheckAgain: () => {},
      ...props,
    }),
  );

describe("probing the solver service", () => {
  it("an answer of any status means the service is up, including a 500", async () => {
    // A 500 is the API's own error and the app handles it as one. Calling it a cold
    // start would hide a real fault behind a "starting" screen.
    const ok = await probeWake("https://api.test", { fetchImpl: async () => new Response("{}", { status: 200 }) });
    expect(ok.state).toBe("awake");
    expect(ok.httpStatus).toBe(200);
    expect(ok.answeredMs).not.toBeNull();

    const broken = await probeWake("https://api.test", { fetchImpl: async () => new Response("boom", { status: 500 }) });
    expect(broken.state).toBe("awake");
    expect(broken.httpStatus).toBe(500);
  });

  it("a held or refused connection is 'not answering yet', not a failure", async () => {
    const held = await probeWake("https://api.test", {
      fetchImpl: async () => {
        const err = new Error("The operation was aborted due to timeout");
        err.name = "TimeoutError";
        throw err;
      },
    });
    expect(held.state).toBe("starting");
    expect(held.httpStatus).toBeNull();
    expect(held.detail).toContain("no answer");

    const refused = await probeWake("https://api.test", {
      fetchImpl: async () => {
        throw new TypeError("fetch failed");
      },
    });
    expect(refused.state).toBe("starting");
    expect(refused.detail).toBe("fetch failed");
  });

  it("no configured backend is a 'starting' answer, never a thrown probe", async () => {
    const probe = await probeWake("");
    expect(probe.state).toBe("starting");
    expect(probe.detail).toContain("no backend origin");
  });

  it("measures the wait instead of estimating it", async () => {
    let clock = 1000;
    const probe = await probeWake("https://api.test", {
      fetchImpl: async () => new Response("{}", { status: 200 }),
      now: () => (clock += 250),
    });
    expect(probe.answeredMs).toBe(250);
    expect(probe.detail).toContain("250 ms");
  });
});

describe("what one answer from /api/wake means", () => {
  it("reports the service awake and keeps its measured time", () => {
    const reading = wakeReading({ status: 200, body: { state: "awake", answered_ms: 47_200 }, failuresBefore: 0 });
    expect(reading.state).toBe("awake");
    expect(reading.answeredMs).toBe(47_200);
  });

  it("keeps waiting while the studio reports the service has not answered", () => {
    const reading = wakeReading({ status: 200, body: { state: "starting", answered_ms: null }, failuresBefore: 0 });
    expect(reading.state).toBe("starting");
    expect(reading.failures).toBe(0);
  });

  it("never holds the page behind a broken probe", () => {
    // A deploy without the endpoint cannot say anything, so it does not gate.
    expect(wakeReading({ status: 404, body: null, failuresBefore: 0 }).state).toBe("awake");
    // A probe that keeps failing gets out of the way rather than block the app.
    expect(wakeReading({ status: null, body: null, failuresBefore: 0 }).state).toBe("starting");
    expect(
      wakeReading({ status: null, body: null, failuresBefore: MAX_WAKE_PROBE_FAILURES - 1 }).state,
    ).toBe("awake");
    expect(
      wakeReading({ status: 500, body: null, failuresBefore: MAX_WAKE_PROBE_FAILURES - 1 }).state,
    ).toBe("awake");
  });
});

describe("the stages the panel lists", () => {
  it("only claims the studio is loaded, and marks the service as the step in flight", () => {
    const stages = wakeStages(false, 12, null);
    expect(stages.map((s) => s.id)).toEqual(["studio", "service", "open"]);
    expect(stages[0].status).toBe("done");
    expect(stages[1].status).toBe("active");
    expect(stages[2].status).toBe("waiting");
    expect(stages[1].detail).toBe("no answer yet · 0:12");
  });

  it("says the service answered, with the measured time, and only then opens the studio", () => {
    const stages = wakeStages(true, 47, 47_200);
    expect(stages[1].status).toBe("done");
    expect(stages[1].detail).toBe("answered in 47.2 s");
    expect(stages[2].status).toBe("active");
  });

  it("counts a long wait in m:ss so it reads as long", () => {
    expect(formatWakeClock(0)).toBe("0:00");
    expect(formatWakeClock(12.9)).toBe("0:12");
    expect(formatWakeClock(95)).toBe("1:35");
    expect(formatWakeClock(Number.NaN)).toBe("0:00");
  });
});

describe("the words a visitor reads", () => {
  it("never calls the service ready before it has answered", () => {
    expect(wakeHeadline(false)).not.toMatch(/ready/i);
    expect(wakeHeadline(true)).toMatch(/ready/i);
  });

  it("never describes the wait as a failure", () => {
    const banned = /error|failed|failure|broken|unavailable|not responding|down\b|problem|crash/i;
    const waiting = [
      wakeHeadline(false),
      wakeBody(false),
      wakeServiceDetail(false, 30, null),
      wakeSlowNote(WAKE_SLOW_AFTER_SECONDS) ?? "",
      wakeSlowNote(WAKE_STALLED_AFTER_SECONDS) ?? "",
    ].join(" ");
    expect(waiting).not.toMatch(banned);
    // ...and it does say what is actually happening, and that it continues by itself.
    expect(wakeBody(false)).toContain("sleeps when nobody is using it");
    expect(wakeBody(false)).toContain("keeps trying");
  });

  it("offers the status page only once the wait stops looking like a cold start", () => {
    expect(wakeSlowNote(WAKE_SLOW_AFTER_SECONDS - 1)).toBeNull();
    expect(wakeSlowNote(WAKE_SLOW_AFTER_SECONDS)).toContain("taking longer");
    expect(wakeSlowNote(WAKE_STALLED_AFTER_SECONDS)).toContain("longer than a cold start");
    expect(wakeShowsStatusLink(WAKE_STALLED_AFTER_SECONDS - 1)).toBe(false);
    expect(wakeShowsStatusLink(WAKE_STALLED_AFTER_SECONDS)).toBe(true);
  });
});

describe("the routes the waking state covers", () => {
  it("leaves the pages that do not need the API alone", () => {
    expect(isWakeGated("/")).toBe(false);
    expect(isWakeGated("/pricing")).toBe(false);
    expect(isWakeGated("/legal/terms")).toBe(false);
    expect(isWakeGated("/docs")).toBe(false);
    // The page that measures the service must not be hidden by the service.
    expect(isWakeGated("/status")).toBe(false);
  });

  it("covers the studios and the pages that cannot work without the API", () => {
    expect(isWakeGated("/quarter-car")).toBe(true);
    expect(isWakeGated("/full-car")).toBe(true);
    // The sign-in form is never covered: a panel that stops a visitor reaching it
    // stops them using the app at all.
    expect(isWakeGated("/auth/login")).toBe(false);
    expect(isWakeGated("/auth/register")).toBe(false);
    expect(isWakeGated("/settings")).toBe(true);
  });
});

describe("the panel a visitor actually sees", () => {
  it("is a status region with a stage, a clock and a way to ask again", () => {
    const html = renderPanel();
    expect(html).toContain('data-testid="wake-panel"');
    expect(html).toContain('role="status"');
    expect(html).toContain('aria-live="polite"');
    expect(html).toContain('aria-busy="true"');
    const text = visibleText(html);
    expect(text).toContain("Starting the solver service");
    expect(text).toContain("Studio loaded");
    expect(text).toContain("Solver service");
    expect(text).toContain("no answer yet · 0:12");
    expect(text).toContain("Check again");
    // Not a spinner on its own: the wait is named and counted.
    expect(text).toContain("0:12");
  });

  it("shows the answered state with the measured time and no way to ask again", () => {
    const html = renderPanel({ awake: true, elapsedSeconds: 47, answeredMs: 47_200 });
    expect(html).toContain('aria-busy="false"');
    const text = visibleText(html);
    expect(text).toContain("The solver service is ready");
    expect(text).toContain("answered in 47.2 s");
    expect(text).not.toContain("Check again");
  });

  it("says nothing on the panel that reads as an error, at any stage", () => {
    const banned = /error|failed|failure|broken|unavailable|problem|crash|try again later/i;
    for (const elapsed of [1, 30, WAKE_SLOW_AFTER_SECONDS, WAKE_STALLED_AFTER_SECONDS, 600]) {
      expect(visibleText(renderPanel({ elapsedSeconds: elapsed }))).not.toMatch(banned);
    }
    expect(visibleText(renderPanel({ awake: true, elapsedSeconds: 47, answeredMs: 47_200 }))).not.toMatch(banned);
  });

  it("offers the status page only after a wait that is no longer a cold start", () => {
    expect(visibleText(renderPanel({ elapsedSeconds: 30 }))).not.toContain("Service status");
    expect(visibleText(renderPanel({ elapsedSeconds: WAKE_STALLED_AFTER_SECONDS }))).toContain("Service status");
  });
});


describe("how long the panel may hold the page", () => {
  it("holds while the service has not answered and the limit has not passed", () => {
    expect(wakeHoldExpired(0)).toBe(false);
    expect(wakeHoldExpired(WAKE_HOLD_LIMIT_SECONDS - 1)).toBe(false);
  });

  it("gives up at the limit rather than holding a visitor forever", () => {
    // A probe that keeps answering "not yet" is not proof the service is coming back:
    // a backend that is up but never reports awake, or a probe aimed at the wrong
    // service, would otherwise hold the page indefinitely.
    expect(wakeHoldExpired(WAKE_HOLD_LIMIT_SECONDS)).toBe(true);
    expect(wakeHoldExpired(WAKE_HOLD_LIMIT_SECONDS + 60)).toBe(true);
  });

  it("sets the limit well after the panel has said the wait is running long", () => {
    expect(WAKE_HOLD_LIMIT_SECONDS).toBeGreaterThan(WAKE_STALLED_AFTER_SECONDS);
  });
});

describe("a warm visit never sees the gate", () => {
  it("shows nothing while the first probe is still out", () => {
    expect(wakeGateVisible({ gated: true, phase: "checking" })).toBe(false);
  });

  it("shows nothing when the first probe answers, however fast", () => {
    expect(wakeGateVisible({ gated: true, phase: "awake" })).toBe(false);
  });

  it("shows only once the service has actually failed to answer", () => {
    expect(wakeGateVisible({ gated: true, phase: "starting" })).toBe(true);
  });

  it("never shows on a page that does not need the API", () => {
    expect(wakeGateVisible({ gated: false, phase: "starting" })).toBe(false);
  });
});
