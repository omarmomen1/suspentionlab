"use client";

import { alignmentOfPreset, withStaticAlignment, staticAlignmentText, STATIC_ALIGNMENT_NOTE, type StaticAlignment } from "../../lib/kinematicsStatic";
import React, { useState, useCallback, useRef, useEffect, useMemo } from "react";
import Plot from "../../components/sim/Plot";
import { useAuth } from "../../contexts/AuthContext";
import KinematicsModelValidity from "../../components/kinematics/KinematicsModelValidity";
import TrustBadge from "../../components/TrustBadge";
import { GT3_MOTION_RATIO_BAND } from "../../lib/v2/instruments";
import BlueprintSVG from "../../components/v2/instruments/BlueprintSVG";
import { kinematicsLedgerRows } from "../../lib/v2/ledgers";
import StudioCockpit, { CockpitNumber } from "../../components/studio/StudioShell";
import PanelChips from "../../components/studio/PanelChips";
import StudioCard from "../../components/studio/StudioCard";
import { useStudioLayers } from "../../components/studio/useStudioLayers";
import { KINEMATICS_INVENTORY, KINEMATICS_NUMBERS, KINEMATICS_PANELS } from "../../components/studio/inventories";
import { cockpitNumberIds, panelClassName, panelVisibility } from "../../components/studio/viewMode";
import VerdictRail from "../../components/v2/VerdictRail";
import LedgerDock from "../../components/v2/instruments/LedgerDock";
import { verdictStatus } from "../../lib/v2/status";
import { solveOnMount } from "../../lib/solveSchedule";
import { KinematicsRun, adoptRunId, newKinematicsRun, runHeaders } from "../../lib/kinematicsRun";
import MotionRatioField from "../../components/v2/instruments/MotionRatioField";
import type { SteerGridResponse } from "../../lib/v2/phase4";
import SuspensionKinematics3D, { KinematicsGeometryMap } from "../../components/kinematics/SuspensionKinematics3D";
import KinematicsComparisonPanel from "../../components/kinematics/KinematicsComparisonPanel";
import KinematicsTargetBandsModal, { DEFAULT_TARGET_BANDS } from "../../components/kinematics/KinematicsTargetBandsModal";
import KinematicsExportModal from "../../components/kinematics/KinematicsExportModal";
import HardpointSensitivityMatrix from "../../components/kinematics/HardpointSensitivityMatrix";
import EngineeringQuestionModal from "../../components/kinematics/EngineeringQuestionModal";
import KinematicsOptimizerPanel from "../../components/kinematics/KinematicsOptimizerPanel";
import FailedPointModal from "../../components/kinematics/FailedPointModal";
import KinematicsBenchmarksModal from "../../components/kinematics/KinematicsBenchmarksModal";
import {
  KinematicsApi,
  KinematicsSolveResponse,
  KinematicsComparisonResponse,
  KinematicsSetupItem,
  KinematicPointResponse,
  HardpointSensitivityMatrixResponse,
  SolverPointDiagnostic,
  formatApiError,
} from "../../lib/api_client";
import { solverChip, type SolverInfoErrorKind } from "../../lib/solverProvenance";
import {
  Play,
  Pause,
  RotateCcw,
  Sliders,
  ChevronRight,
  Layers,
  Eye,
  ShieldCheck,
  ShieldAlert,
  Cpu,
  Sparkles,
  RefreshCw,
  BarChart2,
  Box,
  Compass,
  CheckCircle2,
  AlertTriangle,
  ArrowRightLeft,
  Download,
  TrendingUp,
  Activity,
  FileSpreadsheet,
  Target,
  AlertOctagon,
  Award,
} from "lucide-react";
import NextStepLink from "../../components/NextStepLink";
import { hoverLabel } from "../../components/sim/theme";

// ─── Coordinate Types ─────────────────────────────────────────────────────────
type HP3 = [number, number, number];

export interface Hardpoints {
  [key: string]: HP3;
  UWI_fwd: HP3;
  UWI_aft: HP3;
  UWO: HP3;
  LWI_fwd: HP3;
  LWI_aft: HP3;
  LWO: HP3;
  TRI: HP3;
  TRO: HP3;
  WC: HP3;
  CP: HP3;
  PRI: HP3;
  PRO: HP3;
}

// ─── Default Hardpoints (GT3 Touring Car Baseline, Right-front corner) ───────
const DEFAULT_HP: Hardpoints = {
  UWI_fwd: [-50.0, 300.0, 340.0],
  UWI_aft: [50.0, 300.0, 340.0],
  UWO: [-19.0, 660.0, 425.0],
  LWI_fwd: [-80.0, 300.0, 202.0],
  LWI_aft: [80.0, 300.0, 202.0],
  LWO: [0.0, 692.0, 235.0],
  TRI: [0.0, 200.0, 190.0],
  TRO: [-15.0, 710.0, 230.0],
  WC: [-7.05, 758.0, 330.0],
  CP: [-7.05, 758.0, 0.0],
  PRI: [-20.0, 350.0, 620.0],
  PRO: [-15.0, 610.0, 268.0],
};

// ─── Built-in Benchmark Catalog ───────────────────────────────────────────────
// Illustrative geometries only. None is a measured or CAD-sourced car: the
// numbers are round values built to behave like their class, and the GT3 entry
// was adjusted until the backend's own benchmarks matched (ride frequency 1.85 Hz,
// static camber -1.25 deg, camber gain -0.042 deg/mm), so a benchmark PASS on a
// preset states that the geometry matches the targets it was fitted to and cannot
// validate it. Load your own hardpoints to study a real corner.
const BENCHMARK_CATALOG: Record<
  string,
  {
    id: string;
    name: string;
    category: string;
    description: string;
    zRange: [number, number];
    tireRadiusM: number;
    hardpoints: Hardpoints;
    /** Static camber built into the upright spindle [deg]; omitted = 0.0 (backend default). */
    static_camber_deg?: number;
    /** Static toe [deg, + = toe-out]; omitted = 0.0 (backend default). */
    static_toe_deg?: number;
    /** Vehicle class the preset stands for. BENCH-01's ride-frequency target follows
     *  the class, and a class with no published band gets no target and no verdict. */
    vehicleClass?: string;
  }
> = {
  gt3_touring: {
    id: "gt3_touring",
    vehicleClass: "gt3",
    name: "GT3 Touring Car (Baseline)",
    category: "GT / Sports Car",
    description: "Illustrative GT3-style double wishbone corner with long control arms. Round-number geometry, not from a production car, CAD model or measurement, and adjusted until the app's own benchmarks matched, so a benchmark PASS here is not evidence.",
    zRange: [-50, 50],
    tireRadiusM: 0.330,
    static_camber_deg: -1.2,
    static_toe_deg: 0.0,
    hardpoints: {
      UWI_fwd: [-50.0, 300.0, 340.0],
      UWI_aft: [50.0, 300.0, 340.0],
      UWO: [-19.0, 660.0, 425.0],
      LWI_fwd: [-80.0, 300.0, 202.0],
      LWI_aft: [80.0, 300.0, 202.0],
      LWO: [0.0, 692.0, 235.0],
      TRI: [0.0, 200.0, 190.0],
      TRO: [-15.0, 710.0, 230.0],
      WC: [-7.05, 758.0, 330.0],
      CP: [-7.05, 758.0, 0.0],
      PRI: [-20.0, 350.0, 620.0],
      PRO: [-15.0, 610.0, 268.0],
    },
  },
  gt3_camber_shim_5mm: {
    id: "gt3_camber_shim_5mm",
    vehicleClass: "gt3",
    name: "GT3 Touring (+5mm Camber Shim / Lower Pivot Outboard)",
    category: "GT / Sports Car Variant",
    description: "GT3 corner modified with 5mm outboard shim at lower ball joint (LWO Y+5mm) for enhanced static camber & lateral grip.",
    zRange: [-50, 50],
    tireRadiusM: 0.330,
    static_camber_deg: -1.2,
    static_toe_deg: 0.0,
    hardpoints: {
      UWI_fwd: [-50.0, 300.0, 340.0],
      UWI_aft: [50.0, 300.0, 340.0],
      UWO: [-19.0, 660.0, 425.0],
      LWI_fwd: [-80.0, 300.0, 202.0],
      LWI_aft: [80.0, 300.0, 202.0],
      LWO: [0.0, 697.0, 235.0],
      TRI: [0.0, 200.0, 190.0],
      TRO: [-15.0, 710.0, 230.0],
      WC: [-7.05, 758.0, 330.0],
      CP: [-7.05, 758.0, 0.0],
      PRI: [-20.0, 350.0, 620.0],
      PRO: [-15.0, 610.0, 268.0],
    },
  },
  formula_sae: {
    id: "formula_sae",
    vehicleClass: "high_downforce_prototype_formula",
    name: "Formula SAE Prototype",
    category: "Open Wheel Formula",
    description: "Open-wheel formula car with aggressive camber recovery, controlled roll center, and direct pushrod actuation.",
    zRange: [-30, 30],
    tireRadiusM: 0.254,
    hardpoints: {
      UWI_fwd: [-50.0, 100.0, 295.0],
      UWI_aft: [50.0, 100.0, 295.0],
      UWO: [-7.5, 495.0, 340.0],
      LWI_fwd: [-80.0, 100.0, 172.0],
      LWI_aft: [80.0, 100.0, 172.0],
      LWO: [7.5, 535.0, 185.0],
      TRI: [-15.0, 100.0, 215.1],
      TRO: [-20.0, 511.0, 239.2],
      WC: [0.0, 600.0, 254.0],
      CP: [0.0, 600.0, 0.0],
      PRI: [-20.0, 280.0, 445.0],
      PRO: [-15.0, 515.0, 200.0],
    },
  },
  formula_sae_low_rc: {
    id: "formula_sae_low_rc",
    vehicleClass: "high_downforce_prototype_formula",
    name: "Formula SAE (Low Roll Center / Raised Inboard UWI)",
    category: "Open Wheel Formula Variant",
    description: "FSAE corner with raised upper wishbone inboard pivots (UWI Z+5mm), shifting roll center downward to soften front roll couple.",
    zRange: [-30, 30],
    tireRadiusM: 0.254,
    hardpoints: {
      UWI_fwd: [-50.0, 100.0, 300.0],
      UWI_aft: [50.0, 100.0, 300.0],
      UWO: [-7.5, 495.0, 340.0],
      LWI_fwd: [-80.0, 100.0, 172.0],
      LWI_aft: [80.0, 100.0, 172.0],
      LWO: [7.5, 535.0, 185.0],
      TRI: [-15.0, 100.0, 216.8],
      TRO: [-20.0, 511.0, 239.2],
      WC: [0.0, 600.0, 254.0],
      CP: [0.0, 600.0, 0.0],
      PRI: [-20.0, 280.0, 445.0],
      PRO: [-15.0, 515.0, 200.0],
    },
  },
  lmp_prototype: {
    id: "lmp_prototype",
    vehicleClass: "high_downforce_prototype_formula",
    name: "LMP / Hypercar Prototype",
    category: "Endurance Prototype",
    description: "High-downforce endurance prototype with stiff kinematics, low scrub radius to minimize steering torque.",
    zRange: [-35, 35],
    tireRadiusM: 0.340,
    hardpoints: {
      UWI_fwd: [-60.0, 90.0, 370.0],
      UWI_aft: [60.0, 90.0, 370.0],
      UWO: [-9.0, 685.0, 435.0],
      LWI_fwd: [-90.0, 90.0, 215.0],
      LWI_aft: [90.0, 90.0, 215.0],
      LWO: [9.0, 735.0, 240.0],
      TRI: [-15.0, 90.0, 269.2],
      TRO: [-20.0, 707.5, 308.2],
      WC: [0.0, 820.0, 340.0],
      CP: [0.0, 820.0, 0.0],
      PRI: [-25.0, 410.0, 550.0],
      PRO: [-15.0, 710.0, 265.0],
    },
  },
};

