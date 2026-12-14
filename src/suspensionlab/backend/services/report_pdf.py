"""Real PDF rendering of the Engineering Decision report (ReportLab).

The field values come from the same server-side variables as the HTML report, so the PDF can say
nothing the HTML does not. Nothing is invented here: missing references print "NOT SET", an
unapproved report prints no signature, and the build commit is whatever the server resolved.
"""
from __future__ import annotations

import html as _html
from io import BytesIO
from typing import Any, Dict, List, Optional, Sequence, Tuple
from xml.sax.saxutils import escape as _xml_escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

PDF_MEDIA_TYPE = "application/pdf"


def _t(value: Any) -> str:
    """Plain text for a PDF cell: undo the HTML escaping the HTML path applied, then XML-escape."""
    if value is None or value == "":
        return "NOT SET"
    return _xml_escape(_html.unescape(str(value)))


def _table(rows: Sequence[Tuple[str, Any]], styles: Dict[str, ParagraphStyle], mono: Sequence[str] = ()) -> Table:
    data: List[List[Paragraph]] = []
    for label, value in rows:
        style = styles["mono"] if label in mono else styles["val"]
        data.append([Paragraph(_xml_escape(label), styles["label"]), Paragraph(_t(value), style)])
    tbl = Table(data, colWidths=[48 * mm, 122 * mm])
    tbl.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#e2e8f0")),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    return tbl


def render_decision_report_pdf(f: Dict[str, Any]) -> bytes:
    """Render the decision report. ``f`` carries the server-side report fields (see report_routes)."""
    base = getSampleStyleSheet()
    styles = {
        "title": ParagraphStyle("t", parent=base["Title"], fontSize=17, leading=21, alignment=0, spaceAfter=4),
        "h": ParagraphStyle("h", parent=base["Heading3"], fontSize=11, spaceBefore=10, spaceAfter=4, textColor=colors.HexColor("#0f172a")),
        "label": ParagraphStyle("l", parent=base["BodyText"], fontSize=8.5, textColor=colors.HexColor("#475569")),
        "val": ParagraphStyle("v", parent=base["BodyText"], fontSize=9, leading=11),
        "mono": ParagraphStyle("m", parent=base["Code"], fontSize=7, leading=9, wordWrap="CJK"),
        "note": ParagraphStyle("n", parent=base["BodyText"], fontSize=8.5, leading=11, textColor=colors.HexColor("#334155")),
    }
    state = str(f.get("approval_state") or "PROPOSED")
    build = f.get("software_build")
    story: List[Any] = [
        Paragraph("Engineering Decision &amp; Compliance Report", styles["title"]),
        Paragraph(
            f"Run {_t(f.get('sim_id'))} &middot; Vehicle {_t(f.get('vehicle'))} &middot; "
            f"Decision state: <b>{_t(state)}</b>",
            styles["note"],
        ),
        Spacer(1, 4),
        _table(
            [
                ("Run label", f.get("sim_id")),
                ("Input hash (SHA-256)", f.get("input_hash")),
                ("Result hash (SHA-256)", f.get("result_hash")),
                ("Build commit", build),
                ("Generated at", f.get("date_str")),
            ],
            styles,
            mono=("Input hash (SHA-256)", "Result hash (SHA-256)", "Build commit"),
        ),
    ]
    if f.get("is_default_vehicle_baseline"):
        story += [
            Spacer(1, 6),
            Paragraph(
                "<b>DEFAULT VEHICLE BASELINE.</b> This run used the automatically computed default vehicle, "
                "not a measured car. Treat every number as an unmeasured baseline.",
                styles["note"],
            ),
        ]
    story += [
        Paragraph("1. Provenance of this run", styles["h"]),
        _table(
            [
                ("Vehicle", f.get("vehicle")),
                ("Setup", f.get("setup")),
                ("Track", f.get("track")),
                ("Tyre", f.get("tire")),
                ("Aero version", f.get("aero_ver")),
                ("Vehicle model", f.get("vehicle_model_ver")),
                ("Tyre model", f.get("tire_model_ver")),
                ("Solver", f.get("solver_ver")),
                ("Software build", build),
            ],
            styles,
        ),
        Paragraph("2. Evidence and telemetry correlation", styles["h"]),
        _table(
            [
                ("Dataset ref", f.get("dataset_ref")),
                ("Model validity", f.get("model_validity_verdict")),
                ("Validity checks", f.get("model_validity_checks")),
                (
                    "Hold-out correlation",
                    "None (Unvalidated)" if f.get("correlation_pct") is None else f"{float(f['correlation_pct']):.2f}%",
                ),
                ("Validation state", f.get("validation_state")),
            ],
            styles,
        ),
        Paragraph("3. Chief engineer decision", styles["h"]),
    ]
    if state == "APPROVED":
        story += [
            _table(
                [
                    ("Decision", f.get("approval_decision")),
                    ("Approved by", f"{_html.unescape(str(f.get('approver_name') or ''))} ({_html.unescape(str(f.get('approver_role') or ''))})"),
                    ("Approved at", f.get("approval_time")),
                    ("Comment", f.get("approval_comment")),
                    ("HMAC-SHA256 signature", f.get("approval_signature")),
                    ("Ed25519 signature", f.get("ed25519_sig")),
                    ("Authority public key", f.get("authority_pubkey")),
                ],
                styles,
                mono=("HMAC-SHA256 signature", "Ed25519 signature", "Authority public key"),
            )
        ]
    elif state == "REJECTED":
        story += [
            _table(
                [
                    ("Decision", f.get("approval_decision")),
                    ("Rejected by", f"{_html.unescape(str(f.get('approver_name') or ''))} ({_html.unescape(str(f.get('approver_role') or ''))})"),
                    ("Rejected at", f.get("approval_time")),
                    ("Comment", f.get("approval_comment")),
                ],
                styles,
            )
        ]
    else:
        story += [
            Paragraph(
                "<b>PROPOSED, awaiting chief engineer decision.</b> No approval has been recorded for this report. "
                "Nothing here is signed.",
                styles["note"],
            )
        ]

    if "result" in f:
        from suspensionlab.backend.services.report_pdf_visuals import build_visuals

        story += build_visuals(f.get("result"), styles, (A4[0] - 36 * mm))

    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title=f"Engineering Decision Report {_html.unescape(str(f.get('sim_id') or ''))}",
        author="SuspensionLab",
    )

    # Wave 67: the footer prints 16 hex characters of the result hash. Two runs that differ only
    # after character 16 rendered byte-identical footers, so the short form has to say it is short.
    _rh = str(f.get("result_hash") or "NOT SET")
    _rh_footer = _rh if len(_rh) <= 16 else f"{_rh[:16]} (first 16 of {len(_rh)})"

    def _footer(canvas, d):  # pragma: no cover - drawing only
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor("#64748b"))
        canvas.drawString(
            18 * mm, 9 * mm,
            f"{_html.unescape(str(f.get('sim_id') or ''))} | result hash {_rh_footer} | "
            f"build {str(build or 'NOT SET')[:12]} | page {d.page}",
        )
        canvas.restoreState()

    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return buf.getvalue()
