/**
 * lib/numberLedger.ts — every number the app displays, and what stands behind it.
 *
 * Rule 1 of the readiness bar says every number is measured, derived, or labelled an
 * assumption wherever it appears. Until this file existed the labels were per page and
 * uneven: some numbers carried a provenance badge, most carried nothing, and a reader
 * could not tell a number computed from their own inputs from one that only exists
 * because the app assumed a tyre, an aero map or a damper curve.
 *
 * Four classes, and the reader's question decides which one applies:
 *
 *   MEASURED     a property of data that was recorded (a telemetry file the user loaded).
 *   DERIVED      computed from inputs the user supplied or the app holds, by arithmetic,
 *                geometry or a linear model. The inputs are visible on the page.
 *   PUBLISHED    taken from a published source, named in the reason.
 *   SIMULATION   the value moves with a constant the app assumed (tyre coefficients, aero
 *                map, damper curve, load-transfer split, road spectrum, strategy rate) and
 *                no measurement we hold pins that constant. These are labelled SIMULATION
 *                in the cockpit and named in the page notice.
 *   COUNT        a count of records, not an engineering claim.
 *
 * `closesWith` is required on every SIMULATION entry: the exact piece of data that would
 * let the number stop being a simulation, and where it can come from. A simulation label
 * with no route out of it is just a longer way of saying "we do not know".
 *
 * Nothing here changes a solver. It records what the solver's output already rests on, and
 * tests/numberLedgerCoverage.test.ts fails when a number appears in the app without a row.
 */

export type NumberClass = "MEASURED" | "DERIVED" | "PUBLISHED" | "SIMULATION" | "COUNT";

export interface LedgerEntry {
  /** The route the number is displayed on. */
  page: string;
  cls: NumberClass;
  /** One sentence: where this value comes from. */
  reason: string;
  /** SIMULATION only: the measurement that would end the simulation, and where to get it. */
  closesWith?: string;
}

/** Route for each id prefix. A prefix with no route here fails the coverage test. */
export const PREFIX_PAGE: Record<string, string> = {
  active: "/active",
  aero: "/aero",
  apexsim: "/apexsim",
  audit: "/audit",
  cae: "/cae",
  compare: "/compare",
  experiment: "/experiment",
  correlation: "/correlation",
  "digital-twin": "/digital-twin",
  durability: "/durability",
  evaluation: "/evaluation",
  fcar: "/full-car",
  garage: "/garage",
  "half-car": "/half-car",
  handling: "/handling",
  investigate: "/investigate",
  kinematics: "/kinematics",
  lap14: "/14dof",
  lapsim: "/lap-sim",
  nvh: "/nvh",
  optimize: "/optimize",
  "parameter-trust": "/parameter-trust",
  prerace: "/prerace",
  qcar: "/quarter-car",
  report: "/report",
  runs: "/runs",
  sensitivity: "/sensitivity",
  settings: "/settings",
  "setup-engineering": "/setup-engineering",
  "setup-sensitivity": "/setup-sensitivity",
  "solver-interop": "/solver-interop",
  stint: "/stint",
  telemetry: "/telemetry",
  timeline: "/timeline",
  "tire-load": "/tire-load",
  vnv: "/vnv",
  weekend: "/weekend",
  yaw: "/yaw-dynamics",
};

type Row = [id: string, cls: NumberClass, reason: string, closesWith?: string];

