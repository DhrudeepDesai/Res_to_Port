"""Structured profile schema shared by every parser and by the portfolio renderer.

All fields are optional: a resume that lacks a section simply produces an
empty value, and the renderer hides that section instead of inventing content.
"""
from __future__ import annotations

from pydantic import BaseModel, Field, field_validator


def _clean(value: str | None) -> str | None:
    if value is None:
        return None
    value = " ".join(str(value).split()).strip(" ,;|-•")
    return value or None


class _Base(BaseModel):
    model_config = {"extra": "ignore"}


class Link(_Base):
    label: str
    url: str


class Contact(_Base):
    email: str | None = None
    phone: str | None = None
    location: str | None = None
    linkedin: str | None = None
    github: str | None = None
    website: str | None = None
    other_links: list[Link] = Field(default_factory=list)

    @field_validator("email", "phone", "location", "linkedin", "github", "website", mode="before")
    @classmethod
    def _strip(cls, v):
        return _clean(v)

    def is_empty(self) -> bool:
        return not any([self.email, self.phone, self.location, self.linkedin,
                        self.github, self.website, self.other_links])


class Education(_Base):
    institution: str | None = None
    degree: str | None = None
    dates: str | None = None
    score: str | None = None
    location: str | None = None
    details: list[str] = Field(default_factory=list)

    @field_validator("institution", "degree", "dates", "score", "location", mode="before")
    @classmethod
    def _strip(cls, v):
        return _clean(v)


class Experience(_Base):
    title: str | None = None
    organization: str | None = None
    dates: str | None = None
    location: str | None = None
    highlights: list[str] = Field(default_factory=list)

    @field_validator("title", "organization", "dates", "location", mode="before")
    @classmethod
    def _strip(cls, v):
        return _clean(v)


class Project(_Base):
    name: str | None = None
    description: str | None = None
    tech: list[str] = Field(default_factory=list)
    link: str | None = None
    dates: str | None = None
    highlights: list[str] = Field(default_factory=list)

    @field_validator("name", "description", "link", "dates", mode="before")
    @classmethod
    def _strip(cls, v):
        return _clean(v)


class SkillGroup(_Base):
    category: str | None = None
    items: list[str] = Field(default_factory=list)


class Profile(_Base):
    name: str | None = None
    headline: str | None = None
    summary: str | None = None
    contact: Contact = Field(default_factory=Contact)
    education: list[Education] = Field(default_factory=list)
    experience: list[Experience] = Field(default_factory=list)
    projects: list[Project] = Field(default_factory=list)
    skills: list[SkillGroup] = Field(default_factory=list)
    certifications: list[str] = Field(default_factory=list)
    achievements: list[str] = Field(default_factory=list)

    @field_validator("name", "headline", "summary", mode="before")
    @classmethod
    def _strip(cls, v):
        return _clean(v)

    def prune(self) -> "Profile":
        """Drop empty entries so the renderer never shows blank cards."""
        self.education = [e for e in self.education if e.institution or e.degree]
        self.experience = [e for e in self.experience if e.title or e.organization]
        self.projects = [p for p in self.projects if p.name]
        self.skills = [
            SkillGroup(category=g.category, items=_dedupe(g.items))
            for g in self.skills if _dedupe(g.items)
        ]
        self.certifications = _dedupe(self.certifications)
        self.achievements = _dedupe(self.achievements)
        for p in self.projects:
            p.tech = _dedupe(p.tech)
        return self

    def section_counts(self) -> dict[str, int]:
        return {
            "summary": int(bool(self.summary)),
            "education": len(self.education),
            "experience": len(self.experience),
            "projects": len(self.projects),
            "skills": sum(len(g.items) for g in self.skills),
            "certifications": len(self.certifications),
            "achievements": len(self.achievements),
            "contact": int(not self.contact.is_empty()),
        }


def _dedupe(items: list[str]) -> list[str]:
    seen, out = set(), []
    for item in items:
        item = _clean(item)
        if item and item.lower() not in seen:
            seen.add(item.lower())
            out.append(item)
    return out
