"""Read TYDEX 1.3 ASCII files as written by the KIT inner-drum tyre bench.

The format is a fixed section layout with whitespace-separated numbers:

    **HEADER        RELEASE / MEASID / SUPPLIER / DATE
    **COMMENTS      free text, ignored
    **CONSTANTS     NAME  description  [unit]  value
    **MEASURCHANNELS  NAME  description  unit  scale     (a leading "!" marks a comment line)
    **MEASURDATA    one row per sample, one column per declared channel, in order

Values in MEASURDATA are raw integers scaled by the channel's scale factor, so a
channel with scale 0.01 and a raw value of -800 is -8.0 in the channel's unit.
Channels are read positionally; a row whose width does not match the declared
channel count is an error rather than something to pad or truncate.

Two things in these particular files cannot be taken at face value, and both are
handled here explicitly instead of being guessed:

* ``TRAJVELW`` is labelled m/s everywhere, but in the LONG and COMB files it holds
  the same value in km/h. ``reconcile_trajvelw`` compares it against wheel speed
  times rolling radius and either returns m/s or converts from km/h; anything else
  raises.
* The camber code in a filename (``-1G``, ``0G``, ``1G``) is a bench setting, not a
  camber angle: the ``-1G`` file measures about -9.9 deg and the ``1G`` file about
  +10.3 deg. Read ``INCLANGL`` and never the filename.

Anything the reader cannot reconcile raises :class:`TydexError` naming the file and
the reason. Nothing is repaired, defaulted or dropped silently.
"""

from __future__ import annotations

import pathlib
import re
from dataclasses import dataclass, field
from typing import Dict, List, Sequence, Tuple

#: Rolling radius stated in the dataset's own bench deck (641 mm overall diameter).
ROLLING_RADIUS_M = 0.3117

#: km/h per m/s, used only to recognise a TRAJVELW column written in km/h.
_KMH_PER_MS = 3.6

#: How far a reconciled TRAJVELW may sit from wheel speed times rolling radius. The
#: slip relation is exact to about 2 percent up to 20 percent slip and drifts to about
#: 7 percent at 50 percent slip on the inner drum, while the two candidate units differ
#: by a factor of 3.6, so 15 percent separates them without pretending the model is exact.
_RECONCILE_TOLERANCE = 0.15

_SECTIONS = ("**HEADER", "**COMMENTS", "**CONSTANTS", "**MEASURCHANNELS", "**MEASURDATA", "**END")
_FIELD_SPLIT = re.compile(r"\s{2,}")


class TydexError(ValueError):
    """A TYDEX file that cannot be read or reconciled without guessing."""


@dataclass(frozen=True)
class Channel:
    name: str
    description: str
    unit: str
    scale: float


@dataclass
class TydexFile:
    path: pathlib.Path
    release: str
    constants: Dict[str, str] = field(default_factory=dict)
    channels: List[Channel] = field(default_factory=list)
    rows: List[Tuple[float, ...]] = field(default_factory=list)

    def column(self, name: str) -> List[float]:
        """The named channel's values in its declared unit, scale applied."""
        names = [c.name for c in self.channels]
        try:
            index = names.index(name)
        except ValueError:
            raise TydexError(f"{self.path.name}: no channel {name!r}") from None
        scale = self.channels[index].scale
        return [row[index] * scale for row in self.rows]

    def constant(self, name: str) -> str:
        try:
            return self.constants[name]
        except KeyError:
            raise TydexError(f"{self.path.name}: no constant {name!r}") from None

    @property
    def system(self) -> str:
        """``H`` or ``W``: which axis system the channel names are written in.

        The filenames are identical between the two systems, so the answer comes from
        the directory the file sits in ("TDX H" or "TDX W"), not from its name.
        """
        for part in self.path.parts:
            upper = part.upper()
            if upper.startswith("TDX "):
                return upper.split()[1]
        raise TydexError(f"{self.path.name}: no TDX H or TDX W directory above the file")

    @property
    def manoeuvre(self) -> str:
        """``LONG``, ``SIDE`` or ``COMB``, from the measurement id in the header."""
        for key in ("LONG", "SIDE", "COMB"):
            if key in self.path.name.upper():
                return key
        raise TydexError(f"{self.path.name}: cannot tell LONG, SIDE or COMB from the name")


def _fields(line: str) -> List[str]:
    return [part.strip() for part in _FIELD_SPLIT.split(line.strip()) if part.strip()]


def _as_float(text: str, where: str) -> float:
    try:
        return float(text)
    except ValueError:
        raise TydexError(f"{where}: {text!r} is not a number") from None


