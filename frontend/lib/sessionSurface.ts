/**
 * One ended session must produce one way back in.
 *
 * A 401 during a run raised the app-wide re-auth modal AND, behind it, an inline card
 * with its own "Sign in again" and "Cancel". Two competing instructions for one event,
 * and the card's link is the weaker of the two: it navigates to the sign-in page and
 * leaves the work behind, while the modal re-authenticates in place.
 *
 * The modal is the surface whenever it is up. The card keeps the link only when the
 * modal is not up, so a page that never raised it still offers a way in - and the
 * customer never sees both at once.
 */

export interface SessionSurfaceInput {
  /** The refusal was the session (401), not the account's access (403). */
  sessionProblem: boolean;
  /** The app-wide re-auth modal is on screen. */
  modalOpen: boolean;
}

export interface SessionSurfaces {
  /** The re-auth modal is a sign-in surface for this event. */
  modal: boolean;
  /** The inline card offers its own "Sign in again". */
  cardSignIn: boolean;
  /** The inline card offers a dismiss button. */
  cardDismiss: boolean;
}

export function sessionSignInSurfaces({ sessionProblem, modalOpen }: SessionSurfaceInput): SessionSurfaces {
  if (!sessionProblem) {
    // An access refusal (403) has no modal: the card is the only surface, and it keeps
    // its dismiss so the customer can clear it.
    return { modal: false, cardSignIn: true, cardDismiss: true };
  }
  if (modalOpen) {
    // The modal is the surface. The card states what happened and offers nothing to
    // click, so there is one instruction and one place to act on it.
    return { modal: true, cardSignIn: false, cardDismiss: false };
  }
  return { modal: false, cardSignIn: true, cardDismiss: false };
}

/** How many places offer "sign in" for this event. The answer must always be one. */
export function countSignInSurfaces(surfaces: SessionSurfaces): number {
  return (surfaces.modal ? 1 : 0) + (surfaces.cardSignIn ? 1 : 0);
}
