"""Rule-based resume parser. Works offline, needs no API key.

Pipeline:
  1. Split the text into sections by recognising common resume headings.
  2. Read the header block (before the first heading) for name, headline, contact.
  3. Parse each section with a dedicated function.

The parser only ever copies text that exists in the resume; when it can't
identify something it leaves the field empty rather than guessing.
"""
from __future__ import annotations

import re
from urllib.parse import urlparse

from ..models import Contact, Education, Experience, Link, Profile, Project, SkillGroup
from .pdf_extractor import ExtractedResume

# ---------------------------------------------------------------- section headings
SECTION_ALIASES: dict[str, list[str]] = {
    "summary": ["summary", "professional summary", "profile", "profile summary", "about", "about me",
                "objective", "career objective", "professional profile", "overview", "career summary"],
    "education": ["education", "academic background", "academics", "educational qualifications",
                  "academic qualifications", "education and training", "academic details", "qualifications"],
    "experience": ["experience", "work experience", "professional experience", "internships", "internship",
                   "internship experience", "employment", "employment history", "work history",
                   "relevant experience", "experience and internships", "internships and experience",
                   "industry experience", "professional experience and internships"],
    "projects": ["projects", "personal projects", "academic projects", "key projects", "selected projects",
                 "technical projects", "project experience", "major projects", "notable projects", "project work"],
    "skills": ["skills", "technical skills", "skills and tools", "core skills", "key skills", "technologies",
               "tech stack", "skills summary", "technical proficiencies", "core competencies", "skill set",
               "skillset", "technical expertise", "tools and technologies", "skills and expertise"],
    "certifications": ["certifications", "certificates", "certification", "licenses and certifications",
                       "courses and certifications", "certifications and courses", "courses",
                       "online courses", "certifications and trainings", "trainings"],
    "achievements": ["achievements", "awards", "honors", "honours", "honors and awards", "awards and achievements",
                     "accomplishments", "achievements and awards", "scholastic achievements", "awards and honors",
                     "positions of responsibility", "leadership", "leadership and activities",
                     "extracurricular activities", "extra curricular activities", "activities",
                     "competitive programming", "hackathons"],
    "contact": ["contact", "contact information", "contact details", "contact info"],
    "languages": ["languages", "languages known", "spoken languages"],
    "ignore": ["references", "interests", "hobbies", "hobbies and interests", "declaration",
               "personal details", "personal information", "interests and hobbies"],
}
_ALIAS_LOOKUP = {alias: sec for sec, aliases in SECTION_ALIASES.items() for alias in aliases}

# ---------------------------------------------------------------- regexes
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
PHONE_RE = re.compile(r"(?<![\w/])(\+?\d[\d\s().-]{8,}\d)(?![\w/])")
URL_RE = re.compile(
    r"(https?://[^\s|,()<>]+|www\.[^\s|,()<>]+"
    r"|(?:linkedin\.com|github\.com|gitlab\.com|leetcode\.com|codeforces\.com|kaggle\.com|behance\.net"
    r"|dribbble\.com|medium\.com|hackerrank\.com|codechef\.com)/[^\s|,()<>]+)", re.I)
DOMAIN_RE = re.compile(r"\b(?:[A-Za-z0-9-]+\.)+(?:com|dev|io|me|tech|app|site|xyz|in|org|net|co)\b(?:/[^\s|,()<>]*)?")
TECH_DOMAIN_LIKE = {"socket.io", "node.js", "next.js", "vue.js", "chart.js", "three.js", "d3.js", "express.js",
                    "react.js", "nuxt.js", "nest.js", "p5.js", "angular.io", "ml.net", "asp.net", "ado.net", "vb.net"}

YEAR = r"(?:19[5-9]\d|20[0-4]\d)"
MONTH = (r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?"
         r"|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?")
_DATE = rf"(?:{MONTH},?\s*'?(?:{YEAR}|\d{{2}})|\d{{1,2}}\s*/\s*{YEAR}|{YEAR})"
_END = rf"(?:{_DATE}|Present|Current|Now|Ongoing|Till\s+Date|Today)"
DATE_RANGE_RE = re.compile(rf"\(?\s*{_DATE}\s*(?:-|–|—|to|until)\s*{_END}\s*\)?|\(?\s*{_DATE}\s*\)?", re.I)