const ROWS: Row[] = [
  // ── ApexSim: the coupled lap solve ────────────────────────────────────────────────────
  [
    "apexsim.number.lap_time",
    "SIMULATION",
    "Solved by the coupled 3D lap model from the preset's assumed tyre coefficients, aero map, damper rates and static ride-height datum.",
    "A logged lap on the same car with measured tyre forces (or a measured tyre set for the car's own size) and a measured Cl/Cd/CoP map against ride height; the Stanford Golf lap can supply the motion part only, because its drag and downforce are not measured channels.",
  ],
  [
    "apexsim.number.peak_lat_g",
    "SIMULATION",
    "The peak the assumed tyre set will carry, from friction and load sensitivity the app supplies rather than measures.",
    "A measured tyre force-and-moment set for the fitted tyre size (KIT's 205/55 R17 inner-drum set covers one road tyre; a slick needs its own), or a measured skidpad/slalom peak lateral g for the car.",
  ],
  [
    "apexsim.number.min_plank_clearance",
    "SIMULATION",
    "Ride height runs from the preset's assumed static datum minus suspension travel; the datum is chosen, not measured.",
    "A measured static ride height at each corner on the actual car (four-corner scales plus a ride-height check), which also settles the aero map's datum.",
  ],
  [
    "apexsim.number.min_bumpstop_margin",
    "SIMULATION",
    "The bump travel it is compared against is an assumed preset constant, so the margin is a statement about the assumption as much as the run.",
    "Measured bump and droop travel to first contact at each corner (a suspension travel sweep on the car, or damper-off travel measurement).",
  ],
  [
    "apexsim.number.understeer_gradient",
    "SIMULATION",
    "Set by the assumed cornering-stiffness split; on the cars we can check it reads far below the measured gradient (Civic 0.62 deg/g against a 1-4 deg/g road-car band, Giulia 0.20 against 2.22 measured).",
    "Measured tyre cornering stiffness for the fitted tyre at the car's axle loads, plus a measured steer-angle sweep on the car (the Alfa Giulia on-track set has this for that car).",
  ],
  [
    "apexsim.number.lltd_aero_balance",
    "SIMULATION",
    "The lateral load-transfer split is an assumed lltd constant and the aero balance comes from the assumed map.",
    "Per-wheel vertical load cells or a measured lltd from a four-corner rig / track test, and a measured aero balance (wind tunnel or a pressure-rake run).",
  ],
  [
    "apexsim.number.conservation_check",
    "DERIVED",
    "Arithmetic inside the run: the energy and force sums the solver closes over its own states. It says the run adds up, not that it matches a car.",
  ],

  // ── Kinematics: geometry ─────────────────────────────────────────────────────────────
  [
    "kinematics.number.camber",
    "DERIVED",
    "Exact geometry from the hardpoint coordinates on the page. The number is computed; whether the hardpoints describe a real suspension is a separate question, and the presets' hardpoints are assumed.",
  ],
  [
    "kinematics.number.roll_centre_height",
    "DERIVED",
    "Exact geometry from the hardpoint coordinates on the page, by the standard instant-centre construction.",
  ],
  [
    "kinematics.number.motion_ratio",
    "DERIVED",
    "Exact geometry from the hardpoint coordinates on the page: the ratio of spring travel to wheel travel.",
  ],
  [
    "kinematics.number.scrub_radius",
    "DERIVED",
    "Exact geometry from the hardpoint coordinates on the page: kingpin axis intersection with the ground plane.",
  ],

  // ── Lap sim: the quasi-steady lap ────────────────────────────────────────────────────
  [
    "lapsim.number.lap_time",
    "SIMULATION",
    "Quasi-steady lap from the assumed tyre, aero and suspension set, on a reference circuit whose geometry is a digitised spline rather than a surveyed track.",
    "A logged lap on the same circuit and car (the Stanford Golf lap at Thunderhill West is the one set we hold) plus a measured tyre set; circuit geometry from a survey-grade GPS lap.",
  ],
  [
    "lapsim.number.top_speed",
    "SIMULATION",
    "Set by the assumed drag area and powertrain curve, not by a measured coast-down or a measured power run.",
    "A coast-down test for drag area and a dyno or logged acceleration run for the power curve on the actual car.",
  ],
  [
    "lapsim.number.max_lat_g",
    "SIMULATION",
    "The peak the assumed tyre set carries, not a measured lateral g.",
    "A measured peak lateral g from a skidpad or a logged lap's accelerometer channel (the Giulia and Golf sets both carry measured ay).",
  ],
  [
    "lapsim.number.max_braking_g",
    "SIMULATION",
    "Braking deceleration comes from the assumed tyre friction and the brake model, with no measured brake torque or deceleration behind it.",
    "A logged braking event with measured longitudinal acceleration and brake pressure, or brake dyno data for the calipers and pads.",
  ],
  [
    "lapsim.number.sectors",
    "SIMULATION",
    "Sector splits of the same simulated lap; they inherit every assumption the lap time does.",
    "The same logged lap and tyre set that would close lap time, with a beacon or GPS-derived sector definition.",
  ],
  [
    "lapsim.number.front_lltd",
    "SIMULATION",
    "The front share of lateral load transfer is an assumed constant in the vehicle manifest.",
    "Per-wheel load measurement on the car (load cells or a measured lltd from a four-corner rig).",
  ],
  [
    "lapsim.number.min_ride_height",
    "SIMULATION",
    "Ride height is the preset's assumed static datum minus simulated travel, so the minimum is the datum plus the model's own motion.",
    "A measured static ride height and a measured ride-height trace over a lap (a laser ride-height logger).",
  ],
  [
    "lapsim.number.bottoming",
    "SIMULATION",
    "Counts contacts against the assumed bump travel and assumed ride-height datum.",
    "Measured bump travel to first contact, plus a measured ride-height trace.",
  ],
  [
    "lapsim.number.energy",
    "DERIVED",
    "The solver's own mechanical energy balance over the lap: an arithmetic check on the run, not a measurement.",
  ],

  // ── Correlation: properties of the file the user loaded ─────────────────────────────
  [
    "correlation.number.samples",
    "MEASURED",
    "A count of rows in the telemetry file this session loaded. It is a property of the data, not a model output.",
  ],
  [
    "correlation.number.channels",
    "MEASURED",
    "A count of the channels the reader mapped out of the loaded file.",
  ],
  [
    "correlation.number.events",
    "MEASURED",
    "A count of events detected in the loaded telemetry by the stated detector thresholds.",
  ],
  [
    "correlation.number.max_g",
    "MEASURED",
    "Peak combined acceleration read from the loaded telemetry channels.",
  ],
  [
    "correlation.number.sample_rate",
    "MEASURED",
    "Computed from the timestamps in the loaded file.",
  ],
  [
    "correlation.number.duration",
    "MEASURED",
    "Last timestamp minus first in the loaded file.",
  ],
  [
    "correlation.number.max_lat_g",
    "MEASURED",
    "Peak lateral acceleration in the loaded telemetry.",
  ],
  [
    "correlation.number.max_long_g",
    "MEASURED",
    "Peak longitudinal acceleration in the loaded telemetry.",
  ],

  // ── Evaluation workspace: plan and usage bookkeeping ────────────────────────────────
  ["evaluation.number.days_left", "COUNT", "Days left in the evaluation window, from the account record."],
  ["evaluation.number.simulations", "COUNT", "Simulations left on the plan, from the usage meter."],
  ["evaluation.number.checklist", "COUNT", "Checklist items completed, from the backend-verified checklist."],
  ["evaluation.number.stage", "COUNT", "Which evaluation stage the account has reached."],
  ["evaluation.number.storage", "COUNT", "Telemetry storage used, from the account record."],
  ["evaluation.number.projects", "COUNT", "Vehicle projects on the account."],

  // ── NVH: linear transfer function on the inputs on the page ─────────────────────────
  [
    "nvh.number.peak_transmissibility",
    "DERIVED",
    "Peak of the transfer function between the road input and the body response, computed from the masses, rates and bushings on the page. No measured frequency-response function is behind it.",
  ],
  [
    "nvh.number.peak_frequency",
    "DERIVED",
    "The frequency at which that computed transmissibility peaks.",
  ],
  [
    "nvh.number.boom",
    "DERIVED",
    "Computed response in the boom band from the same transfer function.",
  ],
  [
    "nvh.number.roar",
    "DERIVED",
    "Computed response in the road-roar band from the same transfer function.",
  ],

  // ── Tyre load sensitivity ───────────────────────────────────────────────────────────
  [
    "tire-load.number.static_load",
    "DERIVED",
    "Static corner load from the mass, weight distribution and geometry on the page.",
  ],
  [
    "tire-load.number.transfers_computed",
    "COUNT",
    "How many transfer cases were evaluated.",
  ],
  [
    "tire-load.number.lowest_mu",
    "SIMULATION",
    "The friction each wheel is credited with comes from the assumed tyre's load-sensitivity curve, not from a measured curve at that wheel.",
    "A measured tyre set with load sensitivity for the fitted tyre size, or per-wheel load and force data from the car.",
  ],
  [
    "tire-load.number.worst_loss",
    "SIMULATION",
    "Grip lost to transfer is computed through the same assumed load-sensitivity curve.",
    "The same measured tyre set, with at least three loads per tyre so the sensitivity is measured rather than assumed.",
  ],

  // ── Aero map ────────────────────────────────────────────────────────────────────────
  ["aero.number.points", "COUNT", "How many ride-height points the map was evaluated at."],
  [
    "aero.number.cl_range",
    "SIMULATION",
    "Evaluated from the lift coefficients the map supplies. The built-in map is eight linear sensitivities with no citation, so the range is a property of that assumption.",
    "A measured Cl/Cd/CoP surface against front and rear ride height: a wind-tunnel or track aero test, or CFD correlated against one of those.",
  ],
  [
    "aero.number.best_ld",
    "SIMULATION",
    "The best CL/CD the supplied map offers, which for the built-in map is the best point of an assumed linear surface.",
    "The same measured aero surface; without it the number describes the assumption, not the car.",
  ],
  [
    "aero.number.max_slope",
    "SIMULATION",
    "Steepest dCL per mm in the supplied map, again a property of the assumed sensitivities.",
    "A measured ride-height sweep of downforce (wind tunnel or a track test with ride-height logging).",
  ],

  // ── Sensitivity sweep ──────────────────────────────────────────────────────────────
  ["sensitivity.number.points", "COUNT", "How many grid points the sweep solved."],
  [
    "sensitivity.number.score",
    "SIMULATION",
    "The objective at the best point is evaluated by the lap model, so it inherits the assumed tyre, aero and damper set.",
    "A measured tyre and aero set for the car; the sweep's arithmetic is already exact, the objective is not.",
  ],
  [
    "sensitivity.number.ride_freq",
    "SIMULATION",
    "Ride frequency at the best point is computed from the wheel rates the sweep varied, which are the assumed rates unless the user supplied them.",
    "Measured corner wheel rates (spring rate times motion ratio squared) from a rig or a corner-weight and travel calibration.",
  ],
  ["sensitivity.number.best_x", "SIMULATION", "The parameter value at the objective minimum, chosen by a model whose objective rests on assumed constants.", "A measured tyre and aero set, so the minimum is a minimum for the car rather than for the assumptions."],
  ["sensitivity.number.best_y", "SIMULATION", "The objective value at that parameter, under the same assumptions.", "The same measured tyre and aero set."],

  // ── Yaw dynamics ───────────────────────────────────────────────────────────────────
  [
    "yaw.number.yaw_freq",
    "SIMULATION",
    "Yaw natural frequency from measured mass and geometry but assumed cornering stiffness and no tyre relaxation.",
    "Measured tyre cornering stiffness for the fitted tyre at the car's axle loads (KIT gives one road tyre; a measured set gives the rest).",
  ],
  [
    "yaw.number.yaw_damping",
    "SIMULATION",
    "Damping ratio from the same assumed stiffness set, with the tyre relaxation length the model does not carry.",
    "The same measured stiffness set plus measured relaxation length or measured frequency-response data from a steer sweep.",
  ],
  [
    "yaw.number.understeer_gradient",
    "SIMULATION",
    "Set by the assumed cornering-stiffness split and a missing compliance term; the Giulia check reads 0.20 deg/g against 2.22 measured.",
    "Measured cornering stiffness and a measured steer-angle sweep on the car (the Giulia set has both).",
  ],
  [
    "yaw.number.v_speed",
    "SIMULATION",
    "Characteristic speed follows from the same gradient, so it inherits the same assumption.",
    "The same measured stiffness and steer sweep.",
  ],

  // ── Half car: 4-DOF pitch plane on the inputs on the page ───────────────────────────
  [
    "half-car.number.heave_freq",
    "DERIVED",
    "Heave natural frequency of the 4-DOF model from the masses, springs and dampers on the page.",
  ],
  [
    "half-car.number.pitch_freq",
    "DERIVED",
    "Pitch natural frequency of the same model from the same inputs.",
  ],
  [
    "half-car.number.rms_heave",
    "DERIVED",
    "RMS heave acceleration from the road input and the model on the page.",
  ],
  [
    "half-car.number.rms_travel_f",
    "DERIVED",
    "RMS front travel from the same run.",
  ],

  // ── Durability ─────────────────────────────────────────────────────────────────────
  [
    "durability.number.vdv",
    "SIMULATION",
    "Vibration dose value accumulated over an ISO 8608 road spectrum, which is a standard spectral shape rather than a measured road, through assumed damper rates.",
    "A measured road profile for the circuit or route of interest (a laser or accelerometer profile), plus measured damper curves.",
  ],
  [
    "durability.number.score",
    "SIMULATION",
    "The fatigue index is computed from the same standard spectrum and the assumed damper set.",
    "The same measured road profile and damper curves; the damage accumulation itself is arithmetic.",
  ],
  [
    "durability.number.comfort",
    "SIMULATION",
    "Comfort rating from the same ISO 8608 run, so it rates the standard spectrum rather than a road the car drives.",
    "A measured road profile for the roads of interest.",
  ],
  [
    "durability.number.limiting",
    "SIMULATION",
    "Which component the model says is limiting, under the assumed rates and spectrum.",
    "Measured damper curves and a measured road profile.",
  ],

  // ── Setup sensitivity ──────────────────────────────────────────────────────────────
  [
    "setup-sensitivity.number.roll_total",
    "DERIVED",
    "Total roll stiffness from the spring rates, motion ratios and ARB rates on the page.",
  ],
  [
    "setup-sensitivity.number.arb_balance",
    "DERIVED",
    "Front share of roll stiffness from those same rates.",
  ],
  [
    "setup-sensitivity.number.delta_lt",
    "SIMULATION",
    "The change in front load transfer depends on the assumed lltd split and tyre load sensitivity, not only on the rates.",
    "Per-wheel load measurement on the car, or a measured lltd and tyre load sensitivity.",
  ],
  [
    "setup-sensitivity.number.delta_df",
    "SIMULATION",
    "The change in downforce depends on the assumed aero sensitivities against ride height.",
    "A measured Cl against ride height for both axles.",
  ],

  // ── Active suspension ──────────────────────────────────────────────────────────────
  [
    "active.number.passive",
    "DERIVED",
    "RMS acceleration of the passive case, computed from the masses, rates and road input on the page.",
  ],
  [
    "active.number.active",
    "DERIVED",
    "RMS acceleration with the Skyhook controller, computed from the same inputs and the controller gains shown.",
  ],
  [
    "active.number.improvement",
    "DERIVED",
    "The difference between those two computed cases on the same inputs.",
  ],

  // ── Audit ledger: record counts ────────────────────────────────────────────────────
  ["audit.number.blocks", "COUNT", "How many blocks the audit chain holds."],
  ["audit.number.showing", "COUNT", "How many ledger entries the page is showing."],
  ["audit.number.verified", "COUNT", "When the chain was last verified, from the verification record."],

  // ── Digital twin ───────────────────────────────────────────────────────────────────
  [
    "digital-twin.number.model_confidence",
    "SIMULATION",
    "A confidence percentage the model computes from its own state; nothing measured pins it, and with no telemetry connected there is nothing to compare against.",
    "A logged session on the car with the same channels the observer estimates (speed, yaw rate, accelerations, travel), which is what turns a belief state into a compared one.",
  ],
  [
    "digital-twin.number.divergence",
    "SIMULATION",
    "Model divergence is computed against the model's own propagated state until telemetry is connected; with a session loaded it becomes a measured comparison.",
    "A logged session on the car for the same track and setup, uploaded so the observer has measured states to diverge from.",
  ],
  ["digital-twin.number.calibration_revision", "COUNT", "How many times the twin has been recalibrated."],
  [
    "digital-twin.number.operating_envelope",
    "DERIVED",
    "Where the current state sits against the envelope the model defines.",
  ],

  // ── Full car: 7-DOF ride model on the inputs on the page ───────────────────────────
  ["fcar.number.heave_fn", "DERIVED", "Heave natural frequency of the 7-DOF model from the masses, springs and dampers on the page."],
  ["fcar.number.roll_fn", "DERIVED", "Roll natural frequency from the same inputs."],
  ["fcar.number.pitch_fn", "DERIVED", "Pitch natural frequency from the same inputs."],
  ["fcar.number.rms_heave_accel", "DERIVED", "RMS heave acceleration from the road input and the model on the page."],

  // ── Garage / settings / timeline / solver interop: record counts ───────────────────
  ["garage.number.saved", "COUNT", "How many setups are saved on the account."],
  ["garage.number.shown", "COUNT", "How many of them the page is showing."],
  ["garage.number.types", "COUNT", "How many vehicle types the saved setups cover."],
  ["garage.number.updated", "COUNT", "When the garage was last updated."],
  ["settings.number.api_keys", "COUNT", "How many API keys the account holds."],
  ["settings.number.plan", "COUNT", "The plan recorded on the account."],
  ["settings.number.sessions", "COUNT", "How many sessions are active on the account."],
  ["timeline.number.decisions", "COUNT", "How many decisions the timeline holds."],
  ["timeline.number.events", "COUNT", "How many events the timeline holds."],
  ["timeline.number.signed", "COUNT", "How many of those decisions carry a signature."],
  ["solver-interop.number.adapters", "COUNT", "How many adapters are registered."],
  ["solver-interop.number.contracts", "COUNT", "How many co-simulation contracts exist."],
  ["solver-interop.number.jobs", "COUNT", "How many solver jobs are recorded."],
  ["solver-interop.number.runtimes", "COUNT", "How many runtimes are available."],
  ["vnv.number.compliance", "COUNT", "Share of the verification suite that passed, from the suite's own run."],
  ["vnv.number.failed", "COUNT", "Verification cases that failed in the last run."],
  ["vnv.number.passed", "COUNT", "Verification cases that passed in the last run."],
  ["vnv.number.total", "COUNT", "Verification cases in the suite."],

  // ── Handling: the assumption-driven diagram ────────────────────────────────────────
  [
    "handling.number.understeer_gradient",
    "SIMULATION",
    "Set by the assumed tyre cornering stiffness and a missing compliance term. Measured cars sit at 2.22 (Giulia) and 1.33 (IONIQ 5) deg/g against the app's 0.20 and -0.23.",
    "Measured cornering stiffness for the fitted tyre at the car's axle loads plus a measured steer sweep (the Giulia set carries both; KIT covers one road tyre).",
  ],
  [
    "handling.number.peak_lat_g",
    "SIMULATION",
    "The peak the assumed tyre set carries, not a measured lateral g.",
    "A measured skidpad peak or a logged lap's lateral-g channel for the car.",
  ],
  [
    "handling.number.yaw_time_constant",
    "SIMULATION",
    "From the transient bicycle model with assumed stiffness and no tyre relaxation; the Giulia check shows it tracks to about 1 Hz and lags above 2 Hz.",
    "Measured cornering stiffness and relaxation length, or a measured steer-sweep frequency response.",
  ],
  [
    "handling.number.limiting_axle",
    "SIMULATION",
    "Which axle saturates first is decided by the assumed stiffness and friction split between the axles.",
    "Measured per-axle tyre force data (or a measured tyre set for both axle sizes).",
  ],

  // ── 14-DOF lap ─────────────────────────────────────────────────────────────────────
  [
    "lap14.number.lap_time",
    "SIMULATION",
    "Transient 14-DOF lap from the assumed tyre, aero and damper set on a short reference lap.",
    "A logged lap on the same car and circuit with a measured tyre set; the Stanford Golf lap closes the motion part, not the lap time.",
  ],
  ["lap14.number.top_speed", "SIMULATION", "Set by the assumed drag and powertrain, not by a measured run.", "A coast-down for drag area and a logged acceleration run for the power curve."],
  ["lap14.number.track_length", "DERIVED", "Length of the reference lap the model drove, from the circuit definition."],
  ["lap14.number.outcome", "SIMULATION", "Whether the lap completed, under the same assumed set; a completed lap is arithmetic, not a validation.", "The same logged lap and measured tyre set that would make the outcome a prediction about a car."],

  // ── Parameter trust map ────────────────────────────────────────────────────────────
  ["parameter-trust.number.evidence_count", "COUNT", "How many evidence records the trust map links to the parameter."],
  ["parameter-trust.number.trust_state", "DERIVED", "The trust state the register records for the parameter."],
  ["parameter-trust.number.validation_coverage", "DERIVED", "Share of the parameter's checks that have a measured reference, from the register."],
  ["parameter-trust.number.value", "DERIVED", "The parameter value as recorded in the manifest, with the provenance the manifest carries."],

  // ── Pre-race brief ─────────────────────────────────────────────────────────────────
  ["prerace.number.base_best", "MEASURED", "Best lap of the baseline session in the telemetry you uploaded."],
  ["prerace.number.cand_best", "MEASURED", "Best lap of the candidate session in the telemetry you uploaded."],
  ["prerace.number.mean_delta", "MEASURED", "Mean difference between those two logged sessions."],
  [
    "prerace.number.verdict",
    "SIMULATION",
    "The session verdict combines the logged deltas with the lap model's prediction, so it inherits the assumed tyre and aero set.",
    "The same logged lap and measured tyre set that would let the model's contribution be checked rather than assumed.",
  ],

  // ── Quarter car: 2-DOF vertical dynamics on the inputs on the page ─────────────────
  ["qcar.number.sprung_fn", "DERIVED", "Coupled sprung natural frequency of the 2-DOF model from the mass, spring and tyre rate on the page."],
  ["qcar.number.sprung_zeta", "DERIVED", "Damping ratio of the same model from the damper rate on the page."],
  ["qcar.number.rms_body_accel_wk", "DERIVED", "RMS body acceleration from the road input and the model on the page, with the ISO 2631-1 Wk weighting applied."],
  ["qcar.number.peak_susp_travel", "DERIVED", "Peak travel in the same run."],

  // ── Report / runs ──────────────────────────────────────────────────────────────────
  [
    "report.number.correlation",
    "DERIVED",
    "Computed by comparing the model's prediction with the telemetry you uploaded. It measures agreement with one logged run; it is not a validation of the model.",
  ],
  ["runs.number.delta", "DERIVED", "Difference between two runs the account holds, by subtraction."],
  ["runs.number.export", "COUNT", "Whether the run can be exported, from the run record."],
  ["runs.number.intact", "DERIVED", "The seal check recomputes the run's hash and compares it with the stored one; it says the record is unchanged, not that it is right."],
  ["runs.number.label", "COUNT", "The run's label from the record."],
  ["runs.number.off_by", "DERIVED", "How far the lap-time budget is from adding up, by subtraction."],

  // ── Setup engineering ─────────────────────────────────────────────────────────────
  ["setup-engineering.number.baseline_lat", "MEASURED", "Peak lateral acceleration observed in the baseline telemetry you supplied."],
  [
    "setup-engineering.number.holdout_r2",
    "DERIVED",
    "R squared of the fitted model on held-out data you supplied. It measures how well the fit generalises inside your data, not whether the model's physics is right.",
  ],
  [
    "setup-engineering.number.sim_roll",
    "SIMULATION",
    "Simulated peak roll of the candidate setup, from the assumed roll stiffness split and tyre set.",
    "A measured roll-angle trace from a logged lap with the same setup, plus measured tyre data.",
  ],
  [
    "setup-engineering.number.decision",
    "SIMULATION",
    "The engineering decision is taken on the simulated candidate against the fitted baseline, so it inherits the model's assumptions.",
    "A logged run of the candidate setup on the car, which is the only thing that can confirm the decision.",
  ],

  // ── Stint planner: arithmetic on the rates the user supplies ───────────────────────
  ["stint.number.no_stop", "DERIVED", "Lap-by-lap arithmetic on the fuel-burn and wear rates you entered."],
  ["stint.number.one_stop", "DERIVED", "The same arithmetic with one stop inserted."],
  ["stint.number.stop_lap", "DERIVED", "The stop lap the arithmetic picks as best."],
  ["stint.number.gain", "DERIVED", "The difference between the two strategies under your rates."],

  // ── Telemetry: properties of the file the user loaded ─────────────────────────────
  ["telemetry.number.channels", "MEASURED", "How many channels the loaded session carries."],
  ["telemetry.number.duration", "MEASURED", "Session duration from the loaded file's timestamps."],
  ["telemetry.number.rate", "MEASURED", "Sample rate computed from the loaded file."],
  ["telemetry.number.samples", "MEASURED", "Rows in the loaded session."],
  ["telemetry.number.speed", "MEASURED", "Mean speed from the loaded session's speed channel."],

  // ── Weekend plan ──────────────────────────────────────────────────────────────────
  [
    "weekend.number.best_change",
    "SIMULATION",
    "The change the planner ranks first is chosen on lap times from the lap model, so it inherits the assumed tyre, aero and damper set.",
    "A logged lap on the car with the baseline setup, and a measured tyre set, so the ranking is checked against a car rather than a model.",
  ],

  // ── CAE interop: properties of the imported trace ──────────────────────────────────
  ["cae.number.channels", "MEASURED", "How many channels the imported solver trace carries."],
  ["cae.number.samples", "MEASURED", "How many samples the imported trace holds."],
  ["cae.number.dt", "MEASURED", "Time step of the imported trace, from its own timestamps."],
  ["cae.number.span", "MEASURED", "Time span of the imported trace, from its own timestamps."],
  ["cae.number.compared", "COUNT", "How many channel pairs were compared."],
  ["cae.number.worst_r2", "DERIVED", "Worst channel agreement between the native model and the imported trace, by the stated R-squared."],

  // ── Compare: two solver runs side by side ─────────────────────────────────────────
  ["compare.number.improved", "COUNT", "How many metrics improved between the two runs."],
  ["compare.number.worse", "COUNT", "How many metrics got worse."],
  ["compare.number.changed", "COUNT", "How many inputs changed between the two runs."],
  ["compare.number.r2", "DERIVED", "Agreement between the two runs' traces over the compared window."],
  ["compare.number.confidence", "DERIVED", "Confidence the compare engine reports for its own verdict."],
  [
    "compare.number.verdict",
    "SIMULATION",
    "The verdict compares two runs of the same model, so it inherits the assumed tyre, aero and damper set the model ran on.",
    "A measured tyre and aero set for the car, and a logged run of each setup, so the comparison is between the car's behaviour and the model's.",
  ],

  // ── Closed-loop experiment ────────────────────────────────────────────────────────
  ["experiment.number.baseline_rms", "DERIVED", "RMS response of the baseline run, from the inputs on the page."],
  ["experiment.number.candidate_rms", "DERIVED", "RMS response of the candidate run, from the same inputs with the intervention applied."],
  ["experiment.number.peak_travel", "DERIVED", "Peak travel in the candidate run."],
  ["experiment.number.tire_load_var", "DERIVED", "Tyre load variation in the candidate run, from the model's own wheel loads."],
  ["experiment.number.constraints", "COUNT", "How many constraints the experiment declared."],
  ["experiment.number.target", "DERIVED", "The target the experiment was set against, as entered."],

  // ── Investigate ───────────────────────────────────────────────────────────────────
  ["investigate.number.evidence_channels", "COUNT", "How many evidence channels the investigation attached."],
  ["investigate.number.heave_freq", "DERIVED", "Heave natural frequency from the masses and rates in the investigation."],
  ["investigate.number.zeta", "DERIVED", "Damping ratio from the same inputs."],
  ["investigate.number.peak_travel", "DERIVED", "Peak travel from the same run."],
  ["investigate.number.rms_accel", "DERIVED", "RMS acceleration from the same run."],

  // ── Optimiser ─────────────────────────────────────────────────────────────────────
  ["optimize.number.best_ks", "DERIVED", "The spring rate the optimiser selected, by its own objective on the model."],
  ["optimize.number.best_c", "DERIVED", "The damper rate the optimiser selected on the same objective."],
  ["optimize.number.best_rms", "DERIVED", "The objective value at that point."],
  ["optimize.number.best_tire_var", "DERIVED", "Tyre load variation at that point, from the model's wheel loads."],
  ["optimize.number.evaluated", "COUNT", "How many candidate points the optimiser evaluated."],
  ["optimize.number.feasible_count", "COUNT", "How many candidates met the constraints."],
  ["optimize.number.pareto_count", "COUNT", "How many candidates sit on the Pareto front."],

  // ── Report: the remaining summary numbers ─────────────────────────────────────────
  [
    "report.number.lap",
    "SIMULATION",
    "A simulated lap delta from the lap model, printed on the report as an outcome.",
    "A logged lap on the car with the same setup; the report's own correlation row is the measured part.",
  ],
  [
    "report.number.grip",
    "SIMULATION",
    "Front turn-in grip is a model quantity resting on the assumed tyre set.",
    "A measured tyre set for the car, or logged lateral-g and steering data for the same corner.",
  ],
  [
    "report.number.stability",
    "SIMULATION",
    "Rear platform stability is a model quantity resting on the assumed damper and tyre set.",
    "Measured damper curves and a logged lap's body-attitude channels.",
  ],
  ["report.number.freq", "DERIVED", "Heave natural frequency from the vehicle's masses and rates as recorded in the report."],
  ["report.number.zeta", "DERIVED", "Damping ratio from the same record."],

  // ── Runs: sealed record ───────────────────────────────────────────────────────────
  ["runs.number.hash", "DERIVED", "The run's hash, recomputed from the record; it identifies the record, it does not judge it."],
  ["runs.number.tolerance", "DERIVED", "The conservation tolerance the run was sealed with, as recorded."],

  // ── Weekend plan ──────────────────────────────────────────────────────────────────
  ["weekend.number.changes_ranked", "COUNT", "How many setup changes the planner ranked."],
  ["weekend.number.quali", "SIMULATION", "The qualifying pick is chosen on lap times from the lap model, so it inherits the assumed tyre and aero set.", "A logged qualifying lap on the car with the baseline setup, and a measured tyre set."],
  ["weekend.number.race", "SIMULATION", "The race pick is chosen on the same simulated lap times.", "A logged race stint on the car, and a measured tyre set."],
  ["weekend.number.wet", "SIMULATION", "The wet pick comes from the model's wet tyre assumption, which no measured wet tyre data supports.", "Measured wet-weather tyre data for the fitted tyre size, which no public set we may use provides."],
];

