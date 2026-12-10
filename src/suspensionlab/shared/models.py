from pydantic import AliasChoices, BaseModel, Field, model_validator, field_validator, ConfigDict
from typing import Literal, List, Optional, Any, Dict
from enum import Enum

class PlanTier(str, Enum):
    FREE = "FREE"
    PRO = "PRO"
    TEAM = "TEAM"
    ENTERPRISE = "ENTERPRISE"
    PAST_DUE = "PAST_DUE"
    TRIAL = "TRIAL"


def canonical_plan(plan: Any) -> str:
    """The one place a plan key is reduced to the key entitlements are stored and checked under.

    The Team Pass is one plan. It is stored as ENTERPRISE, and TEAM is an alias for it, so a TEAM
    value anywhere (a hand-edited row, an old token, a future writer) resolves to the same
    entitlements instead of falling to the FREE floor in a table that has no TEAM row.
    Everything else is returned upper-cased and otherwise unchanged.
    """
    key = plan.value if isinstance(plan, Enum) else str(plan or PlanTier.FREE.value)
    key = key.strip().upper()
    return PlanTier.ENTERPRISE.value if key == PlanTier.TEAM.value else key


class QuarterCarParamsSchema(BaseModel):
    model_config = {"allow_inf_nan": False}
    m_s:  float = Field(default=300.0,    gt=10.0,    le=5000.0,  description="Sprung mass [kg]")
    m_u:  float = Field(default=35.0,     gt=1.0,     le=500.0,   description="Unsprung mass [kg]")
    k_s:  float = Field(default=25000.0,  gt=100.0,   le=500000.0, description="Spring rate [N/m]")
    c:    float = Field(default=2050.0,   ge=0.0,     le=50000.0, description="Damping [Ns/m]")
    k_t:  float = Field(default=200000.0, gt=10000.0, le=1000000.0, description="Tire stiffness [N/m]")
    MR:   float = Field(default=0.85,     gt=0.1,     le=1.5,     description="Motion ratio [-]")
    c_t:  float = Field(default=0.0,      ge=0.0,     le=5000.0,  description="Tire damping [Ns/m]")
    damper_curve_v: Optional[List[float]] = Field(default=None, max_length=1000, description="Damper velocity points [m/s] — max 1000 entries")
    damper_curve_f: Optional[List[float]] = Field(default=None, max_length=1000, description="Damper force points [N] — max 1000 entries")
    model_config = ConfigDict(allow_inf_nan=False)

    @model_validator(mode="after")
    def validate_params(self) -> "QuarterCarParamsSchema":
        if self.m_u >= self.m_s:
            raise ValueError(
                f"Unsprung mass ({self.m_u} kg) must be less than sprung mass ({self.m_s} kg)."
            )
        # Validate damper LUT consistency
        if (self.damper_curve_v is None) != (self.damper_curve_f is None):
            raise ValueError("damper_curve_v and damper_curve_f must both be provided or both be None.")
        if self.damper_curve_v is not None and len(self.damper_curve_v) != len(self.damper_curve_f):
            raise ValueError("damper_curve_v and damper_curve_f must have the same length.")
        return self


class RoadProfileSchema(BaseModel):
    model_config = {"allow_inf_nan": False}
    profile_type: Literal["step", "sine", "pothole", "random", "impulse", "iso8608", "bump", "single_bump"] = "step"

    @field_validator("profile_type", mode="before")
    @classmethod
    def normalize_profile_type(cls, v):
        # Wave 5A: accept 'single_bump' as an alias for the single half-sine
        # 'bump' profile so /half-car Single Bump returns HTTP 200, not 422.
        if isinstance(v, str) and v.strip().lower() in ("single_bump", "single-bump", "single bump"):
            return "bump"
        return v
    iso_class: Literal["A", "B", "C", "D", "E", "F", "G", "H"] = "A"
    amplitude: float = 0.05
    frequency: float = Field(2.0, gt=0.0, le=1000.0)
    duration: float = Field(5.0, gt=0.0, le=60.0)
    speed_mps: float = Field(20.0, ge=1.0, le=200.0, description="Vehicle speed for ISO 8608 temporal PSD scaling [m/s]")