SCORE_RE = re.compile(
    r"((?:C?GPA|SGPA|CPI|Grade|Percentage|Score|Marks)\s*[:\-]?\s*\d+(?:\.\d+)?\s*(?:/\s*\d+(?:\.\d+)?|%)?"
    r"|\d{1,3}(?:\.\d+)?\s*%|\d+(?:\.\d+)?\s*/\s*(?:10|4|5)(?:\.0+)?\s*(?:C?GPA|CPI)?)", re.I)

BULLET_RE = re.compile(r"^\s*(?:[•\-\*–▪●◦‣➢►✓✔·o]|\d{1,2}[.)])\s+")
SEPARATORS_RE = re.compile(r"\s+[|•·]\s+|\s+[–—-]\s+|\s*\|\s*")

ROLE_WORDS = re.compile(
    r"\b(intern|internship|engineer|developer|manager|analyst|lead|designer|consultant|associate|researcher"
    r"|research assistant|assistant|head|coordinator|member|trainee|fellow|scientist|architect|specialist"
    r"|founder|co-founder|volunteer|mentor|contributor|ambassador|freelancer?|sde|swe|administrator|executive"
    r"|president|secretary|captain|tutor|teaching assistant|programmer|officer|representative|apprentice)\b", re.I)
ORG_WORDS = re.compile(
    r"\b(pvt|ltd|limited|inc|llc|llp|technologies|technology|solutions|labs?|corp|corporation|company|co\."
    r"|university|institute|systems|software|services|group|foundation|studios?|consulting|ventures|bank"
    r"|google|microsoft|amazon|summer of code|organisation|organization|club|society|startup)\b", re.I)
INSTITUTION_WORDS = re.compile(
    r"\b(university|institute|college|school|academy|vidyalaya|polytechnic|iit|iiit|nit|bits|iim"
    r"|high school|public school|convent)\b", re.I)
DEGREE_WORDS = re.compile(
    r"(\bB\.?\s?Tech\b|\bM\.?\s?Tech\b|\bB\.?\s?E\b\.?|\bM\.?\s?E\b\.|\bB\.?\s?Sc\b|\bM\.?\s?Sc\b|\bBCA\b|\bMCA\b"
    r"|\bMBA\b|\bBBA\b|\bPh\.?\s?D\b|\bB\.?\s?A\b\.|\bM\.?\s?A\b\.|\bB\.?\s?Com\b|\bBachelor|\bMaster|\bDiploma"
    r"|\bDual Degree|\bClass\s+(?:X|XII|10|12)(?:th)?\b|\b(?:10|12)th\b|\bHigher Secondary|\bSenior Secondary"
    r"|\bSecondary School|\bHSC\b|\bSSC\b|\bAISSCE\b|\bAISSE\b|\bIntermediate\b|\bMatriculation)", re.I)
LOCATION_RE = re.compile(r"^(?:Remote|Hybrid|On-?site|[A-Z][a-z.]+(?:\s[A-Z][a-z.]+){0,2},\s*(?:[A-Z]{2,3}|[A-Z][a-z.]+(?:\s[A-Z][a-z.]+){0,2}))$")
NOT_PLACE_RE = re.compile(r"\b(university|institute|school|academy|vidyalaya|iit|iiit|nit)\b", re.I)
LINK_LINE_RE = re.compile(r"^(?:link|github|repo|code|demo|live(?:\s+demo)?|website|url)\s*[:\-]", re.I)
TECH_LABEL_RE = re.compile(r"^(?:tech(?:nologies)?(?:\s+used)?|tech\s*stack|stack|tools(?:\s+used)?|built\s+with)\s*[:\-]\s*", re.I)


# ================================================================= public API
def parse_resume(extracted: ExtractedResume) -> Profile:
    header_lines, sections = split_sections(extracted.lines)
    profile = Profile()

    contact = Contact()
    contact_source = header_lines + sections.get("contact", [])
    _fill_contact(contact, contact_source, extracted.links)
    profile.contact = contact

    name, headline, header_summary = _parse_header(header_lines)
    profile.name = name
    profile.headline = headline

    summary_lines = sections.get("summary", [])
    if summary_lines:
        profile.summary = " ".join(_strip_bullet(l) for l in summary_lines)
    elif header_summary:
        profile.summary = header_summary

    profile.education = parse_education(sections.get("education", []))
    profile.experience = parse_experience(sections.get("experience", []))
    profile.projects = parse_projects(sections.get("projects", []))
    profile.skills = parse_skills(sections.get("skills", []))
    if sections.get("languages"):
        langs = _split_items(" , ".join(_strip_bullet(l) for l in sections["languages"]))
        if langs:
            profile.skills.append(SkillGroup(category="Languages", items=langs))
    profile.certifications = parse_list_section(sections.get("certifications", []))
    profile.achievements = parse_list_section(sections.get("achievements", []))

    _attach_repo_links(profile, extracted.links)
    return profile.prune()


