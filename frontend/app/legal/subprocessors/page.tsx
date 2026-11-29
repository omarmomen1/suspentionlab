import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Subprocessor List — SuspensionLab",
  description: "Third parties that process data on SuspensionLab's behalf, and what each one handles.",
};

type Row = { name: string; purpose: string; data: string; region: string; url: string };

const ROWS: Row[] = [
  {
    name: "Vercel",
    purpose: "Application hosting, edge network, function execution, deployment logs.",
    data: "Request metadata, session cookies, application logs.",
    region: "Global edge; primary compute US/EU",
    url: "https://vercel.com/legal/privacy-policy",
  },
  {
    name: "Neon",
    purpose: "Managed Postgres for accounts, runs, setups, reports and the audit ledger.",
    data: "Account records, customer content (telemetry, setups, run results).",
    region: "AWS, region set per project",
    url: "https://neon.tech/privacy-policy",
  },
  {
    name: "Google (Gemini) and Groq",
    purpose: "AI Engineer inference: diagnosis, setup reasoning, narrative drafting.",
    data: "The prompt content for a request: run results and the question asked. Not used to train models.",
    region: "US",
    url: "https://ai.google.dev/gemini-api/terms",
  },
  {
    name: "Gumroad",
    purpose: "Self-serve licence checkout and licence-key delivery.",
    data: "Purchaser name, email, payment method handled by Gumroad.",
    region: "US",
    url: "https://gumroad.com/privacy",
  },
  {
    name: "Stripe",
    purpose: "Card processing for direct team invoicing where Gumroad is not used.",
    data: "Billing contact, payment method, invoice records.",
    region: "US/EU",
    url: "https://stripe.com/privacy",
  },
];

export default function SubprocessorsPage() {
  return (
    <div className="min-h-full bg-black pt-[44px]">
      <div className="max-w-4xl mx-auto px-6 py-20 text-gray-300">
        <h1 className="text-4xl font-bold text-white mb-2">Subprocessor List</h1>
        <p className="text-sm text-zinc-400 mb-10">
          Current as of this release. We notify account owners before adding a subprocessor that handles personal data.
        </p>

        <div className="overflow-x-auto rounded-xl border border-white/[0.08]">
          <table className="w-full text-sm">
            <thead className="bg-white/[0.03] text-left text-xs uppercase tracking-wider text-zinc-300">
              <tr>
                <th className="px-4 py-3">Subprocessor</th>
                <th className="px-4 py-3">Purpose</th>
                <th className="px-4 py-3">Data</th>
                <th className="px-4 py-3">Region</th>
              </tr>
            </thead>
            <tbody>
              {ROWS.map((r) => (
                <tr key={r.name} className="border-t border-white/[0.06] align-top">
                  <td className="px-4 py-3 font-semibold text-white whitespace-nowrap">
                    <a className="hover:text-signal hover:underline" href={r.url} target="_blank" rel="noopener noreferrer">
                      {r.name}
                    </a>
                  </td>
                  <td className="px-4 py-3">{r.purpose}</td>
                  <td className="px-4 py-3">{r.data}</td>
                  <td className="px-4 py-3 whitespace-nowrap">{r.region}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <p className="text-sm text-gray-400 mt-8 leading-relaxed">
          Object to a subprocessor or ask for the current signed DPA:{" "}
          <a className="text-signal hover:underline" href="mailto:legal@suspensionlab.pro">legal@suspensionlab.pro</a>.
          The processing terms are on the <a className="text-signal hover:underline" href="/legal/dpa">DPA</a> page.
        </p>
      </div>
    </div>
  );
}
