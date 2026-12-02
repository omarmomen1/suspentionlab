import type { Metadata } from "next";
import { TriangleAlert } from "lucide-react";

export const metadata: Metadata = {
  title: "Data Processing Addendum — SuspensionLab",
  description: "Template Data Processing Addendum for teams processing personal data on SuspensionLab.",
};

const SUBJECTS = [
  ["Customer", "The team or company that holds the SuspensionLab account and controls the data it uploads."],
  ["Processor", "SuspensionLab, acting on the Customer's documented instructions."],
  ["Data subjects", "Customer personnel and any individuals whose data appears in uploaded telemetry or setup files."],
];

const DATA = [
  "Account data: name, work email, organization, team membership, role.",
  "Usage data: runs, jobs, audit events, licence and seat records.",
  "Customer content: uploaded telemetry, vehicle and setup parameters, generated reports.",
  "No special-category data is requested. Customers must not upload it.",
];

export default function DpaPage() {
  return (
    <div className="min-h-full bg-black pt-[44px]">
      <div className="max-w-3xl mx-auto px-6 py-20 text-gray-300">
        <h1 className="text-4xl font-bold text-white mb-2">Data Processing Addendum</h1>
        <p className="text-sm text-zinc-400 mb-8">
          Template · version 1.0 · this is a starting document for review by your legal team, not executed until signed by both parties.
        </p>

        <div className="rounded-xl border border-white/20 bg-white/[0.04] p-4 mb-10 text-sm text-gray-200 leading-relaxed">
          <span className="font-semibold text-white inline-flex items-center gap-1.5 mr-1"><TriangleAlert size={15} aria-hidden="true" />Warning:</span>
          This page is a template, not legal advice and not a signed agreement. A countersigned copy is available on request from{" "}
          <a className="text-signal hover:underline" href="mailto:legal@suspensionlab.pro">legal@suspensionlab.pro</a>.
        </div>

        <div className="space-y-10 text-sm leading-relaxed">
          <section>
            <h2 className="text-lg font-semibold text-white mb-3">1. Parties and roles</h2>
            <ul className="space-y-2">
              {SUBJECTS.map(([role, text]) => (
                <li key={role}>
                  <span className="font-semibold text-white">{role}:</span> {text}
                </li>
              ))}
            </ul>
          </section>

          <section>
            <h2 className="text-lg font-semibold text-white mb-3">2. Scope and purpose</h2>
            <p>
              SuspensionLab processes personal data only to provide the simulation platform: authenticating users, running
              and storing the Customer&apos;s simulations, issuing reports, and metering seats and licences. Processing
              continues for the term of the subscription and any agreed wind-down period.
            </p>
          </section>

          <section>
            <h2 className="text-lg font-semibold text-white mb-3">3. Categories of data</h2>
            <ul className="space-y-2 list-disc list-inside text-gray-300">
              {DATA.map((d) => (
                <li key={d}>{d}</li>
              ))}
            </ul>
          </section>

          <section>
            <h2 className="text-lg font-semibold text-white mb-3">4. Processor obligations</h2>
            <ul className="space-y-2 list-disc list-inside text-gray-300">
              <li>Process personal data only on documented Customer instructions, including for transfers outside the EEA where the Customer instructs them.</li>
              <li>Keep the data confidential and limit access to personnel who need it to run the service.</li>
              <li>Apply the technical and organisational measures described on the <a className="text-signal hover:underline" href="/legal/security">Security &amp; Trust</a> page.</li>
              <li>Assist the Customer with data-subject requests, impact assessments and prior consultations, taking into account the nature of the processing.</li>
              <li>Notify the Customer without undue delay after becoming aware of a personal-data breach, with the facts known at the time.</li>
              <li>Delete or return personal data at the end of the agreement, except where law requires retention.</li>
              <li>Make available the information needed to demonstrate compliance and allow audits at agreed times.</li>
            </ul>
          </section>

          <section>
            <h2 className="text-lg font-semibold text-white mb-3">5. Subprocessors</h2>
            <p>
              The Customer authorises the subprocessors listed on the{" "}
              <a className="text-signal hover:underline" href="/legal/subprocessors">Subprocessor List</a>. SuspensionLab
              gives notice before adding one and the Customer may object on reasonable data-protection grounds.
            </p>
          </section>

          <section>
            <h2 className="text-lg font-semibold text-white mb-3">6. International transfers</h2>
            <p>
              Where data leaves the EEA or UK, transfers rely on the European Commission Standard Contractual Clauses and,
              where applicable, the UK Addendum. The Customer appoints SuspensionLab to enter the SCCs on its behalf where a
              direct agreement is needed.
            </p>
          </section>

          <section>
            <h2 className="text-lg font-semibold text-white mb-3">7. Liability and order of precedence</h2>
            <p>
              Liability under this addendum follows the limitation of liability in the underlying subscription terms. If this
              addendum conflicts with those terms on data protection, this addendum governs.
            </p>
          </section>

          <section>
            <h2 className="text-lg font-semibold text-white mb-3">8. Execution</h2>
            <p>
              Request the signable version from{" "}
              <a className="text-signal hover:underline" href="mailto:legal@suspensionlab.pro">legal@suspensionlab.pro</a>{" "}
              with your legal entity name, registered address and signatory.
            </p>
          </section>
        </div>
      </div>
    </div>
  );
}