# ================================================================= sectioning
def _normalise_heading(line: str) -> str:
    s = line.strip()
    if re.fullmatch(r"(?:[A-Za-z]\s){2,}[A-Za-z]", s):  # "E D U C A T I O N"
        s = s.replace(" ", "")
    s = s.replace("&", " and ").lower()
    s = re.sub(r"[^a-z ]", " ", s)
    return " ".join(s.split())


def match_heading(line: str) -> str | None:
    if len(line) > 60:
        return None
    norm = _normalise_heading(line)
    if not norm or len(norm.split()) > 6:
        return None
    return _ALIAS_LOOKUP.get(norm)


def split_sections(lines: list[str]) -> tuple[list[str], dict[str, list[str]]]:
    header: list[str] = []
    sections: dict[str, list[str]] = {}
    current: str | None = None
    for line in lines:
        sec = match_heading(line)
        if sec is None and ":" in line and (current not in ("skills", "projects", "experience")
                                            or line.partition(":")[0].isupper()):
            # Inline heading such as "Technical Skills: Python, Java"
            prefix, _, rest = line.partition(":")
            inline = match_heading(prefix)
            if inline and inline not in ("languages",) and rest.strip():
                current = inline
                sections.setdefault(current, []).append(rest.strip())
                continue
        if sec:
            current = sec
            sections.setdefault(current, [])
            continue
        if current is None:
            header.append(line)
        elif current != "ignore":
            sections[current].append(line)
    return header, sections


# ================================================================= header + contact
def _is_contactish(line: str) -> bool:
    return bool(EMAIL_RE.search(line) or PHONE_RE.search(line) or URL_RE.search(line)
                or re.search(r"\b(linkedin|github|portfolio)\b", line, re.I))


def _parse_header(lines: list[str]) -> tuple[str | None, str | None, str | None]:
    name = headline = None
    leftovers: list[str] = []
    for line in lines:
        clean = _strip_bullet(line)
        if _is_contactish(clean):
            continue
        if name is None:
            candidate = SEPARATORS_RE.split(clean)[0].strip()
            words = candidate.split()
            if 1 <= len(words) <= 5 and re.fullmatch(r"[A-Za-z.'\- ]+", candidate):
                name = candidate.title() if candidate.isupper() else candidate
                continue
        if headline is None and name is not None and len(clean.split()) <= 14 and not _is_location(clean):
            headline = clean
            continue
        if len(clean.split()) > 10:
            leftovers.append(clean)
    summary = " ".join(leftovers) if leftovers else None
    return name, headline, summary


def _fill_contact(contact: Contact, lines: list[str], annotation_links: list[str]) -> None:
    text = "\n".join(lines)
    if m := EMAIL_RE.search(text):
        contact.email = m.group(0)
    for m in PHONE_RE.finditer(text):
        digits = re.sub(r"\D", "", m.group(1))
        if 10 <= len(digits) <= 15:
            contact.phone = m.group(1).strip()
            break

    urls: list[str] = [m.group(0) for m in URL_RE.finditer(text)]
    for line in lines:
        email_spans = [e.span() for e in EMAIL_RE.finditer(line)]
        for m in DOMAIN_RE.finditer(line):
            d = m.group(0)
            inside_email = any(s <= m.start() < e for s, e in email_spans)
            if inside_email or d.lower() in TECH_DOMAIN_LIKE:
                continue
            urls.append(d)
    for link in annotation_links:
        if link.lower().startswith("mailto:"):
            contact.email = contact.email or link[7:].split("?")[0]
        elif link.lower().startswith("tel:"):
            contact.phone = contact.phone or link[4:]
        elif _is_profile_link(link):
            urls.append(link)

    for raw in urls:
        url = _normalise_url(raw)
        host, path = _host_path(url)
        if not host or (contact.email and host in contact.email.lower()):
            continue
        if "linkedin.com" in host:
            contact.linkedin = contact.linkedin or url
        elif host in ("github.com", "www.github.com"):
            if len(path) == 1:
                contact.github = contact.github or url
        elif any(u.url == url for u in contact.other_links) or url in (contact.website,):
            continue
        elif any(k in host for k in ("leetcode", "codeforces", "kaggle", "hackerrank", "codechef", "medium",
                                     "behance", "dribbble", "gitlab", "stackoverflow")):
            contact.other_links.append(Link(label=_label_for(host), url=url))
        elif contact.website is None:
            contact.website = url

    for line in lines:
        for part in SEPARATORS_RE.split(line):
            part = part.strip()
            if part and _is_location(part) and not _is_contactish(part):
                contact.location = part
                return


