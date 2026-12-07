import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";

const page = readFileSync(path.resolve(process.cwd(), "app/cae/page.tsx"), "utf8");
const client = readFileSync(path.resolve(process.cwd(), "lib/api_client.ts"), "utf8");

describe("a substituted tire load is never shown as measured", () => {
  it("renders the derived-load warning from the dataset provenance", () => {
    expect(page).toContain('dataset.tire_load_provenance === "DERIVED_STATIC_LOAD"');
    expect(page).toContain('testId="cae-tire-load-derived"');
    expect(page).toMatch(/static load/);
    expect(page).toMatch(/not a measurement/);
  });

  it("shows the notes the importer sends with the dataset", () => {
    expect(page).toContain("dataset.notes");
  });

  it("carries the provenance on the dataset the page types", () => {
    expect(client).toContain("tire_load_provenance?");
    expect(client).toContain("DERIVED_STATIC_LOAD");
  });
});

describe("the import panel stays readable", () => {
  it("truncates the artifact hash and keeps the full value on the element", () => {
    expect(page).toContain("artifact_hash.slice(0, 12)");
    expect(page).toContain("title={dataset.identity?.artifact_hash");
  });

  it("does not print the tire-load note twice", () => {
    expect(page).toContain('note.startsWith("Tire load was not in this file")');
  });
});

describe("a dataset without an identity block cannot white-screen the page", () => {
  it("reads identity fields defensively", () => {
    expect(page).toContain("dataset.identity?.origin");
    expect(page).toContain("dataset.identity?.artifact_hash");
  });
});
