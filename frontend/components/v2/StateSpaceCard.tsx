import { stateSpaceRows, type StateSpaceInput } from "../../lib/v2/stateSpaceRows";

/**
 * The state-space summary rows, lifted out of app/quarter-car/page.tsx unchanged so a test can
 * render them with a chosen solver run. Same markup, same rows, same colours.
 */
export default function StateSpaceCard({ results }: { results: StateSpaceInput }) {
  return (
      <div className="h-full p-5 flex flex-col justify-center gap-4">
                              <p className="text-xs font-bold tracking-widest text-zinc-300 uppercase">State-Space Summary (Coupled 4-State Eigenvalues)</p>
                              <div className="space-y-3 font-mono text-xs">
                                {stateSpaceRows(results).map(({ label, val, color }) => (
                                  <div key={label} className="flex justify-between items-center border-b border-[#1a1a1a] pb-2">
                                    <span className="text-zinc-300">{label}</span>
                                    <span style={{ color }}>{val}</span>
                                  </div>
                                ))}
                              </div>
                              <p className="text-xs text-zinc-400 mt-2">
                                Coupled 4-state eigenvalues from matrix A (matches MATLAB export; differs from uncoupled k_w/m_s preview above).
                              </p>
                            </div>

  );
}
