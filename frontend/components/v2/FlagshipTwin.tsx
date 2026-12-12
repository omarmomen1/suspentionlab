"use client";

/**
 * FlagshipTwin — the Twin panel on the landing page.
 *
 * Twin is a specification and a mockup. It is not built, it is not priced, and nothing here is a
 * customer result. The screen below is drawn from the design study so the shape of the output is
 * legible, and every figure on it is stamped ILLUSTRATION for that reason.
 *
 * The design argument, which is the part worth showing: Twin's value goes up because our base
 * model is imperfect. It fits the model to the customer's own lap, prints the error before and
 * after, and refuses the parameters one lap cannot identify instead of guessing them.
 */

import React from "react";

interface Parameter {
  name: string;
  identified: boolean;
  detail: string;
}

/** Nine parameters asked for from one logged lap. Four are identifiable; five are not. */
const PARAMETERS: Parameter[] = [
  { name: "Mass", identified: true, detail: "3.4 %" },
  { name: "CG height", identified: true, detail: "0.51 m" },
  { name: "Tyre lateral stiffness", identified: true, detail: "fitted" },
  { name: "Front wheel rate", identified: true, detail: "fitted" },
  { name: "Rear wheel rate", identified: false, detail: "needs a bump event" },
  { name: "Front damper", identified: false, detail: "no step input in this lap" },
  { name: "Rear damper", identified: false, detail: "no step input in this lap" },
  { name: "Aero balance", identified: false, detail: "speed range too narrow" },
  { name: "Brake balance", identified: false, detail: "not separable from tyre stiffness" },
];

