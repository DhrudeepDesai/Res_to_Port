"""Orchestrates the pipeline: validate -> extract -> parse -> ground -> render -> store."""
from __future__ import annotations

import json
import logging
import re
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from ..config import Config
from ..errors import NotFoundError
from ..models import Profile
from . import heuristic_parser, llm_parser
from .pdf_extractor import extract_pdf, validate_pdf_bytes
from .renderer import render_portfolio

log = logging.getLogger(__name__)
ID_RE = re.compile(r"^[a-f0-9]{12}$")


@dataclass
class GenerationResult:
    id: str
    profile: Profile
    parser: str
    warnings: list[str] = field(default_factory=list)
    timings_ms: dict[str, int] = field(default_factory=dict)


class ResumeService:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.cfg.output_dir.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------ pipeline
    def generate(self, data: bytes, filename: str) -> GenerationResult:
        t0 = time.perf_counter()
        validate_pdf_bytes(data, filename, self.cfg.max_upload_bytes)
        extracted = extract_pdf(data, self.cfg.max_pages)
        t1 = time.perf_counter()

        warnings: list[str] = []
        parser = "rule-based"
        rules_profile = heuristic_parser.parse_resume(extracted)
        profile = rules_profile
        if llm_parser.llm_enabled(self.cfg):
            try:
                llm_profile = llm_parser.parse_with_llm(extracted.text, self.cfg)
                profile = _merge(llm_profile, rules_profile)
                profile = _ground(profile, extracted.text).prune()
                parser = f"llm:{self.cfg.llm_provider}"
            except llm_parser.LLMError as exc:
                log.warning("LLM parsing failed, using rule-based parser: %s", exc)
                warnings.append("AI parsing was unavailable, so the built-in parser was used instead.")
        t2 = time.perf_counter()

        if not profile.name:
            warnings.append("Couldn't detect a name at the top of the resume.")
        counts = profile.section_counts()
        if sum(counts[k] for k in ("education", "experience", "projects", "skills")) == 0:
            warnings.append("Few standard sections were recognised; the portfolio may look sparse. "
                            "Resumes with clear headings (Education, Experience, Projects, Skills) work best.")

        portfolio_id = uuid.uuid4().hex[:12]
        out_dir = self.cfg.output_dir / portfolio_id
        out_dir.mkdir(parents=True)
        (out_dir / "index.html").write_text(render_portfolio(profile), encoding="utf-8")
        (out_dir / "profile.json").write_text(profile.model_dump_json(indent=2), encoding="utf-8")
        t3 = time.perf_counter()

        return GenerationResult(
            id=portfolio_id, profile=profile, parser=parser, warnings=warnings,
            timings_ms={"extract": _ms(t0, t1), "parse": _ms(t1, t2), "render": _ms(t2, t3)})

    # ------------------------------------------------------------ storage
    def portfolio_path(self, portfolio_id: str) -> Path:
        if not ID_RE.match(portfolio_id or ""):
            raise NotFoundError("Portfolio not found.")
        path = self.cfg.output_dir / portfolio_id / "index.html"
        if not path.is_file():
            raise NotFoundError("Portfolio not found. It may have been removed.")
        return path

    def load_profile(self, portfolio_id: str) -> Profile:
        path = self.portfolio_path(portfolio_id).with_name("profile.json")
        return Profile.model_validate(json.loads(path.read_text(encoding="utf-8")))


def _ms(a: float, b: float) -> int:
    return round((b - a) * 1000)


def _merge(primary: Profile, fallback: Profile) -> Profile:
    """Prefer LLM output, but fill gaps from the regex-based extraction (reliable for contacts)."""
    c, f = primary.contact, fallback.contact
    for attr in ("email", "phone", "location", "linkedin", "github", "website"):
        if not getattr(c, attr) and getattr(f, attr):
            setattr(c, attr, getattr(f, attr))
    if not c.other_links:
        c.other_links = f.other_links
    primary.name = primary.name or fallback.name
    for p in primary.projects:
        if not p.link:
            match = next((q for q in fallback.projects if q.link and q.name and p.name
                          and q.name.lower() == p.name.lower()), None)
            if match:
                p.link = match.link
    return primary


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9+#]", "", s.lower())


def _ground(profile: Profile, text: str) -> Profile:
    """Guard against LLM hallucination: drop short facts that don't appear in the resume text."""
    haystack = _norm(text)

    def present(value: str | None) -> bool:
        return bool(value) and _norm(value) in haystack

    if profile.name and not present(profile.name):
        profile.name = None
    if profile.contact.email and not present(profile.contact.email):
        profile.contact.email = None
    for group in profile.skills:
        group.items = [i for i in group.items if present(i)]
    for proj in profile.projects:
        proj.tech = [t for t in proj.tech if present(t)]
    return profile