def read(path: pathlib.Path | str) -> TydexFile:
    """Parse one TYDEX 1.3 file, or raise :class:`TydexError`."""
    path = pathlib.Path(path)
    text = path.read_text(encoding="utf-8", errors="strict")
    lines = text.replace("\r\n", "\n").split("\n")

    release: str | None = None
    constants: Dict[str, str] = {}
    channels: List[Channel] = []
    rows: List[Tuple[float, ...]] = []
    section: str | None = None

    for number, raw in enumerate(lines, start=1):
        line = raw.rstrip()
        if not line.strip():
            continue
        if line.startswith("**"):
            head = line.split()[0]
            if head not in _SECTIONS:
                raise TydexError(f"{path.name}:{number}: unknown section {head!r}")
            section = head
            continue
        if section is None:
            raise TydexError(f"{path.name}:{number}: content before any section header")
        if section in ("**COMMENTS",) or line.lstrip().startswith("!"):
            continue
        if section == "**HEADER":
            parts = _fields(line)
            if not parts:
                continue
            if parts[0] == "RELEASE":
                release = parts[-1]
            continue
        if section == "**CONSTANTS":
            parts = _fields(line)
            if len(parts) < 2:
                raise TydexError(f"{path.name}:{number}: constant line {line!r} has no value")
            constants[parts[0]] = parts[-1]
            continue
        if section == "**MEASURCHANNELS":
            parts = _fields(line)
            if len(parts) != 4:
                raise TydexError(
                    f"{path.name}:{number}: channel line {line!r} is not NAME / description / unit / scale"
                )
            channels.append(
                Channel(parts[0], parts[1], parts[2], _as_float(parts[3], f"{path.name}:{number}"))
            )
            continue
        # **MEASURDATA
        parts = line.split()
        if len(parts) != len(channels):
            raise TydexError(
                f"{path.name}:{number}: {len(parts)} values for {len(channels)} declared channels"
            )
        rows.append(tuple(_as_float(part, f"{path.name}:{number}") for part in parts))

    if release is None:
        raise TydexError(f"{path.name}: no RELEASE line")
    if release != "1.3":
        raise TydexError(f"{path.name}: RELEASE {release}, this reader is written against 1.3")
    if not channels:
        raise TydexError(f"{path.name}: no measurement channels")
    if not rows:
        raise TydexError(f"{path.name}: no measurement data")
    return TydexFile(path, release, constants, channels, rows)


def read_directory(root: pathlib.Path | str) -> List[TydexFile]:
    """Every ``.TDA`` / ``.TDB`` / ``.TDX`` file under ``root``, sorted by path."""
    root = pathlib.Path(root)
    paths = sorted(p for p in root.rglob("*") if p.suffix.upper() in (".TDA", ".TDB", ".TDX"))
    if not paths:
        raise TydexError(f"{root}: no TYDEX files")
    return [read(p) for p in paths]


def reconcile_trajvelw(tydex: TydexFile) -> Tuple[List[float], str]:
    """``TRAJVELW`` in m/s, and which unit the file actually wrote it in.

    The label says m/s in every file. In SIDE files it agrees with wheel speed times
    rolling radius; in LONG and COMB files it is that value in km/h. The test is
    made against the wheel speed the file itself carries, so no external assumption
    decides it. Returns ``(values_in_m_s, "m/s" | "km/h")``.
    """
    trajvel = tydex.column("TRAJVELW")
    wheel = tydex.column("WHROTSPD")
    slip = tydex.column("LONGSLIP")

    # The wheel runs at trajectory velocity plus slip, so the file's own wheel speed
    # and slip say what TRAJVELW has to be, in m/s, without assuming anything external.
    expected = [
        abs(w) * ROLLING_RADIUS_M / (1.0 + s / 100.0)
        for w, s in zip(wheel, slip)
        if abs(w) * ROLLING_RADIUS_M > 1.0 and abs(1.0 + s / 100.0) > 0.2
    ]
    if not expected:
        raise TydexError(f"{tydex.path.name}: wheel speed is zero everywhere, cannot reconcile TRAJVELW")
    worst = {}
    for unit, divisor in (("m/s", 1.0), ("km/h", _KMH_PER_MS)):
        worst[unit] = max(abs(v / divisor - e) / e for v, e in zip(trajvel, expected))
    if worst["m/s"] <= _RECONCILE_TOLERANCE:
        return trajvel, "m/s"
    if worst["km/h"] <= _RECONCILE_TOLERANCE:
        return [v / _KMH_PER_MS for v in trajvel], "km/h"
    raise TydexError(
        f"{tydex.path.name}: TRAJVELW is {worst['m/s']:.1%} off wheel speed times rolling radius "
        f"read as m/s and {worst['km/h']:.1%} off read as km/h, so neither unit reconciles"
    )


def inclination_deg(tydex: TydexFile) -> List[float]:
    """``INCLANGL`` in degrees. Use this for camber, never the filename code."""
    return tydex.column("INCLANGL")


def require_consistent_constant(files: Sequence[TydexFile], name: str) -> str:
    """The one value of a header constant across ``files``, or an error naming both sides."""
    seen: Dict[str, str] = {}
    for tydex in files:
        if name in tydex.constants:
            seen.setdefault(tydex.constants[name], tydex.path.name)
    if not seen:
        raise TydexError(f"no file carries the constant {name!r}")
    if len(seen) > 1:
        detail = "; ".join(f"{value!r} in {where}" for value, where in sorted(seen.items()))
        raise TydexError(f"{name} disagrees across files: {detail}")
    return next(iter(seen))
