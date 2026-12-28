"""Compare the three published copies of the 235/60 R16 PAC2002 coefficient set.

This is the check behind ``ref-pac2006-235-60r16`` in ``apexsim/tire_model.py`` and behind
``docs/validation/published-tyre-235-60r16.md``. It reads three copies of the same published
set and prints a key-by-key comparison, so the claim "these are published coefficients" can be
re-checked instead of taken on trust.

The three copies, all of the same 235/60 R16 91V road tire:

  adams      MSC/Hexagon, *Adams Tire User's Guide* 2023.2, "Example of PAC2002 Tire Property
             Files". The file is printed in TYDEX key names, which is what this repository's
             parser reads. Pass the guide's extracted text (``pdftotext`` on the PDF).
  jcmadsen   github.com/jcmadsen/PacTire_Matlab/blob/master/235_60_R16.tir, header "Tire:
             235/60R16 91V, 2.2bar (Pacejka, 2006)", an "Alex Dirr input file" in MATLAB-style
             ``p_Dy1`` names. This is the transcription the brief named.
  sysplorer  the ``PAC02_235_60R16`` record in the Sysplorer VehLib documentation
             (tongyuan.cc), a Modelica library shipping the same tire with fnomin 4850.

Nothing here fetches anything: the copies are inputs, because the sources are published
documents and a test must not depend on the network. ``--adams-text`` is the whole extracted
PDF text; the example file is located by its ``[MDI_HEADER]`` line.

Usage:
    pdftotext Adams_Tire_User_Guide.pdf /tmp/adams.txt
    python scripts/validation/published_tyre_sources.py \
        --adams-text /tmp/adams.txt --jcmadsen /tmp/235_60_R16.tir --sysplorer /tmp/vehlib.md

Exit code is 1 if any coefficient the model reads differs between the copies.
"""

from __future__ import annotations

import argparse
import pathlib
import re
import sys

#: The coefficients ApexSim's model reads, plus the geometry its moment model needs. Every
#: one of these is shipped in ``_PAC2006_235_60R16``, so every one of them is checked here.
MODEL_KEYS = """FNOMIN UNLOADED_RADIUS WIDTH ASPECT_RATIO RIM_RADIUS VERTICAL_STIFFNESS
PCY1 PDY1 PDY2 PDY3 PEY1 PEY2 PEY3 PEY4 PKY1 PKY2 PKY3 PHY1 PHY2 PHY3 PVY1 PVY2 PVY3 PVY4
PCX1 PDX1 PDX2 PDX3 PEX1 PEX2 PEX3 PEX4 PKX1 PKX2 PKX3 PHX1 PHX2 PVX1 PVX2
RBX1 RBX2 RCX1 REX1 REX2 RHX1 RBY1 RBY2 RBY3 RCY1 REY1 REY2 RHY1 RHY2
RVY1 RVY2 RVY3 RVY4 RVY5 RVY6""".split()

#: TYDEX name -> the Sysplorer record's own field name, where they differ.
_SYSPLORER_NAMES = {"UNLOADED_RADIUS": "R0", "LONGVL": "VREF"}


def parse_adams(path: pathlib.Path) -> dict:
    """The example PAC2002 property file printed in the Adams guide.

    ``pdftotext`` puts a key and its ``= value`` on separate lines, so a key line is held
    until the assignment that follows it. The example ends at ``[DYNAMIC_COEFFICIENTS]``.
    """
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    try:
        start = next(i for i, line in enumerate(lines) if line.strip() == "[MDI_HEADER]")
    except StopIteration:
        raise SystemExit(f"{path}: no [MDI_HEADER] line, is this the Adams guide's text?") from None

    numbers: dict = {}
    key = None
    for raw in lines[start:]:
        line = raw.strip()
        if not line:
            continue
        if line.startswith("[") and line.endswith("]"):
            if line == "[DYNAMIC_COEFFICIENTS]":
                break
            key = None
            continue
        if re.fullmatch(r"[A-Z][A-Z0-9_]*", line):
            key = line
            continue
        if line.startswith("=") and key:
            value = line[1:].split("$")[0].strip().strip("'")
            try:
                numbers[key] = float(value)
            except ValueError:
                pass
            key = None
            continue
        if not line.startswith(("!", "$")):
            key = None
    return numbers