# ─── HalfCarParamsSchema MUST be defined before HalfCarSimulateRequest ───────
class HalfCarParamsSchema(BaseModel):
    model_config = {"allow_inf_nan": False}
    m_s: float = Field(default=1200.0, gt=50.0, le=50000.0)
    I_y: float = Field(default=1800.0, gt=10.0, le=200000.0)
    m_uf: float = Field(default=40.0, gt=1.0, le=1000.0)
    m_ur: float = Field(default=40.0, gt=1.0, le=1000.0)
    k_sf: float = Field(default=30_000.0, gt=100.0, le=2000000.0)
    k_sr: float = Field(default=35_000.0, gt=100.0, le=2000000.0)
    c_f: float = Field(default=2_500.0, ge=0.0, le=200000.0)
    c_r: float = Field(default=3_000.0, ge=0.0, le=200000.0)
    k_tf: float = Field(default=250_000.0, gt=1000.0, le=10000000.0)
    k_tr: float = Field(default=250_000.0, gt=1000.0, le=10000000.0)
    L: float = Field(default=2.6, gt=0.5, le=20.0)
    a: float = Field(default=1.2, gt=0.1, le=10.0)
    b: float = Field(default=1.4, gt=0.1, le=10.0)
    speed_mps: float = Field(default=20.0, ge=0.0, le=150.0)
    c_tf: float = Field(default=0.0, ge=0.0, le=50000.0)
    c_tr: float = Field(default=0.0, ge=0.0, le=50000.0)
    damper_curve_v_f: Optional[List[float]] = Field(default=None, max_length=1000)
    damper_curve_f_f: Optional[List[float]] = Field(default=None, max_length=1000)
    damper_curve_v_r: Optional[List[float]] = Field(default=None, max_length=1000)
    damper_curve_f_r: Optional[List[float]] = Field(default=None, max_length=1000)
    model_config = ConfigDict(allow_inf_nan=False)

    @model_validator(mode="after")
    def mass_ratio_check(self) -> "HalfCarParamsSchema":
        if (self.m_uf + self.m_ur) >= self.m_s:
            raise ValueError(
                f"Total unsprung mass ({self.m_uf + self.m_ur} kg) must be less than sprung mass ({self.m_s} kg)."
            )
        return self


class SimulateRequest(BaseModel):
    params: QuarterCarParamsSchema
    profile: RoadProfileSchema


class HalfCarSimulateRequest(BaseModel):
    params: HalfCarParamsSchema
    profile: RoadProfileSchema


class QuarterCarResultSchema(BaseModel):
    # Modal
    omega_n_s: float
    omega_n_u: float
    f_n_s: float
    f_n_u: float
    zeta_s: Optional[float] = None  # None = overdamped / real poles
    zeta_u: Optional[float] = None
    c_crit_s: float
    c_crit_u: float
    k_w: float

    # Frequency domain
    freq_hz: List[float]
    transmissibility_body: List[float]
    transmissibility_wheel: List[float]
    bode_magnitude_db: List[float]
    bode_phase_deg: List[float]
    peak_transmissibility: float
    freq_at_peak_tx: float

    # Time domain
    time: List[float]
    z_s: List[float]
    z_u: List[float]
    z_r: List[float]
    dz_s: List[float]
    dz_u: List[float]
    ddz_s: List[float]
    susp_travel: List[float]
    tire_defl: List[float]
    tire_load_var: List[float]

    # Metrics
    rms_body_accel: float
    rms_body_accel_wk: float = 0.0  # ISO 2631-1 Wk frequency-weighted RMS [m/s²]
    rms_susp_travel: float
    rms_tire_load: float
    peak_susp_travel: float
    comfort_rating: str = ""

    # Integrity
    params_hash: str = ""  # SHA-256 of input params — used to verify result-param binding

    # PSD
    psd_freqs: List[float] = []
    psd_values: List[float] = []

    # Optional dictionary for additional arbitrary metrics
    metrics: Dict[str, Any] = {}


