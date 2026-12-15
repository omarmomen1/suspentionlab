/**
 * What Reset says before it replaces the user's car.
 *
 * On /handling, Reset is one click, there is no undo, and it swaps whatever car is loaded for
 * the page's own generic example - 1200 kg, 0.40 m CG, 30 kN/m springs, 20/10 kNm/rad bars,
 * which the page's provenance text itself calls "a generic example car ... not a measurement of
 * your car". A notice after the fact arrives after the damage, so the sentence comes first and
 * names both sides: what it takes away, then what it puts there.
 */
export const HANDLING_GENERIC_CAR = { massKg: 1200, cgM: 0.4 } as const;

const mass = (kg: number) => `${Number(kg).toFixed(0)} kg`;
const cg = (m: number) => `${Number(m).toFixed(2)} m CG`;

export function resetConfirmSentence(massKg: number, cgM: number): string {
  return (
    `Reset the car to the generic example? This replaces ${mass(massKg)} and ${cg(cgM)} ` +
    `with the generic ${mass(HANDLING_GENERIC_CAR.massKg)} and ${cg(HANDLING_GENERIC_CAR.cgM)}.`
  );
}
