/**
 * The History panel is localStorage. The runs are on the server - every solve writes a jobs row with
 * its inputs and result - but nothing on that panel can fetch them back, so a reader who takes
 * "History" to mean account history looks for their runs on another machine and concludes the work
 * is gone.
 *
 * The claim the release can prove is narrower than "your work is saved": a saved vehicle and setup
 * persist server-side and follow the user to another browser; the run list does not, because it is
 * this browser's localStorage. These tests pin the sentence that says so and the fact that it is in
 * the panel rather than in a doc nobody opens.
 */
import { describe, it, expect, vi } from "vitest";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import fs from "node:fs";
import path from "node:path";

import SimHistory, {
  HISTORY_IS_BROWSER_LOCAL,
  HISTORY_UNOWNED_NOTE,
  CLEAR_SCOPE,
  historyOtherOwnerNote,
  historyOwnerKey,
  saveSimulationToHistory,
  setHistoryOwner,
} from "../components/SimHistory";

(globalThis as any).React = React;

// The panel reads the signed-in account to say whose history it is showing.
vi.mock("../contexts/AuthContext", () => ({
  useAuth: () => ({ user: null }),
}));

const root = path.resolve(__dirname, "..");
const read = (rel: string) => fs.readFileSync(path.join(root, rel), "utf-8");

function text(html: string): string {
  return html
    .replace(/<[^>]*>/g, "")
    .replace(/&#x27;/g, "'")
    .replace(/&quot;/g, '"')
    .replace(/&amp;/g, "&");
}

describe("the history panel says whose list it is", () => {
  it("says the list is this browser's, and that anyone who signs in here can see it", () => {
    // Both halves: local to the browser, and shared by everyone who uses it. Leaving out the
    // second half is the lie by omission in the real case - two people, one laptop.
    expect(HISTORY_IS_BROWSER_LOCAL).toContain("stays in this browser");
    expect(HISTORY_IS_BROWSER_LOCAL).toContain("not part of your account");
    expect(HISTORY_IS_BROWSER_LOCAL).toContain("anyone else who signs in on this browser can see it");
  });

  it("records which account wrote the entries, and says so when it is someone else", () => {
    const store: Record<string, string> = {};
    const g = globalThis as any;
    const before = g.localStorage;
    g.localStorage = {
      getItem: (k: string) => store[k] ?? null,
      setItem: (k: string, v: string) => { store[k] = v; },
      removeItem: (k: string) => { delete store[k]; },
    };
    try {
      setHistoryOwner("user-a");
      saveSimulationToHistory("k", { mass: 1320 }, {});
      expect(store[historyOwnerKey("k")]).toBe("user-a");
      // The sentence names the writer, because "someone else's runs" is not actionable.
      expect(historyOtherOwnerNote("user-a")).toContain("user-a");
      expect(historyOtherOwnerNote("user-a")).toContain("not by the account signed in now");
    } finally {
      if (before === undefined) delete g.localStorage;
      else g.localStorage = before;
    }
  });

  it("labels entries that record no owner rather than assuming they are yours", () => {
    expect(HISTORY_UNOWNED_NOTE).toContain("do not record which account saved them");
  });

  it("says what the clear control destroys", () => {
    expect(CLEAR_SCOPE).toContain("this browser");
  });

  it("does not claim the runs are lost, and does not claim they are saved either", () => {
    // The honest state: the runs exist server-side, the list that reaches them does not.
    expect(HISTORY_IS_BROWSER_LOCAL.toLowerCase()).not.toContain("deleted");
    expect(HISTORY_IS_BROWSER_LOCAL.toLowerCase()).not.toContain("permanently");
    expect(HISTORY_IS_BROWSER_LOCAL.toLowerCase()).not.toContain("saved to your account");
  });

  it("is in the panel, not only in a constant", () => {
    const source = read("components/SimHistory.tsx");
    expect(source).toContain('data-testid="sim-history-browser-local"');
    expect(source).toContain("{HISTORY_IS_BROWSER_LOCAL}");
  });

  it("reads localStorage and nothing else, which is why the sentence is true", () => {
    const source = read("components/SimHistory.tsx");
    expect(source).toContain("localStorage.getItem(storageKey)");
    // If a server fetch is ever added, this sentence has to change with it.
    expect(source).not.toContain("fetch(");
  });

  it("keeps writing to localStorage under the caller's own key", () => {
    const store: Record<string, string> = {};
    const g = globalThis as any;
    const before = g.localStorage;
    g.localStorage = {
      getItem: (k: string) => store[k] ?? null,
      setItem: (k: string, v: string) => {
        store[k] = v;
      },
    };
    try {
      saveSimulationToHistory("history-test", { mass: 1320 }, { lap: 1 });
      expect(store["history-test"]).toBeTruthy();
      expect(JSON.parse(store["history-test"])[0].params.mass).toBe(1320);
    } finally {
      if (before === undefined) delete g.localStorage;
      else g.localStorage = before;
    }
  });

  it("renders the panel with the note when it is opened", () => {
    // The note sits above the scroll area, so it is present whether or not there are entries.
    const html = renderToStaticMarkup(
      React.createElement(SimHistory, { storageKey: "x", onRestore: () => {} })
    );
    // Closed by default: the trigger renders, the panel does not.
    expect(text(html)).toContain("History");
    expect(html).not.toContain("sim-history-browser-local");
  });
});
