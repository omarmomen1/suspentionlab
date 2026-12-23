"use client";

import { usePathname } from "next/navigation";
import { shouldTrackPath } from "../lib/trafficBeacon";
import TrafficBeacon from "./TrafficBeacon";

/**
 * Mounts the page-view beacon only on pages that are counted.
 *
 * The exclusion is structural, not a filter: on an excluded path this returns
 * null, so <TrafficBeacon> is never rendered, its effect never runs, no tab id
 * is written and no request is made. That matters most on /telemetry, whose
 * whole argument is that nothing leaves the browser: a reader watching the
 * network tab there must see no request at all, not a request we discarded.
 */
export default function TrafficBeaconGate() {
  const pathname = usePathname();
  if (!shouldTrackPath(pathname ?? "")) return null;
  return <TrafficBeacon />;
}
