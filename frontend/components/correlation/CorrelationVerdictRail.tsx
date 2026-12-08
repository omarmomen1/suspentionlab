import React from "react";
import VerdictRail from "../v2/VerdictRail";
import { correlationScoreState, type ScoreState } from "../../lib/correlationScoreState";

export interface CorrelationVerdictInput {
  /** Model comparison response, or null before anything has run. */
  data: { channels?: unknown[] | null } | null | undefined;
  activeR2: number;
  referenceIsSynthetic: boolean;
  /** Set when the compared channel was synthesized in the browser: never scored. */
  derivedScoreNote?: string | null;
}

/** Chip and rail wording for the correlation page: one source for both, so they cannot disagree. */
export function correlationVerdictView({
  data,
  activeR2,
  referenceIsSynthetic,
  derivedScoreNote,
}: CorrelationVerdictInput) {
  // A derived channel is never scored, whatever the numbers say.
  const scoreState: ScoreState = derivedScoreNote ? "not_scored" : correlationScoreState(data, activeR2);
  const verdictAllowed = scoreState === "good" && !referenceIsSynthetic;
  const chip =
    scoreState === "no_data" ? { label: "NO DATA", tone: "idle" as const }
    : scoreState === "not_scored" ? { label: "NOT SCORED", tone: "idle" as const }
    : referenceIsSynthetic ? { label: "SAMPLE DATA", tone: "warn" as const }
    : verdictAllowed ? { label: "CORRELATED", tone: "ok" as const }
    : { label: "UNVERIFIED", tone: "bad" as const };
  const railStatus =
    scoreState === "no_data" || scoreState === "not_scored" ? null
    : referenceIsSynthetic ? "WARNING"
    : verdictAllowed ? "VERIFIED"
    : "FAILED";
  const railLabel =
    scoreState === "no_data" ? undefined
    : scoreState === "not_scored" ? "NOT SCORED"
    : referenceIsSynthetic ? "SAMPLE - NO VERDICT"
    : verdictAllowed ? "CORRELATED"
    : "UNVERIFIED (R2 < 0.70)";
  return { scoreState, verdictAllowed, chip, railStatus, railLabel };
}

export default function CorrelationVerdictRail(
  props: CorrelationVerdictInput & { heroes: React.ComponentProps<typeof VerdictRail>["heroes"] },
) {
  const v = correlationVerdictView(props);
  return (
    <VerdictRail
      status={v.railStatus}
      statusLabel={v.railLabel}
      solverVersion="Deterministic detector + ODE models"
      runId={null}
      heroes={props.heroes}
    />
  );
}
