import fs from "node:fs";
import path from "node:path";
import type { Metadata } from "next";
import Link from "next/link";
import { ArrowLeft } from "lucide-react";

import MarkdownDoc from "../../../components/docs/MarkdownDoc";

export const metadata: Metadata = {
  title: "Aero model disclosure | SuspensionLab",
  description:
    "What the aero model behind the lap solvers evaluates: assumed sensitivities, a declared domain the running code does not enforce, and the claims its numbers may not support.",
};

/**
 * The disclosure was written as a repository document (docs/phase3h_aero_model_disclosure.md) and
 * nothing in the product served it, so a customer never met the sentence that says what the aero
 * numbers are built on. It is served here verbatim from a copy of that file, and a test fails if the
 * copy and the document ever differ: this page is not allowed to become a second, drifting version
 * of it.
 */
const SOURCE = path.join(process.cwd(), "content", "aero-model-disclosure.md");

export default function AeroModelDisclosurePage() {
  const source = fs.readFileSync(SOURCE, "utf8");
  return (
    <div className="min-h-full bg-black pt-[44px]">
      <div className="mx-auto max-w-3xl px-6 py-12">
        <Link
          href="/docs"
          className="inline-flex items-center gap-1.5 text-xs text-zinc-400 hover:text-white"
        >
          <ArrowLeft size={13} /> Documentation
        </Link>
        <div className="mt-6 space-y-6">
          <MarkdownDoc source={source} />
        </div>
        <p className="mt-10 border-t border-[#1e1e1e] pt-4 text-xs leading-relaxed text-zinc-500">
          This page is generated from the repository document of the same name. If a figure here and a
          figure in the product disagree, the document is the one that was checked against the solver.
        </p>
      </div>
    </div>
  );
}
