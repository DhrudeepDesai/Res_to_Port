"""Renders a Profile into a single self-contained static HTML file (Jinja2)."""
from __future__ import annotations

import re
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

from jinja2 import Environment, FileSystemLoader, select_autoescape

from ..models import Profile

TEMPLATE_DIR = Path(__file__).resolve().parent.parent / "templates"

_env = Environment(
    loader=FileSystemLoader(TEMPLATE_DIR),
    autoescape=select_autoescape(["html"]),
    trim_blocks=True,
    lstrip_blocks=True,
)


def _initials(name: str | None) -> str:
    if not name:
        return "ME"
    parts = [p for p in re.split(r"\s+", name) if p[:1].isalpha()]
    return "".join(p[0] for p in parts[:2]).upper() or "ME"


def _pretty_url(url: str | None) -> str:
    if not url:
        return ""
    parsed = urlparse(url)
    return (parsed.netloc.replace("www.", "") + parsed.path).rstrip("/")


def _safe_url(url: str | None) -> str | None:
    """Only allow http(s)/mailto links in the generated page."""
    if not url:
        return None
    return url if re.match(r"^(https?://|mailto:)", url, re.I) else None


_env.filters["initials"] = _initials
_env.filters["pretty_url"] = _pretty_url
_env.filters["safe_url"] = _safe_url


def render_portfolio(profile: Profile) -> str:
    nav = [
        ("about", "About", bool(profile.summary)),
        ("experience", "Experience", bool(profile.experience)),
        ("projects", "Projects", bool(profile.projects)),
        ("skills", "Skills", bool(profile.skills)),
        ("education", "Education", bool(profile.education)),
        ("recognition", "Recognition", bool(profile.certifications or profile.achievements)),
        ("contact", "Contact", not profile.contact.is_empty()),
    ]
    template = _env.get_template("portfolio.html")
    return template.render(
        p=profile,
        nav=[(anchor, label) for anchor, label, show in nav if show],
        year=date.today().year,
    )
