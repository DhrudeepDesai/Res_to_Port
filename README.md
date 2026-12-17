# Folio: Resume → Portfolio

Upload a PDF resume and get a polished, responsive personal portfolio website, with no manual data entry.

Folio reads the PDF, pulls out the name, headline, contact links, education, experience, projects, skills,
certifications and achievements, organises them into a structured profile, and renders a static, self-contained
portfolio site that you can preview, open in a new tab, or download as a single HTML file and host anywhere.

![Upload screen](docs/screenshots/01-upload.png)

| Generated portfolio (desktop) | Mobile | Dark mode |
|---|---|---|
| ![Portfolio hero](docs/screenshots/06-portfolio-hero.png) | ![Mobile](docs/screenshots/09-portfolio-mobile.png) | ![Dark](docs/screenshots/08-portfolio-dark.png) |

More screenshots: [result preview](docs/screenshots/03-result-preview.png) ·
[mobile preview toggle](docs/screenshots/04-result-mobile-preview.png) ·
[extracted data view](docs/screenshots/05-extracted-data.png) ·
[error handling](docs/screenshots/02-error-invalid-file.png) ·
[full portfolio page](docs/screenshots/07-portfolio-full.png)

---

## Quick start

Requires **Python 3.10+**. No Node build step, no database, no API key.

```bash
git clone <this-repo-url> resume-to-portfolio
cd resume-to-portfolio
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python run.py
```

Open **http://127.0.0.1:5000**, drop in a PDF resume (or click one of the sample resumes), and the portfolio
appears in a few hundred milliseconds.

Run the tests:

```bash
pip install -r requirements-dev.txt
pytest
```

Docker alternative: `docker build -t folio . && docker run -p 5000:5000 folio`

---

## Features

| Requirement | How it is met |
|---|---|
| **Resume upload** | Drag-and-drop or file picker; client-side type/size checks; upload via `multipart/form-data`. |
| **Resume parsing** | `pdfplumber` extracts text **and embedded hyperlinks** (so a "LinkedIn" label that is only a link still yields the URL). A rule-based parser identifies sections and entries. An optional LLM parser can be switched on with an API key. |
| **Backend processing** | Data is validated into a typed `Profile` schema (Pydantic), de-duplicated, and empty entries are pruned. |
| **Portfolio generation** | Jinja2 renders one self-contained HTML file (inline CSS/JS, no external requests), saved under `generated/<id>/`. |
| **User interface** | Clean upload flow with step-by-step progress, live preview in a browser frame, desktop/mobile preview toggle, and an "Extracted data" tab showing exactly what was found. |
| **Responsiveness** | Both the app and the generated portfolio are fully responsive (tested at 390 px and 1440 px). The portfolio also has dark mode, print styles and reduced-motion support. |
| **Error handling** | Wrong file type, renamed non-PDFs, corrupt or password-protected PDFs, scanned/image-only PDFs, oversized files, too many pages, missing upload, unknown portfolio IDs and LLM outages each give a clear, specific message. |
| **Missing information** | Sections with no data are not rendered at all (nav links included). Nothing is invented: a resume without a headline gets no headline. |

---

## How it works

```
 Browser (frontend/)                    Flask backend (backend/)
 ───────────────────                    ────────────────────────────────────────────────────────────
 index.html + app.js   POST /api/portfolios
 drag & drop PDF  ───────────────────▶  1. validate    extension, %PDF magic bytes, size, page count
                                        2. extract     pdfplumber → text lines + hyperlink annotations
                                        3. parse       rule-based parser  ──(optional)──▶ LLM parser
                                                       └─ merge + grounding check (drop facts not in the PDF)
                                        4. structure   Pydantic Profile → prune empty sections
                                        5. render      Jinja2 → generated/<id>/index.html + profile.json
                ◀───────────────────    201 { id, profile, sections, warnings, portfolio_url, download_url }
 iframe preview  ── GET /portfolio/<id>/
 download        ── GET /api/portfolios/<id>/download
```

### Parsing approach

Resumes vary a lot, so the parser works in layers and stays conservative:

1. **Sectioning.** Each line is normalised (case, `&`, punctuation, letter-spaced headings like `E D U C A T I O N`)
   and matched against ~100 known heading aliases ("Work Experience", "Internships", "Positions of Responsibility"…).
   Exact matching on short lines avoids false positives from body text.
2. **Header block.** Everything above the first heading is scanned for the name (first non-contact line),
   headline (next short line), and contact details via regexes for email, phone, URLs and `City, State` locations.
   PDF link annotations add LinkedIn/GitHub/portfolio URLs that aren't visible as text.
3. **Entries.** Experience and project lines are grouped into entries: bullets belong to the current entry,
   wrapped bullet lines are re-joined, and non-bullet title lines start a new entry. Dates (`May 2025 – Jul 2025`,
   `2022 – Present`…), locations, tech stacks (`| React, Node.js`, `Tech Stack: …`, `(React, Node)`) and links
   are pulled out of title lines. Role vs. organisation is decided with keyword lists (Intern, Engineer… vs.
   Pvt Ltd, Labs, University…).
4. **Education** uses institution and degree keywords (B.Tech, Class XII, CBSE…) plus CGPA/percentage detection.
5. **Skills** keep their categories when written as `Category: a, b, c`.
6. **GitHub repo links** embedded in the PDF are matched to projects by name.

