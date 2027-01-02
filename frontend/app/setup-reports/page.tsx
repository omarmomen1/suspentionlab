import type { Metadata } from "next";
import Image from "next/image";
import {
  ArrowRight,
  Check,
  FileText,
  Minus,
  ShieldCheck,
} from "lucide-react";

// Public listing for the paid one-off setup report, with the Radical SR3 XXR
// factory-baseline sample as the free preview.
//
// All three Gumroad products are live. The URLs below are the defaults, so the page
// needs no build-time configuration; the env vars exist only to point a button
// somewhere else (a different link, a re-created product) without editing this file.
//   NEXT_PUBLIC_SETUP_REPORT_CHECKOUT_URL      -> "Order a report · EUR 300" buttons
//   NEXT_PUBLIC_SETUP_REPORT_PACK_CHECKOUT_URL -> "Order the three-report pack" button
const SNAPSHOT_URL = "https://suspendlab.gumroad.com/l/setup-snapshot";
const REPORT_URL =
  process.env.NEXT_PUBLIC_SETUP_REPORT_CHECKOUT_URL ??
  "https://suspendlab.gumroad.com/l/setup-report";
const PACK_URL =
  process.env.NEXT_PUBLIC_SETUP_REPORT_PACK_CHECKOUT_URL ??
  "https://suspendlab.gumroad.com/l/setup-report-pack";
const CONTACT_EMAIL = "omarmomen685@gmail.com";
const SAMPLE_PDF = "/samples/SR3_XXR_factory_baseline_sample.pdf";
// The lap telemetry report is a separate, cheaper product (one iRacing lap, six pages) and is
// deliberately its own block below the three setup-report cards rather than a fourth card: it is
// a different thing, and putting it in the same row would read as a cheaper version of the
// EUR 300 report. Both links were read from the live store, and the sample is the primary action
// because it is the only thing a stranger can check without paying.
const LAP_REPORT_URL = "https://suspendlab.gumroad.com/l/lap-report";
const LAP_SAMPLE_URL = "https://suspendlab.gumroad.com/l/lap-report-sample";

export const metadata: Metadata = {
  title: "Setup reports | SuspensionLab",
  description:
    "A setup report for one car on one circuit, built from the numbers you already have. Every input sourced or printed as an assumption with the range it moves.",
  // Linked from the nav as of this branch, and still not indexed on purpose: this is the one page
  // on the site that asks for money, and letting a search engine cache it is a promise that the
  // price and the three-working-day delivery shown here are what a customer will get. Flipping it
  // is a one-line change, made after the checkout and the sample PDF are verified end to end.
  robots: { index: false, follow: false },
};

// Questions only. There is deliberately no order-by-email path: an order we cannot
// invoice and cannot take payment for is a dead end, so the mail link asks a question.
const QUESTION_HREF = `mailto:${CONTACT_EMAIL}?subject=${encodeURIComponent(
  "Question about setup reports"
)}`;

const REPORT_SECTIONS = [
  {
    n: "01",
    title: "The inputs",
    body: "Every row is sourced to a page of a published document, or marked as an assumption with the range considered. No silent numbers.",
  },
  {
    n: "02",
    title: "The car as modelled",
    body: "The model as it was run, with the geometry, masses and motion ratios the results are built on.",
  },
  {
    n: "03",
    title: "Hand check",
    body: "The model against an independent recomputation from the same inputs, with the tolerances declared before the run.",
  },
  {
    n: "04",
    title: "Where the balance is now",
    body: "What the data alone supports, and any number the model cannot yet be trusted to give, printed with the reason it is withheld.",
  },
  {
    n: "05",
    title: "How far the assumptions move it",
    body: "Each headline result swept across the range of the assumption it depends on, so you can see which one a tape measure settles.",
  },
  {
    n: "06",
    title: "The changes worth making",
    body: "Four changes in the order to try them, each with its computed effect and the effort it takes on the day.",
  },
  {
    n: "07",
    title: "The predicted lap-time change",
    body: "A dash until your logged laps and a tyre model fitted to your compound exist. Never a guess dressed as a result.",
  },
  {
    n: "08",
    title: "What to measure next",
    body: "Ordered by how much uncertainty each hour of measuring removes.",
  },
];

