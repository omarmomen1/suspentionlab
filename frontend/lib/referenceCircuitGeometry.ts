/**
 * What the lap-sim circuits are, said once so both surfaces that offer them say the same thing.
 *
 * The preset circuits on /lap-sim and the 3D reference circuits in the Studio rail carry real
 * circuit names and real published lengths, and nothing on either surface said the shape behind
 * the name is ours. It is not a survey: `synthesizeTrackGeometry` in the lap-sim page builds the
 * centreline from a list of corner radii, and the shipped Spa curve integrates 17.4 degrees short
 * of a closed lap. The radii are published ones (see `lib/championshipCircuits`), but a set of
 * published corner radii is not a surveyed centreline, and a lap driven round this shape is not a
 * lap of the circuit it is named after.
 *
 * The voice is the one /14dof already uses for its own made-up track: "It is a test track you
 * define, not a surveyed circuit."
 */
export const REFERENCE_GEOMETRY_DISCLOSURE =
  "These are reference geometries built for comparison, not surveyed centrelines, and lap times " +
  "from them are not comparable to the real circuit.";
