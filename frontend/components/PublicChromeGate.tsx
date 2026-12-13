"use client";

import { usePathname } from "next/navigation";
import type { ReactNode } from "react";

// Chrome that belongs to the signed-in workspace rather than to a public page:
// the ribbon that names the car, setup, track and validation state, and the
// preview-build notice about free hosting and slow solves. On a public route the
// ribbon only prints signed-out defaults, and the notice describes a solver the
// page does not have. Kept as a list so other marketing routes can be added
// without touching the root layout.
const ROUTES_WITHOUT_WORKSPACE_CHROME = ["/setup-reports", "/licensing"];

export default function PublicChromeGate({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const hidden = ROUTES_WITHOUT_WORKSPACE_CHROME.some(
    (route) => pathname === route || pathname.startsWith(`${route}/`)
  );

  if (hidden) return null;
  return <>{children}</>;
}