const SAMPLE_FIGURES = [
  {
    value: "55.9%",
    label: "front share of axle roll stiffness",
    note: "On an axle carrying 41.1% of the static weight. From published spring rates and geometry only.",
  },
  {
    value: "2.30 / 1.85",
    unit: "Hz",
    label: "ride frequency, front / rear",
    note: "Recomputed by hand and agreeing to 0.01 Hz.",
  },
  {
    value: "18 / 9",
    label: "rows sourced / values assumed",
    note: "Every assumption printed with the range considered and what it moves.",
  },
];

const PREVIEW_PAGES = [
  {
    src: "/samples/preview/page-01-cover.jpg",
    caption: "Page 1 · Cover and headline numbers",
    alt: "Page 1 of the sample: the SR3 XXR cover, the three headline figures and the contents list.",
  },
  {
    src: "/samples/preview/page-03-assumptions.jpg",
    caption: "Page 3 · Every assumption, with its range",
    alt: "Page 3 of the sample: the table of nine assumed values, why each is an assumption and what it changes.",
  },
  {
    src: "/samples/preview/page-08-changes.jpg",
    caption: "Page 8 · The changes worth making",
    alt: "Page 8 of the sample: four computed changes in the order to try them, with effort and the limits of the numbers.",
  },
];

const DATA_CHECKLIST = [
  "Corner weights with driver and ballast",
  "Spring rates, front and rear",
  "Anti-roll bars",
  "Dampers, clicks or a curve",
  "Tyres: compound, sizes, hot and cold pressures",
  "Alignment: camber and toe",
  "Ride heights",
  "Any logged data you already have",
  "The circuit",
];

const FAQS = [
  {
    q: "Who does the work?",
    a: "I do. I wrote the models the report is built with, so you deal with the person who made the tool rather than a support queue.",
  },
  {
    q: "What if I have no logged data?",
    a: "Most cars do not. It changes what the lap-time page can say, not whether the report is worth having: the sample's lap-time page is a dash for exactly that reason, and the measure-first list tells you what to log before the next test.",
  },
  {
    q: "What if a number is missing?",
    a: "It is printed as an assumption with the range considered, next to the result it moves. Nothing is filled in quietly.",
  },
  {
    q: "How long is the report?",
    a: "The sample below runs to ten pages across the eight sections above. Yours is as long as your data supports, and it is not padded to reach a page count.",
  },
];