// ─── Plot Theme ───────────────────────────────────────────────────────────────
const THEME = {
  paper_bgcolor: "transparent",
  plot_bgcolor: "transparent",
  font: { color: "#94A3B8", size: 11, family: "Inter, monospace" },
  xaxis: {
    color: "#94A3B8",
    gridcolor: "#161820",
    zerolinecolor: "#2a2d3d",
    tickfont: { color: "#94A3B8", size: 10 },
  },
  yaxis: {
    color: "#94A3B8",
    gridcolor: "#161820",
    zerolinecolor: "#2a2d3d",
    tickfont: { color: "#94A3B8", size: 10 },
  },
  legend: {
    font: { color: "#94A3B8", size: 10 },
    bgcolor: "rgba(0,0,0,0)",
    orientation: "h" as const,
    y: -0.22,
  },
  margin: { l: 55, r: 25, t: 36, b: 50 },
  autosize: true,
  // Comparison series here run to 54 characters ("GT3 Touring (+5mm Camber Shim / Lower Pivot
  // Outboard)"), so the name is capped rather than allowed to cover the plot it describes.
  hoverlabel: hoverLabel({ bgcolor: "#0a0c14", bordercolor: "#2f3347", font: { color: "#e2e8f0", size: 11 } }, 40),
};

function plotLayout(
  title: string,
  zMin: number,
  zMax: number,
  currentTravel: number,
  xaxis?: object,
  yaxis?: object,
  extraShapes?: any[],
  targetBand?: [number, number]
) {
  const shapes: any[] = [
    // Shaded Droop Region (z < 0)
    {
      type: "rect",
      xref: "x",
      yref: "paper",
      x0: zMin,
      x1: 0,
      y0: 0,
      y1: 1,
      fillcolor: "rgba(56, 189, 248, 0.04)",
      line: { width: 0 },
    },
    // Shaded Bump Region (z > 0)
    {
      type: "rect",
      xref: "x",
      yref: "paper",
      x0: 0,
      x1: zMax,
      y0: 0,
      y1: 1,
      fillcolor: "rgba(251, 146, 60, 0.04)",
      line: { width: 0 },
    },
    // Static Neutral Reference Line (z = 0)
    {
      type: "line",
      xref: "x",
      yref: "paper",
      x0: 0,
      x1: 0,
      y0: 0,
      y1: 1,
      line: { color: "#64748b", width: 1.5, dash: "dash" },
    },
    // Interactive Travel Cursor Indicator
    {
      type: "line",
      xref: "x",
      yref: "paper",
      x0: currentTravel,
      x1: currentTravel,
      y0: 0,
      y1: 1,
      line: { color: "#e2e8f0", width: 2, dash: "dot" },
    },
  ];

  // Optional target band corridor shading
  if (targetBand) {
    shapes.push({
      type: "rect",
      xref: "paper",
      yref: "y",
      x0: 0,
      x1: 1,
      y0: targetBand[0],
      y1: targetBand[1],
      fillcolor: "rgba(34, 197, 94, 0.07)",
      line: { color: "rgba(34, 197, 94, 0.3)", width: 1, dash: "dot" },
    });
  }

  if (extraShapes) {
    shapes.push(...extraShapes);
  }

  const annotations: any[] = [
    {
      xref: "x",
      yref: "paper",
      x: zMin * 0.5,
      y: 0.98,
      text: "DROOP",
      showarrow: false,
      font: { size: 9, color: "#38bdf8" },
    },
    {
      xref: "x",
      yref: "paper",
      x: zMax * 0.5,
      y: 0.98,
      text: "BUMP",
      showarrow: false,
      font: { size: 9, color: "#94A3B8" },
    },
    {
      xref: "x",
      yref: "paper",
      x: 0,
      y: 0.02,
      text: "STATIC (0mm)",
      showarrow: false,
      font: { size: 8, color: "#94a3b8" },
    },
  ];

  return {
    ...THEME,
    title: { text: title, font: { size: 12, color: "#94a3b8" }, x: 0.02 },
    xaxis: { ...THEME.xaxis, ...xaxis },
    yaxis: { ...THEME.yaxis, ...yaxis },
    shapes,
    annotations,
  };
}

// Dark surface, one lime accent (the signal colour in the theme), no orange.
// The palette used to carry four names (violet, amber, orange, candidateAmber) for one
// single amber colour, so this page showed orange in its KPI cards and two chart traces.
const COLORS = {
  cyan: "#06B6D4",
  violet: "#8B5CF6",
  neutral: "#E2E8F0", // warnings and secondary series read as neutral light, not a third hue
  emerald: "#10B981",
  rose: "#F43F5E",
  blue: "#06B6D4",
  sky: "#38BDF8",
  candidateB: "#10B981",
  candidateViolet: "#10B981",
};

// ─── KPI Card Component ───────────────────────────────────────────────────────
function KPICard({
  label,
  value,
  unit,
  sub,
  color = "#22d3ee",
  targetRange,
}: {
  label: string;
  value: string | number;
  unit?: string;
  sub?: string;
  color?: string;
  targetRange?: [number, number];
}) {
  const numVal = typeof value === "number" ? value : parseFloat(value);
  const isOutOfBand = targetRange && !isNaN(numVal) && (numVal < targetRange[0] || numVal > targetRange[1]);

  return (
    <div
      className={`bg-[#0b0c12] border rounded-xl p-2.5 flex flex-col gap-0.5 shadow-sm transition-colors ${
        isOutOfBand ? "border-slate-500/60 bg-slate-900/10" : "border-[#1d202b] hover:border-[#2a2f42]"
      }`}
    >
      <div className="flex items-center justify-between">
        <span className="text-xs font-bold tracking-[0.14em] text-gray-400 uppercase truncate">
          {label}
        </span>
        {isOutOfBand && (
          <span className="text-xs font-mono px-1 py-0.2 rounded bg-slate-500/20 text-slate-200 font-bold">
            OUT
          </span>
        )}
      </div>
      <span className="text-[1.1rem] font-bold font-mono leading-tight tracking-tight" style={{ color }}>
        {typeof value === "number" ? value.toFixed(2) : value}
        {unit && <span className="text-xs font-normal text-gray-400 ml-1">{unit}</span>}
      </span>
      {sub && <span className="text-xs text-zinc-400 leading-tight truncate mt-0.5">{sub}</span>}
    </div>
  );
}

// ─── Hardpoint Editor Row ─────────────────────────────────────────────────────
function HPRow({
  label,
  name,
  value,
  onChange,
  isHovered,
  onHover,
}: {
  label: string;
  name: string;
  value: HP3;
  onChange: (k: string, v: HP3) => void;
  isHovered?: boolean;
  onHover?: (k: string | null) => void;
}) {
  const axes = ["X", "Y", "Z"];
  return (
    <div
      onMouseEnter={() => onHover?.(name)}
      onMouseLeave={() => onHover?.(null)}
      className={`grid grid-cols-[5.2rem_1fr_1fr_1fr] gap-1.5 items-center px-2 py-1 rounded-md transition-colors ${
        isHovered ? "bg-cyan-950/40 border border-cyan-500/60" : "border border-transparent hover:bg-[#12141c]"
      }`}
    >
      <span className={`text-xs font-mono truncate ${isHovered ? "text-cyan-300 font-bold" : "text-gray-400"}`}>
        {label}
      </span>
      {[0, 1, 2].map((i) => (
        <input
          key={i}
          type="number"
          step="1"
          value={value[i]}
          title={`${label} ${axes[i]}`}
          aria-label={`${label} ${axes[i]}`}
          className="w-full bg-[#0a0b10] border border-[#1e2230] rounded px-1.5 py-1 text-xs text-gray-200 font-mono text-center focus:border-cyan-500 focus:outline-none hover:border-[#333a52] transition-colors"
          onChange={(e) => {
            const next = [...value] as HP3;
            next[i] = parseFloat(e.target.value) || 0;
            onChange(name, next);
          }}
        />
      ))}
    </div>
  );
}

