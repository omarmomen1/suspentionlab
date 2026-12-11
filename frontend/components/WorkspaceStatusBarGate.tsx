"use client";

import { usePathname } from "next/navigation";
import WorkspaceStatusBar from "./WorkspaceStatusBar";

// The workspace ribbon names the car, setup, track and validation state of the
// workspace you are in. A public page has no workspace, so on those routes it
// would only print the signed-out defaults to a visitor. Kept as a list so other
// marketing routes can be added without touching the root layout.
const ROUTES_WITHOUT_WORKSPACE = ["/setup-reports"];

export default function WorkspaceStatusBarGate() {
  const pathname = usePathname();
  const hidden = ROUTES_WITHOUT_WORKSPACE.some(
    (route) => pathname === route || pathname.startsWith(`${route}/`)
  );

  if (hidden) return null;
  return <WorkspaceStatusBar />;
}
