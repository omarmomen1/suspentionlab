import type { Metadata } from "next";
import { TriangleAlert } from "lucide-react";

export const metadata: Metadata = {
  title: "Security & Trust — SuspensionLab",
  description: "What SuspensionLab does today for security, and what it does not yet claim.",
};

const IN_PLACE = [
  ["Tenant isolation", "Every query is scoped by organization and team; a dedicated suite asserts cross-tenant reads return 404 rather than confirming an id exists."],
  ["Audit ledger", "Simulation and approval events are written as hash-chained blocks; decision reports are signed and tamper-evident."],
  ["Authentication", "Short-lived JWTs, per-account API keys, role-based permissions, and rate limiting on simulation endpoints."],
  ["Encryption", "TLS in transit everywhere; managed-database encryption at rest."],
  ["Compute guardrails", "Per-route compute budgets return a stated 504 instead of hanging until the platform kills the request."],
  ["Release integrity", "A generated release manifest, a pinned dependency lock and an SBOM drift check gate every build."],
  ["Data honesty", "No fabricated telemetry correlation: a report with no measured dataset says so on the page."],
];

const NOT_YET = [
  ["SOC 2 Type II", "Not certified. No report exists to share; we will not imply one."],
  ["ISO 27001", "Not certified."],
  ["External penetration test", "No third-party pen-test report is on file for this release. An internal adversarial suite exists and is not a substitute."],
  ["HIPAA / PCI DSS scope", "Not applicable and not claimed. Card data never touches our servers: Gumroad and Stripe handle it."],
  ["Uptime SLA with credits", "Not offered on self-serve tiers. Team and OEM agreements can carry a negotiated SLA."],
];

export default function SecurityPage() {
  return (
    <div className="min-h-full bg-black pt-[44px]">
      <div className="max-w-3xl mx-auto px-6 py-20 text-gray-300">
        <h1 className="text-4xl font-bold text-white mb-2">Security &amp; Trust</h1>
        <p className="text-sm text-zinc-400 mb-4">
          Written for an engineer evaluating the platform, not for a badge wall. What follows is what is true today.
        </p>
        <p className="text-sm text-gray-400 mb-10">
          The control inventory with the module that enforces each one lives on the{" "}
          <a className="text-signal hover:underline" href="/trust">Trust &amp; Security</a> page. This page adds the
          procurement questions that page does not answer: what we do not hold, and how to report a vulnerability.
        </p>

        <section className="mb-12">
          <h2 className="text-lg font-semibold text-white mb-4">Controls in place</h2>
          <div className="space-y-4">
            {IN_PLACE.map(([title, text]) => (
              <div key={title} className="rounded-xl border border-white/[0.08] bg-white/[0.02] p-4">
                <div className="font-semibold text-white text-sm mb-1">{title}</div>
                <p className="text-sm leading-relaxed">{text}</p>
              </div>
            ))}
          </div>
        </section>

        <section className="mb-12">
          <h2 className="text-lg font-semibold text-white mb-4">Not claimed</h2>
          <div className="space-y-4">
            {NOT_YET.map(([title, text]) => (
              <div key={title} className="rounded-xl border border-white/20 bg-white/[0.04] p-4">
                <div className="font-semibold text-gray-100 text-sm mb-1 flex items-center gap-2">
                  <TriangleAlert size={15} aria-hidden="true" />
                  <span>Not claimed: {title}</span>
                </div>
                <p className="text-sm leading-relaxed text-gray-300">{text}</p>
              </div>
            ))}
          </div>
        </section>

        <section className="mb-12">
          <h2 className="text-lg font-semibold text-white mb-3">Reporting a vulnerability</h2>
          <p className="text-sm leading-relaxed">
            Send a description and reproduction steps to{" "}
            <a className="text-signal hover:underline" href="mailto:security@suspensionlab.pro">security@suspensionlab.pro</a>.
            We acknowledge within two business days and will not pursue action against researchers who test within their own
            account and stop at the point of access.
          </p>
        </section>

        <p className="text-sm text-gray-400">
          Service health is published on the <a className="text-signal hover:underline" href="/status">status page</a>.
          Processing terms are in the <a className="text-signal hover:underline" href="/legal/dpa">DPA</a> and the{" "}
          <a className="text-signal hover:underline" href="/legal/subprocessors">subprocessor list</a>.
        </p>
      </div>
    </div>
  );
}
