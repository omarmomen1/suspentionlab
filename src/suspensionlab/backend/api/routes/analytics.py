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
    """Generate setup verdict from simulation KPIs + optimizer output."""
    try:
        result = _reconstruct_result(payload.kpis)
        
        params = None
        if payload.params is not None:
            params = QuarterCarParams(**payload.params.model_dump())
        
        optimizer_output = payload.optimizer_output.model_dump()
        
        verdict = generate_setup_verdict(result, optimizer_output, params)
        # Popped because it is not part of VerdictResponse: an overdamped setup has no damping ratio
        # for the verdict to judge, so the ratio rule did not run and the response has to say so
        # rather than leave a score that reads as if every rule had been applied.
        damping_ratio_defined = verdict.pop("damping_ratio_defined", True)
        # decision_engine's hardware-architecture rule needs both halves: the
        # modal separation f_n_u/f_n_s (supplied) and the unsprung-to-sprung mass
        # ratio (only knowable from params). With params absent the mass-ratio
        # half cannot run, and the score silently reflects a different setup.
        not_evaluated = []
        if not damping_ratio_defined:
            not_evaluated.append(
                "The damping-ratio check (target 0.35-0.45) was not applied: the setup is "
                "overdamped, so no damping ratio is defined for it and none was computed."
            )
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
