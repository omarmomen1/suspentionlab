import { REFERENCE_GEOMETRY_DISCLOSURE } from "../../lib/referenceCircuitGeometry";

/**
 * The line that says the circuit behind a real name is a geometry we built.
 *
 * It renders on the face of both places a reader meets a circuit - under the preset circuit
 * buttons on /lap-sim and under the 3D reference circuit select in the Studio rail - because a
 * hover title or a details block is not where a reader is looking when they read a lap time.
 *
 * The words come from `lib/referenceCircuitGeometry` rather than being written twice: two
 * sentences about the same thing would read as two different caveats.
 */
export function ReferenceCircuitDisclosure({
  testId,
  className = "",
}: {
  testId: string;
  className?: string;
}) {
  return (
    <p
      data-testid={testId}
      className={`text-[11px] leading-snug text-zinc-400 ${className}`.trim()}
    >
      {REFERENCE_GEOMETRY_DISCLOSURE}
    </p>
  );
}
