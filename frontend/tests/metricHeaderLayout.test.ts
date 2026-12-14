import { describe, expect, it } from "vitest";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";

import EngineeringMetric from "../components/engineering/EngineeringMetric";

/**
 * The five KPI titles were truncated to about three characters at 1440 px
 * ("LAP TI...", "PEAK ...") because the title shared one flex line with the
 * UNVALIDATED pill and the WHY button, which cannot shrink: the title got 54 px
 * against content needing up to 179 px, at every width, because the page caps
 * its content at 1280 px. The title now sits on its own line with the cluster
 * below it, unconditionally, so all five cards are the same shape at any width.
 *
 * This pins the structure, not the pixels: the header stacks instead of sharing
 * a line, the title comes before the cluster, and the title keeps its truncate
 * as a guard for a card narrower than the longest title.
 */

describe("the metric header stacks the title above the badge cluster", () => {
  const html = renderToStaticMarkup(
    React.createElement(EngineeringMetric, {
      label: "Aero Platform Variance",
      value: null,
      state: "UNVALIDATED",
      emptyReason: "NO RUN IN THIS SESSION",
    }),
  );

  it("uses a stacked header instead of one line shared with the cluster", () => {
    expect(html).toContain('class="flex flex-col items-start gap-2 mb-2"');
    expect(html).not.toContain('class="flex items-center justify-between gap-2 mb-2"');
  });

  it("still prints the whole title before the badge and the why button", () => {
    const titleAt = html.indexOf("Aero Platform Variance");
    const badgeAt = html.indexOf("UNVALIDATED");
    const whyAt = html.indexOf("WHY");
    expect(titleAt).toBeGreaterThan(-1);
    expect(badgeAt).toBeGreaterThan(titleAt);
    expect(whyAt).toBeGreaterThan(badgeAt);
  });

  it("keeps truncate on the title as a guard, so a narrow card cannot overflow", () => {
    expect(html).toContain("uppercase tracking-wider truncate font-sans");
  });
});
