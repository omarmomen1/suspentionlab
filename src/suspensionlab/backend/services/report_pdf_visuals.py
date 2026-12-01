"""Result visuals for the decision report PDF (ReportLab vector drawings).

Every plotted point is solver output taken from the stored run result. Nothing is fitted or
smoothed, axes are computed from the data, and runs without the needed arrays get an explicit
note instead of an empty or invented chart.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

from reportlab.graphics.shapes import Circle, Drawing, Line, PolyLine, Rect, String
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, Spacer, Table, TableStyle

_GRID = colors.HexColor("#e2e8f0")
_AXIS = colors.HexColor("#94a3b8")
_MUTED = colors.HexColor("#475569")
MAX_POINTS = 4000


def _ticks(lo: float, hi: float, n: int = 5) -> List[float]:
    if not (math.isfinite(lo) and math.isfinite(hi)) or hi <= lo:
        hi = lo + 1.0
    step = (hi - lo) / n
    mag = 10 ** math.floor(math.log10(step))
    for m in (1, 2, 5, 10):
        if step <= m * mag:
            step = m * mag
            break
    v = math.floor(lo / step) * step
    out = [v]
    while v < hi - 1e-9:
        v += step
        out.append(v)
    return out


def _series(tel: Dict[str, Any], key: str, n: int) -> Optional[List[float]]:
    raw = tel.get(key)
    if not isinstance(raw, (list, tuple)) or len(raw) != n:
        return None
    try:
        vals = [float(x) for x in raw]
    except (TypeError, ValueError):
        return None
    return vals if all(math.isfinite(v) for v in vals) else None


def _frame(w: float, h: float, title: str, ylabel: str, xlabel: str,
           xr: Tuple[float, float], yr: Tuple[float, float]):
    dr = Drawing(w, h)
    left, bottom, right, top = 44, 30, 8, 34
    pw, ph = w - left - right, h - bottom - top
    xt, yt = _ticks(*xr), _ticks(*yr)
    dr.add(Rect(left, bottom, pw, ph, fillColor=colors.white, strokeColor=_AXIS))
    dr.add(String(left, h - 12, title, fontSize=9, fontName="Helvetica-Bold"))
    dr.add(String(left, h - 24, "y: " + ylabel, fontSize=7, fillColor=_MUTED))

    def fx(x: float) -> float:
        return left + (x - xt[0]) / (xt[-1] - xt[0]) * pw

    def fy(y: float) -> float:
        return bottom + (y - yt[0]) / (yt[-1] - yt[0]) * ph

    for v in xt:
        dr.add(Line(fx(v), bottom, fx(v), bottom + ph, strokeColor=_GRID, strokeWidth=0.4))
        dr.add(String(fx(v), bottom - 9, f"{v:g}", fontSize=6.5, textAnchor="middle"))
    for v in yt:
        dr.add(Line(left, fy(v), left + pw, fy(v), strokeColor=_GRID, strokeWidth=0.4))
        dr.add(String(left - 3, fy(v) - 2.3, f"{v:g}", fontSize=6.5, textAnchor="end"))
    dr.add(String(left + pw / 2, 3, xlabel, fontSize=7, textAnchor="middle"))
    return dr, fx, fy


def _poly(dr, fx, fy, xs, ys, col, width=1.0):
    pts: List[float] = []
    for x, y in zip(xs, ys):
        pts += [fx(x), fy(y)]
    dr.add(PolyLine(pts, strokeColor=col, strokeWidth=width))


def _decimate(n: int) -> List[int]:
    if n <= MAX_POINTS:
        return list(range(n))
    stride = math.ceil(n / MAX_POINTS)
    idx = list(range(0, n, stride))
    if idx[-1] != n - 1:
        idx.append(n - 1)
    return idx


def build_visuals(result: Any, styles: Dict[str, Any], width_pt: float) -> List[Any]:
    """Return flowables for the "Result visuals" section, or a plain note when none can be drawn."""
    tel = result.get("telemetry") if isinstance(result, dict) else None
    dist = tel.get("distances") if isinstance(tel, dict) else None
    n = len(dist) if isinstance(dist, (list, tuple)) else 0
    out: List[Any] = [Paragraph("4. Result visuals", styles["h"])]
    if not isinstance(tel, dict) or n < 2:
        out.append(Paragraph(
            "No distance-based solver telemetry is stored for this run type, so no charts are drawn. "
            "Nothing is estimated in its place.", styles["note"]))
        return out
    s_dist = _series(tel, "distances", n)
    spd = _series(tel, "speeds_kmh", n)
    if s_dist is None or spd is None:
        out.append(Paragraph("Stored telemetry is incomplete (distance or speed missing), so no charts are drawn.",
                             styles["note"]))
        return out
    idx = _decimate(n)
    d_ = [s_dist[i] for i in idx]
    out.append(Paragraph(
        "<b>SIMULATION ONLY.</b> Every point below is solver output from this run. Nothing is fitted or smoothed.",
        styles["note"]))
    out.append(Spacer(1, 3))

    full = width_pt
    half = (width_pt - 8) / 2
    dr, fx, fy = _frame(full, 160, "Speed vs distance", "Speed (km/h)", "Distance (m)",
                        (0.0, max(d_)), (0.0, max(spd)))
    _poly(dr, fx, fy, d_, [spd[i] for i in idx], colors.HexColor("#2563eb"))
    out.append(dr)

    lat = _series(tel, "lateral_g", n)
    lon = _series(tel, "longitudinal_g", n)
    ux = _series(tel, "tire_utilization_x", n)
    uy = _series(tel, "tire_utilization_y", n)
    left_cell: Any = ""
    right_cell: Any = ""
    notes: List[str] = []
    if lat is not None and lon is not None:
        g1, f1, f2 = _frame(half, 200, "G-G diagram", "Longitudinal g", "Lateral g (magnitude)",
                            (min(0.0, min(lat)), max(lat)), (min(lon), max(lon)))
        for i in idx:
            g1.add(Circle(f1(lat[i]), f2(lon[i]), 1.2, fillColor=colors.HexColor("#dc2626"), strokeColor=None))
        left_cell = g1
        notes.append("Lateral g is reported by the solver as a magnitude (no left/right sign), so the G-G is a half diagram.")
    if ux is not None and uy is not None:
        top = max(1.0, max(ux), max(uy))
        g2, h1, h2 = _frame(half, 200, "Tyre utilisation by axis", "Utilisation (1 = axis limit); green lateral, amber longitudinal", "Distance (m)",
                            (0.0, max(d_)), (0.0, top))
        _poly(g2, h1, h2, d_, [uy[i] for i in idx], colors.HexColor("#059669"))
        _poly(g2, h1, h2, d_, [ux[i] for i in idx], colors.HexColor("#d97706"))
        right_cell = g2
        notes.append("Utilisation is shown per axis, each against that axis's own limit. The stored combined value is a "
                     "root-sum-square of the two and can exceed 1.0 without the tyre being beyond its limit, so it is not plotted.")
    if left_cell != "" or right_cell != "":
        t = Table([[left_cell, right_cell]], colWidths=[half + 4, half + 4])
        t.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                               ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        out.append(Spacer(1, 4))
        out.append(t)
    for text in notes:
        out.append(Paragraph(text, styles["note"]))
    out.append(Paragraph(
        "Model limits: quasi-steady equilibrium, isothermal tyres, no transient yaw dynamics. "
        "Simulation only, not correlated to measured data unless section 2 states a correlation.", styles["note"]))
    return out
