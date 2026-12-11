import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Licensing — SuspensionLab",
  description:
    "License the SuspensionLab vehicle dynamics engine: 14-DOF vehicle model, Pacejka tyres, suspension kinematics and a lap solver behind a JSON API. Validation status stated in full.",
};

const CONTACT_EMAIL = "omarmomen685@gmail.com";
const BRIEF_PATH = "/downloads/suspensionlab-technical-brief.pdf";

const MODELS = [
  "2-DOF quarter car",
  "4-DOF half car",
  "7-DOF full car",
  "14-DOF vehicle",
  "Double-wishbone kinematics",
  "Pacejka MF 5.2–6.2",
  "Quasi-steady lap solver",
];

type Verdict = "pass" | "partial" | "fail" | "none";

const VALIDATION: { check: string; reference: string; model: string; verdict: Verdict; result: string }[] = [
  {
    check: "Statics and steady-state yaw",
    reference: "1998 NHTSA Civic, seven measured inputs",
    model: "14-DOF model, pre-2.0. Data not in the repo."
    verdict: "pass",
    result:
      "PASS — all inputs inside class ranges. 1 g lateral load transfer 3,916 N vs 3,917 N measured. Yaw 13.70 vs 13.76 deg/s.",
  },
  {
    check: "14-DOF transient response",
    reference: "Stanford VW Golf, Thunderhill",
    model: "14-DOF model, pre-2.0. Data not in the repo."
    verdict: "partial",
    result:
      "PARTIAL — yaw correlation 0.75–0.98 over 5 s; lateral acceleration correlation 0.03 at 0.5 s and 0.58 at 5 s. Under-predicts lateral acceleration.",
  },
  {
    check: "Handling diagram",
    reference: "KIT Hyundai IONIQ 5",
    model: "Handling model, pre-2.0. Data not in the repo."
    verdict: "fail",
    result:
      "FAIL — calls an understeering car neutral: −0.23 vs +1.33 deg/g measured.",
  },
  {
    check: "Absolute lap time",
    reference: "GT3 at Spa, published 2:15.2",
    model: "ApexSim 2.0 lap engine."
    verdict: "fail",
    result:
      "UNVALIDATED — 2:05.6 predicted, 9.5 s optimistic (7%). The reference circuit is a spline, not survey data, and most of that gap sits in its shape.",
  },
  {
    check: "Tyre, aero, kinematics, dampers, brakes, powertrain",
    reference: "No measured data we may use",
    model: "ApexSim 2.0."
    verdict: "none",
    result: "NOT VALIDATED — no claim made.",
  },
  {
    check: "Active-suspension rig",
    reference: "Quanser laboratory rig, 1 kHz",
    model: "14-DOF model, pre-2.0. Data not in the repo."
    verdict: "partial",
    result:
      "INCONCLUSIVE — the model does not reproduce the rig; input and rig mismatch dominate.",
  },
];

const VERDICT_CLASS: Record<Verdict, string> = {
  pass: "text-verified",
  partial: "text-gray-300",
  fail: "text-fault",
  none: "text-zinc-400",
};

const NOT_BUILT = [
  ["Driver model", "Quasi-steady friction limit, no optimal control. Estimated +1.2–2.0 s at Spa."],
  [
    "Setup sensitivity",
    "Roll stiffness distribution does not enter the cornering limit yet: an anti-roll bar change moves the lap by hundredths of a second. Being fixed.",
  ],
  ["Aero", "One constant with fixed balance. No ride-height or yaw map."],
  ["Tyre thermal, pressure, wear", "Not modelled. Baselines are ASSUMED_DEFAULT."],
  ["Real-car correlation", "None yet. One logged lap, with its setup, closes it."],
  ["Real-time", "Not a 1 kHz driver-in-the-loop plant model, and not sold as one."],
];

const FORMS = [
  {
    name: "Hosted API",
    price: "€0.015 per run",
    sub: "€500/month minimum, or €15,000 flat",
    get: "We run the service; you call it with JSON. Runs isolated per tenant.",
    not: "No source code. No offline operation.",
  },
  {
    name: "Source licence",
    price: "€24,000 a year",
    sub: "Python package and Docker image",
    get: "Runs in your infrastructure, up to five named engineers.",
    not: "No redistribution. No right to publish the source.",
  },
  {
    name: "OEM embed",
    price: "from €45,000 a year",
    sub: "Inside a product you ship",
    get: "Distribution inside your product, including a port to your runtime.",
    not: "No standalone resale. No sublicensing.",
  },
];

