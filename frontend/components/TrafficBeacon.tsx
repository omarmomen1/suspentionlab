"use client";

import { useEffect, useRef } from "react";
import { usePathname, useSearchParams } from "next/navigation";
import { buildPageViewPayload, getOrCreateSessionId, sendPageView, shouldTrackPath } from "../lib/trafficBeacon";

/**
 * Reports one page view per arrival to the admin traffic page.
 *
 * Rendered by <TrafficBeaconGate>, which decides whether this page is counted
 * at all; on an excluded path this component is never mounted. It renders
 * nothing, sets no cookie and keeps no identifier beyond a tab-scoped random id
 * in sessionStorage.
 */
export default function TrafficBeacon() {
  const pathname = usePathname();
  const searchParams = useSearchParams();
  // One report per path per page load: a re-render or a back/forward restore is
  // not a new arrival.
  const reported = useRef<Set<string>>(new Set());

  useEffect(() => {
    if (!pathname || !shouldTrackPath(pathname)) return;
    if (typeof window === "undefined" || typeof document === "undefined") return;
    // Automation flags itself. Its arrival is not a reader's.
    if ((navigator as Navigator & { webdriver?: boolean }).webdriver) return;
    if (document.visibilityState === "prerender") return;

    const search = searchParams?.toString() ?? "";
    const key = `${pathname}?${search}`;
    if (reported.current.has(key)) return;
    reported.current.add(key);

    const sessionId = getOrCreateSessionId(window.sessionStorage);
    const payload = buildPageViewPayload({
      pathname,
      search,
      referrer: document.referrer,
      selfHost: window.location.host,
      sessionId,
    });
    sendPageView(payload);
  }, [pathname, searchParams]);

  return null;
}