**Optional AI parsing.** Setting `LLM_PROVIDER` and a key (Gemini, OpenAI or Anthropic, called over plain HTTPS,
no SDKs) sends the text to an LLM with a strict JSON schema and "never invent" rules. The result is still
validated by Pydantic, merged with the regex results (which are more reliable for emails and URLs), and
**grounded**: skills, tech tags, name and email that don't appear in the resume text are dropped. If the LLM call
fails for any reason, the app falls back to the rule-based parser and shows a warning; the upload never fails
because of the AI step.

### Design decisions

- **Flask + vanilla JS, no build step.** One `pip install` and one command to run, which keeps setup reliable
  for reviewers. The UI is small enough that a framework would add tooling without adding value.
- **Server-side rendering of the portfolio with Jinja2.** One template is the single source of truth, the output is
  a real static site (fast, SEO-friendly, works with JS disabled), and the same file is what users download.
  Jinja autoescaping plus an `http(s)`/`mailto`-only URL filter prevent injected HTML or `javascript:` links.
- **Works offline by default; AI is an enhancement.** Reviewers can run it without keys, and the behaviour is
  deterministic and testable.
- **No database** (not required). Each portfolio is a folder with `index.html` and `profile.json`; IDs are random
  12-hex strings validated by regex, which also blocks path traversal.

---

## API

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/health` | Status, active parser and upload limit. |
| `POST` | `/api/portfolios` | Form field `resume` (PDF). Returns `201` with the structured profile and URLs. |
| `GET` | `/api/portfolios/<id>` | The stored structured profile. |
| `GET` | `/api/portfolios/<id>/download` | The portfolio as an HTML attachment. |
| `GET` | `/portfolio/<id>/` | The generated portfolio website. |

```bash
curl -F "resume=@samples/alex_sharma_fullstack.pdf" http://127.0.0.1:5000/api/portfolios
```

Errors always use one shape: `{"error": {"code": "invalid_file", "message": "Only PDF files are supported…"}}`

| Situation | Status | Code |
|---|---|---|
| No file, empty file, wrong extension, not really a PDF, corrupt/encrypted PDF, too many pages | 400 | `invalid_file` |
| File over the size limit | 413 | `file_too_large` |
| PDF has no text layer (scanned image) | 422 | `extraction_failed` |
| Unknown portfolio | 404 | `not_found` |
| Unexpected server error | 500 | `internal_error` (details logged, not exposed) |

---

## Configuration

Copy `.env.example` to `.env`. All settings are optional.

| Variable | Default | Purpose |
|---|---|---|
| `PORT` / `HOST` | `5000` / `127.0.0.1` | Server address |
| `MAX_UPLOAD_MB` | `5` | Upload size limit |
| `MAX_PAGES` | `10` | Maximum resume pages |
| `LLM_PROVIDER` | *(empty)* | `gemini`, `openai` or `anthropic` to enable AI parsing |
| `GEMINI_API_KEY` / `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` | *(empty)* | Key for the chosen provider |
| `LLM_MODEL` | provider default | Override the model name |

API keys are read from the environment only. `.env` is git-ignored and never committed.

---

## Project structure

```
├── run.py                      # entry point: python run.py
├── backend/
│   ├── app.py                  # Flask app factory, routes, JSON error handlers
│   ├── config.py               # env-based configuration
│   ├── errors.py               # typed errors → HTTP status codes
│   ├── models.py               # Pydantic Profile schema + pruning
│   ├── services/
│   │   ├── pdf_extractor.py    # validation + pdfplumber text/link extraction
│   │   ├── heuristic_parser.py # rule-based section & entry parser
│   │   ├── llm_parser.py       # optional Gemini/OpenAI/Anthropic parser
│   │   ├── resume_service.py   # pipeline orchestration, merge, grounding, storage
│   │   └── renderer.py         # Jinja2 rendering + safe URL filters
│   └── templates/portfolio.html  # the generated site (self-contained)
├── frontend/                   # upload app: index.html, styles.css, app.js
├── samples/                    # synthetic demo resumes + generator script
├── tests/                      # pytest: parser, API, LLM fallback (33 tests)
├── scripts/take_screenshots.py # regenerates docs/screenshots with Playwright
└── docs/screenshots/
```

---

## Testing

`pytest` runs 33 tests covering:

- parsing of four differently formatted sample resumes (headers, contact links hidden in PDF annotations,
  wrapped bullets, grouped skills, education scores, alternative section names);
- the full HTTP flow: upload → JSON → portfolio page → download;
- every error path (fake PDFs, corrupt files, scanned PDFs, oversize, path traversal);
- HTML escaping of hostile resume content;
- LLM fallback and hallucination grounding, with the HTTP call mocked (no key needed).

The sample resumes in `samples/` are synthetic: the people and companies are fictional.
Regenerate them with `python samples/generate_samples.py`.

---

## Limitations and next steps

- The rule-based parser handles common single-column resumes well; heavily designed or multi-column layouts
  can mix text across columns. Enabling an LLM provider handles those much better.
- Image-only (scanned) PDFs are rejected with a clear message; OCR (e.g. Tesseract) would be the next addition.
- Possible extensions: an edit-before-publish step, multiple themes, profile photo extraction, and one-click
  deploy of the generated site (GitHub Pages / Netlify).

## Use of AI tools

AI coding assistants were used during development, as the assessment permits. All code was reviewed, run and
covered by the automated tests above.
