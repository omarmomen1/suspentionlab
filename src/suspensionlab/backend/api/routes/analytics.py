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

@router.post("/analyze/verdict", response_model=VerdictResponse)
async def analyze_verdict(payload: VerdictRequest):
    """Generate setup verdict from simulation KPIs + optimizer output.

    A run past critical damping has no sprung damping ratio to judge: the solver
    answers zeta_s = None, because that mode's poles are real and there is no ratio
    to read. decision_engine's damping rule compares the ratio to its 0.25 and 0.65
    guidelines, so the case cannot be scored at all, and a score invented for it
    would be a fabricated number. The route answers the case here, in the words the
    quarter-car report and the history row already use, and reports no score.
    """
    try:
        # Answered before decision_engine is called. With no damping ratio there is
        # nothing for its thresholds to compare, and None reaches them as a TypeError
        # rather than a verdict.
        if payload.kpis.zeta_s is None:
            # zeta_s is Optional, so None is two different statements: the solver's own
            # answer for an overdamped mode (the field was sent as null), or a caller
            # who left it out. Only the first says anything about the car, and a verdict
            # must not assert a physical state the request never reported.
            if "zeta_s" in payload.kpis.model_fields_set:
                status = "OVERDAMPED"
                headline = "OVERDAMPED: DAMPING RATIO NOT IDENTIFIABLE"
                message = (
                    "The sprung-mass mode has real poles (no oscillation), so a damping "
                    "ratio is not defined for this run and the damping guidelines cannot be "
                    "applied. No confidence score is reported for a setup with no damping "
                    "ratio to judge."
                )
                action = (
                    "Reduce overall damping, especially compression, until the mode becomes "
                    "oscillatory (a damping ratio of about 0.4 to 0.6). The travel and "
                    "transmissibility figures are still measured and still apply."
                )
                not_evaluated = [
                    "Confidence was not computed: the run is overdamped, so the solver "
                    "reports no sprung damping ratio (zeta_s is null) and the damping sanity "
                    "penalty could not be applied."
                ]
            else:
                status = "NOT_EVALUATED"
                headline = "NOT EVALUATED: NO DAMPING RATIO WAS SUPPLIED"
                message = (
                    "The request carried no sprung damping ratio (zeta_s). This route does "
                    "not assume one, because a substituted value would be scored as a setup "
                    "nobody measured. No confidence score is reported without a damping ratio "
                    "to judge."
                )
                action = (
                    "Send the sprung damping ratio the quarter-car solver reported, or null "
                    "if that mode is overdamped, and the verdict can be scored."
                )
                not_evaluated = [
                    "Confidence was not computed: the request supplied no sprung damping ratio "
                    "(zeta_s was absent), so the damping sanity penalty could not be applied."
                ]
            return VerdictResponse(
                status=status,
                headline=headline,
                message=message,
                action=action,
                score=None,
                score_label="Not Computable",
                not_evaluated=not_evaluated,
                complete=False,
            )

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
    except Exception as e:
        logger.exception("analytics request failed: %s", e)
        raise HTTPException(status_code=400, detail="The request could not be processed. Check the submitted parameters and try again.")
