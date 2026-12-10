"""Report link previews for the static studio.

The studio is a static export, so nothing on it can vary per request. A shared
report link is /report/<token>, and the two things that have to be true of it
are that a crawler reads the report's real title and image, and that the
address bar still says /report/<token> once a person is looking at it.

So /report/* is a Render dashboard rewrite to /api/v1/reports/<token>/preview,
and this module answers that with the studio's own exported document for the
report route, with the per-token head written into it:

  - the <title>, the description and the OpenGraph/Twitter tags, from the row;
  - window.__SL_REPORT_TOKEN__, which the exported client page reads before it
    falls back to the ?token= query, so the browser stays on /report/<token>
    and the page still knows which report to fetch.

No redirect happens, so the URL never changes under the visitor. The title is
read from the database on every request, so a report issued a second ago shows
its real title; there is no ISR window to be stale inside (the old server
component cached for 60 s).

The document is the studio's own export, fetched once a minute from
<APP_BASE_URL>/report/shared.html and cached. If that fetch fails the endpoint
still answers with a minimal shell carrying the correct head, so a crawler is
never told the wrong thing and a person gets a working link back to the app.
"""
from __future__ import annotations

import html
import io
import logging
import time
from typing import Optional

import httpx
from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from suspensionlab.backend.config import settings
from suspensionlab.backend.database.core import get_db_dependency
from suspensionlab.backend.database.models.shared_report import SharedReport

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/reports", tags=["report-preview"])

# The studio's exported document for /report, cached briefly. A minute is short
# enough that a new deploy is picked up without a restart and long enough that a
# crawler and a visitor arriving together cost one fetch.
_TEMPLATE_TTL_SECONDS = 60.0
_template_cache: dict[str, tuple[float, str]] = {}


async def _studio_template() -> Optional[str]:
    """The exported /report document, or None when the studio cannot be reached."""
    base = (settings.app_base_url or "").rstrip("/")
    if not base:
        return None
    cached = _template_cache.get(base)
    now = time.monotonic()
    if cached and now - cached[0] < _TEMPLATE_TTL_SECONDS:
        return cached[1]
    # With trailingSlash off - what this export does - a route is written as
    # <route>.html, so /report/shared is /report/shared.html on disk. The directory
    # forms are tried after it so turning trailingSlash on does not silently break
    # every shared report link.
    for path in ("/report/shared.html", "/report/shared/index.html", "/report/index.html"):
        url = f"{base}{path}"
        try:
            async with httpx.AsyncClient(timeout=5.0, follow_redirects=True) as client:
                res = await client.get(url)
            if res.status_code != 200 or "<html" not in res.text[:2000].lower():
                logger.warning("report preview: studio document at %s answered %s", url, res.status_code)
                continue
            _template_cache[base] = (now, res.text)
            return res.text
        except Exception as exc:  # a preview must not fail because the studio is asleep
            logger.warning("report preview: studio document at %s unreachable: %s", url, type(exc).__name__)
    return None


def _origin(request: Request) -> str:
    """The public origin this request arrived on, for absolute og:image URLs.

    A crawler fetches the image too, and it must resolve. Behind the rewrite the
    Host header is the address the visitor used, so it is the right origin; a
    configured origin wins when it is set, because a proxy that rewrites Host
    would otherwise put an internal address in a public tag.
    """
    configured = (getattr(settings, "report_public_origin", "") or "").strip().rstrip("/")
    if configured:
        return configured
    proto = request.headers.get("x-forwarded-proto") or request.url.scheme or "https"
    host = request.headers.get("host") or request.url.netloc
    return f"{proto.split(',')[0].strip()}://{host}"


async def _report_row(token: str, db: AsyncSession) -> Optional[SharedReport]:
    result = await db.execute(
        select(SharedReport).where(SharedReport.token == token, SharedReport.deleted_at.is_(None))
    )
    report = result.scalar_one_or_none()
    if not report or not report.is_public:
        return None
    return report


def _head(report: Optional[SharedReport], token: str, origin: str) -> tuple[str, str, str, str]:
    """title, description, image url, canonical url for one report (or a not-found page)."""
    canonical = f"{origin}/report/{token}"
    image = f"{origin}/api/v1/reports/{token}/og.png"
    if report is None:
        return (
            "Report Not Found | SuspensionLab",
            "This SuspensionLab report link is not valid, or the report has been withdrawn.",
            f"{origin}/api/v1/reports/notfound/og.png",
            canonical,
        )
    title = f"{report.title or 'Suspension Analysis'} | SuspensionLab"
    result = report.result if isinstance(report.result, dict) else {}
    detail = result.get("comfort_rating") or result.get("summary") or ""
    description = (
        f"Suspension simulation report. {detail}".strip()
        if detail
        else "Suspension simulation report from SuspensionLab."
    )
    return title, str(description)[:300], image, canonical


def _inject(template: str, title: str, description: str, image: str, canonical: str, token: str) -> str:
    """Write the per-token head into the studio's own exported document."""
    t = html.escape(title, quote=True)
    d = html.escape(description, quote=True)
    i = html.escape(image, quote=True)
    c = html.escape(canonical, quote=True)
    tok = html.escape(token, quote=True)

    meta = (
        f'<meta name="description" content="{d}">\n'
        f'<meta property="og:type" content="article">\n'
        f'<meta property="og:site_name" content="SuspensionLab">\n'
        f'<meta property="og:title" content="{t}">\n'
        f'<meta property="og:description" content="{d}">\n'
        f'<meta property="og:url" content="{c}">\n'
        f'<meta property="og:image" content="{i}">\n'
        f'<meta property="og:image:width" content="1200">\n'
        f'<meta property="og:image:height" content="630">\n'
        f'<meta name="twitter:card" content="summary_large_image">\n'
        f'<meta name="twitter:title" content="{t}">\n'
        f'<meta name="twitter:description" content="{d}">\n'
        f'<meta name="twitter:image" content="{i}">\n'
        f'<script>window.__SL_REPORT_TOKEN__="{tok}";</script>\n'
    )

    # Replace the exported route's own title rather than adding a second one: a
    # document with two <title> tags shows whichever the crawler reads first.
    lowered = template.lower()
    start = lowered.find("<title")
    if start != -1:
        end = lowered.find("</title>", start)
        if end != -1:
            template = template[:start] + f"<title>{t}</title>" + template[end + len("</title>"):]

    head_end = template.lower().find("</head>")
    if head_end == -1:
        return meta + template
    return template[:head_end] + meta + template[head_end:]


