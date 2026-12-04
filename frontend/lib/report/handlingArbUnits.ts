/** The handling page adds the ARB value directly to axle roll stiffness (Nm/rad). */
export const HANDLING_ARB_ROLL_STIFFNESS_UNIT = "Nm/rad";

export function handlingArbNumberRows(front: number, rear: number) {
  return [
    { label: "ARB F", value: front.toFixed(0), unit: HANDLING_ARB_ROLL_STIFFNESS_UNIT },
    { label: "ARB R", value: rear.toFixed(0), unit: HANDLING_ARB_ROLL_STIFFNESS_UNIT },
  ];
}
