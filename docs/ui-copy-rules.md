# Rules for UI copy that has to be true

Two rules, both learned from shipping sentences that were wrong in a way a reader could not check.

## 1. Ask what the code can distinguish before writing the sentence

A string can only be as specific as the state behind it. If the sentence needs to tell two cases
apart and the state has one value for both, the fix is in the code first and the words second.

The worked example: `PlanGate` printed "The access check did not come back" whenever
`entitlement === "failed"`, but that state covers both a 401 from the server and a check that never
answered. The card was telling a reader nothing came back when something had. The repair was to carry
the outcome (`entitlementOutcome`) and branch the copy on it, not to soften the sentence.

The order matters: a softened sentence written first hides the missing distinction, and the next
person reads the copy as evidence that the state is already fine.

## 2. A shared component does not get per-page copy

When one page needs a sentence the others cannot honestly say, do not put a page check inside the
shared component. Pass the copy in as a prop from the page that can back it.

The worked example: the session-ended card wanted "Signing in again picks up where you left off",
which is only proved on `/handling`, where the draft survives a reload. `PlanGate` wraps every studio.
Naming a page inside the gate would have rotted the first time another page grew a draft, so the
sentence became "Signing in again lets you carry on", which is true wherever the card appears.

If a page ever genuinely needs its own sentence, the prop is the mechanism. A conditional on
`pathname` inside a shared component is the thing to refuse.