/** Every number the app displays, keyed by its cockpit id. */
export const NUMBER_LEDGER: Record<string, LedgerEntry> = Object.fromEntries(
  ROWS.map(([id, cls, reason, closesWith]) => {
    const prefix = id.split(".")[0];
    const page = PREFIX_PAGE[prefix];
    if (!page) throw new Error(`numberLedger: no page mapped for prefix "${prefix}" (${id})`);
    if (cls === "SIMULATION" && !closesWith) {
      throw new Error(`numberLedger: ${id} is a simulation with no closesWith`);
    }
    return [id, { page, cls, reason, closesWith }];
  }),
);

export function ledgerEntry(id: string): LedgerEntry | undefined {
  return NUMBER_LEDGER[id];
}

export interface PageEvidence {
  page: string;
  total: number;
  simulation: Array<{ id: string; reason: string; closesWith: string }>;
  /** One line per distinct measurement that would close the page's simulations. */
  closesWith: string[];
}

/** What a page's numbers rest on, or null when the page declares no numbers. */
export function pageEvidence(page: string): PageEvidence | null {
  const entries = Object.entries(NUMBER_LEDGER).filter(([, e]) => e.page === page);
  if (entries.length === 0) return null;
  const simulation = entries
    .filter(([, e]) => e.cls === "SIMULATION")
    .map(([id, e]) => ({ id, reason: e.reason, closesWith: e.closesWith as string }));
  const closesWith = Array.from(new Set(simulation.map((s) => s.closesWith)));
  return { page, total: entries.length, simulation, closesWith };
}

/** Every route that declares at least one number. */
export function pagesWithNumbers(): string[] {
  return Array.from(new Set(Object.values(NUMBER_LEDGER).map((e) => e.page))).sort();
}
