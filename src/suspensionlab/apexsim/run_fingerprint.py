"""What identifies one lap-engine run: the car, the track, the tyres, the kinematics and the solver.

The vehicle manifest's own fingerprint answers "is this the same car". It does not answer "is this
the same run": the same car on Spa and on Monza is two different runs, and so is the same car and
track under two solver settings or two versions of this engine. A stored result, a golden record or
a comparison needs the second question answered, so this module builds one SHA-256 over all of the
inputs that can change a lap.

Everything that goes into the payload is a value the solver actually reads: the manifest
fingerprint, the track's geometry arrays and length, both tyre models' coefficients and provenance,
the rack hardpoints and their provenance, the solver configuration, the package version, the solver
revision and (where the source is readable) a digest of the engine's own source files. Nothing is
inferred from a label, so relabelling a quantity without changing it cannot pass for a new run, and
changing the physics cannot pass for the same one.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import fields
from pathlib import Path
from typing import Any, Dict, Mapping, Optional

import numpy as np

#: Bumped when the payload layout changes, so two different payload shapes can never collide.
FINGERPRINT_FORMAT = 1

#: Bumped when the physics in the solver changes. The source digest below catches a code change on
#: its own wherever the source is readable; this is the fallback that still changes the hash when it
#: is not, and it is the part a reviewer sees in a diff.
SOLVER_REVISION = 1

_SOURCE_DIGEST: Optional[str] = None
_SOURCE_READ = False


def _number(value: Any) -> str:
    """A float as an exact decimal string, so the payload never depends on repr() defaults."""
    return repr(float(value))


def _tag(value: Any) -> str:
    """A provenance enum as its value, a plain string as itself."""
    return str(getattr(value, "value", value))


def _arrays_sha256(*arrays: Any) -> str:
    digest = hashlib.sha256()
    for array in arrays:
        digest.update(np.ascontiguousarray(np.asarray(array, dtype=np.float64)).tobytes())
    return digest.hexdigest()


def track_payload(track: Any) -> Dict[str, Any]:
    """The track as the solver sees it: identity, declared length and the geometry arrays."""
    return {
        "name": str(track.name),
        "provenance": _tag(track.provenance),
        "source_ref": str(track.source_ref),
        "survey_status": str(getattr(track, "survey_status", "")),
        "closed": bool(track.closed),
        "node_count": int(track.node_count),
        "length_m": _number(track.length_m),
        "ds_m": _number(track.ds),
        "geometry_sha256": _arrays_sha256(
            track.x, track.y, track.z, track.s, track.kappa_horiz, track.kappa_vert, track.banking
        ),
    }


def tire_payload(tire: Any) -> Dict[str, Any]:
    """The tyre model as the solver sees it: the coefficients it evaluates, not only its name."""
    return {
        "tire_id": str(tire.tire_id),
        "label": str(getattr(tire, "label", "")),
        "version": str(getattr(tire, "version", "")),
        "provenance": _tag(tire.provenance),
        "source_ref": str(tire.source_ref),
        "coefficients": {key: _number(value) for key, value in sorted(tire.coefficients.items())},
        "assumed_coefficients": list(getattr(tire, "assumed_coefficients", ())),
        "assumptions": list(getattr(tire, "assumptions", ())),
    }


def _hardpoints(corner: Any) -> Dict[str, Any]:
    return {
        item.name: [
            _number(getattr(corner, item.name).x),
            _number(getattr(corner, item.name).y),
            _number(getattr(corner, item.name).z),
        ]
        for item in fields(corner)
    }


def kinematics_payload(rack: Any) -> Dict[str, Any]:
    """The rack sweep as the solver sees it: hardpoints, axle dimensions and where they came from."""
    return {
        "label": str(rack.label),
        "wheelbase_m": _number(rack.wheelbase_m),
        "track_width_m": _number(rack.track_width_m),
        "camber_static_rad": _number(rack.camber_static_rad),
        "bumpstop_travel_m": _number(rack.bumpstop_travel_m),
        "bumpstop_clearance_static_m": _number(rack.bumpstop_clearance_static_m),
        "provenance": _tag(rack.provenance),
        "source_ref": str(rack.source_ref),
        "hardpoints": _hardpoints(rack.right),
    }


def config_payload(config: Any) -> Dict[str, Any]:
    """Every solver control, so two settings that produce different laps cannot share a hash."""
    payload: Dict[str, Any] = {}
    for item in fields(config):
        value = getattr(config, item.name)
        if isinstance(value, bool):
            payload[item.name] = value
        elif isinstance(value, int):
            payload[item.name] = int(value)
        elif isinstance(value, float):
            payload[item.name] = _number(value)
        else:
            payload[item.name] = str(value)
    return payload


def _package_version() -> str:
    from suspensionlab import __version__

    return str(__version__)


def source_digest() -> Optional[str]:
    """SHA-256 over this package's own source files, or None when the source is not readable.

    Computed once per process. A deployment that ships bytecode only cannot answer this, and the
    caller reports that rather than hashing the same value for two different builds.
    """
    global _SOURCE_DIGEST, _SOURCE_READ
    if not _SOURCE_READ:
        _SOURCE_READ = True
        _SOURCE_DIGEST = _compute_source_digest()
    return _SOURCE_DIGEST


def _compute_source_digest() -> Optional[str]:
    package = Path(__file__).resolve().parent
    try:
        files = sorted(package.glob("*.py"))
        if not files:
            return None
        digest = hashlib.sha256()
        for path in files:
            digest.update(path.name.encode("utf-8"))
            digest.update(b"\0")
            digest.update(path.read_bytes())
            digest.update(b"\0")
        return digest.hexdigest()
    except OSError:
        return None


def engine_payload(config: Any) -> Dict[str, Any]:
    return {
        "version": _package_version(),
        "revision": SOLVER_REVISION,
        "source_sha256": source_digest(),
        "config": config_payload(config),
    }


def run_fingerprint_payload(
    manifest: Any,
    track: Any,
    tire_front: Any,
    tire_rear: Any,
    rack: Any,
    config: Any,
) -> Mapping[str, Any]:
    """The full input set of one run, as plain JSON-able data. Public so a caller can see the parts."""
    return {
        "format": FINGERPRINT_FORMAT,
        "manifest": manifest.run_hash(),
        "track": track_payload(track),
        "tire_front": tire_payload(tire_front),
        "tire_rear": tire_payload(tire_rear),
        "kinematics": kinematics_payload(rack),
        "engine": engine_payload(config),
    }


def run_fingerprint(
    manifest: Any,
    track: Any,
    tire_front: Any,
    tire_rear: Any,
    rack: Any,
    config: Any,
) -> str:
    """SHA-256 identifying one run. Two runs that differ in any input the solver reads differ here."""
    payload = run_fingerprint_payload(manifest, track, tire_front, tire_rear, rack, config)
    blob = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()
