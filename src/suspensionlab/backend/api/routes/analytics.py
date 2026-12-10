import logging
logger = logging.getLogger(__name__)
from fastapi import APIRouter, HTTPException
from suspensionlab.shared.models import RaceEngineerRequest, VerdictRequest, QuarterCarKPIs, RaceEngineerResponse, VerdictResponse, RecommendationSchema
from suspensionlab.physics.quarter_car import QuarterCarParams, QuarterCarResult
from suspensionlab.analytics.race_engineer import generate_race_engineer_report, unevaluated_rules
from suspensionlab.physics.decision_engine import generate_setup_verdict

router = APIRouter()

def _reconstruct_result(kpis: QuarterCarKPIs) -> QuarterCarResult:
    """Reconstruct a minimal QuarterCarResult for analytics from KPIs.

    Every field the body does not carry lands on its dataclass default, which is
    0.0 for numbers and an empty array for the series. That is why the two
    routes below disclose the rules they could not evaluate instead of letting a
    default pass for a measurement: rms_body_accel_wk is dropped when absent so
    the report is told it is missing, while zeta_s = None is passed through
    untouched because None is the solver's own answer for an overdamped run.
    """
    dump = kpis.model_dump()
    if "metrics" in dump:
        del dump["metrics"]
    if dump.get("rms_body_accel_wk") is None:
        del dump["rms_body_accel_wk"]
    return QuarterCarResult(**dump)

@router.post("/analyze/report", response_model=RaceEngineerResponse)
async def analyze_report(payload: RaceEngineerRequest):
    """Generate race engineer diagnostics from simulation KPIs."""
    try:
        result = _reconstruct_result(payload.kpis)
        report = generate_race_engineer_report(result)
        
        recs = [
            RecommendationSchema(
                category=r.category,
                diagnosis=r.diagnosis,
                finding=r.finding,
                action=r.action,
                severity=r.severity.value,
                confidence=round(r.confidence, 2)
            )
            for r in report.recommendations
        ]
        # A report that could not check a rule must say so, or a shorter list of
        # findings reads as a clean bill.
        not_evaluated = unevaluated_rules(
            weighted_rms_supplied="rms_body_accel_wk" in payload.kpis.model_fields_set
            and payload.kpis.rms_body_accel_wk is not None
        )
        return RaceEngineerResponse(
            critical_flags=report.has_critical,
            recommendations=recs,
            not_evaluated=not_evaluated,
            complete=not not_evaluated,
        )
    except Exception as e:
        logger.exception("analytics request failed: %s", e)
        raise HTTPException(status_code=400, detail="The request could not be processed. Check the submitted parameters and try again.")

# The only honest thing this layer can say about an exception it did not expect: the failure is
# ours. It deliberately does not mention the caller's parameters, damping, or any cause.
VERDICT_INTERNAL_FAILURE = (
    "The verdict could not be computed: an unexpected failure occurred inside our service. "
    "This is not a rejection of your request, and it says nothing about the parameters you sent. "
    "The request id above identifies this failure in our logs."
)

# A verdict needs a sprung damping ratio. The quarter-car solver returns zeta_s = None when the
# eigenvalue problem has no conjugate pair, and its modal routine calls that mode
# "OVERDAMPED_OR_UNIDENTIFIED": past critical damping there is no decaying oscillation to measure a
# ratio from. Measured at 1.9x critical damping, that answer reached decision_engine, crashed on a
# None comparison, and left as HTTP 400 "Check the submitted parameters and try again." - our
# failure blamed on the driver. Substituting 0.0 for it is worse: the same setup came back as
# "dropping damping dangerously low (zeta = 0.00)" with the action "Increase rebound damping".
# So the route refuses instead, and says which of the two cases it is holding.
VERDICT_OVERDAMPED_REFUSAL = (
    "The verdict cannot be evaluated for this setup. The quarter-car solver identified no sprung "
    "modal damping ratio, which is what it reports when that mode is overdamped: past critical "
    "damping the body does not oscillate, so there is no ratio to read. An overdamped setup is not "
    "underdamped, and this route will not score it as if it were. Read the quarter-car modal output "
    "for the setup, or supply a damping ratio the solver could identify."
)
VERDICT_ZETA_MISSING_REFUSAL = (
    "The verdict cannot be evaluated: the request carried no sprung modal damping ratio (zeta_s). "
    "This route does not assume one, because a substituted zero would be scored as an undamped "
    "setup. Supply the ratio the quarter-car solver reported, or its null if the mode is overdamped."
)

@router.post("/analyze/verdict", response_model=VerdictResponse)
async def analyze_verdict(payload: VerdictRequest):
    """Generate setup verdict from simulation KPIs + optimizer output.

    A body that cannot be parsed or that breaks a field rule is refused by the
    request models before this function runs, as a 422 naming the field. So an
    exception that reaches the handler below was not raised by the caller's
    body: it is a fault in this service. It used to leave as HTTP 400 "The
    request could not be processed. Check the submitted parameters and try
    again.", which told a customer their legal setup was to blame for our
    crash. It now leaves as a 500 that says the failure was ours, keeps the
    request id the error envelope already carries, and names no cause, because
    none has been established here.

    A missing or unidentifiable sprung damping ratio is refused here, before
    decision_engine is called, because that answer is the solver's verdict on
    an overdamped mode and not a number to substitute or score.
    """
    try:
        # Refuse before decision_engine sees it: a None ratio is the solver's answer for an
        # overdamped mode, not a missing number, and it must not be scored or substituted.
        if payload.kpis.zeta_s is None:
            if "zeta_s" in payload.kpis.model_fields_set:
                raise HTTPException(status_code=422, detail=VERDICT_OVERDAMPED_REFUSAL)
            raise HTTPException(status_code=422, detail=VERDICT_ZETA_MISSING_REFUSAL)

        result = _reconstruct_result(payload.kpis)
        
        params = None
        if payload.params is not None:
            params = QuarterCarParams(**payload.params.model_dump())
        
        optimizer_output = payload.optimizer_output.model_dump()
        
        verdict = generate_setup_verdict(result, optimizer_output, params)
        # decision_engine's hardware-architecture rule needs both halves: the
        # modal separation f_n_u/f_n_s (supplied) and the unsprung-to-sprung mass
        # ratio (only knowable from params). With params absent the mass-ratio
        # half cannot run, and the score silently reflects a different setup.
        not_evaluated = []
        if params is None:
            not_evaluated.append(
                "Hardware architecture was only partly evaluated: params was not "
                "supplied, so the unsprung-to-sprung mass ratio (m_u/m_s) could not "
                "be checked and its penalty was not applied. The modal separation "
                "check (f_n_u/f_n_s) was applied."
            )
        return VerdictResponse(**verdict, not_evaluated=not_evaluated, complete=not not_evaluated)
    except HTTPException:
        # A refusal raised inside the block keeps its own status and sentence.
        raise
    except Exception as e:
        logger.exception("verdict computation failed: %s", e)
        raise HTTPException(status_code=500, detail=VERDICT_INTERNAL_FAILURE) from e