const CAPABILITIES = [
  {
    title: "One run, one answer",
    body: "Car, circuit and setup in. Lap time, sector and corner splits, and the speed trace out.",
  },
  {
    title: "The budget must sum",
    body: "Ranked deltas have to add up to the total within 0.001 s, or the run is returned as an error instead of a budget.",
  },
  {
    title: "Sensitivities, not opinions",
    body: "d(lap time)/d(setup parameter) over nine parameters, each derivative reported with the slopes it came from.",
  },
  {
    title: "Every run is a record",
    body: "Immutable, with model versions, code reference and provenance IDs for every derived number.",
  },
  {
    title: "Your telemetry",
    body: "MoTeC, AiM and CSV ingest; tracks built from GPS or CSV; channel health and unit checks.",
  },
];

const PILOT = [
  ["Weeks 1–2", "Your telemetry in. Six parameters fitted to one logged lap, residuals reported per corner."],
  ["Weeks 3–4", "Integrated in your product against one endpoint, on your codebase or ours."],
  ["Weeks 5–8", "A written tolerance we both agree counts as correlated, and a residual report against it."],
];

export default function LicensingPage() {
  return (
    <div className="min-h-full bg-black pt-[44px]">
      <div className="mx-auto max-w-4xl px-6 py-16">
        {/* Hero */}
        <p className="font-mono text-[11px] tracking-[0.22em] text-signal">LICENSING</p>
        <h1 className="mt-4 font-display text-4xl font-bold tracking-tight text-white md:text-5xl">
          A vehicle dynamics engine you can license.
        </h1>
        <p className="mt-5 max-w-2xl text-lg leading-relaxed text-gray-300">
          Fourteen degrees of freedom, Pacejka tyres, double-wishbone kinematics and a
          quasi-steady lap solver behind a JSON API. It returns a lap time, a
          conservation-checked budget of where the time went, and which inputs it is and
          is not yet sensitive to.
        </p>

        <div className="mt-8 border border-hairline bg-panel p-5">
          <div className="flex items-start gap-3">
            <span className="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-fault" />
            <div>
              <p className="text-sm font-semibold text-white">
                Not validated against a real car.
              </p>
              <p className="mt-1 text-sm leading-relaxed text-gray-300">
                The full validation table is below, including the checks that fail. Every
                uncorrelated run is labelled PREDICTION and cannot be exported as a result.
              </p>
            </div>
          </div>
        </div>

        <div className="mt-6 flex flex-wrap items-center gap-3">
          <a
            href={BRIEF_PATH}
            className="bg-signal px-5 py-3 text-sm font-semibold text-carbon transition-colors hover:bg-white"
          >
            Download the technical brief (PDF)
          </a>
          <a
            href={`mailto:${CONTACT_EMAIL}?subject=SuspensionLab%20licensing`}
            className="border border-hairline px-5 py-3 text-sm font-semibold text-white transition-colors hover:border-signal hover:text-signal"
          >
            Write to the author
          </a>
        </div>
        <p className="mt-5 flex flex-wrap items-baseline gap-x-4 gap-y-1">
          <span className="font-display text-lg font-semibold text-white">
            Pilot €3,000 for eight weeks
          </span>
          <span className="font-mono text-xs text-zinc-400">
            €15,000/yr hosted · €24,000/yr source
          </span>
        </p>

        {/* What it does */}
        <section className="mt-16">
          <h2 className="border-b border-hairline pb-2 font-mono text-[11px] uppercase tracking-[0.2em] text-zinc-400">
            What it does
          </h2>
          <div className="mt-6 grid gap-x-10 gap-y-6 md:grid-cols-2">
            {CAPABILITIES.map((c) => (
              <div key={c.title}>
                <p className="text-sm font-semibold text-white">{c.title}</p>
                <p className="mt-1 text-sm leading-relaxed text-gray-400">{c.body}</p>
              </div>
            ))}
          </div>
          <div className="mt-7 flex flex-wrap gap-2">
            {MODELS.map((m) => (
              <span
                key={m}
                className="border border-hairline px-2.5 py-1 font-mono text-[11px] text-gray-300"
              >
                {m}
              </span>
            ))}
          </div>
          <p className="mt-5 font-mono text-xs text-zinc-400">
            Six endpoints under /api/v2/apexsim · JSON in, JSON out · Docker image · no browser dependency
          </p>
        </section>

        {/* Validation */}
        <section className="mt-16">
          <h2 className="border-b border-hairline pb-2 font-mono text-[11px] uppercase tracking-[0.2em] text-zinc-400">
            Validation status
          </h2>
          <p className="mt-4 max-w-2xl text-sm leading-relaxed text-gray-300">
            Every check we have run, including the ones that fail. Nothing outside this table
            is a validation result.
          </p>
          <div className="mt-5 divide-y divide-hairline border-y border-hairline">
            {VALIDATION.map((row) => (
              <div key={row.check} className="grid gap-1 py-4 md:grid-cols-[220px_1fr] md:gap-6">
                <div>
                  <p className="text-sm font-semibold text-white">{row.check}</p>
                  <p className="mt-0.5 text-xs text-zinc-400">{row.reference}</p>
                  <p className="mt-1 font-mono text-[10px] uppercase tracking-[0.08em] text-zinc-500">
                    {row.model}
                  </p>
                </div>
                <p className={`text-sm leading-relaxed ${VERDICT_CLASS[row.verdict]}`}>
                  {row.result}
                </p>
              </div>
            ))}
          </div>
          <p className="mt-4 text-xs leading-relaxed text-zinc-400">
            Model column: rows marked pre-2.0 were produced by the earlier 14-DOF engine and its
            handling model, not by the ApexSim 2.0 code being licensed, and the data behind them
            is not in the repository, so they cannot be re-run from it. The Spa row is the only
            lap time here from ApexSim 2.0.
          </p>
          <p className="mt-2 text-xs leading-relaxed text-zinc-400">
            Tyre baselines ship labelled ASSUMED_DEFAULT; they are not a fit to measured data.
            Car templates (1,320 kg GT3, 800 kg solver default) are editable and carry the same
            label.
          </p>

          <div className="mt-8">
            <p className="font-mono text-[11px] uppercase tracking-[0.2em] text-zinc-400">
              Not built yet
            </p>
            <div className="mt-3 divide-y divide-hairline border-y border-hairline">
              {NOT_BUILT.map(([item, detail]) => (
                <div key={item} className="grid gap-1 py-3 md:grid-cols-[220px_1fr] md:gap-6">
                  <p className="text-sm font-medium text-gray-300">{item}</p>
                  <p className="text-sm leading-relaxed text-zinc-400">{detail}</p>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* Licence forms */}
        <section className="mt-16">
          <h2 className="border-b border-hairline pb-2 font-mono text-[11px] uppercase tracking-[0.2em] text-zinc-400">
            Three ways to license
          </h2>
          <div className="mt-6 grid gap-4 md:grid-cols-3">
            {FORMS.map((f) => (
              <div key={f.name} className="border border-hairline bg-panel p-5">
                <p className="text-sm font-semibold text-white">{f.name}</p>
                <p className="mt-3 font-mono text-lg text-signal">{f.price}</p>
                <p className="mt-0.5 text-xs text-zinc-400">{f.sub}</p>
                <p className="mt-4 text-sm leading-relaxed text-gray-300">{f.get}</p>
                <p className="mt-2 text-xs leading-relaxed text-zinc-500">{f.not}</p>
              </div>
            ))}
          </div>
          <p className="mt-4 text-sm leading-relaxed text-gray-300">
            Every form starts with the same pilot: <span className="text-white">€3,000 for eight
            weeks</span>, one product, one car class calibrated, credited in full against year one.
          </p>
        </section>

        {/* Pilot */}
        <section className="mt-16">
          <h2 className="border-b border-hairline pb-2 font-mono text-[11px] uppercase tracking-[0.2em] text-zinc-400">
            What a pilot looks like
          </h2>
          <div className="mt-6 space-y-4">
            {PILOT.map(([week, body]) => (
              <div key={week} className="grid gap-1 md:grid-cols-[110px_1fr] md:gap-6">
                <p className="font-mono text-xs text-signal">{week}</p>
                <p className="text-sm leading-relaxed text-gray-300">{body}</p>
              </div>
            ))}
          </div>
          <div className="mt-7 border border-hairline p-5">
            <p className="text-sm font-semibold text-white">What we need from you</p>
            <ul className="mt-2 space-y-1 text-sm leading-relaxed text-gray-300">
              <li>One logged lap, or simulator telemetry, with the setup that produced it.</li>
              <li>A named technical contact who can read a speed trace.</li>
              <li>Two integration windows in the first six weeks.</li>
            </ul>
          </div>
        </section>

        {/* Contact */}
        <section className="mt-16 border-t border-hairline pt-8">
          <p className="text-sm leading-relaxed text-gray-300">
            Licensing is handled by the engineer who wrote the engine, not a sales team.
            Write to{" "}
            <a
              href={`mailto:${CONTACT_EMAIL}?subject=SuspensionLab%20licensing`}
              className="text-signal hover:underline"
            >
              {CONTACT_EMAIL}
            </a>{" "}
            with the car and the simulator or dataset you care about.
          </p>
          <p className="mt-3 font-mono text-xs text-zinc-500">
            SuspensionLab · suspensionlab-studio.onrender.com · Technical brief v1.0, 11 December 2026
          </p>
        </section>
      </div>
    </div>
  );
}