def _is_profile_link(url: str) -> bool:
    host, path = _host_path(_normalise_url(url))
    if not host:
        return False
    if "github.com" in host:
        return len(path) == 1
    return len(path) <= 2


def _normalise_url(url: str) -> str:
    url = url.strip().rstrip(".,;)")
    if not re.match(r"https?://", url, re.I):
        url = "https://" + url
    return url


def _host_path(url: str) -> tuple[str, list[str]]:
    try:
        parsed = urlparse(url)
    except ValueError:
        return "", []
    return parsed.netloc.lower(), [p for p in parsed.path.split("/") if p]


def _label_for(host: str) -> str:
    names = {"leetcode": "LeetCode", "codeforces": "Codeforces", "kaggle": "Kaggle", "hackerrank": "HackerRank",
             "codechef": "CodeChef", "medium": "Medium", "behance": "Behance", "dribbble": "Dribbble",
             "gitlab": "GitLab", "stackoverflow": "Stack Overflow"}
    for key, label in names.items():
        if key in host:
            return label
    return host.replace("www.", "")


# ================================================================= helpers
def _is_location(text: str) -> bool:
    text = text.strip()
    return bool(LOCATION_RE.match(text)) and not (
        ROLE_WORDS.search(text) or ORG_WORDS.search(text) or NOT_PLACE_RE.search(text))


def _is_bullet(line: str) -> bool:
    return bool(BULLET_RE.match(line))


def _strip_bullet(line: str) -> str:
    return BULLET_RE.sub("", line, count=1).strip()


def _find_dates(line: str) -> tuple[str | None, str]:
    """Return (date string, line with the date removed)."""
    m = None
    for candidate in DATE_RANGE_RE.finditer(line):
        if m is None or len(candidate.group(0)) > len(m.group(0)):
            m = candidate
    if not m:
        return None, line
    dates = m.group(0).strip(" ()")
    dates = re.sub(r"\s*(?:-|–|—|to|until)\s*", " – ", dates, count=1) if re.search(r"\d.*(?:-|–|—|to|until)", dates) else dates
    rest = (line[:m.start()] + " " + line[m.end():]).strip()
    rest = re.sub(r"\s*[|,–—-]\s*$", "", re.sub(r"^\s*[|,–—-]\s*", "", rest))
    return dates, " ".join(rest.split())


def _looks_like_title(line: str) -> bool:
    if _find_dates(line)[0] or "|" in line:
        return True
    words = [w for w in line.split() if w[:1].isalpha()]
    if not words or len(line.split()) > 9:
        return False
    caps = sum(1 for w in words if w[:1].isupper())
    return caps / len(words) >= 0.6


def _parts(line: str) -> list[str]:
    return [p.strip(" ,") for p in SEPARATORS_RE.split(line) if p and p.strip(" ,")]


def _split_items(text: str) -> list[str]:
    items = re.split(r"\s*[,;|•·]\s*|\s+\band\b\s+(?=[A-Z])", text)
    out = []
    for item in items:
        item = item.strip(" .:-")
        if item and len(item) <= 40:
            out.append(item)
    return out


def _group_entries(lines: list[str]) -> list[dict]:
    """Group a section's lines into entries of {head: [...], bullets: [...]}."""
    entries: list[dict] = []
    for line in lines:
        if _is_bullet(line):
            if not entries:
                entries.append({"head": [], "bullets": []})
            entries[-1]["bullets"].append(_strip_bullet(line))
            continue
        cur = entries[-1] if entries else None
        if cur and (LINK_LINE_RE.match(line) or URL_RE.fullmatch(line.strip())):
            cur["bullets"].append(line)  # "Link: github.com/..." belongs to the entry above
            continue
        if cur and cur["bullets"]:
            last = cur["bullets"][-1]
            starts_mid_sentence = line[:1].islower() or (line[:1].isdigit() and not _find_dates(line)[0])
            if starts_mid_sentence or (not last.endswith((".", "!", "?")) and not _looks_like_title(line)):
                cur["bullets"][-1] = f"{last} {line}"
                continue
            entries.append({"head": [line], "bullets": []})
        elif cur and len(line.split()) > 12 and not _find_dates(line)[0]:
            cur["bullets"].append(line)  # an un-bulleted description paragraph
        elif cur and len(cur["head"]) < 2:
            cur["head"].append(line)
        else:
            entries.append({"head": [line], "bullets": []})
    return entries


