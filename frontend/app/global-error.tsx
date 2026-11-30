"use client";

import { useEffect } from "react";

// Last-resort boundary: replaces the root layout, so it carries its own html and body.
// Never renders error.message (it can leak internals); shows the digest for support.
export default function GlobalError({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  useEffect(() => {
    console.error(error);
  }, [error]);

  return (
    <html lang="en">
      <body style={{ background: "#0C0F12", color: "#E5E7EB", fontFamily: "system-ui, sans-serif", margin: 0 }}>
        <div role="alert" style={{ minHeight: "100vh", display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", padding: 16, textAlign: "center" }}>
          <h1 style={{ fontSize: 24, marginBottom: 12 }}>SuspensionLab could not load</h1>
          <p style={{ color: "#A1A1AA", maxWidth: 420, marginBottom: 8 }}>An unexpected error stopped the app. Reload to try again.</p>
          {error?.digest && <p style={{ fontFamily: "monospace", fontSize: 12, color: "#A1A1AA" }}>Error reference: {error.digest}</p>}
          <button onClick={() => reset()} style={{ marginTop: 16, padding: "8px 16px", borderRadius: 8, background: "#C8F04B", color: "#0C0F12", fontWeight: 700, border: 0, cursor: "pointer" }}>Reload</button>
        </div>
      </body>
    </html>
  );
}
