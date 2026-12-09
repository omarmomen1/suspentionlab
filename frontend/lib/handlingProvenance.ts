/**
 * lib/handlingProvenance.ts
 *
 * What the handling page's provenance chip says.
 *
 * The chip used to print `LUT {kinematics_study_id} | {solver version}` unconditionally, and the
 * backend filled `kinematics_study_id` with the literal "KIN-DEFAULT-LUT" when no study was supplied.
 * So a run with no kinematics study at all displayed a LUT id next to the solver version, on the same
 * screen as a notice saying the roll centre heights were defaulted without a K&C LUT. Nothing ever
 * defined a study by that id: it existed only so the field would not be empty.
 *
 * The rule here is that the chip may only name a study the run actually carried. With no study it
 * says so plainly instead of inventing a name.
 */

export type HandlingProvenanceLike = {
  kinematics_study_id?: string | null;
  solver_versions?: { handling_dynamics?: string | null } | null;
};

export function kinematicsChipLabel(provenance: HandlingProvenanceLike | null | undefined): string | null {
  if (!provenance) return null;
  const version = (provenance.solver_versions?.handling_dynamics ?? "").trim();
  const study = (provenance.kinematics_study_id ?? "").trim();

  const head = study ? `LUT ${study}` : "Default kinematics, no study";
  return version ? `${head} | ${version}` : head;
}
