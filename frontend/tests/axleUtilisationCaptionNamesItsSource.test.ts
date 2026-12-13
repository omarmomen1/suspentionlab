/**
 * The axle-utilisation chart has to say which model produced its number.
 *
 * The handling page plots the step-steer solve's own utilisation. The lap engine publishes a
 * utilisation of its own, measured while solving a lap, and a chart titled "Axle Utilization" gives
 * a reader no way to tell the two apart. The caption names the source; this test renders the
 * component that ships and reads the words a reader sees.
 */
import { describe, expect, it } from "vitest";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";

import { AxleUtilisationCaption } from "../components/handling/AxleUtilisationCaption";

function text(): string {
  return renderToStaticMarkup(React.createElement(AxleUtilisationCaption))
    .replace(/<[^>]+>/g, "")
    .replace(/&#x27;/g, "'")
    .replace(/&quot;/g, '"')
    .replace(/&amp;/g, "&");
}

describe("the axle-utilisation caption", () => {
  it("names the solve the number comes from", () => {
    expect(text()).toContain("step-steer solve at each steer point");
  });

  it("says it is not the lap engine's utilisation", () => {
    expect(text()).toContain("not the lap engine's");
    expect(text()).toContain("measured while solving a lap");
  });

  it("says what the ratio is, so the number is not a bare coefficient", () => {
    expect(text()).toContain("lateral demand on each axle over the load");
  });
});
