"""Fingerprint calibration harness.

A synthetic ground truth for the parameter identification behind Fingerprint:
a quarter car whose parameters are known, a session generator that records what
a real test day records, a reference identifier, and the two studies that decide
whether its intervals are honest.

This package is an instrument, not the product. It answers one question: given a
session like this and a method like this, how often does the reported interval
contain the truth, and how often does it stay tight around a wrong number?
"""

from suspensionlab.calibration.fingerprint.estimate import (
    BOUNDS,
    DEFAULT_START,
    STATUS_FAILED,
    STATUS_OK,
    CannotSee,
    IdentificationResult,
    Identifiability,
    STRUCTURAL_LIMITS,
    cannot_see,
    identify,
    structural_identifiability,
)
from suspensionlab.calibration.fingerprint.model import (
    CHANNELS,
    PARAMETERS,
    UNITS,
    QuarterCarTruth,
    TruthModel,
    response_spectrum,
    simulate,
    simulate_linear,
)
from suspensionlab.calibration.fingerprint.session import (
    Manoeuvre,
    Run,
    SensorModel,
    Session,
    generate_session,
)
from suspensionlab.calibration.fingerprint.studies import (
    HARNESS_LIMITS,
    MISSPECIFICATIONS,
    StudyConfig,
    coverage_study,
    falsification_study,
    wilson_interval,
)

__all__ = [
    "BOUNDS",
    "CHANNELS",
    "DEFAULT_START",
    "HARNESS_LIMITS",
    "MISSPECIFICATIONS",
    "PARAMETERS",
    "STATUS_FAILED",
    "STATUS_OK",
    "STRUCTURAL_LIMITS",
    "UNITS",
    "CannotSee",
    "IdentificationResult",
    "Identifiability",
    "Manoeuvre",
    "QuarterCarTruth",
    "Run",
    "SensorModel",
    "Session",
    "StudyConfig",
    "TruthModel",
    "cannot_see",
    "coverage_study",
    "falsification_study",
    "generate_session",
    "identify",
    "response_spectrum",
    "simulate",
    "simulate_linear",
    "structural_identifiability",
    "wilson_interval",
]
