"use client";
import { useEffect, useState } from "react";
import { Trophy, Loader2 } from "lucide-react";
import { useAuth } from "../contexts/AuthContext";

/**
 * Setup Score fleet benchmark badge (Tier A1).
 *
 * Given the current simulation metrics, asks the backend to score the setup.
 * Scoring never stores anything and no fleet percentile is shown: the fleet is
 * only past submissions, not a real population, so a percentile would be invented.
 */

export interface SetupScoreResult {
  score: number;
  band: string;
  percentile: number | null;
  fleet_size: number | null;
  message: string | null;
  components: { comfort: number; grip: number; control: number };
  assumptions?: { name: string; value: number; unit: string }[];
}

interface SetupScoreBadgeProps {
  /** Sprung-mass RMS acceleration [m/s²] */
  rmsBodyAccel: number;
  /** RMS dynamic tire load [N] */
  rmsTireLoadN: number;
  /** Peak suspension travel [m] (converted to mm internally) */
  peakSuspTravelM: number;
  /** Static vertical tire load of this run [N]. Omit only if unknown; the score then says it assumed a reference value. */
  staticLoadN?: number;
  /** Working travel window of this run [mm]. Omit only if unknown; the score then says it assumed a reference value. */
  travelWindowMm?: number;
  /** Trigger: changes whenever a new simulation completes */
  runKey: string;
}

const BAND_STYLES: Record<string, string> = {
  Excellent: "text-emerald-400 border-emerald-500/30 bg-emerald-500/5",
  Good:      "text-signal border-signal/30 bg-signal/5",
  Fair:      "text-amber-400 border-amber-500/30 bg-amber-500/5",
  Poor:      "text-red-400 border-red-500/30 bg-red-500/5",
};

export default function SetupScoreBadge({
  rmsBodyAccel, rmsTireLoadN, peakSuspTravelM, staticLoadN, travelWindowMm, runKey,
}: SetupScoreBadgeProps) {
  const { fetchWithAuth } = useAuth();
  const [result, setResult] = useState<SetupScoreResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!runKey) return;
    let cancelled = false;
    setLoading(true);
    setError(null);
    fetchWithAuth("/api/v1/scores/submit", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        vehicle_class: "road",
        rms_body_accel_ms2: rmsBodyAccel,
        rms_tire_load_var_n: rmsTireLoadN,
        peak_susp_travel_mm: peakSuspTravelM * 1000,
        ...(staticLoadN && staticLoadN > 0 ? { static_load_per_corner_n: staticLoadN } : {}),
        ...(travelWindowMm && travelWindowMm > 0 ? { travel_window_mm: travelWindowMm } : {}),
        submit_to_fleet: false,
      }),
    })
      .then(async (res) => {
        if (!res.ok) throw new Error(`Score service returned ${res.status}`);
        return res.json();
      })
      .then((data: SetupScoreResult) => { if (!cancelled) setResult(data); })
      .catch((err: Error) => { if (!cancelled) setError(err.message); })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [runKey]);

  if (loading) {
    return (
      <div className="flex items-center gap-2 text-xs text-zinc-300 px-3 py-2">
        <Loader2 size={12} className="animate-spin" /> Scoring setup…
      </div>
    );
  }
  if (error || !result) return null;

  const style = BAND_STYLES[result.band] ?? BAND_STYLES.Fair;
  return (
    <div className={`inline-flex items-center gap-2.5 rounded-xl border px-3 py-2 ${style}`}
      title={`Comfort ${Math.round(result.components.comfort)} · Grip ${Math.round(result.components.grip)} · Control ${Math.round(result.components.control)}`}>
      <Trophy size={14} />
      <div className="leading-tight">
        <span className="text-sm font-bold">{result.score.toFixed(0)}</span>
        <span className="text-xs uppercase tracking-wider ml-1.5 opacity-80">{result.band}</span>
        <p className="text-xs text-zinc-400">
          Comfort {Math.round(result.components.comfort)} · Grip {Math.round(result.components.grip)} · Control {Math.round(result.components.control)}
        </p>
        {result.assumptions && result.assumptions.length > 0 && (
          <p data-testid="setup-score-assumptions" className="text-xs text-zinc-400">
            Assumes {result.assumptions.map((a) => `${a.value} ${a.unit} ${a.name}`).join(" and ")}, not taken from your car.
          </p>
        )}
      </div>
    </div>
  );
}