export default function FlagshipTwin() {
  const identified = PARAMETERS.filter((p) => p.identified).length;

  return (
    <article
      data-testid="flagship-twin"
      className="flex h-full flex-col rounded border border-hairline bg-panel"
    >
      <header className="border-b border-hairline p-5">
        <div className="flex items-center gap-2">
          <span
            data-testid="twin-state"
            className="inline-flex items-center gap-1.5 rounded border border-dashed border-slate-500/70 bg-transparent px-2 py-0.5 text-xs font-bold uppercase tracking-[0.14em] text-slate-200"
          >
            <span aria-hidden className="h-1.5 w-1.5 rounded-full border border-current" />
            Not built · specification
          </span>
          <span className="text-xs uppercase tracking-[0.14em] text-gray-500">Flagship 02</span>
        </div>
        <h3 className="mt-2 font-[var(--font-display)] text-2xl font-bold text-white">Twin</h3>
        <p className="mt-1 text-sm leading-relaxed text-gray-400">
          Fit the model to one logged lap, print how far off it was before and after, then answer
          setup what-ifs against that car instead of ours.
        </p>
      </header>

      <div className="flex-1 p-5">
        {/* The mock screen */}
        <div
          data-testid="twin-screen"
          className="rounded border border-hairline bg-carbon"
          aria-label="Mock screen: Twin output on one logged lap. Illustration from the design study, not a customer result."
        >
          <div className="flex items-center justify-between border-b border-hairline px-3 py-2">
            <p className="font-mono text-xs text-gray-400">Twin · customer GT3 · 1 logged lap</p>
            <span className="rounded border border-slate-500/70 px-1.5 py-0.5 text-xs font-bold uppercase tracking-[0.12em] text-slate-300">
              Illustration
            </span>
          </div>

          <div className="grid grid-cols-2 divide-x divide-hairline border-b border-hairline">
            <div className="p-3">
              <p className="text-xs uppercase tracking-[0.14em] text-gray-500">Error before the fit</p>
              <p className="v2-num mt-1 text-2xl font-bold text-gray-300">
                9.53 <span className="text-xs font-normal text-gray-500">s</span>
              </p>
            </div>
            <div className="p-3">
              <p className="text-xs uppercase tracking-[0.14em] text-signal">Error after the fit</p>
              <p className="v2-num mt-1 text-2xl font-bold text-signal">
                0.41 <span className="text-xs font-normal text-gray-500">s</span>
              </p>
            </div>
          </div>

          <div className="border-b border-hairline px-3 py-2">
            <p className="text-xs uppercase tracking-[0.14em] text-gray-500">
              {PARAMETERS.length} parameters asked for · {identified} identified ·{" "}
              {PARAMETERS.length - identified} refused
            </p>
            {/* Two columns on a phone: three columns leave about 80 px for a label, which cut
                "Tyre lateral stiffness" to "Tyre lateral st...". The labels say what the number is. */}
            <ul className="mt-2 grid grid-cols-2 gap-1 sm:grid-cols-3">
              {PARAMETERS.map((p) => (
                <li
                  key={p.name}
                  title={p.detail}
                  className={`rounded border px-1.5 py-1 ${
                    p.identified
                      ? "border-signal/40 bg-black/20"
                      : "border-dashed border-slate-600/70 bg-transparent"
                  }`}
                >
                  <p
                    className={`text-xs font-semibold leading-snug break-words ${
                      p.identified ? "text-gray-100" : "text-gray-500"
                    }`}
                  >
                    {p.name}
                  </p>
                  <p
                    className={`v2-num text-xs leading-snug break-words ${
                      p.identified ? "text-signal" : "text-gray-500"
                    }`}
                  >
                    {p.identified ? p.detail : "refused"}
                  </p>
                </li>
              ))}
            </ul>
          </div>

          <div className="px-3 py-2">
            <p className="text-xs uppercase tracking-[0.14em] text-gray-500">What-if, with its band</p>
            <div className="mt-1 flex items-baseline justify-between gap-3">
              <p className="text-xs text-gray-300">Rear ARB +20%</p>
              <p className="v2-num text-xs text-gray-200">
                -0.18 s <span className="text-gray-500">band ±0.31 s</span>
              </p>
            </div>
            {/* The band straddles zero: the honest read is that this is not a gain. */}
            <div className="relative mt-3 h-5 w-full">
              <div className="absolute inset-x-0 top-1/2 h-px -translate-y-1/2 bg-white/15" aria-hidden />
              <div
                className="absolute inset-y-0 left-[11%] w-[62%] rounded-sm border border-dashed border-signal/60 bg-signal/10"
                aria-hidden
              />
              <div className="absolute inset-y-0 left-[42%] w-0.5 -translate-x-1/2 bg-signal" aria-hidden />
              <div className="absolute inset-y-0 left-[60%] w-px -translate-x-1/2 bg-white/50" aria-hidden />
            </div>
            <div className="relative mt-1 h-3 text-xs text-gray-500">
              <span className="v2-num absolute left-[11%] -translate-x-1/2">-0.49 s</span>
              <span className="v2-num absolute left-[73%] -translate-x-1/2">+0.13 s</span>
            </div>
            <p className="mt-1.5 text-xs leading-relaxed text-gray-500">
              The band crosses zero, so the screen says the change is inside the noise instead of
              promising the gain.
            </p>
          </div>
        </div>

        <p className="mt-2 text-xs leading-relaxed text-gray-500">
          Every figure on that screen comes from the design study, not from a customer&apos;s lap,
          because Twin has not been built. It is here to show the shape of the output, not to
          promise a result.
        </p>

        {/* How it works */}
        <ol className="mt-4 space-y-2">
          {[
            ["One logged lap in", "Steering, throttle, brake, yaw rate and speed from the customer's own data logger. No model of ours is assumed to be right."],
            ["Fit, then hold out", "Fit on one lap and predict a second one blind. The miss on the second lap is the number that goes on screen, not the fit."],
            ["Refuse what one lap cannot identify", "If a parameter is not separable from the others, Twin says which one and why, and the what-ifs that depend on it go dark instead of guessing."],
          ].map(([title, body], i) => (
            <li key={title} className="flex gap-3 border-t border-hairline pt-2 first:border-t-0 first:pt-0">
              <span className="v2-num text-xs font-bold text-signal">{String(i + 1).padStart(2, "0")}</span>
              <div>
                <p className="text-xs font-semibold text-white">{title}</p>
                <p className="mt-0.5 text-xs leading-relaxed text-gray-400">{body}</p>
              </div>
            </li>
          ))}
        </ol>
      </div>

      <footer className="border-t border-hairline p-5">
        <p className="text-xs leading-relaxed text-gray-400">
          <span className="font-semibold text-white">The test it has to pass:</span> fit on one lap,
          predict a second one blind, and put the miss on screen. A fit shown only where it was
          fitted is a magic trick, and an engineer spots it in ten seconds.
        </p>
        <p className="mt-2 text-xs uppercase tracking-[0.12em] text-gray-500">
          No price, no date, no waitlist
        </p>
      </footer>
    </article>
  );
}