export default function SetupReportsPage() {
  return (
    <div className="min-h-full bg-carbon text-gray-100">
      <div className="max-w-6xl mx-auto px-5 sm:px-8 py-14 sm:py-20">
        {/* Hero */}
        <div className="max-w-3xl">
          <p className="font-mono text-xs tracking-[0.18em] text-signal uppercase">
            SuspensionLab · Setup reports
          </p>
          <h1 className="font-display text-4xl sm:text-5xl leading-[1.05] text-white mt-5">
            A setup report for one car on one circuit.
          </h1>
          <p className="text-base sm:text-lg text-zinc-300 leading-relaxed mt-6">
            You get the changes worth trying, in the order to try them, each one with its effect
            computed from your own numbers. Anything the model cannot compute goes on a
            measure-first list instead of into the changes.
          </p>
          <p className="text-base sm:text-lg text-zinc-400 leading-relaxed mt-4">
            Every input is traced to a document you can open, or printed as an assumption with the
            range it moves. I model the car for that circuit and send the report back in three
            working days.
          </p>

          <div className="flex flex-col sm:flex-row sm:items-center gap-3 mt-9">
            <a
              href={REPORT_URL}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center justify-center gap-2 px-6 py-3.5 rounded-xl bg-signal text-carbon font-bold border border-signal hover:bg-[#d6f56e] transition-colors"
            >
              Order a report · EUR 300 <ArrowRight size={16} />
            </a>
            <a
              href={SAMPLE_PDF}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center justify-center gap-2 px-6 py-3.5 rounded-xl bg-panel text-white border border-hairline hover:border-white/25 transition-colors"
            >
              <FileText size={16} /> Read the free sample
            </a>
          </div>
          <p className="text-xs text-zinc-400 mt-4">
            One car, one circuit. Three reports for EUR 750. Half up front, delivered in three
            working days.
          </p>
        </div>

        {/* Sample figures */}
        <div className="mt-14 grid sm:grid-cols-3 gap-px bg-hairline border border-hairline rounded-2xl overflow-hidden">
          {SAMPLE_FIGURES.map((fig) => (
            <div key={fig.label} className="bg-panel p-6">
              <div className="font-mono text-2xl text-signal">
                {fig.value}
                {fig.unit ? <span className="text-sm text-zinc-400 ml-1">{fig.unit}</span> : null}
              </div>
              <div className="text-sm text-white mt-2">{fig.label}</div>
              <p className="text-xs text-zinc-400 leading-relaxed mt-2">{fig.note}</p>
            </div>
          ))}
        </div>
        <p className="text-xs text-zinc-500 mt-3">
          Figures from the SR3 XXR sample below: a factory baseline, not a customer chassis.
        </p>

        {/* What is in it */}
        <div className="grid lg:grid-cols-[1.6fr_1fr] gap-8 mt-16">
          <section aria-labelledby="inside">
            <h2 id="inside" className="font-display text-2xl text-white">
              What is in it
            </h2>
            <p className="text-sm text-zinc-400 mt-3 leading-relaxed">
              Where a number cannot be produced honestly, the report shows a dash and says what
              would fill it.
            </p>
            <ol className="mt-6 divide-y divide-[#1e242a] border-y border-[#1e242a]">
              {REPORT_SECTIONS.map((s) => (
                <li key={s.n} className="py-4 flex gap-5">
                  <span className="font-mono text-xs text-zinc-500 pt-1 shrink-0">{s.n}</span>
                  <div>
                    <h3 className="text-sm font-semibold text-white">{s.title}</h3>
                    <p className="text-sm text-zinc-400 leading-relaxed mt-1">{s.body}</p>
                  </div>
                </li>
              ))}
            </ol>
          </section>

          <aside className="space-y-6">
            <div className="rounded-2xl border border-hairline bg-panel p-6">
              <h2 className="text-sm font-semibold text-white flex items-center gap-2">
                <ShieldCheck size={16} className="text-signal" /> What it is
              </h2>
              <ul className="mt-4 space-y-3">
                {[
                  "A worked baseline for your car at one circuit, built from your numbers.",
                  "The changes worth trying, in the order to try them, each with its effect computed.",
                  "The measurements that remove the most uncertainty per hour spent.",
                ].map((item) => (
                  <li key={item} className="flex gap-2.5 text-sm text-zinc-300 leading-relaxed">
                    <Check size={15} className="text-signal shrink-0 mt-0.5" />
                    <span>{item}</span>
                  </li>
                ))}
              </ul>
            </div>

          </aside>
        </div>

        {/* Free preview */}
        <section aria-labelledby="preview" className="mt-16">
          <div className="flex flex-wrap items-end justify-between gap-3">
            <div>
              <h2 id="preview" className="font-display text-2xl text-white">
                The sample, in full
              </h2>
              <p className="text-sm text-zinc-400 mt-2 max-w-2xl leading-relaxed">
                A Radical SR3 XXR on the Dubai Grand Prix layout, built only from the documents
                Radical publishes. This is the whole document, not an extract.
              </p>
            </div>
            <a
              href={SAMPLE_PDF}
              target="_blank"
              rel="noopener noreferrer"
              className="text-xs font-semibold text-signal hover:text-white transition-colors inline-flex items-center gap-1.5"
            >
              Open in a new tab <ArrowRight size={13} />
            </a>
          </div>

          <div className="mt-5 grid sm:grid-cols-3 gap-4">
            {PREVIEW_PAGES.map((page) => (
              <a
                key={page.src}
                href={SAMPLE_PDF}
                target="_blank"
                rel="noopener noreferrer"
                className="group block rounded-xl border border-hairline bg-panel overflow-hidden hover:border-signal/50 transition-colors"
              >
                <Image
                  src={page.src}
                  alt={page.alt}
                  width={909}
                  height={1287}
                  className="w-full h-auto block"
                />
                <div className="flex items-center justify-between gap-2 px-3 py-2.5 border-t border-hairline">
                  <span className="font-mono text-xs text-zinc-400 group-hover:text-white transition-colors">
                    {page.caption}
                  </span>
                  <ArrowRight
                    size={12}
                    className="text-zinc-500 group-hover:text-signal transition-colors shrink-0"
                  />
                </div>
              </a>
            ))}
          </div>

          <div className="mt-4 rounded-xl border border-hairline bg-panel px-4 py-3 flex flex-wrap items-center justify-between gap-3">
            <span className="font-mono text-xs text-zinc-400">
              SR3_XXR_factory_baseline_sample.pdf · 10 pages · 878 KB
            </span>
            <a
              href={SAMPLE_PDF}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-2 text-xs font-semibold text-signal hover:text-white transition-colors"
            >
              <FileText size={14} /> Open the full sample <ArrowRight size={13} />
            </a>
          </div>
        </section>

        {/* Limits, after the sample: a stranger should meet the evidence before the caveats */}
        <section
          aria-labelledby="limits"
          className="mt-10 rounded-2xl border border-hairline bg-panel p-6 sm:p-7"
        >
          <h2 id="limits" className="text-sm font-semibold text-white flex items-center gap-2">
            <Minus size={16} className="text-zinc-400" /> What it is not
          </h2>
          <ul className="mt-4 grid sm:grid-cols-3 gap-x-8 gap-y-3">
            {[
              "A setup sheet for a car nobody measured.",
              "A lap time, a grip figure or a downforce figure.",
              "A page padded with numbers to look complete.",
            ].map((item) => (
              <li key={item} className="flex gap-2.5 text-sm text-zinc-400 leading-relaxed">
                <Minus size={15} className="text-zinc-500 shrink-0 mt-0.5" />
                <span>{item}</span>
              </li>
            ))}
          </ul>
        </section>

        {/* Price and terms */}
        <section aria-labelledby="price" className="mt-16">
          <h2 id="price" className="font-display text-2xl text-white">
            Price and terms
          </h2>
          <div className="mt-6 rounded-2xl border border-signal/40 bg-panel p-6">
            <div className="text-xs uppercase tracking-[0.14em] text-signal">Start here</div>
            <div className="font-mono text-3xl text-white mt-3">
              EUR 40
              <span className="text-sm text-zinc-400 ml-2 font-sans">
                Setup Snapshot, one car, one page, 24 hours
              </span>
            </div>
            <p className="text-sm text-zinc-400 mt-3 leading-relaxed max-w-2xl">
              The fastest way to see how the numbers come back: one car, one page, 24 hours. The
              full report and the three-report pack are the same analysis at more depth.
            </p>
            <a
              href={SNAPSHOT_URL}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center justify-center gap-2 px-6 py-3.5 rounded-xl bg-signal text-carbon font-bold border border-signal hover:bg-[#d6f56e] transition-colors mt-5"
            >
              Get the EUR 40 check <ArrowRight size={16} />
            </a>
          </div>

          <div className="grid sm:grid-cols-2 gap-6 mt-6">
            <div className="rounded-2xl border border-hairline bg-panel p-6">
              <div className="flex items-center justify-between gap-3">
                <div className="text-xs uppercase tracking-[0.14em] text-zinc-400">Single report</div>
              </div>
              <div className="font-mono text-3xl text-white mt-3">
                EUR 300
                <span className="text-sm text-zinc-400 ml-2 font-sans">one car, one circuit</span>
              </div>
              <p className="text-sm text-zinc-400 mt-3 leading-relaxed">
                Everything in the eight sections above, for the car and circuit you send.
              </p>
              {REPORT_URL ? (
                <a
                  href={REPORT_URL}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center justify-center gap-2 px-5 py-3 rounded-xl bg-signal text-carbon font-bold border border-signal hover:bg-[#d6f56e] transition-colors mt-5"
                >
                  Order the single report <ArrowRight size={16} />
                </a>
              ) : null}
            </div>
            <div className="rounded-2xl border border-hairline bg-panel p-6">
              <div className="flex items-center justify-between gap-3">
                <div className="text-xs uppercase tracking-[0.14em] text-zinc-400">Three reports</div>
              </div>
              <div className="font-mono text-3xl text-white mt-3">
                EUR 750
                <span className="text-sm text-zinc-400 ml-2 font-sans">three cars, or one on three circuits</span>
              </div>
              <p className="text-sm text-zinc-400 mt-3 leading-relaxed">
                EUR 250 a report, and the second circuit on the same car starts from the baseline
                the first one established.
              </p>
              {PACK_URL ? (
                <a
                  href={PACK_URL}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center justify-center gap-2 px-5 py-3 rounded-xl bg-signal text-carbon font-bold border border-signal hover:bg-[#d6f56e] transition-colors mt-5"
                >
                  Order the three-report pack <ArrowRight size={16} />
                </a>
              ) : null}
            </div>
          </div>
          <ul className="mt-6 grid sm:grid-cols-3 gap-4 text-sm text-zinc-300">
            <li className="rounded-xl border border-hairline bg-panel px-4 py-3">Half up front, half on delivery</li>
            <li className="rounded-xl border border-hairline bg-panel px-4 py-3">Three working days from the last number arriving</li>
            <li className="rounded-xl border border-hairline bg-panel px-4 py-3">Delivered as a PDF</li>
          </ul>
        </section>

        {/* The lap report. A different product, so its own quieter block rather than a fourth card. */}
        <section aria-labelledby="lap-report" className="mt-16">
          <h2 id="lap-report" className="font-display text-2xl text-white">
            One lap, read properly
          </h2>
          <div className="mt-6 rounded-2xl border border-hairline bg-panel p-6">
            <p className="text-sm text-zinc-300 leading-relaxed max-w-2xl">
              Send one iRacing telemetry export and you get a six-page PDF of what that lap
              actually did: speed and pedal traces, lateral and longitudinal g, a g-g diagram,
              corner-by-corner entry, minimum and exit speed, and the time spent loaded in each.
              Every figure is tagged MEASURED, DERIVED or ASSUMPTION, so you can see which is
              which, and the file&apos;s sha256 is printed so you can prove which data every number
              came from.
            </p>
            <p className="text-sm text-zinc-400 mt-3 leading-relaxed max-w-2xl">
              It is not setup advice, it does not predict a lap time, and it does not tell you why
              the car did anything. Two laps of the same car on the same track can go into one
              report, side by side.
            </p>
            <p className="text-sm text-zinc-400 mt-3 leading-relaxed max-w-2xl">
              <span className="text-zinc-200">This one is iRacing only</span>, and it reads a
              single export format: the 18-column CSV whose header starts{" "}
              <span className="font-mono text-xs text-zinc-300">Speed,LapDistPct</span> and ends{" "}
              <span className="font-mono text-xs text-zinc-300">PositionType</span>. The script
              reads that header and refuses any other layout instead of guessing at it. If you
              drive Assetto Corsa, ACC, rFactor or anything else, this report is not for you.
            </p>
            <div className="mt-5 flex flex-wrap items-center gap-3">
              <a
                href={LAP_SAMPLE_URL}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center justify-center gap-2 px-6 py-3.5 rounded-xl bg-signal text-carbon font-bold border border-signal hover:bg-[#d6f56e] transition-colors"
              >
                Read the free sample <ArrowRight size={16} />
              </a>
              <a
                href={LAP_REPORT_URL}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center justify-center gap-2 px-5 py-3 rounded-xl border border-hairline text-zinc-200 hover:border-signal/40 transition-colors"
              >
                Buy the lap report - $15
              </a>
            </div>
            <p className="text-xs text-zinc-500 mt-3">
              The sample is a real lap, run through the same script as every paid report.
            </p>
          </div>
        </section>

        {/* What to send */}
        <section aria-labelledby="send" className="mt-16 grid lg:grid-cols-[1fr_1fr] gap-8">
          <div>
            <h2 id="send" className="font-display text-2xl text-white">
              What to send
            </h2>
            <p className="text-sm text-zinc-400 mt-3 leading-relaxed">
              Whatever of this you have. If something is missing, the report prints what was
              assumed instead of guessing quietly.
            </p>
            <ul className="mt-5 grid sm:grid-cols-2 gap-x-6 gap-y-2.5">
              {DATA_CHECKLIST.map((item) => (
                <li key={item} className="flex gap-2.5 text-sm text-zinc-300 leading-relaxed">
                  <Check size={15} className="text-signal shrink-0 mt-0.5" />
                  <span>{item}</span>
                </li>
              ))}
            </ul>
          </div>
          <div className="rounded-2xl border border-hairline bg-panel p-6">
            <h2 className="text-sm font-semibold text-white">Frequently asked</h2>
            <dl className="mt-4 space-y-5">
              {FAQS.map((faq) => (
                <div key={faq.q}>
                  <dt className="text-sm font-semibold text-white">{faq.q}</dt>
                  <dd className="text-sm text-zinc-400 leading-relaxed mt-1">{faq.a}</dd>
                </div>
              ))}
            </dl>
          </div>
        </section>

        {/* Closing CTA */}
        <section className="mt-16 rounded-2xl border border-hairline bg-panel p-8 sm:p-12 text-center">
          <h2 className="font-display text-2xl sm:text-3xl text-white">Ready when your numbers are.</h2>
          <p className="text-sm text-zinc-400 mt-3 max-w-xl mx-auto leading-relaxed">
            Send the car, the circuit and whatever data you have. You get a reply with what is
            missing, then the report three working days after the last number arrives.
          </p>
          <div className="flex flex-col sm:flex-row items-center justify-center gap-3 mt-7">
            <a
              href={REPORT_URL}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center justify-center gap-2 px-6 py-3.5 rounded-xl bg-signal text-carbon font-bold border border-signal hover:bg-[#d6f56e] transition-colors"
            >
              Order a report · EUR 300 <ArrowRight size={16} />
            </a>
            <a
              href={SAMPLE_PDF}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center justify-center gap-2 px-6 py-3.5 rounded-xl bg-carbon text-white border border-hairline hover:border-white/25 transition-colors"
            >
              <FileText size={16} /> Read the sample first
            </a>
          </div>
          <p className="text-xs text-zinc-500 mt-6">
            Setup reports are produced by Omar Momen, using the SuspensionLab models.{" "}
            <a
              href={QUESTION_HREF}
              className="text-zinc-300 underline decoration-white/20 hover:decoration-white/60"
            >
              Ask a question before you buy
            </a>
            .
          </p>
        </section>
      </div>
    </div>
  );
}