class OptimizeRequest(BaseModel):
    params: QuarterCarParamsSchema
    profile: RoadProfileSchema
    objective_type: str = "Balanced"
    max_travel: float = 0.05


class OptimizationResponse(BaseModel):
    optimal_ks: float
    optimal_c: float
    success: bool


class QuarterCarKPIs(BaseModel):
    """Lightweight subset of QuarterCarResult used purely for analytics.

    rms_body_accel_wk is Optional because the Wk-weighted acceleration is a
    different number from rms_body_accel (unweighted) and a caller may not have
    it. When it is absent the report says which rules it could not check rather
    than scoring a zero in its place; see analytics/race_engineer.py.
    """
    f_n_s: float
    f_n_u: float
    zeta_s: Optional[float] = None
    rms_body_accel: float
    rms_body_accel_wk: Optional[float] = None
    peak_susp_travel: float
    peak_transmissibility: float
    freq_at_peak_tx: float
    metrics: Dict[str, Any] = {}


class RaceEngineerRequest(BaseModel):
    kpis: QuarterCarKPIs


class RecommendationSchema(BaseModel):
    category: str
    diagnosis: str
    finding: str
    action: str
    severity: str
    confidence: float


def _evaluation_complete(complete: bool, not_evaluated: List[str]) -> bool:
    """A response that names something it could not evaluate is not complete.

    The word is `complete`, the flag /telemetry/sessions already carries
    (routes/telemetry_routes.py: `"complete": unavailable is None`), so a client
    that reads one of them does not need a second vocabulary for the other. It
    defaults to True for a response that evaluated everything and is forced
    False whenever not_evaluated is non-empty, so the boolean and the list can
    never tell a caller different things.
    """
    return complete and not not_evaluated


class RaceEngineerResponse(BaseModel):
    critical_flags: bool
    recommendations: List[RecommendationSchema]
    # Rules the report could not evaluate because an input was not supplied.
    # Empty means every rule in the report ran. A caller must not have to read a
    # shorter recommendation list as a clean bill of health.
    not_evaluated: List[str] = Field(default_factory=list)
    # False when not_evaluated is non-empty. A client that only wants to know
    # whether the answer is whole can read this and nothing else.
    complete: bool = True

    @model_validator(mode="after")
    def _complete_matches_the_list(self) -> "RaceEngineerResponse":
        self.complete = _evaluation_complete(self.complete, self.not_evaluated)
        return self


class VerdictRequest(BaseModel):
    kpis: QuarterCarKPIs
    optimizer_output: OptimizationResponse
    params: Optional[QuarterCarParamsSchema] = None


class VerdictResponse(BaseModel):
    status: str
    headline: str
    message: str
    action: str
    score: int
    score_label: str
    # Rules the verdict could not apply because an input was not supplied. Empty
    # means every rule in the score ran.
    not_evaluated: List[str] = Field(default_factory=list)
    # False when not_evaluated is non-empty; see RaceEngineerResponse.complete.
    complete: bool = True

    @model_validator(mode="after")
    def _complete_matches_the_list(self) -> "VerdictResponse":
        self.complete = _evaluation_complete(self.complete, self.not_evaluated)
        return self