@router.get("/{token}/preview", response_class=HTMLResponse)
async def report_preview(token: str, request: Request, db: AsyncSession = Depends(get_db_dependency)):
    """The document a shared /report/<token> link serves: real head, no redirect."""
    report = await _report_row(token, db)
    title, description, image, canonical = _head(report, token, _origin(request))
    template = await _studio_template()
    if template is None:
        template = (
            "<!doctype html><html><head><meta charset=\"utf-8\"></head>"
            "<body><main style=\"font-family:sans-serif;padding:10vh 24px;text-align:center\">"
            f"<h1>{html.escape(title)}</h1><p>{html.escape(description)}</p>"
            f"<p><a href=\"{html.escape(canonical)}\">Open the report</a></p>"
            "</main></body></html>"
        )
    body = _inject(template, title, description, image, canonical, token)
    return HTMLResponse(
        content=body,
        status_code=200 if report is not None else 404,
        headers={"cache-control": "no-store"},
    )


def _wrap(draw, text: str, font, limit: int, max_lines: int) -> list[str]:
    """Greedy word wrap that ends in an ellipsis when the text does not fit.

    Measured, not counted: DejaVu at 64px is wide, and a title that looks short
    in characters can still run off the card.
    """
    words = text.split()
    lines: list[str] = []
    line = ""
    for word in words:
        trial = f"{line} {word}".strip()
        if draw.textlength(trial, font=font) <= limit:
            line = trial
            continue
        if line:
            lines.append(line)
        line = word
        if len(lines) == max_lines:
            break
    if line and len(lines) < max_lines:
        lines.append(line)
    if not lines:
        return [""]
    dropped = " ".join(lines) != " ".join(words)
    if dropped or draw.textlength(lines[-1], font=font) > limit:
        last = lines[-1]
        while last and draw.textlength(last + "\u2026", font=font) > limit:
            last = last[:-1].rstrip()
        lines[-1] = (last + "\u2026") if last else "\u2026"
    return lines[:max_lines]


def _png(report: Optional[SharedReport], token: str) -> bytes:
    """A 1200x630 preview card, drawn with Pillow (already in the locked image)."""
    from PIL import Image, ImageDraw, ImageFont

    width, height = 1200, 630
    bg = (8, 8, 8)
    panel = (17, 17, 17)
    accent = (200, 240, 75)
    ink = (255, 255, 255)
    muted = (150, 150, 150)

    img = Image.new("RGB", (width, height), bg)
    draw = ImageDraw.Draw(img)
    draw.rectangle([24, 24, width - 24, height - 24], fill=panel, outline=(34, 34, 34), width=3)

    def font(size: int, bold: bool = False):
        names = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
            if bold
            else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ]
        try:  # matplotlib ships DejaVu inside the wheel; use it when the OS has none
            import matplotlib

            names.append(
                f"{matplotlib.get_data_path()}/fonts/ttf/DejaVuSans-{'Bold' if bold else 'Regular'}.ttf"
            )
        except Exception:
            pass
        for path in names:
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
        return ImageFont.load_default()

    draw.text((80, 96), "SUSPENSIONLAB REPORT", font=font(30, bold=True), fill=accent)

    if report is None:
        title = "Report not found"
        detail = "This link is not valid, or the report has been withdrawn."
    else:
        title = " ".join((report.title or "Suspension Analysis").split())
        result = report.result if isinstance(report.result, dict) else {}
        rating = result.get("comfort_rating")
        summary = result.get("summary")
        if isinstance(rating, (int, float)) and not isinstance(rating, bool):
            detail = f"Comfort {rating:g} / 10"
        elif isinstance(summary, str) and summary.strip():
            detail = " ".join(summary.split())
        else:
            # No verdict on this report. Print nothing: an empty line or the word
            # "None" would both read as a bug on a card that goes to a customer.
            detail = ""

    # Three lines is the whole budget. A title that needs a fourth is cut with an
    # ellipsis here rather than silently losing its tail to a slice.
    f_title = font(64, bold=True)
    lines = _wrap(draw, title, f_title, width - 160, max_lines=3)
    y = 210
    for text in lines:
        draw.text((80, y), text, font=f_title, fill=ink)
        y += 78

    if detail:
        draw.text((80, y + 40), detail[:110], font=font(32), fill=muted)
    draw.text((80, height - 70), f"/report/{token}"[:80], font=font(24), fill=muted)

    out = io.BytesIO()
    img.save(out, format="PNG", optimize=True)
    return out.getvalue()


@router.get("/{token}/og.png")
async def report_og_image(token: str, db: AsyncSession = Depends(get_db_dependency)):
    """The OpenGraph image for one report. Public, like the report itself."""
    report = await _report_row(token, db)
    png = _png(report, token)
    return Response(
        content=png,
        media_type="image/png",
        headers={"cache-control": "public, max-age=300"},
    )