# ================================================================= sections
def parse_experience(lines: list[str]) -> list[Experience]:
    out: list[Experience] = []
    for entry in _group_entries(lines):
        dates = None
        parts: list[str] = []
        for head in entry["head"]:
            d, rest = _find_dates(head)
            dates = dates or d
            parts.extend(_parts(rest))
        exp = Experience(dates=dates, highlights=entry["bullets"])
        remaining = []
        for part in parts:
            if exp.location is None and _is_location(part):
                exp.location = part
            else:
                remaining.append(part)
        if len(remaining) == 1 and "," in remaining[0]:
            left, _, right = remaining[0].partition(",")
            if ROLE_WORDS.search(left) or ROLE_WORDS.search(right):
                remaining = [left.strip(), right.strip()]
        role_idx = next((i for i, p in enumerate(remaining) if ROLE_WORDS.search(p) and not ORG_WORDS.search(p)), None)
        if role_idx is None:
            role_idx = next((i for i, p in enumerate(remaining) if ROLE_WORDS.search(p)), None)
        if role_idx is not None:
            exp.title = remaining.pop(role_idx)
            exp.organization = remaining.pop(0) if remaining else None
        elif remaining:
            exp.title = remaining.pop(0)
            exp.organization = remaining.pop(0) if remaining else None
        if exp.organization and "," in exp.organization and exp.location is None:
            org, _, loc = exp.organization.partition(",")
            if _is_location(loc.strip()) or len(loc.split()) <= 2:
                exp.organization, exp.location = org.strip(), loc.strip()
        if exp.title or exp.organization:
            out.append(exp)
        elif out and exp.highlights:
            out[-1].highlights.extend(exp.highlights)
    return out


def parse_projects(lines: list[str]) -> list[Project]:
    out: list[Project] = []
    for entry in _group_entries(lines):
        proj = Project()
        head = entry["head"]
        if not head and entry["bullets"]:
            # Projects written entirely as bullets: "Name: description"
            for bullet in entry["bullets"]:
                name, sep, desc = bullet.partition(":")
                if sep and len(name.split()) <= 6:
                    out.append(Project(name=name, description=desc.strip()))
            continue
        first = head[0]
        dates, first = _find_dates(first)
        proj.dates = dates
        if m := URL_RE.search(first):
            proj.link = _normalise_url(m.group(0))
            first = (first[:m.start()] + first[m.end():]).strip(" |–-")
        paren = re.match(r"^(.*?)\s*\(([^)]*)\)\s*$", first)
        if paren and "," in paren.group(2):
            first, proj.tech = paren.group(1), _split_items(paren.group(2))
        bits = _parts(first)
        if ":" in (bits[0] if bits else "") and len(bits[0].partition(":")[0].split()) <= 6:
            name, _, desc = bits[0].partition(":")
            bits[0] = name
            proj.description = desc.strip() or None
        proj.name = bits[0] if bits else None
        for bit in bits[1:]:
            bit = TECH_LABEL_RE.sub("", bit)
            if len(bit.split()) > 6 and "," not in bit:
                proj.description = proj.description or bit
            else:
                proj.tech.extend(_split_items(bit))
        for extra in head[1:]:
            d, extra = _find_dates(extra)
            proj.dates = proj.dates or d
            if m := URL_RE.search(extra):
                proj.link = proj.link or _normalise_url(m.group(0))
                extra = (extra[:m.start()] + extra[m.end():]).strip(" |–-:")
                if re.fullmatch(r"(?i)(link|github|demo|live|code|repo)?\s*[:\-]?", extra):
                    continue
            if TECH_LABEL_RE.match(extra):
                proj.tech.extend(_split_items(TECH_LABEL_RE.sub("", extra)))
            elif extra:
                if len(extra.split()) <= 8 and "," in extra and not proj.tech:
                    proj.tech.extend(_split_items(extra))
                else:
                    proj.description = f"{proj.description} {extra}".strip() if proj.description else extra
        for bullet in entry["bullets"]:
            if TECH_LABEL_RE.match(bullet):
                proj.tech.extend(_split_items(TECH_LABEL_RE.sub("", bullet)))
                continue
            if m := URL_RE.search(bullet):
                proj.link = proj.link or _normalise_url(m.group(0))
                if len(bullet.split()) <= 4:
                    continue
            proj.highlights.append(bullet)
        if proj.name:
            out.append(proj)
    return out