class HalfCarResultSchema(BaseModel):
    f_n_heave: float
    f_n_pitch: float
    f_n_uf: float
    f_n_ur: float

    time: List[float]
    z_s: List[float]
    theta: List[float]
    z_uf: List[float]
    z_ur: List[float]
    z_rf: List[float]
    z_rr: List[float]
    dz_s: List[float]
    dtheta: List[float]
    ddz_s: List[float]
    ddtheta: List[float]
    susp_travel_f: List[float]
    susp_travel_r: List[float]
    tire_load_f: List[float]
    tire_load_r: List[float]

    rms_heave_accel: float
    rms_pitch_accel: float
    rms_susp_travel_f: float
    rms_susp_travel_r: float
    rms_tire_load_f: float
    rms_tire_load_r: float
    tire_liftoff_detected: Optional[bool] = False


class FullCarParamsSchema(BaseModel):
    model_config = {"allow_inf_nan": False}
    m_s: float = Field(default=1200.0, gt=50.0, le=50000.0)
    I_x: float = Field(default=400.0, gt=10.0, le=100000.0)
    I_y: float = Field(default=1800.0, gt=10.0, le=200000.0)
    m_uf: float = Field(default=40.0, gt=1.0, le=1000.0)
    m_ur: float = Field(default=40.0, gt=1.0, le=1000.0)
    k_sf: float = Field(default=30_000.0, gt=100.0, le=2000000.0)
    k_sr: float = Field(default=35_000.0, gt=100.0, le=2000000.0)
    c_f: float = Field(default=2_500.0, ge=0.0, le=200000.0)
    c_r: float = Field(default=3_000.0, ge=0.0, le=200000.0)
    k_arb_f: float = Field(
        default=20_000.0, ge=0.0, le=1000000.0,
        description="Front anti-roll bar rate at the wheel [N/m]. Converted to the "
                    "wheel-to-wheel differential rate where FullCarParams consumes it.",
    )
    k_arb_r: float = Field(
        default=10_000.0, ge=0.0, le=1000000.0,
        description="Rear anti-roll bar rate at the wheel [N/m]. Converted to the "
                    "wheel-to-wheel differential rate where FullCarParams consumes it.",
    )
    k_tf: float = Field(default=250_000.0, gt=1000.0, le=10000000.0)
    k_tr: float = Field(default=250_000.0, gt=1000.0, le=10000000.0)
    L: float = Field(default=2.6, gt=0.5, le=20.0)
    a: float = Field(default=1.2, gt=0.1, le=10.0)
    b: float = Field(default=1.4, gt=0.1, le=10.0)
    tw_f: float = Field(default=1.6, gt=0.5, le=5.0)
    tw_r: float = Field(default=1.6, gt=0.5, le=5.0)
    speed_mps: float = Field(default=20.0, ge=0.0, le=150.0)
    c_tf: float = Field(default=0.0, ge=0.0, le=50000.0)
    c_tr: float = Field(default=0.0, ge=0.0, le=50000.0)
    # Wave 11: a default run must be symmetric. 1.0 = right road equals left road.
    road_asymmetry: float = Field(default=1.0, ge=0.0, le=1.0, description="Fraction of left-side amplitude applied to right side")
    MR_f: float = Field(default=0.85, gt=0.1, le=1.5)
    MR_r: float = Field(default=0.85, gt=0.1, le=1.5)
    cg_height_mm: float = Field(default=350.0, gt=50.0, le=2000.0, description="CG height [mm]")
    brake_bias_front: float = Field(default=0.60, ge=0.0, le=1.0, description="Front brake bias fraction")
    drive_bias_rear: float = Field(default=1.00, ge=0.0, le=1.0, description="Rear drive bias fraction (1.0 = full RWD)")
    lateral_accel_g: float = Field(default=0.0, ge=-5.0, le=5.0, description="Cornering lateral acceleration [g]")
    model_config = ConfigDict(allow_inf_nan=False)
    damper_curve_v_f: Optional[List[float]] = Field(default=None, max_length=1000)
    damper_curve_f_f: Optional[List[float]] = Field(default=None, max_length=1000)
    damper_curve_v_r: Optional[List[float]] = Field(default=None, max_length=1000)
    damper_curve_f_r: Optional[List[float]] = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def mass_ratio_check(self) -> "FullCarParamsSchema":
        if (self.m_uf + self.m_ur) >= self.m_s:
            raise ValueError(
                f"Total unsprung mass ({self.m_uf + self.m_ur} kg) must be less than sprung mass ({self.m_s} kg)."
            )
        return self