def parse_jcmadsen(path: pathlib.Path) -> dict:
    """The MATLAB-style transcription, mapped onto TYDEX names."""
    raw = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.split("%")[0].strip()
        if "=" not in line:
            continue
        name, value = line.split("=", 1)
        try:
            raw[name.strip()] = float(value.strip())
        except ValueError:
            continue
    return _jcmadsen_to_tydex(raw)


def _jcmadsen_to_tydex(raw: dict) -> dict:
    out: dict = {}
    for name, value in raw.items():
        if name == "F_z0":
            out["FNOMIN"] = value
        elif name == "R_0":
            out["UNLOADED_RADIUS"] = value
        elif name == "V_0":
            out["LONGVL"] = value
        elif re.fullmatch(r"[pqrs]_[A-Za-z0-9]+", name):
            out[name[0].upper() + name[2:].upper()] = value
        elif name.startswith("lambda_"):
            body = name[len("lambda_") :]
            body = {
                "Fz0": "FZO",
                "mux": "MUX",
                "muy": "MUY",
                "muV": "MUV",
                "KxKap": "KX",
                "KyAlp": "KY",
                "KyGam": "KYG",
                "KzGam": "KZG",
                "xAlp": "XAL",
                "yKap": "YKA",
                "VyKap": "VYKA",
            }.get(body, body.upper())
            out["L" + body] = value
    return out


def parse_sysplorer(path: pathlib.Path) -> dict:
    """The VehLib record's parameter table (markdown rows: type | name | default | unit | ...)."""
    out: dict = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) < 3 or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", cells[1]):
            continue
        try:
            out[cells[1].upper()] = float(cells[2])
        except ValueError:
            continue
    return out


def compare(adams: dict, jcmadsen: dict, sysplorer: dict) -> list:
    """One row per model key: the three values and whether they agree."""
    rows = []
    for key in MODEL_KEYS:
        other = _SYSPLORER_NAMES.get(key, key)
        values = {"adams": adams.get(key), "jcmadsen": jcmadsen.get(key), "sysplorer": sysplorer.get(other)}
        present = {source: value for source, value in values.items() if value is not None}
        reference = present.get("adams", next(iter(present.values()), None))
        agree = all(abs(value - reference) <= 1e-9 * max(1.0, abs(reference)) for value in present.values())
        rows.append((key, values, agree))
    return rows


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--adams-text", required=True, type=pathlib.Path)
    parser.add_argument("--jcmadsen", required=True, type=pathlib.Path)
    parser.add_argument("--sysplorer", required=True, type=pathlib.Path)
    args = parser.parse_args(argv)

    rows = compare(
        parse_adams(args.adams_text),
        parse_jcmadsen(args.jcmadsen),
        parse_sysplorer(args.sysplorer),
    )
    print(f"{'key':<20}{'adams':>14}{'jcmadsen':>14}{'sysplorer':>14}   check")
    disagreements = []
    for key, values, agree in rows:
        cells = "".join(
            f"{('%.6g' % values[source]) if values[source] is not None else '--':>14}"
            for source in ("adams", "jcmadsen", "sysplorer")
        )
        print(f"{key:<20}{cells}   {'same' if agree else 'DIFFERS'}")
        if not agree:
            disagreements.append(key)
    print(f"\n{len(rows)} keys compared, {len(disagreements)} differ: {disagreements or 'none'}")
    return 1 if disagreements else 0


if __name__ == "__main__":
    sys.exit(main())
