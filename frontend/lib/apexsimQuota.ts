/**
 * lib/apexsimQuota.ts — the monthly cap on the ApexSim compute endpoints, read from the response.
 *
 * The ApexSim 2.0 studio now spends a monthly simulation run per solve, the same allowance every
 * other solver route spends. A refused call answers 402 with the API's own sentence naming the
 * count, the cap, the plan and the month. That sentence is the thing a person needs to read: it is
 * the only place that says which plan they are on and when the allowance comes back.
 *
 * The classification is on the STATUS, not on the words. The 402 sentence and a 429 sentence read
 * similarly ("another run is in flight" vs "your allowance is spent"), and the correct next step is
 * opposite: a 402 is terminal for the month, a 429 clears when the in-flight run finishes. Reading
 * the status is the only way to be sure which one arrived.
 *
 * A 402 is not retried. Nothing on this page retries it, and the notice offers no retry button,
 * because the same request will be refused until the plan is upgraded, credits are bought, or the
 * month rolls over.
 */

export interface ApexSimQuotaRefusal {
  /** The API's sentence, verbatim. Never reworded: it names the plan and the month. */
  sentence: string;
}

interface ApiErrorLike {
  status?: unknown;
  body?: unknown;
  message?: unknown;
}

/** The detail string out of an error body, when the body is JSON with a string `detail`. */
function detailFrom(body: string): string | null {
  if (!body) return null;
  try {
    const parsed: unknown = JSON.parse(body);
    if (parsed && typeof parsed === "object" && "detail" in parsed) {
      const detail = (parsed as { detail?: unknown }).detail;
      if (typeof detail === "string" && detail.trim()) return detail.trim();
    }
  } catch {
    // Not JSON. Fall through to null rather than showing a fragment of a stack trace.
  }
  return null;
}

/**
 * The refusal when this error is the monthly cap, null for every other error.
 *
 * When the status is 402 but the body carries no readable sentence, the sentence falls back to the
 * one thing that is certainly true - the allowance is spent - rather than to the transport message,
 * which reads `API 402 Payment Required: {...}` and tells a person nothing.
 */
export function apexSimQuotaRefusal(error: unknown): ApexSimQuotaRefusal | null {
  if (!error || typeof error !== "object") return null;
  const err = error as ApiErrorLike;
  if (err.status !== 402) return null;
  const body = typeof err.body === "string" ? err.body : "";
  const sentence =
    detailFrom(body) ??
    "This month's simulation allowance is spent, so the run was not started and nothing was charged.";
  return { sentence };
}

/**
 * What the page's primary run button says, and whether it may be pressed.
 *
 * The refused state is not the same as the idle one. A spent allowance leaves the button in a
 * state that names why it cannot run, rather than looking ready and then doing nothing when
 * pressed: a tap that produces no visible change is how a user concludes the app is broken and
 * taps again. `title` carries the API's sentence, which names the plan and the month, so the
 * reason survives even after the notice has been scrolled past.
 */
export interface ApexSimRunActionState {
  label: string;
  disabled: boolean;
  title?: string;
}

export function apexSimRunActionState(input: {
  signedIn: boolean;
  manifestReady: boolean;
  refusal: ApexSimQuotaRefusal | null;
}): ApexSimRunActionState {
  if (input.refusal) {
    return { label: "Allowance spent", disabled: true, title: input.refusal.sentence };
  }
  if (!input.signedIn) {
    return { label: "Sign in to solve", disabled: true };
  }
  return { label: "Run coupled solve", disabled: !input.manifestReady };
}

/** The part of an element this needs, so it can be tested without a DOM. */
interface Scrollable {
  scrollIntoView?: (options?: { block?: "center"; behavior?: "smooth" }) => void;
}

/**
 * Whether the notice is out of view and needs scrolling to.
 *
 * Only scroll when it is needed: on a desktop window the notice is already on screen, and scrolling
 * anyway would jump the page for a reader who was never going to miss it. A card that is only
 * partly on screen counts as out of view, because the part that is missing is the sentence.
 */
export function refusalNeedsScroll(
  rect: { top: number; bottom: number },
  viewportHeight: number
): boolean {
  return rect.top < 0 || rect.bottom > viewportHeight;
}

/**
 * Bring a refusal to the reader.
 *
 * The notice sits in the studio's middle column, which on a phone is several screens below the
 * Run button. A refusal the user never sees is indistinguishable from a button that does nothing,
 * so the notice asks to be scrolled to instead of waiting to be found. Centring it keeps the whole
 * card on screen, including the upgrade link. Guarded: jsdom and older browsers have no
 * scrollIntoView, and a missing scroll must never take the refusal down with it.
 */
export function scrollRefusalIntoView(el: Scrollable | null | undefined): void {
  el?.scrollIntoView?.({ block: "center", behavior: "smooth" });
}