class FullCarResultSchema(BaseModel):
    f_n_heave: float
    f_n_pitch: float
    f_n_roll: float
    f_n_uf: float
    f_n_ur: float
    eigenmodes: Optional[List[Dict[str, Any]]] = None

    # Run honesty (Wave 5A-2): CONVERGED or DIVERGED_NUMERICAL_INSTABILITY;
    # symmetric_input=True marks runs whose road profile cannot excite roll.
    status: str = "CONVERGED"
    symmetric_input: bool = False

    time: List[float]

    # Body States
    z_s: List[float]
    theta: List[float]
    phi: List[float]

    # Unsprung States (FL, FR, RL, RR)
    z_ufl: List[float]
    z_ufr: List[float]
    z_url: List[float]
    z_urr: List[float]

    # Road Inputs
    z_rfl: List[float]
    z_rfr: List[float]
    z_rrl: List[float]
    z_rrr: List[float]

    # Body Velocities/Accelerations
    dz_s: List[float]
    dtheta: List[float]
    dphi: List[float]
    ddz_s: List[float]
    ddtheta: List[float]
    ddphi: List[float]

    # Metrics
    rms_heave_accel: float
    rms_pitch_accel: float
    rms_roll_accel: float

    # Advanced KPIs
    lateral_load_transfer_f: List[float]
    lateral_load_transfer_r: List[float]
    roll_stiffness_dist: float
    rms_tire_load_fl: float
    rms_tire_load_fr: float
    rms_tire_load_rl: float
    rms_tire_load_rr: float

    # PSD
    psd_freqs: List[float] = []
    psd_values: List[float] = []

    # Diagnostics & Contact States
    contact_states_fl: Optional[List[str]] = None
    contact_states_fr: Optional[List[str]] = None
    contact_states_rl: Optional[List[str]] = None
    contact_states_rr: Optional[List[str]] = None
    minimum_Fz: Optional[float] = None
    tire_liftoff_detected: Optional[bool] = False
    diagnostics: Optional[Dict[str, Any]] = None
    provenance: Optional[Dict[str, Any]] = None


class FullCarSimulateRequest(BaseModel):
    params: FullCarParamsSchema
    profile: RoadProfileSchema


class TireCoeffsSchema(BaseModel):
    """Pacejka MF 5.2 tire coefficient schema.

    All fields have defaults matching the TireCoeffs dataclass for
    backward compatibility.  New MF 5.2 coefficients use sensible defaults
    that recover the simplified model behaviour when not explicitly set.
    """
    # Nominal load
    Fz0: float = 4000.0

    # Lateral pure slip
    pCy1: float = 1.30
    pDy1: float = 1.05
    pDy2: float = -0.10
    pDy3: float = 0.0
    pEy1: float = -0.50
    pEy2: float = -0.10
    pEy3: float = 0.0
    pEy4: float = 0.0
    pKy1: float = 15.0
    pKy2: float = 2.0
    pKy3: float = 0.0
    pHy1: float = 0.0
    pHy2: float = 0.0
    pHy3: float = 0.0
    pVy1: float = 0.0
    pVy2: float = 0.0
    pVy3: float = 0.0
    pVy4: float = 0.0

    # Longitudinal pure slip
    pCx1: float = 1.60
    pDx1: float = 1.10
    pDx2: float = -0.10
    pDx3: float = 0.0
    pEx1: float = 0.30
    pEx2: float = 0.0
    pEx3: float = 0.0
    pEx4: float = 0.0
    pKx1: float = 22.0
    pKx2: float = 0.4
    pKx3: float = 0.4
    pHx1: float = 0.0
    pHx2: float = 0.0
    pVx1: float = 0.0
    pVx2: float = 0.0

    # Combined slip (Similarity Method)
    rBx1: float = 10.0
    rBx2: float = 8.0
    rCx1: float = 1.0
    rBy1: float = 10.0
    rBy2: float = 8.0
    rCy1: float = 1.0
    rHx1: float = 0.0
    rHy1: float = 0.0

