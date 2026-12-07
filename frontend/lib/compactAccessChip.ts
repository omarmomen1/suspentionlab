/**
 * One "check again" control per page.
 *
 * Every gated control on a page shares the same access check, so a toolbar with three
 * gated controls rendered three identical "ACCESS · check again" buttons for one state.
 * Three of the same button is not a state. The first compact gate to render on a path
 * owns the chip; the rest render nothing and stay gated.
 */
const owner = new Map<string, symbol>();

export function claimAccessChip(key: string, id: symbol): boolean {
  const current = owner.get(key);
  if (!current) {
    owner.set(key, id);
    return true;
  }
  return current === id;
}

export function releaseAccessChip(key: string, id: symbol): void {
  if (owner.get(key) === id) owner.delete(key);
}

/** Test hook: forget every claim. */
export function resetAccessChipClaims(): void {
  owner.clear();
}
