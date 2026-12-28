import { describe, expect, it, vi } from "vitest";

import { apexSimRunActionState, refusalNeedsScroll, scrollRefusalIntoView } from "../lib/apexsimQuota";

const QUOTA_SENTENCE =
  "Monthly simulation quota reached (50/50 on the TRIAL plan for 2026-12). Upgrade your plan or buy simulation credits to continue.";

describe("apexSimRunActionState", () => {
  it("turns the run button into a stated refusal when the allowance is spent", () => {
    const action = apexSimRunActionState({
      signedIn: true,
      manifestReady: true,
      refusal: { sentence: QUOTA_SENTENCE },
    });
    // Not "Run coupled solve": a button that looks ready and then does nothing is how a user
    // concludes the app is broken and taps again.
    expect(action.label).toBe("Allowance spent");
    expect(action.disabled).toBe(true);
    // The API's sentence travels with the button, so the reason survives being scrolled past.
    expect(action.title).toBe(QUOTA_SENTENCE);
  });

  it("keeps the refusal ahead of the signed-out and not-ready states", () => {
    const action = apexSimRunActionState({
      signedIn: false,
      manifestReady: false,
      refusal: { sentence: QUOTA_SENTENCE },
    });
    expect(action.label).toBe("Allowance spent");
    expect(action.disabled).toBe(true);
  });

  it("still offers the run when nothing has been refused", () => {
    const action = apexSimRunActionState({ signedIn: true, manifestReady: true, refusal: null });
    expect(action.label).toBe("Run coupled solve");
    expect(action.disabled).toBe(false);
    expect(action.title).toBeUndefined();
  });

  it("asks a signed-out visitor to sign in, and holds the run until a manifest is ready", () => {
    expect(apexSimRunActionState({ signedIn: false, manifestReady: true, refusal: null })).toEqual({
      label: "Sign in to solve",
      disabled: true,
    });
    expect(apexSimRunActionState({ signedIn: true, manifestReady: false, refusal: null })).toEqual({
      label: "Run coupled solve",
      disabled: true,
    });
  });
});

describe("scrollRefusalIntoView", () => {
  it("centres the notice, so the whole card including the upgrade link lands on screen", () => {
    const el = { scrollIntoView: vi.fn() };
    scrollRefusalIntoView(el);
    expect(el.scrollIntoView).toHaveBeenCalledTimes(1);
    expect(el.scrollIntoView).toHaveBeenCalledWith({ block: "center", behavior: "smooth" });
  });

  it("never throws when there is nothing to scroll or no scrollIntoView to call", () => {
    // jsdom and older browsers have no scrollIntoView; a missing scroll must not take the
    // refusal down with it.
    expect(() => scrollRefusalIntoView(null)).not.toThrow();
    expect(() => scrollRefusalIntoView(undefined)).not.toThrow();
    expect(() => scrollRefusalIntoView({})).not.toThrow();
  });
});

describe("refusalNeedsScroll", () => {
  it("leaves a page alone when the notice is already fully on screen", () => {
    // A desktop window shows the notice without scrolling; scrolling anyway would jump the page
    // for a reader who was never going to miss it.
    expect(refusalNeedsScroll({ top: 399, bottom: 523 }, 900)).toBe(false);
  });

  it("scrolls when the notice is below the fold, which is the phone case", () => {
    expect(refusalNeedsScroll({ top: 2301, bottom: 2477 }, 844)).toBe(true);
  });

  it("scrolls when only part of the card is on screen, because the missing part is the sentence", () => {
    expect(refusalNeedsScroll({ top: 700, bottom: 876 }, 844)).toBe(true);
    expect(refusalNeedsScroll({ top: -40, bottom: 136 }, 844)).toBe(true);
  });
});