class HandlingParamsSchema(BaseModel):
    m: float = Field(default=1200.0, gt=50.0, le=50000.0, description="Vehicle mass [kg]")
    # Unsprung mass is a property of the axles and it is PER AXLE here: m_uf is both front corners
    # together, not one corner. The full-car model carries the same names per corner, so a figure
    # moved between the two without conversion describes a different car. Omitted, the route uses its
    # stated default and names it in the response.
    m_uf: float = Field(default=100.0, gt=0.0, le=2000.0, description="Front unsprung mass per AXLE, both front corners together [kg]")
    m_ur: float = Field(default=100.0, gt=0.0, le=2000.0, description="Rear unsprung mass per AXLE, both rear corners together [kg]")
    I_z: float = Field(default=2000.0, gt=100.0, le=100000.0, description="Yaw moment of inertia [kg·m²]")
    h_cg: float = Field(default=0.4, gt=0.05, le=5.0, description="CG height [m]")
    roll_dist: float = Field(default=0.55, ge=0.0, le=1.0, description="Front roll stiffness fraction")
    # Chassis stiffness, damper and aero terms the handling model uses. They are listed here so a
    # caller-supplied setup reaches the worker instead of being dropped by the schema: this model
    # ignores unknown fields, so anything missing here silently ran the job on the defaults.
    K_wheel_f: float = Field(default=30000.0, gt=0.0, validation_alias=AliasChoices("K_wheel_f", "K_spring_f"), description="Front spring rate at the wheel [N/m]")
    K_wheel_r: float = Field(default=30000.0, gt=0.0, validation_alias=AliasChoices("K_wheel_r", "K_spring_r"), description="Rear spring rate at the wheel [N/m]")
    # A caller that holds the rate at the spring seat says so here, with the motion ratio it
    # belongs to, and the model converts through HandlingParams.from_seat_rate. No fallback: a
    # seat rate without its motion ratio is rejected rather than guessed.
    spring_seat_rate_f: Optional[float] = Field(default=None, gt=0.0, description="Front spring rate at the seat [N/m]")
    spring_seat_rate_r: Optional[float] = Field(default=None, gt=0.0, description="Rear spring rate at the seat [N/m]")
    MR_f: Optional[float] = Field(default=None, gt=0.0, description="Front motion ratio, damper travel / wheel travel")
    MR_r: Optional[float] = Field(default=None, gt=0.0, description="Rear motion ratio, damper travel / wheel travel")
    K_arb_f: float = Field(default=20000.0, ge=0.0, description="Front anti-roll bar roll stiffness [Nm/rad]")
    K_arb_r: float = Field(default=10000.0, ge=0.0, description="Rear anti-roll bar roll stiffness [Nm/rad]")
    C_damper_f: float = Field(default=3000.0, gt=0.0, description="Front damper rate at the wheel [N*s/m]")
    C_damper_r: float = Field(default=3000.0, gt=0.0, description="Rear damper rate at the wheel [N*s/m]")
    tw_f: float = Field(default=1.6, gt=0.1, description="Front track width [m]")
    tw_r: float = Field(default=1.6, gt=0.1, description="Rear track width [m]")
    C_l: float = Field(default=0.1, description="Lift coefficient [-]")
    C_d: float = Field(default=0.3, description="Drag coefficient [-]")
    frontal_area: float = Field(default=2.2, gt=0.0, description="Frontal area [m^2]")
    tire_coeffs: Optional[TireCoeffsSchema] = None