def parse_education(lines: list[str]) -> list[Education]:
    out: list[Education] = []
    cur: Education | None = None

    def new() -> Education:
        edu = Education()
        out.append(edu)
        return edu

    for raw in lines:
        if _is_bullet(raw):
            cur = cur or new()
            cur.details.append(_strip_bullet(raw))
            continue
        line = raw
        dates, line = _find_dates(line)
        score = None
        if m := SCORE_RE.search(line):
            score = m.group(0).strip()
            line = (line[:m.start()] + line[m.end():]).strip()
        line = re.sub(r"\s*[|,–—-]\s*$", "", line).strip()
        is_inst = bool(INSTITUTION_WORDS.search(line))
        is_degree = bool(DEGREE_WORDS.search(line))

        if is_inst and is_degree:
            # "B.Tech in CSE, IIIT Kota" on one line -> split it
            pieces = _parts(line) if _parts(line) and len(_parts(line)) > 1 else [p.strip() for p in line.split(",")]
            inst = next((p for p in pieces if INSTITUTION_WORDS.search(p)), None)
            deg = next((p for p in pieces if DEGREE_WORDS.search(p) and p != inst), None)
            if inst and deg:
                cur = new()
                cur.institution, cur.degree = inst, deg
                rest = [p for p in pieces if p not in (inst, deg)]
                for p in rest:
                    if _is_location(p):
                        cur.location = p
            else:
                cur = new() if (cur is None or cur.degree or cur.institution) else cur
                cur.degree = line
        elif is_inst:
            if cur is None or cur.institution:
                cur = new()
            inst_parts = _parts(line)
            cur.institution = inst_parts[0] if inst_parts else line
            for p in inst_parts[1:]:
                if _is_location(p) or len(p.split()) <= 3:
                    cur.location = cur.location or p
        elif is_degree:
            if cur is None or cur.degree:
                cur = new()
            cur.degree = line
        elif line:
            if cur is None:
                cur = new()
            if _is_location(line) and not cur.location:
                cur.location = line
            elif re.match(r"(?i)(relevant\s+)?course\s*work|courses", line):
                cur.details.append(line)
            elif not cur.institution and len(line.split()) <= 10:
                cur.institution = line
            else:
                cur.details.append(line)
        if cur is None and (dates or score):
            cur = new()
        if cur is not None:
            cur.dates = cur.dates or dates
            cur.score = cur.score or score
    return out


def parse_skills(lines: list[str]) -> list[SkillGroup]:
    groups: list[SkillGroup] = []
    for raw in lines:
        line = _strip_bullet(raw)
        prefix, sep, rest = line.partition(":")
        if sep and 0 < len(prefix.split()) <= 4 and rest.strip():
            groups.append(SkillGroup(category=prefix.strip(), items=_split_items(rest)))
            continue
        items = _split_items(line)
        if len(items) == 1 and len(line.split()) > 4:
            items = [w for w in line.split() if len(w) <= 20]
        if groups and (groups[-1].category is not None or raw[:1].islower()):
            groups[-1].items.extend(items)
        elif groups and groups[-1].category is None:
            groups[-1].items.extend(items)
        else:
            groups.append(SkillGroup(category=None, items=items))
    return groups


def parse_list_section(lines: list[str]) -> list[str]:
    items: list[str] = []
    for raw in lines:
        if _is_bullet(raw):
            items.append(_strip_bullet(raw))
        elif items and (raw[:1].islower() or not items[-1].endswith((".", ")")) and not _looks_like_title(raw)):
            items[-1] = f"{items[-1]} {raw}"
        else:
            items.append(raw)
    return [i for i in items if len(i) > 2]


def _attach_repo_links(profile: Profile, links: list[str]) -> None:
    """Match GitHub repo hyperlinks embedded in the PDF to projects by name."""
    repos = []
    for link in links:
        host, path = _host_path(_normalise_url(link))
        if "github.com" in host and len(path) >= 2:
            repos.append((re.sub(r"[^a-z0-9]", "", path[1].lower()), _normalise_url(link)))
    for proj in profile.projects:
        if proj.link or not proj.name:
            continue
        key = re.sub(r"[^a-z0-9]", "", proj.name.lower())
        for slug, url in repos:
            if slug and key and (slug in key or key in slug):
                proj.link = url
                break
