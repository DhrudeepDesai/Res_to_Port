"""Unit tests for the rule-based parser, run against the synthetic sample resumes."""
from pathlib import Path

import pytest

from backend.services.heuristic_parser import match_heading, parse_resume, parse_skills, split_sections
from backend.services.pdf_extractor import extract_pdf

SAMPLES = Path(__file__).resolve().parent.parent / "samples"


def load(name):
    return parse_resume(extract_pdf((SAMPLES / name).read_bytes(), max_pages=10))


@pytest.fixture(scope="module")
def alex():
    return load("alex_sharma_fullstack.pdf")


def test_header_and_contact(alex):
    assert alex.name == "Alex Sharma"
    assert alex.headline == "Full Stack Developer"
    assert alex.contact.email == "alex.sharma@example.com"
    assert alex.contact.phone == "+91 98765 43210"
    assert alex.contact.location == "Jaipur, Rajasthan"
    # These two only exist as clickable links in the PDF, not as visible text.
    assert alex.contact.linkedin == "https://www.linkedin.com/in/alex-sharma-demo"
    assert alex.contact.github == "https://github.com/alexsharma-demo"
    assert alex.contact.website == "https://alexsharma.dev"


def test_experience_entries(alex):
    assert [e.title for e in alex.experience] == ["Software Engineering Intern", "Web Developer Intern"]
    first = alex.experience[0]
    assert first.organization == "Northwind Labs Pvt. Ltd."
    assert first.dates == "May 2025 – Jul 2025"
    assert first.location == "Bengaluru, India"
    # Wrapped bullet lines are joined back together
    assert first.highlights[2].endswith("from 41% to 78%.")
    assert len(first.highlights) == 3


def test_projects(alex):
    names = [p.name for p in alex.projects]
    assert names == ["Analytics Dashboard", "Career Platform", "DevNotes CLI"]
    assert alex.projects[0].tech == ["React", "TypeScript", "FastAPI", "PostgreSQL"]
    assert alex.projects[1].link == "https://github.com/alexsharma-demo/career-platform"


def test_skills_grouped(alex):
    cats = {g.category: g.items for g in alex.skills}
    assert cats["Languages"] == ["JavaScript", "TypeScript", "Python", "Java", "SQL"]
    assert "Docker" in cats["Databases & Tools"]


def test_education(alex):
    assert alex.education[0].institution == "Indian Institute of Information Technology Kota"
    assert alex.education[0].degree == "B.Tech in Computer Science and Engineering"
    assert alex.education[0].score == "CGPA: 8.7/10"
    assert alex.education[1].score == "94.2%"


def test_certs_and_achievements(alex):
    assert len(alex.certifications) == 2
    assert len(alex.achievements) == 2


def test_alternate_layout():
    p = load("priya_verma_data.pdf")
    assert p.name == "Priya Verma"
    assert p.headline is None  # not in the resume, so not invented
    assert p.summary is None
    assert p.experience[0].title == "Data Science Intern"
    assert p.experience[0].organization == "Tidewater Analytics"
    assert [x.name for x in p.projects] == ["Crop Yield Predictor", "Lecture Summariser"]
    assert p.projects[1].tech == ["PyTorch", "Hugging Face Transformers", "Flask"]
    assert p.education[0].degree.startswith("B.Tech")
    assert p.education[0].score == "CGPA 9.1/10"
    assert len(p.achievements) == 2  # "Positions of Responsibility" section
    assert p.certifications == []


def test_minimal_resume_has_no_empty_sections():
    p = load("rohan_mehta_minimal.pdf")
    assert p.experience == [] and p.certifications == [] and p.achievements == []
    counts = p.section_counts()
    assert counts["education"] == 1 and counts["projects"] == 1 and counts["skills"] == 5


@pytest.mark.parametrize("line,expected", [
    ("EDUCATION", "education"), ("Work Experience", "experience"), ("TECHNICAL SKILLS", "skills"),
    ("Projects", "projects"), ("Honors & Awards", "achievements"), ("E X P E R I E N C E", "experience"),
    ("Built a dashboard with React", None), ("Indian Institute of Technology", None),
])
def test_heading_detection(line, expected):
    assert match_heading(line) == expected


def test_inline_heading_and_unknown_sections_ignored():
    header, sections = split_sections(["Jane Doe", "Skills: Go, Rust", "Hobbies", "Chess"])
    assert header == ["Jane Doe"]
    assert sections["skills"] == ["Go, Rust"]
    assert "Chess" not in sum(sections.values(), [])


def test_skill_lines_without_categories():
    groups = parse_skills(["• Python, Java, C++", "• Docker | Kubernetes"])
    assert groups[0].items == ["Python", "Java", "C++", "Docker", "Kubernetes"]


def test_right_aligned_dates_and_locations():
    p = load("jordan_lee_classic.pdf")
    assert p.contact.linkedin == "https://linkedin.com/in/jordanlee-demo"
    edu = p.education[0]
    assert (edu.institution, edu.location, edu.dates) == ("Lakeside State University", "Austin, TX", "Aug. 2022 – May 2026")
    intern = p.experience[1]
    assert (intern.title, intern.organization, intern.location) == (
        "Backend Developer Intern", "Harbor Logistics Inc.", "Houston, TX")
    assert intern.dates == "May 2024 – Aug. 2024"
    assert p.projects[0].tech == ["Python", "Flask", "React", "PostgreSQL", "Docker"]