class TelemetryDataSchema(BaseModel):
    time: List[float] = Field(..., max_length=100_000, description="Timestamp array [s] — max 100,000 entries")
    speed: List[float] = Field(..., max_length=100_000, description="Speed array [m/s] — max 100,000 entries")
    lat_g: List[float] = Field(..., max_length=100_000, description="Lateral accel array [g] — max 100,000 entries")
    long_g: List[float] = Field(..., max_length=100_000, description="Longitudinal accel array [g] — max 100,000 entries")
    yaw_rate: List[float] = Field(..., max_length=100_000, description="Yaw rate array [rad/s] — max 100,000 entries")


class HandlingRequest(BaseModel):
    params: HandlingParamsSchema
    maneuver_type: str = "Step Steer (J-Turn)"
    v_init_kph: float = 100.0


class HandlingResultSchema(BaseModel):
    time: List[float]
    v_x: List[float]
    v_y: List[float]
    yaw_rate: List[float]
    X: List[float]
    Y: List[float]
    Psi: List[float]
    a_x: List[float]
    a_y: List[float]
    slip_angle: List[float]


class ActiveParamsSchema(BaseModel):
    m_s: float = Field(default=300.0, gt=10.0, le=5000.0)
    m_u: float = Field(default=35.0, gt=1.0, le=500.0)
    k_s: float = Field(default=25000.0, gt=100.0, le=500000.0)
    k_t: float = Field(default=200000.0, gt=10000.0, le=1000000.0)
    MR: float = Field(default=0.85, gt=0.1, le=1.5)
    c_sky: float = Field(default=4000.0, ge=0.0, le=50000.0)
    c_min: float = Field(default=500.0, ge=0.0, le=50000.0)

    @model_validator(mode="after")
    def mass_ratio_check(self) -> "ActiveParamsSchema":
        if self.m_u >= self.m_s:
            raise ValueError(
                f"Unsprung mass ({self.m_u} kg) must be less than sprung mass ({self.m_s} kg)."
            )
        return self


class ActiveRequest(BaseModel):
    params: ActiveParamsSchema
    bump_height: float = 0.05


class ActiveResultSchema(BaseModel):
    time: List[float]
    active_ddz_s: List[float]
    active_susp_travel: List[float]
    active_rms_accel: float
    passive_ddz_s: List[float]
    passive_susp_travel: List[float]
    passive_rms_accel: float


class SweepRequest(BaseModel):
    var_x: Literal["Spring Rate (ks)", "Damping (c)", "Tire Stiffness (kt)"]
    var_y: Literal["Spring Rate (ks)", "Damping (c)", "Tire Stiffness (kt)"]
    objective: str
    grid_res: int = Field(default=20, ge=2, le=25, description="Grid resolution per axis (max 25, yielding up to 625 evaluations to fit within serverless timeout)")


class SweepResultSchema(BaseModel):
    X: List[List[float]]
    Y: List[List[float]]
    Z: List[List[float]]
    min_x: float
    min_y: float
    min_z: float
    # Sprung ride frequency of the winning cell, from compute_modal_properties.
    # Optional because a backend deployed before this field existed does not send it.
    min_f_n_hz: Optional[float] = None

class MonteCarloRequest(BaseModel):
    params: QuarterCarParamsSchema
    profile: RoadProfileSchema
    iterations: int = Field(500, le=1000)
    tolerance_pct: float = Field(5.0, le=20.0)

class MonteCarloResultSchema(BaseModel):
    iterations: int
    tolerance_pct: float
    mean_rms_body_accel_wk: float
    std_rms_body_accel_wk: float
    p95_rms_body_accel_wk: float
    mean_rms_tire_load: float
    std_rms_tire_load: float

class JobResponse(BaseModel):
    job_id: str
    status: str
    result: Optional[dict[str, Any]] = None
    error: Optional[str] = None