// ─── Main Page Component ──────────────────────────────────────────────────────
export default function KinematicsPage() {
  const { fetchWithAuth } = useAuth();

  // State: Setup A (Baseline / Primary)
  const [hp, setHP] = useState<Hardpoints>(DEFAULT_HP);
  const [hoveredHP, setHoveredHP] = useState<string | null>(null);
  const [selectedPreset, setSelectedPreset] = useState<string>("gt3_touring");
  const [staticA, setStaticA] = useState<StaticAlignment>(alignmentOfPreset(BENCHMARK_CATALOG["gt3_touring"]));

  // State: Setup B (Candidate for Comparison)
  const [hpB, setHPB] = useState<Hardpoints>(BENCHMARK_CATALOG["gt3_camber_shim_5mm"].hardpoints);
  const [selectedPresetB, setSelectedPresetB] = useState<string>("gt3_camber_shim_5mm");
  const [staticB, setStaticB] = useState<StaticAlignment>(alignmentOfPreset(BENCHMARK_CATALOG["gt3_camber_shim_5mm"]));
  const [resultB, setResultB] = useState<KinematicsSolveResponse | null>(null);

  // Setup comparison mode toggle
  const [isComparisonMode, setIsComparisonMode] = useState<boolean>(false);
  const [comparisonResult, setComparisonResult] = useState<KinematicsComparisonResponse | null>(null);
  const [comparisonLoading, setComparisonLoading] = useState<boolean>(false);
  // A refused comparison or Setup B sweep: the panel said nothing before, so a refusal left the
  // previous comparison on screen with no note beside it.
  const [comparisonError, setComparisonError] = useState<string | null>(null);

  // Sweep configuration bounds
  const [zMin, setZMin] = useState<number>(-50);
  const [zMax, setZMax] = useState<number>(50);
  const [nSteps, setNSteps] = useState<number>(33);
  const [tireRadiusM, setTireRadiusM] = useState<number>(0.33);

  // Modals state
  const [isTargetBandsOpen, setIsTargetBandsOpen] = useState<boolean>(false);
  const [isExportModalOpen, setIsExportModalOpen] = useState<boolean>(false);
  const [targetBands, setTargetBands] = useState<Record<string, [number, number]>>(DEFAULT_TARGET_BANDS);

  // Solvers outputs
  const [result, setResult] = useState<KinematicsSolveResponse | null>(null);
  // True while the sweep on screen was solved for hardpoints or bounds that have since
  // changed. It is the page saying it is behind its inputs, not a solve in progress.
  const [sweepStale, setSweepStale] = useState(false);
  // Set when /kinematics/info was refused: the chip must not print a backend and a version
  // nobody read, which is what the defaults below would otherwise do.
  const [backendInfoError, setBackendInfoError] = useState<string | null>(null);
  // Why the read failed, as far as the page can tell. A 402 means the account is out of
  // runs rather than the service being down, and the chip says something different for it.
  const [backendInfoErrorKind, setBackendInfoErrorKind] = useState<SolverInfoErrorKind>(null);
  const [backendInfo, setBackendInfo] = useState<{
    backend: string;
    cpp_loaded?: boolean;
    fallback?: boolean;
    solver_version?: string;
    execution_time_ms?: number;
  }>({
    // Seeded empty on purpose: a value here is a value the chips would print as read. Until
    // /kinematics/info answers, nothing has been read, and solverChip() says so.
    backend: "",
    cpp_loaded: false,
    fallback: false,
    solver_version: "",
  });

  const [loading, setLoading] = useState<boolean>(false);
  // One place decides what the chips print. backendInfo still holds the last identity that was
  // actually read, so a quota refusal can name it instead of printing "unknown".
  const chip = solverChip(result, backendInfo, backendInfoError, {
    errorKind: backendInfoErrorKind,
    lastKnown: backendInfo,
  });
  const [mrField, setMrField] = useState<SteerGridResponse | null>(null);
  const [mrFieldBusy, setMrFieldBusy] = useState(false);
  const [mrWheelbase, setMrWheelbase] = useState<string>("");
  const [mrFieldError, setMrFieldError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Travel slider & animation
  const [travelIdx, setTravelIdx] = useState<number>(16);
  const [isPlaying, setIsPlaying] = useState<boolean>(false);
  const animDirectionRef = useRef<number>(1);
  const animTimerRef = useRef<any>(null);

  // Active view tab
  type ViewTab =
    | "workspace"
    | "camber"
    | "rc"
    | "mr"
    | "track"
    | "caster"
    | "derivatives"
    | "comparison"
    | "sensitivity"
    | "optimizer";
  const [activeTab, setActiveTab] = useState<ViewTab>("workspace");
  const [workspaceView, setWorkspaceView] = useState<"2d" | "3d">("2d");

  // Sensitivity Matrix State
  const [sensitivityData, setSensitivityData] = useState<HardpointSensitivityMatrixResponse | null>(null);
  const [loadingSensitivity, setLoadingSensitivity] = useState<boolean>(false);
  const [sensitivityStepSize, setSensitivityStepSize] = useState<number>(1.0);

  // Engineering Question Modal State
  const [isQuestionModalOpen, setIsQuestionModalOpen] = useState<boolean>(false);

  // Benchmarks Modal State
  const [isBenchmarksOpen, setIsBenchmarksOpen] = useState<boolean>(false);

  // Failed Point Root-Cause Modal State
  const [isFailedModalOpen, setIsFailedModalOpen] = useState<boolean>(false);
  const [selectedFailedPoint, setSelectedFailedPoint] = useState<{
    idx: number;
    diag: SolverPointDiagnostic;
    travel: number;
    converged: boolean;
  } | null>(null);

  // Compute sensitivity callback
  const handleComputeSensitivity = useCallback(async () => {
    setLoadingSensitivity(true);
    try {
      const res = await KinematicsApi.computeSensitivity({
        hardpoints: hp,
        target_hardpoints: ["UWI_fwd", "UWI_aft", "UWO", "LWI_fwd", "LWI_aft", "LWO", "TRI", "TRO"],
        axes: ["X", "Y", "Z"],
        step_size_mm: sensitivityStepSize,
        z_min_mm: zMin,
        z_max_mm: zMax,
        n_steps: nSteps,
      });
      setSensitivityData(res);
    } catch (err: any) {
      console.error("Failed to compute sensitivity:", err);
    } finally {
      setLoadingSensitivity(false);
    }
  }, [hp, sensitivityStepSize, zMin, zMax, nSteps]);

  // Handle hardpoint coordinate changes for Setup A
  const handleHP = useCallback((k: keyof Hardpoints, v: HP3) => {
    setHP((prev) => ({ ...prev, [k]: v }));
    setSelectedPreset("custom");
  }, []);

  // Convert presets catalog into KinematicsSetupItem array
  const setupCatalogList: KinematicsSetupItem[] = useMemo(() => {
    return Object.values(BENCHMARK_CATALOG).map((b) => ({
      id: b.id,
      name: b.name,
      category: b.category,
      description: b.description,
      wheel_travel_range: b.zRange,
      tire_radius_m: b.tireRadiusM,
      hardpoints: b.hardpoints as Record<string, [number, number, number]>,
    }));
  }, []);

  // MR(bump, steer): real 2-D solve, python 5-DOF solver on the backend.
  const computeMrField = useCallback(async (run?: KinematicsRun) => {
    setMrFieldBusy(true);
    setMrFieldError(null);
    try {
      const res = await fetchWithAuth("/api/v1/kinematics/mr-field", {
        method: "POST",
        headers: { "Content-Type": "application/json", ...runHeaders(run) },
        body: JSON.stringify({
          hardpoints: withStaticAlignment(hp, staticA),
          ...(Number.isFinite(Number(mrWheelbase)) && Number(mrWheelbase) > 500 && Number(mrWheelbase) < 6000 && mrWheelbase.trim() !== ""
            ? { wheelbase_mm: Number(mrWheelbase) } : {}),
        }),
      });
      if (!res.ok) {
        const d = await res.json().catch(() => ({}));
        throw new Error(typeof d.detail === "string" ? d.detail : `HTTP ${res.status}`);
      }
      adoptRunId(run, res.headers.get("x-run-id"));
      setMrField((await res.json()) as SteerGridResponse);
    } catch (err: any) {
      setMrField(null);
      setMrFieldError(formatApiError(err, "Failed to compute the MR field"));
    } finally {
      setMrFieldBusy(false);
    }
  }, [fetchWithAuth, hp, staticA, mrWheelbase]);

  // Solve Sweep Function for Setup A. One press is one run: this call opens it, and the
  // motion-ratio field that follows carries the same id instead of opening a second one.
  const solve = useCallback(async (run?: KinematicsRun) => {
    setLoading(true);
    setError(null);
    const startTime = performance.now();
    try {
      const res = await fetchWithAuth("/api/v1/kinematics/solve", {
        method: "POST",
        headers: { "Content-Type": "application/json", ...runHeaders(run) },
        body: JSON.stringify({
          hardpoints: withStaticAlignment(hp, staticA),
          z_min_mm: zMin,
          z_max_mm: zMax,
          n_steps: nSteps,
          ...(BENCHMARK_CATALOG[selectedPreset]?.vehicleClass
            ? { vehicle_class: BENCHMARK_CATALOG[selectedPreset].vehicleClass }
            : {}),
        }),
      });

      if (!res.ok) {
        const d = await res.json().catch(() => ({}));
        throw new Error(d.detail || `HTTP ${res.status}`);
      }

      const data: KinematicsSolveResponse = await res.json();
      adoptRunId(run, res.headers.get("x-run-id"));
      const elapsedMs = performance.now() - startTime;

      setResult(data);
      const active = (data.active_backend || data.backend || "").toLowerCase();
      const isCppActive = active === "cpp" || active.includes("c++");
      const isFallback = Boolean(data.fallback_reason) || ((data.requested_backend === "cpp" || data.requested_backend === "auto") && !isCppActive);
      setBackendInfo({
        backend: data.active_backend || data.backend,
        cpp_loaded: isCppActive,
        fallback: isFallback,
        solver_version: data.solver_version,
        execution_time_ms: elapsedMs,
      });

      // Find neutral static step (closest to dz = 0)
      const zeroIdx = data.wheel_travel_mm.findIndex((z) => Math.abs(z) < 1.0);
      setTravelIdx(zeroIdx >= 0 ? zeroIdx : Math.floor(data.n_points / 2));
      // The sweep on screen now agrees with the hardpoints it was solved for.
      setSweepStale(false);
      // Surface Motion Ratio heatmap directly in primary workspace after solve. It is part
      // of this press, so it rides this run rather than opening one of its own.
      computeMrField(run);
    } catch (err: any) {
      setError(formatApiError(err, "Failed to solve suspension kinematics"));
    } finally {
      setLoading(false);
    }
  }, [fetchWithAuth, hp, staticA, zMin, zMax, nSteps, computeMrField, selectedPreset]);

  // Solve Sweep for Setup B (for comparison overlay)
  const solveSetupB = useCallback(async (run?: KinematicsRun) => {
    try {
      const res = await fetchWithAuth("/api/v1/kinematics/solve", {
        method: "POST",
        headers: { "Content-Type": "application/json", ...runHeaders(run) },
        body: JSON.stringify({
          hardpoints: withStaticAlignment(hpB, staticB),
          z_min_mm: zMin,
          z_max_mm: zMax,
          n_steps: nSteps,
          ...(BENCHMARK_CATALOG[selectedPresetB]?.vehicleClass
            ? { vehicle_class: BENCHMARK_CATALOG[selectedPresetB].vehicleClass }
            : {}),
        }),
      });
      if (!res.ok) {
        const d = await res.json().catch(() => ({} as any));
        throw new Error(
          typeof d?.detail === "string" ? d.detail : d?.detail?.message ?? d?.message ?? `HTTP ${res.status}`,
        );
      }
      const data: KinematicsSolveResponse = await res.json();
      adoptRunId(run, res.headers.get("x-run-id"));
      setResultB(data);
    } catch (err: any) {
      // The overlay on screen would be the previous sweep's, under this comparison's numbers.
      setResultB(null);
      setComparisonError(formatApiError(err, "The Setup B sweep was refused"));
    }
  }, [fetchWithAuth, hpB, staticB, zMin, zMax, nSteps, selectedPresetB]);

  // Run full physics comparison between Setup A and Setup B
  // Comparison mode is one action and two requests: the comparison opens the run and the
  // Setup B sweep that feeds the overlay joins it.
  const runComparison = useCallback(async (run?: KinematicsRun) => {
    setComparisonLoading(true);
    setComparisonError(null);
    try {
      const nameA = BENCHMARK_CATALOG[selectedPreset]?.name || "Setup A";
      const nameB = BENCHMARK_CATALOG[selectedPresetB]?.name || "Setup B";

      const compData = await KinematicsApi.compareSetups(
        {
          setup_a: { name: nameA, hardpoints: withStaticAlignment(hp, staticA) },
          setup_b: { name: nameB, hardpoints: withStaticAlignment(hpB, staticB) },
          z_min_mm: zMin,
          z_max_mm: zMax,
          n_steps: nSteps,
        },
        run?.id ?? null,
      );
      adoptRunId(run, compData.run_id);

      setComparisonResult(compData);
      await solveSetupB(run);
    } catch (err: any) {
      setComparisonError(formatApiError(err, "The comparison was refused"));
    } finally {
      setComparisonLoading(false);
    }
  }, [selectedPreset, selectedPresetB, hp, hpB, staticA, staticB, zMin, zMax, nSteps, solveSetupB]);

  // Load benchmark preset for Setup A
  const applyPreset = (key: string) => {
    setSelectedPreset(key);
    if (BENCHMARK_CATALOG[key]) {
      const b = BENCHMARK_CATALOG[key];
      setHP(b.hardpoints);
      setStaticA(alignmentOfPreset(b));
      setZMin(b.zRange[0]);
      setZMax(b.zRange[1]);
      setTireRadiusM(b.tireRadiusM);
    }
  };

  // Load benchmark preset for Setup B
  const applyPresetB = (key: string) => {
    setSelectedPresetB(key);
    if (BENCHMARK_CATALOG[key]) {
      const b = BENCHMARK_CATALOG[key];
      setHPB(b.hardpoints);
      setStaticB(alignmentOfPreset(b));
    }
  };

  // Swap Setups A and B
  const handleSwapSetups = () => {
    const tempHP = { ...hp };
    const tempPreset = selectedPreset;
    setHP({ ...hpB });
    setSelectedPreset(selectedPresetB);
    setHPB(tempHP);
    setSelectedPresetB(tempPreset);
    const tempStatic = staticA;
    setStaticA(staticB);
    setStaticB(tempStatic);
  };

  // Opening the page does not spend a run. This page used to solve on mount, which charged
  // the trial for the app's own decision to fill the screen before anyone asked for a
  // sweep; the sweep now opens in its unsolved state and "Recompute Sweep" runs it.
  useEffect(() => {
    // Read the way the two solve calls above read: a non-200 carries a reason, and turning it into
    // null said nothing while the chip went on printing the default backend and version.
    (async () => {
      try {
        const res = await fetchWithAuth("/api/v1/kinematics/info");
        if (!res.ok) {
          const d = await res.json().catch(() => ({} as any));
          // Keep the status: 402 is the account being out of runs, not the service being down.
          setBackendInfoErrorKind(res.status === 402 ? "quota" : "unavailable");
          throw new Error(
            typeof d?.detail === "string" ? d.detail : d?.detail?.message ?? d?.message ?? `HTTP ${res.status}`,
          );
        }
        const info = await res.json();
        const isCpp = Boolean(info.cpp_loaded);
        setBackendInfo((prev) => ({
          ...prev,
          backend: info.backend || (isCpp ? "cpp" : "python_reference"),
          cpp_loaded: isCpp,
          solver_version: info.version || prev.solver_version,
        }));
        setBackendInfoError(null);
        setBackendInfoErrorKind(null);
      } catch (err: any) {
        setBackendInfoError(formatApiError(err, "The solver's own info could not be read"));
      }
    })();
    if (solveOnMount("kinematics")) solve(newKinematicsRun());
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Choosing a preset for Setup A is a press, so it runs the sweep once. The ref keeps the
  // first render (the page opening on its default preset) from spending a run.
  const presetMountedRef = useRef(false);
  useEffect(() => {
    if (!presetMountedRef.current) {
      presetMountedRef.current = true;
      return;
    }
    if (selectedPreset !== "custom") {
      solve(newKinematicsRun());
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedPreset]);

  // An edit does not spend a run. This page used to re-solve on a debounce after every
  // hardpoint edit and every sweep-bound change, which charged the trial for the app's own
  // decision to recompute while someone was still typing. The sweep now says it is behind
  // the hardpoints and waits for "Recompute Sweep".
  const sweepMountedRef = useRef(false);
  useEffect(() => {
    if (!sweepMountedRef.current) {
      sweepMountedRef.current = true;
      return;
    }
    setSweepStale(true);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [hp, zMin, zMax, nSteps]);

  // Automatically solve Setup B and run comparison when comparison mode is enabled
  useEffect(() => {
    if (isComparisonMode) {
      runComparison(newKinematicsRun());
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isComparisonMode, selectedPresetB]);

  // Animation player effect for cyclic travel bump <-> droop
  useEffect(() => {
    if (!isPlaying || !result || result.n_points <= 1) {
      if (animTimerRef.current) clearInterval(animTimerRef.current);
      return;
    }

    animTimerRef.current = setInterval(() => {
      setTravelIdx((prev) => {
        let next = prev + animDirectionRef.current;
        if (next >= result.n_points - 1) {
          next = result.n_points - 1;
          animDirectionRef.current = -1;
        } else if (next <= 0) {
          next = 0;
          animDirectionRef.current = 1;
        }
        return next;
      });
    }, 45);

    return () => {
      if (animTimerRef.current) clearInterval(animTimerRef.current);
    };
  }, [isPlaying, result]);

  // Extract live metrics at current travel slider index
  const currentTravel = result?.wheel_travel_mm[travelIdx] ?? 0;
  const currentCamber = result?.camber_deg[travelIdx] ?? 0;
  const currentToe = result?.toe_deg[travelIdx] ?? 0;
  const currentCaster = result?.caster_deg[travelIdx] ?? 0;
  const currentKPI = result?.kpi_deg[travelIdx] ?? 0;
  const currentRC = result?.roll_center_height_mm[travelIdx] ?? 0;
  const currentRCLateral = result?.roll_center_lateral_mm ? result.roll_center_lateral_mm[travelIdx] : 0;
  const currentTrack = result?.track_change_mm[travelIdx] ?? 0;
  const currentWB = result?.wheelbase_change_mm[travelIdx] ?? 0;
  const currentMR = result?.motion_ratio[travelIdx] ?? 0;
  const currentScrub = result?.scrub_radius_mm[travelIdx] ?? 0;

  // Live derivative rates at current index
  const currentCamberGain = result?.derivatives?.camber_gain_deg_per_100mm
    ? result.derivatives.camber_gain_deg_per_100mm[travelIdx]
    : 0;
  const currentToeGain = result?.derivatives?.toe_gain_deg_per_100mm
    ? result.derivatives.toe_gain_deg_per_100mm[travelIdx]
    : 0;
  const currentRCRate = result?.derivatives?.rc_migration_rate
    ? result.derivatives.rc_migration_rate[travelIdx]
    : 0;

  // Geometry mapping for 3D Viewport
  const current3DGeometry: KinematicsGeometryMap =
    result?.geometry_steps && result.geometry_steps[travelIdx]
      ? (result.geometry_steps[travelIdx] as KinematicsGeometryMap)
      : {
          UWI_fwd: hp.UWI_fwd,
          UWI_aft: hp.UWI_aft,
          UWO: [hp.UWO[0], hp.UWO[1], hp.UWO[2] + currentTravel],
          LWI_fwd: hp.LWI_fwd,
          LWI_aft: hp.LWI_aft,
          LWO: [hp.LWO[0], hp.LWO[1], hp.LWO[2] + currentTravel],
          TRI: hp.TRI,
          TRO: [hp.TRO[0], hp.TRO[1], hp.TRO[2] + currentTravel],
          WC: [hp.WC[0], hp.WC[1], hp.WC[2] + currentTravel],
          CP: [hp.CP[0], hp.CP[1], 0],
          PRI: hp.PRI,
          PRO: [hp.PRO[0], hp.PRO[1], hp.PRO[2] + currentTravel],
          ic_fv: undefined,
          ic_sv: undefined,
          rc: [0, currentRCLateral, currentRC],
          steering_pierce: undefined,
        };

  const dz = result?.wheel_travel_mm ?? [];
  const dzB = resultB?.wheel_travel_mm ?? [];

  // Helper to inject null at diverged points to prevent fake interpolation
  const maskDiverged = useCallback(
    (arr: number[] | undefined, conv: boolean[] | undefined) => {
      if (!arr) return [];
      if (!conv) return arr;
      return arr.map((v, i) => (conv[i] === false ? (null as any) : v));
    },
    []
  );

  // Identify all diverged points with attached diagnostics
  const failedPoints = useMemo(() => {
    if (!result || !result.point_diagnostics) return [];
    return result.point_diagnostics
      .map((diag, idx) => ({
        idx,
        diag,
        travel: result.wheel_travel_mm[idx],
        converged: result.converged[idx],
      }))
      .filter((p) => p.converged === false || p.diag.convergence_status === "FAILED");
  }, [result]);

  // Dedicated scatter trace for divergence markers
  const failureTrace = useCallback(
    (yGetter: (idx: number) => number) => {
      if (failedPoints.length === 0) return [];
      return [
        {
          x: failedPoints.map((p) => p.travel),
          y: failedPoints.map((p) => yGetter(p.idx)),
          name: "⚠ Divergence (Click to Inspect)",
          type: "scatter" as const,
          mode: "markers" as const,
          marker: {
            symbol: "x",
            size: 11,
            color: "#f43f5e",
            line: { width: 2.5, color: "#ffe4e6" },
          },
          hoverinfo: "text" as const,
          hovertext: failedPoints.map(
            (p) =>
              `⚠ Solver Divergence @ ${
                p.travel >= 0 ? `+${p.travel.toFixed(1)}` : p.travel.toFixed(1)
              } mm\nClick marker to view 5-point root-cause analysis`
          ),
        },
      ];
    },
    [failedPoints]
  );

  // Click handler on plot to inspect root cause of failed point
  const handlePlotClick = useCallback(
    (data: any) => {
      if (data?.points && data.points.length > 0) {
        const pt = data.points[0];
        const clickedX = pt.x;
        const match = failedPoints.find((p) => Math.abs(p.travel - clickedX) < 1e-2);
        if (match) {
          setSelectedFailedPoint(match);
          setIsFailedModalOpen(true);
        }
      }
    },
    [failedPoints]
  );

  // V2 verdict and ledger.
  const verdict = verdictStatus({ isRunning: loading, error, hasResults: Boolean(result), backendStatus: result?.overall_model_status });
  const kinLedgerSource = result?.run_id ? `solver run ${result.run_id}` : "this session's solver run";
  const kinLedgerRows = useMemo(
    () => kinematicsLedgerRows(result as any, travelIdx, verdict.status, kinLedgerSource),
    [result, travelIdx, verdict.status, kinLedgerSource],
  );
  const atIdx = (a: number[] | undefined | null): number | null => (a && Number.isFinite(a[travelIdx]) ? a[travelIdx] : null);

  // Layer state for this page: compact / full data and the pinned panels and numbers.
  const layers = useStudioLayers("kinematics");
  const visibility = panelVisibility(
    layers.mode,
    KINEMATICS_PANELS,
    layers.pinned,
    `kinematics.panel.${activeTab}`,
  );
  const numberValue = (id: string): CockpitNumber | null => {
    switch (id) {
      case "kinematics.number.camber":
        return { id, label: "Camber", value: atIdx(result?.camber_deg)?.toFixed(3) ?? "Not available", unit: "deg" };
      case "kinematics.number.roll_centre_height":
        return {
          id,
          label: "Roll-centre height",
          value: atIdx(result?.roll_center_height_mm)?.toFixed(1) ?? "Not available",
          unit: "mm",
        };
      case "kinematics.number.motion_ratio":
        return { id, label: "Motion ratio", value: atIdx(result?.motion_ratio)?.toFixed(3) ?? "Not available" };
      case "kinematics.number.scrub_radius":
        return {
          id,
          label: "Scrub radius",
          value: atIdx(result?.scrub_radius_mm)?.toFixed(1) ?? "Not available",
          unit: "mm",
        };
      default:
        return null;
    }
  };
  const cockpitNumbers = cockpitNumberIds(KINEMATICS_NUMBERS, layers.pinned)
    .map(numberValue)
    .filter((n): n is CockpitNumber => Boolean(n));
  const showPanel = (panelId: string) => {
    const tab = panelId.replace("kinematics.panel.", "");
    setActiveTab(tab as ViewTab);
    if (layers.mode === "full" && typeof document !== "undefined") {
      document.getElementById(`panel-${panelId}`)?.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  };

  const PANEL_ID_FOR_TAB: Record<ViewTab, string> = {
    workspace: "kinematics.panel.workspace",
    camber: "kinematics.panel.camber",
    rc: "kinematics.panel.rc",
    mr: "kinematics.panel.mr",
    track: "kinematics.panel.track",
    caster: "kinematics.panel.caster",
    derivatives: "kinematics.panel.derivatives",
    comparison: "kinematics.panel.comparison",
    sensitivity: "kinematics.panel.sensitivity",
    optimizer: "kinematics.panel.optimizer",
  };

  const kinNumbersRows = [
    ...cockpitNumbers.map((n) => ({ label: n.label, value: n.value, unit: n.unit })),
    { label: "Travel", value: currentTravel.toFixed(1), unit: "mm" },
    { label: "Geometry preset", value: selectedPreset },
  ];

  return (
    <div className="min-h-screen bg-[#07080c] text-gray-200 font-['Inter',sans-serif]">
      {!result && !loading && (
        <div
          role="status"
          data-testid="kinematics-unsolved-note"
          className="mx-5 mt-3 rounded-xl border border-slate-500/20 bg-slate-500/5 p-3 text-sm text-slate-100/90"
        >
          Nothing has been solved on this page yet. Press Recompute Sweep to run the sweep for these hardpoints.
        </div>
      )}

      {result && sweepStale && !loading && (
        <div
          role="status"
          data-testid="kinematics-stale-note"
          className="mx-5 mt-3 rounded-xl border border-slate-500/20 bg-slate-500/5 p-3 text-sm text-slate-100/90"
        >
          This sweep was solved for the previous hardpoints. Press Recompute Sweep to update it.
        </div>
      )}

      <StudioCockpit
        pageId="kinematics"
        title="Suspension Kinematics & 3D CAE Study"
        subtitle="Multibody kinematics · hardpoints, travel sweep, geometry truth"
        status={{
          label: verdict.label ?? verdict.status,
          tone:
            verdict.status === "VERIFIED"
              ? "ok"
              : verdict.status === "FAILED"
                ? "bad"
                : verdict.status === "WARNING" || verdict.status === "OUT_OF_DOMAIN"
                  ? "warn"
                  : "idle",
        }}
        numbers={cockpitNumbers}
        primaryAction={{
          label: loading ? "Solving…" : "Recompute Sweep",
          onClick: () => solve(newKinematicsRun()),
          loading,
        }}
        onReset={() => {
          setTravelIdx(16);
          setIsPlaying(false);
        }}
        secondaryActions={
          <>
            <NextStepLink />
            <button
              type="button"
              onClick={() => {
                const next = !isComparisonMode;
                setIsComparisonMode(next);
                if (next && activeTab !== "comparison") setActiveTab("comparison");
              }}
              className={`flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-xs font-semibold transition ${
                isComparisonMode
                  ? "border-signal bg-signal text-carbon"
                  : "border-[#222536] bg-[#10121a] text-gray-400 hover:text-white"
              }`}
            >
              <ArrowRightLeft className="h-3.5 w-3.5" />
              <span>{isComparisonMode ? "Setup A vs B: Active" : "Compare Setups"}</span>
            </button>
            <button
              type="button"
              onClick={() => setIsQuestionModalOpen(true)}
              title="Ask Design Engineering Question (Sensitivity-Based Recommendations)"
              className="flex items-center gap-1.5 rounded-lg border border-[#222536] bg-[#10121a] px-2.5 py-1 text-xs font-semibold text-slate-200 transition hover:bg-[#181b28]"
            >
              <Sparkles className="h-3.5 w-3.5 text-slate-300" />
              <span>Ask Question</span>
            </button>
            <button
              type="button"
              onClick={() => setIsTargetBandsOpen(true)}
              title="Configure Target Design Corridors"
              className="flex items-center gap-1.5 rounded-lg border border-[#222536] bg-[#10121a] px-2.5 py-1 text-xs font-semibold text-gray-300 transition hover:bg-[#181b28]"
            >
              <Sliders className="h-3.5 w-3.5 text-cyan-400" />
              <span>Target Bands</span>
            </button>
            <button
              type="button"
              onClick={() => setIsExportModalOpen(true)}
              title="Export Full Sweep Data to CSV or JSON"
              className="flex items-center gap-1.5 rounded-lg border border-[#222536] bg-[#10121a] px-2.5 py-1 text-xs font-semibold text-gray-300 transition hover:bg-[#181b28]"
            >
              <Download className="h-3.5 w-3.5 text-emerald-400" />
              <span>Export</span>
            </button>
            <div className="flex items-center gap-1.5 rounded-lg border border-[#222536] bg-[#10121a] px-2.5 py-1">
              <span className="text-xs font-semibold uppercase tracking-wider text-gray-400">Preset:</span>
              <select
                value={selectedPreset}
                onChange={(e) => applyPreset(e.target.value)}
                className="max-w-[17rem] cursor-pointer bg-transparent text-xs font-mono text-cyan-300 focus:outline-none"
              >
                {Object.values(BENCHMARK_CATALOG).map((preset) => (
                  <option key={preset.id} value={preset.id} className="bg-[#10121a] text-gray-200">
                    {preset.name}
                  </option>
                ))}
                <option value="custom" className="bg-[#10121a] text-gray-200">
                  Custom User Geometry
                </option>
              </select>
            </div>
          </>
        }
        mode={layers.mode}
        onModeChange={layers.setMode}
        pinned={layers.pinned}
        onPin={layers.pin}
        leftCards={
          <>
            <VerdictRail
                        status={verdict.status}
                        statusLabel={verdict.label}
                        heroes={[]}
                        solverVersion={result?.solver_version ?? backendInfo.solver_version}
                        runId={result?.run_id}
                        inputSha256={result?.input_sha256}
                      />
            <StudioCard title="Test conditions" testId="kinematics-test-conditions">
              <dl className="space-y-1 text-xs">
                <div className="flex items-baseline justify-between gap-2">
                  <dt className="text-gray-400">Geometry preset</dt>
                  <dd className="truncate font-mono text-gray-100">{selectedPreset}</dd>
                </div>
                <div className="flex items-baseline justify-between gap-2" title={STATIC_ALIGNMENT_NOTE}>
                  <dt className="text-gray-400">Static alignment</dt>
                  <dd className="font-mono text-gray-100">{staticAlignmentText(staticA)}</dd>
                </div>
                <p className="text-xs text-gray-500" data-testid="kinematics-static-alignment-note">{STATIC_ALIGNMENT_NOTE}</p>
                <div className="flex items-baseline justify-between gap-2">
                  <dt className="text-gray-400">Travel</dt>
                  <dd className="font-mono text-gray-100">{currentTravel.toFixed(1)} mm</dd>
                </div>
                <div className="flex items-baseline justify-between gap-2">
                  <dt className="text-gray-400">Solver</dt>
                  <dd className="truncate font-mono text-gray-100">{chip.backend}</dd>
                </div>
              </dl>
            </StudioCard>
          </>
        }
        numbersColumn={{
          rows: kinNumbersRows,
          allInputs: (
            <aside className="w-full flex flex-col">
                      <div className="p-3.5 border-b border-[#181a24] bg-[#0d0e16]">
                        <h2 className="text-xs font-bold text-gray-300 uppercase tracking-wider flex items-center justify-between">
                          <span>{isComparisonMode ? "Setup A Hardpoints (mm)" : "Corner Hardpoints (mm)"}</span>
                          <span className="text-xs font-mono text-cyan-400">Right-Front</span>
                        </h2>
                        <p className="text-xs text-zinc-400 mt-0.5">
                          Hover rows to highlight corresponding nodes in 3D canvas.
                        </p>
                      </div>

                      <div className="p-3 space-y-3.5 flex-1">
                        {/* Travel Sweep Parameters */}
                        <div className="bg-[#0e0f17] border border-[#1c1f2c] rounded-lg p-2.5 space-y-2">
                          <span className="text-xs font-bold text-gray-400 uppercase tracking-wider block">
                            Wheel Travel Sweep Bounds
                          </span>
                          <div className="grid grid-cols-3 gap-2">
                            <div>
                              <label className="text-xs text-gray-400">Droop (mm)</label>
                              <input
                                type="number"
                                value={zMin}
                                onChange={(e) => {
                                  const v = parseFloat(e.target.value);
                                  setZMin(Number.isFinite(v) ? v : -50);
                                }}
                                className="w-full mt-0.5 bg-[#08090d] border border-[#232738] rounded px-1.5 py-1 text-xs text-gray-200 font-mono text-center focus:border-cyan-500 focus:outline-none"
                              />
                            </div>
                            <div>
                              <label className="text-xs text-gray-400">Bump (mm)</label>
                              <input
                                type="number"
                                value={zMax}
                                onChange={(e) => {
                                  const v = parseFloat(e.target.value);
                                  setZMax(Number.isFinite(v) ? v : 50);
                                }}
                                className="w-full mt-0.5 bg-[#08090d] border border-[#232738] rounded px-1.5 py-1 text-xs text-gray-200 font-mono text-center focus:border-cyan-500 focus:outline-none"
                              />
                            </div>
                            <div>
                              <label className="text-xs text-gray-400">Steps</label>
                              <input
                                type="number"
                                value={nSteps}
                                onChange={(e) => {
                                  const v = parseInt(e.target.value, 10);
                                  setNSteps(Number.isFinite(v) && v > 1 ? v : 33);
                                }}
                                className="w-full mt-0.5 bg-[#08090d] border border-[#232738] rounded px-1.5 py-1 text-xs text-gray-200 font-mono text-center focus:border-cyan-500 focus:outline-none"
                              />
                            </div>
                          </div>
                        </div>

                        {/* Hardpoint Coordinate Tables */}
                        {(
                          [
                            [
                              "Upper Wishbone",
                              [
                                ["UWI_fwd", "UWI fwd"],
                                ["UWI_aft", "UWI aft"],
                                ["UWO", "UWO (UBJ)"],
                              ],
                            ],
                            [
                              "Lower Wishbone",
                              [
                                ["LWI_fwd", "LWI fwd"],
                                ["LWI_aft", "LWI aft"],
                                ["LWO", "LWO (LBJ)"],
                              ],
                            ],
                            [
                              "Steering Tie Rod",
                              [
                                ["TRI", "TR Inboard"],
                                ["TRO", "TR Outboard"],
                              ],
                            ],
                            [
                              "Wheel Spindle & Patch",
                              [
                                ["WC", "Wheel Ctr"],
                                ["CP", "Contact Pt"],
                              ],
                            ],
                            [
                              "Pushrod / Actuation",
                              [
                                ["PRI", "PR Inboard"],
                                ["PRO", "PR Outboard"],
                              ],
                            ],
                          ] as [string, [string, string][]][]
                        ).map(([section, rows]) => (
                          <div key={section} className="space-y-1">
                            <span className="text-xs font-bold text-gray-400 uppercase tracking-widest pl-1">
                              {section}
                            </span>
                            <div className="bg-[#0e0f17] border border-[#1b1e2a] rounded-lg p-1.5 space-y-1">
                              <div className="grid grid-cols-[5.2rem_1fr_1fr_1fr] gap-1.5 px-2 text-xs text-zinc-300 font-mono text-center">
                                <span />
                                <span>X</span>
                                <span>Y</span>
                                <span>Z</span>
                              </div>
                              {rows.map(([key, label]) => (
                                <HPRow
                                  key={key}
                                  label={label}
                                  name={key}
                                  value={hp[key]}
                                  onChange={handleHP}
                                  isHovered={hoveredHP === key}
                                  onHover={setHoveredHP}
                                />
                              ))}
                            </div>
                          </div>
                        ))}
                      </div>

                      {/* Sidebar Footer Error / Summary */}
                      {error && (
                        <div className="p-3 bg-rose-950/40 border-t border-rose-500/40 text-rose-300 text-xs">
                          <span className="font-bold flex items-center gap-1.5">
                            <AlertTriangle className="w-3.5 h-3.5 text-rose-400" />
                            Solver Error
                          </span>
                          <p className="mt-1 font-mono text-xs text-rose-200/80 leading-relaxed">{error}</p>
                        </div>
                      )}
                    </aside>
          ),
        }}
        footer={{
          build: result?.solver_version ?? null,
          inputHash: result?.input_sha256 ?? null,
          runAt: result?.run_id ?? null,
          acceptance: verdict.label ?? null,
        }}
        inventory={KINEMATICS_INVENTORY}
      >
        <div className="flex flex-col gap-3 p-3">

      {/* ── Main Workspace Grid ─────────────────────────────────────────────── */}
        {/* ── LEFT SIDEBAR: Hardpoint Controls & Travel Config ──────────────── */}

        {/* ── MAIN VIEWPORT AREA ────────────────────────────────────────────── */}
        <div className="rounded border border-hairline bg-panel">
        <div className="flex-1 flex flex-col overflow-y-auto bg-[#07080c] p-4 space-y-4">
          {/* ── Results Provenance & Scope Header ─────────────────────────── */}
          <div data-testid="results-provenance-header" className="bg-[#0b0c12] border border-[#1e2230] rounded-xl p-3.5 space-y-2.5 shadow-md">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#181a24] pb-2.5">
              <div className="flex items-center gap-3 flex-wrap">
                <div className="flex items-center gap-1.5 font-mono text-xs">
                  <span className="text-gray-400">Solver:</span>
                  <span
                    data-testid="active-backend-display"
                    className={`font-bold px-2 py-0.5 rounded text-xs ${
                      ((result?.active_backend || backendInfo.backend || "").toLowerCase().includes("cpp") || (result?.active_backend || backendInfo.backend || "").toLowerCase().includes("c++"))
                        ? "bg-cyan-950/60 text-cyan-300 border border-cyan-800/50"
                        : "bg-slate-900/40 text-slate-200 border border-slate-700/50"
                    }`}
                  >
                    {chip.backend}
                  </span>
                </div>
                <div className="flex items-center gap-1.5 font-mono text-xs">
                  <span className="text-gray-400">Version:</span>
                  <span data-testid="solver-version-display" className="font-semibold text-gray-200">
                    {chip.version}
                  </span>
                  {chip.note && (
                    <span data-testid="solver-version-note" className="font-mono text-xs text-amber-300/90">
                      ({chip.note})
                    </span>
                  )}
                </div>
                {backendInfoError && (
                  <span data-testid="solver-info-unread" className="font-mono text-xs text-amber-300/90">
                    {backendInfoError}
                  </span>
                )}
                {result?.geometry_hash && (
                  <div className="flex items-center gap-1.5 font-mono text-xs hidden sm:flex">
                    <span className="text-gray-400">Geometry Hash:</span>
                    <span data-testid="geometry-hash-display" className="text-gray-400 text-xs truncate max-w-[140px]" title={result.geometry_hash}>
                      {result.geometry_hash}
                    </span>
                  </div>
                )}
              </div>
              {result?.active_backend && (
                <div className="text-xs font-mono text-gray-400">
                  Status: <span className="text-signal font-semibold">{result.convergence_summary || "Calculated"}</span>
                </div>
              )}
            </div>

            {/* Solver Fallback Banner when Python reference answered while C++ was requested or expected */}
            {((!((result?.active_backend || backendInfo.backend || "").toLowerCase().includes("cpp") || (result?.active_backend || backendInfo.backend || "").toLowerCase().includes("c++"))) &&
              (backendInfo.fallback || Boolean(result?.fallback_reason) || result?.requested_backend === "cpp" || result?.requested_backend === "auto" || !backendInfo.cpp_loaded)) && (
              <div
                data-testid="solver-fallback-banner"
                className="bg-slate-900/30 border border-slate-500/40 rounded-lg p-2.5 flex items-center gap-2.5 text-xs text-slate-100"
              >
                <AlertTriangle className="w-4 h-4 text-slate-300 flex-shrink-0" />
                <span>Python reference solver active (C++ module not deployed on this host). Results identical, computation slower.</span>
              </div>
            )}

            {/* Model Scope Notes */}
            <div data-testid="model-scope-notes" className="space-y-1 text-xs text-gray-400 font-sans leading-relaxed pt-0.5">
              <div className="flex items-start gap-1.5">
                <span className="text-cyan-400 font-semibold">•</span>
                <p data-testid="rigid-body-scope-note">
                  Rigid-body kinematics. Bushing compliance (elastokinematics) is not included in these curves.
                </p>
              </div>
              <div className="flex items-start gap-1.5">
                <span className="text-cyan-400 font-semibold">•</span>
                <p data-testid="corner-model-scope-note">
                  Single-corner sweep; roll centre from a 2-D front-view construction. Left/right interaction and steering-rack compliance are not modeled.
                </p>
              </div>
            </div>
          </div>
          {/* Decoupled Model Validity Component */}
          <KinematicsModelValidity
            report={result?.validation_report}
            modelValidity={result?.model_validity}
            numericalStatus={result?.numerical_status}
            physicalStatus={result?.physical_status}
            overallStatus={result?.overall_model_status}
            convergenceSummary={result?.convergence_summary}
            reproducibility={result?.reproducibility}
            benchmarks={result?.benchmarks}
            onOpenBenchmarks={() => setIsBenchmarksOpen(true)}
            backendInfo={backendInfo}
            allConverged={result?.all_converged ?? true}
            travelMm={currentTravel}
          />

          {/* Wave 6: solver provenance Trust Badge */}
          <TrustBadge
            solverVersion={result?.solver_version ?? backendInfo.solver_version}
            runId={result?.run_id}
            inputSha256={result?.input_sha256}
          />

          {/* ── 9 Real-Time Engineering KPI Cards (with Target Band Highlights) ── */}
          <div className="grid grid-cols-3 sm:grid-cols-5 md:grid-cols-9 gap-2">
            <KPICard
              label="1. Camber"
              value={currentCamber}
              unit="°"
              sub={currentCamber < 0 ? "Negative camber" : "Positive camber"}
              color={COLORS.cyan}
            />
            <KPICard
              label="2. Toe"
              value={currentToe}
              unit="°"
              sub={currentToe < 0 ? "Toe-in" : "Toe-out"}
              color={COLORS.violet}
            />
            <KPICard
              label="3. RC Height"
              value={currentRC}
              unit="mm"
              sub="Roll center Z"
              color={COLORS.rose}
              targetRange={targetBands.roll_center_height_mm}
            />
            <KPICard
              label="4. Motion Ratio"
              value={currentMR}
              unit=""
              sub="Δspring / Δwheel"
              color={COLORS.emerald}
              targetRange={targetBands.motion_ratio}
            />
            <KPICard
              label="5. Track Change"
              value={currentTrack}
              unit="mm"
              sub="Transverse scrub"
              color={COLORS.blue}
            />
            <KPICard
              label="6. Wheelbase Δ"
              value={currentWB}
              unit="mm"
              sub="Fore-aft scrub"
              color={COLORS.blue}
            />
            <KPICard
              label="7. Caster"
              value={currentCaster}
              unit="°"
              sub="Steering axis caster angle"
              color={COLORS.neutral}
            />
            <KPICard
              label="8. KPI"
              value={currentKPI}
              unit="°"
              sub="Kingpin angle"
              color={COLORS.sky}
            />
            <KPICard
              label="9. Scrub Radius"
              value={currentScrub}
              unit="mm"
              sub="Ground offset"
              color={COLORS.rose}
              targetRange={targetBands.scrub_radius_mm}
            />
          </div>

          {/* ── Real-Time Kinematic Derivative / Rate Metrics Bar ────────────── */}
          <div className="bg-[#0b0c12] border border-[#1d202b] rounded-xl px-4 py-2.5 flex flex-wrap items-center justify-between gap-3 text-xs">
            <div className="flex items-center gap-2 text-cyan-400 font-semibold">
              <TrendingUp className="w-4 h-4" />
              <span>Real Finite-Difference Kinematic Rates (at {currentTravel.toFixed(1)} mm):</span>
            </div>
            <div className="flex items-center gap-6 font-mono text-xs flex-wrap">
              <div>
                <span className="text-gray-400">dγ/dz (Camber Gain): </span>
                <span className="font-bold text-cyan-300">{currentCamberGain.toFixed(2)} °/100mm</span>
                <span className="text-gray-400 text-xs ml-1">
                  ({(currentCamberGain * 10.0).toFixed(1)} °/m)
                </span>
              </div>
              <div>
                <span className="text-gray-400">dToe/dz (Bump Steer): </span>
                <span className="font-bold text-slate-200">{currentToeGain.toFixed(2)} °/100mm</span>
              </div>
              <div>
                <span className="text-gray-400">dRC/dz (Migration Rate): </span>
                <span className="font-bold text-rose-300">{currentRCRate.toFixed(2)} mm/mm</span>
              </div>
              <div>
                <span className="text-gray-400">RC Lateral (Y): </span>
                <span className="font-bold text-slate-200">{currentRCLateral.toFixed(1)} mm</span>
              </div>
            </div>
          </div>

          {/* ── Live Wheel Travel Scrubber Control Bar ──────────────────────── */}
          <div className="bg-[#0b0c12] border border-[#1e2230] rounded-xl p-3 flex flex-col sm:flex-row items-center justify-between gap-3 shadow-md">
            {/* Play/Pause & Reset Controls */}
            <div className="flex items-center gap-2">
              <button
                onClick={() => setIsPlaying(!isPlaying)}
                className={`p-2 rounded-lg border transition-colors ${
                  isPlaying
                    ? "bg-cyan-500/20 border-cyan-500/50 text-cyan-300"
                    : "bg-[#141622] border-[#292d40] text-gray-300 hover:text-white hover:bg-[#1a1d2c]"
                }`}
                title={isPlaying ? "Pause Travel Motion" : "Play Continuous Bump/Droop Cycle"}
              >
                {isPlaying ? <Pause className="w-4 h-4" /> : <Play className="w-4 h-4" />}
              </button>

              <button
                onClick={() => {
                  setIsPlaying(false);
                  if (result) {
                    const zeroIdx = result.wheel_travel_mm.findIndex((z) => Math.abs(z) < 1.0);
                    setTravelIdx(zeroIdx >= 0 ? zeroIdx : Math.floor(result.n_points / 2));
                  }
                }}
                className="p-2 rounded-lg bg-[#141622] border border-[#292d40] text-gray-400 hover:text-gray-200 hover:bg-[#1a1d2c] transition-colors"
                title="Reset to Static Neutral (0 mm)"
              >
                <RotateCcw className="w-4 h-4" />
              </button>

              <div className="flex flex-col ml-1">
                <span className="text-xs font-bold uppercase tracking-wider text-gray-400">
                  Wheel Travel Position
                </span>
                <span className="text-xs font-mono font-bold text-cyan-300">
                  {currentTravel >= 0 ? `+${currentTravel.toFixed(1)}` : currentTravel.toFixed(1)} mm
                  <span className="text-xs text-zinc-400 font-normal ml-1">
                    {currentTravel > 0 ? "(BUMP)" : currentTravel < 0 ? "(DROOP)" : "(STATIC)"}
                  </span>
                </span>
              </div>
            </div>

            {/* Travel Scrubber Range Slider */}
            <div className="flex items-center gap-3 w-full sm:w-auto flex-1 max-w-xl px-2">
              <span className="text-xs font-mono text-zinc-400 w-16 text-right">
                {result ? `${result.wheel_travel_mm[0].toFixed(0)} mm` : `${zMin} mm`}
              </span>
              <input
                type="range"
                min={0}
                max={result ? result.n_points - 1 : 32}
                value={travelIdx}
                onChange={(e) => {
                  setIsPlaying(false);
                  setTravelIdx(parseInt(e.target.value));
                }}
                aria-label="Interactive Wheel Travel Slider"
                className="flex-1 accent-cyan-400 cursor-pointer h-2 bg-[#171924] rounded-lg"
              />
              <span className="text-xs font-mono text-zinc-400 w-16 text-left">
                {result ? `+${result.wheel_travel_mm[result.n_points - 1].toFixed(0)} mm` : `+${zMax} mm`}
              </span>
            </div>
          </div>

          {/* ── CAE Hostile Auditor Alert Banner ─────────────────────────────── */}
          {failedPoints.length > 0 && (
            <div className="bg-rose-950/40 border border-rose-500/50 rounded-xl p-3.5 flex flex-wrap items-center justify-between gap-3 text-xs text-rose-200 shadow-lg animate-in fade-in duration-200">
              <div className="flex items-center gap-2.5">
                <AlertTriangle className="w-5 h-5 text-rose-400 flex-shrink-0 animate-pulse" />
                <div>
                  <span className="font-bold text-rose-300 uppercase tracking-wide">
                    CAE Hostile Audit Notice: {failedPoints.length} travel point(s) diverged / failed solver tolerances!
                  </span>
                  <p className="text-xs text-rose-300/80 mt-0.5">
                    Curve interpolation across failed points is suppressed to prevent fabricated results. Red divergence markers are placed on plot curves. Click any marker to view the 5-point root-cause analysis.
                  </p>
                </div>
              </div>
              <button
                onClick={() => {
                  setSelectedFailedPoint(failedPoints[0]);
                  setIsFailedModalOpen(true);
                }}
                className="px-3 py-1.5 rounded-lg bg-rose-600/30 hover:bg-rose-600/50 text-rose-100 border border-rose-500/50 text-xs font-semibold whitespace-nowrap transition shadow-sm"
              >
                Inspect Divergence Diagnostic
              </button>
            </div>
          )}

          {/* ── Tab Content Views ───────────────────────────────────────────── */}
          <div className="flex-1 min-h-[520px]">
            {/* Tab 1: 3D Suspension Workspace */}
            <section
              key="workspace"
              id="panel-kinematics.panel.workspace"
              data-testid="kin-panel-workspace"
              data-panel-state={visibility.shown.includes("kinematics.panel.workspace") ? "shown" : "hidden"}
              className={panelClassName(visibility, "kinematics.panel.workspace")}
            >
              <div className="space-y-3">
                <div role="tablist" aria-label="Workspace view" className="flex gap-px self-start rounded border border-hairline bg-hairline w-fit">
                  {([["2d", "2D Blueprint"], ["3d", "3D Rig"]] as const).map(([id, label]) => (
                    <button
                      key={id}
                      role="tab"
                      type="button"
                      data-testid={`view-${id}`}
                      aria-selected={workspaceView === id}
                      onClick={() => setWorkspaceView(id)}
                      className={`px-3 py-1.5 text-xs font-semibold ${workspaceView === id ? "bg-signal text-carbon" : "bg-panel text-gray-300"}`}
                    >
                      {label}
                    </button>
                  ))}
                </div>
                {workspaceView === "2d" ? (
                  <BlueprintSVG
                    geometry={current3DGeometry as any}
                    staticGeometry={hp as any}
                    travelMm={currentTravel}
                    rollCenterHeightMm={atIdx(result?.roll_center_height_mm)}
                    rollCenterLateralMm={atIdx(result?.roll_center_lateral_mm)}
                    icYMm={atIdx(result?.ic_y_mm)}
                    icZMm={atIdx(result?.ic_z_mm)}
                    motionRatio={atIdx(result?.motion_ratio)}
                    motionRatioBand={GT3_MOTION_RATIO_BAND}
                    travelValues={result?.wheel_travel_mm}
                    travelIdx={travelIdx}
                    onTravelIdxChange={setTravelIdx}
                  />
                ) : (
                <SuspensionKinematics3D
                  geometry={current3DGeometry}
                  camberDeg={currentCamber}
                  toeDeg={currentToe}
                  rollCenterHeightMm={currentRC}
                  scrubRadiusMm={currentScrub}
                  tireRadiusM={tireRadiusM}
                  hoveredNode={hoveredHP}
                  onHoverNode={setHoveredHP}
                />
                )}

                <div className="p-3 bg-[#0a0c12] border border-[#1c1f2e] rounded-xl flex flex-wrap items-center justify-between gap-4 text-xs">
                  <div className="flex items-center gap-2 text-gray-400">
                    <span className="w-2 h-2 rounded-full bg-signal inline-block" />
                    <span>
                      {((result?.active_backend || backendInfo.backend || "").toLowerCase().includes("cpp") || (result?.active_backend || backendInfo.backend || "").toLowerCase().includes("c++"))
                        ? "Rigid-Body Kinematics: C++ Newton-Raphson active."
                        : "Rigid-Body Kinematics: Python reference solver active."}
                    </span>
                  </div>
                  <div className="flex items-center gap-4 text-zinc-400 font-mono text-xs">
                    <span>Left Drag: Orbit 3D</span>
                    <span>Right Drag: Pan</span>
                    <span>Wheel: Zoom</span>
                  </div>
                </div>

                <div className="bg-[#13181D] border border-white/10 p-4" data-testid="workspace-mr-field-card">
                  <div className="flex flex-wrap items-center gap-3 mb-2">
                    <h3 className="text-xs uppercase tracking-wide text-[#8a909a] m-0">Motion-ratio field MR(bump, steer)</h3>
                    <button type="button" onClick={() => computeMrField(newKinematicsRun())} disabled={mrFieldBusy} className="text-xs px-2.5 py-1 border border-signal bg-signal text-carbon font-semibold hover:bg-[#d6f56e] disabled:opacity-40">
                      {mrFieldBusy ? "Computing" : "Compute MR Field"}
                    </button>
                    <label className="text-xs text-[#8a909a] flex items-center gap-1">
                      Wheelbase (mm, optional, enables Ackermann)
                      <input type="number" inputMode="decimal" value={mrWheelbase} onChange={(e) => setMrWheelbase(e.target.value)} className="v2-num w-20 bg-[#0C0F12] border border-white/10 px-1 py-0.5 text-zinc-200" aria-label="Wheelbase mm" />
                    </label>
                  </div>
                  {mrFieldError && <p role="alert" className="text-xs text-[#d9534f] m-0 mb-2">{mrFieldError}</p>}
                  <MotionRatioField data={mrField} />
                </div>
              </div>
            </section>

            {/* Tab 2: Camber & Toe Curves */}
            <section
              key="camber"
              id="panel-kinematics.panel.camber"
              data-testid="kin-panel-camber"
              data-panel-state={visibility.shown.includes("kinematics.panel.camber") ? "shown" : "hidden"}
              className={panelClassName(visibility, "kinematics.panel.camber")}
            >
              <div className="bg-[#080a10] border border-[#1c1f2e] rounded-xl p-4 h-[520px]">
                <Plot
                  data={[
                    // Setup A Traces
                    {
                      x: dz,
                      y: maskDiverged(result?.camber_deg, result?.converged),
                      name: isComparisonMode ? "Setup A — Camber Angle" : "Camber Angle",
                      type: "scatter",
                      mode: "lines",
                      line: { color: COLORS.cyan, width: 2.5 },
                    },
                    {
                      x: dz,
                      y: maskDiverged(result?.toe_deg, result?.converged),
                      name: isComparisonMode ? "Setup A — Toe Angle (Bump Steer)" : "Toe Angle (Bump Steer)",
                      type: "scatter",
                      mode: "lines",
                      yaxis: "y2",
                      line: { color: COLORS.violet, width: 2, dash: "dash" },
                    },
                    // Setup B Traces (Overlay when in comparison mode)
                    ...(isComparisonMode && resultB
                      ? [
                          {
                            x: dzB,
                            y: maskDiverged(resultB.camber_deg, resultB.converged),
                            name: "Setup B — Camber Angle",
                            type: "scatter" as const,
                            mode: "lines" as const,
                            line: { color: COLORS.candidateB, width: 2.5, dash: "dot" as const },
                          },
                          {
                            x: dzB,
                            y: maskDiverged(resultB.toe_deg, resultB.converged),
                            name: "Setup B — Toe Angle",
                            type: "scatter" as const,
                            mode: "lines" as const,
                            yaxis: "y2",
                            line: { color: COLORS.candidateViolet, width: 2, dash: "dot" as const },
                          },
                        ]
                      : []),
                    ...failureTrace((idx) => result?.camber_deg?.[idx] ?? 0),
                  ]}
                  layout={{
                    ...plotLayout(
                      isComparisonMode
                        ? "Setup A vs Setup B: Camber & Toe across Travel (Droop / Bump)"
                        : "Camber & Toe vs Wheel Travel (Droop / Bump)",
                      zMin,
                      zMax,
                      currentTravel,
                      { title: { text: "Wheel Travel [mm]", font: { size: 11, color: "#94A3B8" } } },
                      { title: { text: "Camber [°]", font: { size: 11, color: "#94A3B8" } } }
                    ),
                    yaxis2: {
                      ...THEME.yaxis,
                      title: { text: "Toe [°]", font: { size: 11, color: "#94A3B8" } },
                      overlaying: "y",
                      side: "right",
                    },
                  }}
                  config={{ responsive: true, displaylogo: false }}
                  style={{ width: "100%", height: "100%" }}
                  useResizeHandler
                  onClick={handlePlotClick}
                />
              </div>
            </section>

            {/* Tab 3: Roll Center Migration (Z & Lateral Y) */}
            <section
              key="rc"
              id="panel-kinematics.panel.rc"
              data-testid="kin-panel-rc"
              data-panel-state={visibility.shown.includes("kinematics.panel.rc") ? "shown" : "hidden"}
              className={panelClassName(visibility, "kinematics.panel.rc")}
            >
              <div className="bg-[#080a10] border border-[#1c1f2e] rounded-xl p-4 h-[520px]">
                <Plot
                  data={[
                    // Setup A Roll Center Height
                    {
                      x: dz,
                      y: maskDiverged(result?.roll_center_height_mm, result?.converged),
                      name: isComparisonMode ? "Setup A — RC Height (Z)" : "Roll Center Height (Z)",
                      type: "scatter",
                      mode: "lines",
                      line: { color: COLORS.rose, width: 2.5 },
                    },
                    // Setup A Roll Center Lateral Migration
                    {
                      x: dz,
                      y: maskDiverged(result?.roll_center_lateral_mm, result?.converged),
                      name: isComparisonMode ? "Setup A — RC Lateral (Y)" : "Roll Center Lateral (Y)",
                      type: "scatter",
                      mode: "lines",
                      yaxis: "y2",
                      line: { color: COLORS.blue, width: 2, dash: "dash" },
                    },
                    // Setup B Overlays
                    ...(isComparisonMode && resultB
                      ? [
                          {
                            x: dzB,
                            y: maskDiverged(resultB.roll_center_height_mm, resultB.converged),
                            name: "Setup B — RC Height (Z)",
                            type: "scatter" as const,
                            mode: "lines" as const,
                            line: { color: COLORS.candidateB, width: 2.5, dash: "dot" as const },
                          },
                          {
                            x: dzB,
                            y: maskDiverged(resultB.roll_center_lateral_mm || [], resultB.converged),
                            name: "Setup B — RC Lateral (Y)",
                            type: "scatter" as const,
                            mode: "lines" as const,
                            yaxis: "y2",
                            line: { color: COLORS.candidateViolet, width: 2, dash: "dot" as const },
                          },
                        ]
                      : []),
                    ...failureTrace((idx) => result?.roll_center_height_mm?.[idx] ?? 0),
                  ]}
                  layout={{
                    ...plotLayout(
                      "Roll-Center Height & Lateral Migration vs Wheel Travel",
                      zMin,
                      zMax,
                      currentTravel,
                      { title: { text: "Wheel Travel [mm]", font: { size: 11, color: "#94A3B8" } } },
                      { title: { text: "Roll Center Height (Z) [mm]", font: { size: 11, color: "#94A3B8" } } },
                      undefined,
                      targetBands.roll_center_height_mm
                    ),
                    yaxis2: {
                      ...THEME.yaxis,
                      title: { text: "RC Lateral Migration (Y) [mm]", font: { size: 11, color: "#94A3B8" } },
                      overlaying: "y",
                      side: "right",
                    },
                  }}
                  config={{ responsive: true, displaylogo: false }}
                  style={{ width: "100%", height: "100%" }}
                  useResizeHandler
                  onClick={handlePlotClick}
                />
              </div>
            </section>

            {/* Tab 4: Kinematic Rate / Derivative Curves */}
            <section
              key="derivatives"
              id="panel-kinematics.panel.derivatives"
              data-testid="kin-panel-derivatives"
              data-panel-state={visibility.shown.includes("kinematics.panel.derivatives") ? "shown" : "hidden"}
              className={panelClassName(visibility, "kinematics.panel.derivatives")}
            >
              <div className="bg-[#080a10] border border-[#1c1f2e] rounded-xl p-4 h-[520px]">
                <Plot
                  data={[
                    {
                      x: dz,
                      y: maskDiverged(result?.derivatives?.camber_gain_deg_per_100mm, result?.converged),
                      name: "Camber Gain Rate dγ/dz [°/100mm]",
                      type: "scatter",
                      mode: "lines",
                      line: { color: COLORS.cyan, width: 2.5 },
                    },
                    {
                      x: dz,
                      y: maskDiverged(result?.derivatives?.toe_gain_deg_per_100mm, result?.converged),
                      name: "Bump Steer Rate dToe/dz [°/100mm]",
                      type: "scatter",
                      mode: "lines",
                      line: { color: COLORS.violet, width: 2, dash: "dash" },
                    },
                    {
                      x: dz,
                      y: maskDiverged(result?.derivatives?.rc_migration_rate, result?.converged),
                      name: "RC Migration Rate dRC/dz [mm/mm]",
                      type: "scatter",
                      mode: "lines",
                      yaxis: "y2",
                      line: { color: COLORS.rose, width: 2, dash: "dot" },
                    },
                    ...(isComparisonMode && resultB?.derivatives
                      ? [
                          {
                            x: dzB,
                            y: maskDiverged(resultB.derivatives.camber_gain_deg_per_100mm, resultB.converged),
                            name: "Setup B — Camber Gain [°/100mm]",
                            type: "scatter" as const,
                            mode: "lines" as const,
                            line: { color: COLORS.candidateB, width: 2.5, dash: "dot" as const },
                          },
                        ]
                      : []),
                    ...failureTrace((idx) => result?.derivatives?.camber_gain_deg_per_100mm?.[idx] ?? 0),
                  ]}
                  layout={{
                    ...plotLayout(
                      "Kinematic Rates & Derivatives across Wheel Travel (Finite Differences)",
                      zMin,
                      zMax,
                      currentTravel,
                      { title: { text: "Wheel Travel [mm]", font: { size: 11, color: "#94A3B8" } } },
                      { title: { text: "Angular Rate [°/100mm]", font: { size: 11, color: "#94A3B8" } } },
                      undefined,
                      targetBands.camber_gain_deg_per_100mm
                    ),
                    yaxis2: {
                      ...THEME.yaxis,
                      title: { text: "Linear Rate [mm/mm]", font: { size: 11, color: "#94A3B8" } },
                      overlaying: "y",
                      side: "right",
                    },
                  }}
                  config={{ responsive: true, displaylogo: false }}
                  style={{ width: "100%", height: "100%" }}
                  useResizeHandler
                  onClick={handlePlotClick}
                />
              </div>
            </section>

            {/* Tab 5: Motion Ratio */}
            <section
              key="mr"
              id="panel-kinematics.panel.mr"
              data-testid="kin-panel-mr"
              data-panel-state={visibility.shown.includes("kinematics.panel.mr") ? "shown" : "hidden"}
              className={panelClassName(visibility, "kinematics.panel.mr")}
            >
              <div className="space-y-4">
                <div className="bg-[#13181D] border border-white/10 p-4" data-testid="mr-field-card">
                  <div className="flex flex-wrap items-center gap-3 mb-2">
                    <h3 className="text-xs uppercase tracking-wide text-[#8a909a] m-0">Motion-ratio field MR(bump, steer)</h3>
                    <button type="button" onClick={() => computeMrField(newKinematicsRun())} disabled={mrFieldBusy} className="text-xs px-2.5 py-1 border border-signal bg-signal text-carbon font-semibold hover:bg-[#d6f56e] disabled:opacity-40">
                      {mrFieldBusy ? "Computing" : "Compute MR Field"}
                    </button>
                    <label className="text-xs text-[#8a909a] flex items-center gap-1">
                      Wheelbase (mm, optional, enables Ackermann)
                      <input type="number" inputMode="decimal" value={mrWheelbase} onChange={(e) => setMrWheelbase(e.target.value)} className="v2-num w-20 bg-[#0C0F12] border border-white/10 px-1 py-0.5 text-zinc-200" aria-label="Wheelbase mm" />
                    </label>
                  </div>
                  {mrFieldError && <p role="alert" className="text-xs text-[#d9534f] m-0 mb-2">{mrFieldError}</p>}
                  <MotionRatioField data={mrField} />
                </div>

                <div className="bg-[#080a10] border border-[#1c1f2e] rounded-xl p-4 h-[520px]">
                  <Plot
                    data={[
                      {
                        x: dz,
                        y: maskDiverged(result?.motion_ratio, result?.converged),
                        name: isComparisonMode ? "Setup A — Motion Ratio" : "Motion Ratio",
                        type: "scatter",
                        mode: "lines",
                        line: { color: COLORS.emerald, width: 2.5 },
                      },
                      ...(isComparisonMode && resultB
                        ? [
                            {
                              x: dzB,
                              y: maskDiverged(resultB.motion_ratio, resultB.converged),
                              name: "Setup B — Motion Ratio",
                              type: "scatter" as const,
                              mode: "lines" as const,
                              line: { color: COLORS.candidateB, width: 2.5, dash: "dot" as const },
                            },
                          ]
                        : []),
                      ...failureTrace((idx) => result?.motion_ratio?.[idx] ?? 0),
                    ]}
                    layout={{
                      ...plotLayout(
                        "Damper Motion Ratio (Spring / Wheel Deflection Rate) vs Wheel Travel",
                        zMin,
                        zMax,
                        currentTravel,
                        { title: { text: "Wheel Travel [mm]", font: { size: 11, color: "#94A3B8" } } },
                        { title: { text: "Motion Ratio [mm/mm]", font: { size: 11, color: "#94A3B8" } } },
                        undefined,
                        targetBands.motion_ratio
                      ),
                    }}
                    config={{ responsive: true, displaylogo: false }}
                    style={{ width: "100%", height: "100%" }}
                    useResizeHandler
                    onClick={handlePlotClick}
                  />
                </div>
              </div>
            </section>

            {/* Tab 6: Track & Wheelbase Change */}
            <section
              key="track"
              id="panel-kinematics.panel.track"
              data-testid="kin-panel-track"
              data-panel-state={visibility.shown.includes("kinematics.panel.track") ? "shown" : "hidden"}
              className={panelClassName(visibility, "kinematics.panel.track")}
            >
              <div className="bg-[#080a10] border border-[#1c1f2e] rounded-xl p-4 h-[520px]">
                <Plot
                  data={[
                    {
                      x: dz,
                      y: maskDiverged(result?.track_change_mm, result?.converged),
                      name: isComparisonMode ? "Setup A — Track Width Change" : "Track Width Change (Scrub)",
                      type: "scatter",
                      mode: "lines",
                      line: { color: COLORS.blue, width: 2.5 },
                    },
                    {
                      x: dz,
                      y: maskDiverged(result?.wheelbase_change_mm, result?.converged),
                      name: isComparisonMode ? "Setup A — Wheelbase Change" : "Wheelbase Change",
                      type: "scatter",
                      mode: "lines",
                      line: { color: COLORS.sky, width: 2, dash: "dash" },
                    },
                    ...(isComparisonMode && resultB
                      ? [
                          {
                            x: dzB,
                            y: maskDiverged(resultB.track_change_mm, resultB.converged),
                            name: "Setup B — Track Width Change",
                            type: "scatter" as const,
                            mode: "lines" as const,
                            line: { color: COLORS.candidateB, width: 2.5, dash: "dot" as const },
                          },
                        ]
                      : []),
                    ...failureTrace((idx) => result?.track_change_mm?.[idx] ?? 0),
                  ]}
                  layout={{
                    ...plotLayout(
                      "Track Width & Wheelbase Migration vs Wheel Travel",
                      zMin,
                      zMax,
                      currentTravel,
                      { title: { text: "Wheel Travel [mm]", font: { size: 11, color: "#94A3B8" } } },
                      { title: { text: "Δ [mm]", font: { size: 11, color: "#94A3B8" } } }
                    ),
                  }}
                  config={{ responsive: true, displaylogo: false }}
                  style={{ width: "100%", height: "100%" }}
                  useResizeHandler
                  onClick={handlePlotClick}
                />
              </div>
            </section>

            {/* Tab 7: Caster, KPI & Scrub Radius */}
            <section
              key="caster"
              id="panel-kinematics.panel.caster"
              data-testid="kin-panel-caster"
              data-panel-state={visibility.shown.includes("kinematics.panel.caster") ? "shown" : "hidden"}
              className={panelClassName(visibility, "kinematics.panel.caster")}
            >
              <div className="bg-[#080a10] border border-[#1c1f2e] rounded-xl p-4 h-[520px]">
                <Plot
                  data={[
                    {
                      x: dz,
                      y: maskDiverged(result?.caster_deg, result?.converged),
                      name: "Caster Angle",
                      type: "scatter",
                      mode: "lines",
                      line: { color: COLORS.neutral, width: 2.5 },
                    },
                    {
                      x: dz,
                      y: maskDiverged(result?.kpi_deg, result?.converged),
                      name: "Kingpin Inclination (KPI)",
                      type: "scatter",
                      mode: "lines",
                      line: { color: COLORS.sky, width: 2, dash: "dot" },
                    },
                    {
                      x: dz,
                      y: maskDiverged(result?.scrub_radius_mm, result?.converged),
                      name: "Scrub Radius",
                      type: "scatter",
                      mode: "lines",
                      yaxis: "y2",
                      line: { color: COLORS.rose, width: 2, dash: "dash" },
                    },
                    ...failureTrace((idx) => result?.caster_deg?.[idx] ?? 0),
                  ]}
                  layout={{
                    ...plotLayout(
                      "Steering Axis Geometry: Caster, KPI & Scrub Radius vs Wheel Travel",
                      zMin,
                      zMax,
                      currentTravel,
                      { title: { text: "Wheel Travel [mm]", font: { size: 11, color: "#94A3B8" } } },
                      { title: { text: "Angle [°]", font: { size: 11, color: "#94A3B8" } } }
                    ),
                    yaxis2: {
                      ...THEME.yaxis,
                      title: { text: "Scrub Radius [mm]", font: { size: 11, color: "#94A3B8" } },
                      overlaying: "y",
                      side: "right",
                    },
                  }}
                  config={{ responsive: true, displaylogo: false }}
                  style={{ width: "100%", height: "100%" }}
                  useResizeHandler
                  onClick={handlePlotClick}
                />
              </div>
            </section>

            {/* Tab 8: Setup A vs B Study Panel */}
            <section
              key="comparison"
              id="panel-kinematics.panel.comparison"
              data-testid="kin-panel-comparison"
              data-panel-state={visibility.shown.includes("kinematics.panel.comparison") ? "shown" : "hidden"}
              className={panelClassName(visibility, "kinematics.panel.comparison")}
            >
              {comparisonError && (
                <div
                  role="alert"
                  data-testid="kin-comparison-refused"
                  className="mb-2 rounded border border-red-900/50 bg-red-950/40 px-3 py-2 font-mono text-xs text-red-300"
                >
                  {comparisonError}
                </div>
              )}
              <KinematicsComparisonPanel
                comparison={comparisonResult}
                loading={comparisonLoading}
                setups={setupCatalogList}
                selectedSetupAId={selectedPreset}
                selectedSetupBId={selectedPresetB}
                onSelectSetupA={(id) => applyPreset(id)}
                onSelectSetupB={(id) => applyPresetB(id)}
                onSwapSetups={handleSwapSetups}
                onRunComparison={() => runComparison(newKinematicsRun())}
              />
            </section>

            {/* Tab 9: Hardpoint Sensitivity Matrix (Jacobian) */}
            <section
              key="sensitivity"
              id="panel-kinematics.panel.sensitivity"
              data-testid="kin-panel-sensitivity"
              data-panel-state={visibility.shown.includes("kinematics.panel.sensitivity") ? "shown" : "hidden"}
              className={panelClassName(visibility, "kinematics.panel.sensitivity")}
            >
              <HardpointSensitivityMatrix
                data={sensitivityData}
                loading={loadingSensitivity}
                stepSizeMm={sensitivityStepSize}
                onChangeStepSize={(sz) => setSensitivityStepSize(sz)}
                onRecompute={handleComputeSensitivity}
                onSelectCandidate={(targetHp, targetAxis) => {
                  setIsQuestionModalOpen(true);
                }}
              />
            </section>

            {/* Tab 10: Multi-Objective Bounded Optimizer & Pareto */}
            <section
              key="optimizer"
              id="panel-kinematics.panel.optimizer"
              data-testid="kin-panel-optimizer"
              data-panel-state={visibility.shown.includes("kinematics.panel.optimizer") ? "shown" : "hidden"}
              className={panelClassName(visibility, "kinematics.panel.optimizer")}
            >
              <KinematicsOptimizerPanel
                hardpoints={hp}
                onApplyCandidate={(candHp, label) => {
                  setHP(candHp as Hardpoints);
                  setSelectedPreset("custom");
                  setActiveTab("workspace");
                }}
                onSetAsSetupB={(candHp, label) => {
                  setHPB(candHp as Hardpoints);
                  setSelectedPresetB("custom");
                  setIsComparisonMode(true);
                  setActiveTab("comparison");
                  runComparison(newKinematicsRun());
                }}
              />
            </section>
          </div>
          {result && <LedgerDock rows={kinLedgerRows} pinnable={false} caption="Kinematics ledger (at current travel)" />}
        </div>
          <PanelChips
            panels={KINEMATICS_PANELS}
            activeId={PANEL_ID_FOR_TAB[activeTab]}
            pinned={layers.pinned}
            onShow={showPanel}
            onPin={layers.pin}
            variant="in-card"
          />
        </div>

        </div>
      </StudioCockpit>

      {/* ── Modals ──────────────────────────────────────────────────────────── */}
      <EngineeringQuestionModal
        isOpen={isQuestionModalOpen}
        onClose={() => setIsQuestionModalOpen(false)}
        hardpoints={hp}
        onApplyCandidateToWorkspace={(candHp, label) => {
          setHP(candHp as Hardpoints);
          setSelectedPreset("custom");
          setIsQuestionModalOpen(false);
          setActiveTab("workspace");
        }}
      />

      <KinematicsTargetBandsModal
        isOpen={isTargetBandsOpen}
        onClose={() => setIsTargetBandsOpen(false)}
        bands={targetBands}
        onSaveBands={(bands) => setTargetBands(bands)}
      />

      <KinematicsExportModal
        isOpen={isExportModalOpen}
        onClose={() => setIsExportModalOpen(false)}
        hardpoints={hp}
        sweepData={result}
        setupName={BENCHMARK_CATALOG[selectedPreset]?.name || "Custom Setup"}
        zMin={zMin}
        zMax={zMax}
        nSteps={nSteps}
      />

      <FailedPointModal
        isOpen={isFailedModalOpen}
        onClose={() => setIsFailedModalOpen(false)}
        diagnostic={selectedFailedPoint?.diag ?? null}
        travelMm={selectedFailedPoint?.travel ?? 0}
      />

      <KinematicsBenchmarksModal
        isOpen={isBenchmarksOpen}
        onClose={() => setIsBenchmarksOpen(false)}
        benchmarks={result?.benchmarks || []}
      />
    </div>
  );
}
