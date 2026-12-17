"""Generates the synthetic demo resumes in this folder (all people and companies are fictional).

    python samples/generate_samples.py
"""
from pathlib import Path

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

OUT = Path(__file__).resolve().parent
W, H = A4
M = 50  # margin


class Writer:
    def __init__(self, path: Path, accent="#1f3a5f"):
        self.c = canvas.Canvas(str(path), pagesize=A4)
        self.y = H - M
        self.accent = HexColor(accent)

    def _need(self, h):
        if self.y - h < M:
            self.c.showPage()
            self.y = H - M

    def text(self, s, size=10, font="Helvetica", gap=4, x=M, color=None, link=None):
        self._need(size + gap)
        self.c.setFont(font, size)
        self.c.setFillColor(color or HexColor("#222222"))
        self.c.drawString(x, self.y - size, s)
        if link:
            wid = self.c.stringWidth(s, font, size)
            self.c.linkURL(link, (x, self.y - size - 2, x + wid, self.y + 2), relative=0)
        self.y -= size + gap

    def row(self, left, right, size=10.5, font="Helvetica-Bold"):
        self._need(size + 4)
        self.c.setFont(font, size)
        self.c.setFillColor(HexColor("#111111"))
        self.c.drawString(M, self.y - size, left)
        self.c.setFont("Helvetica", 9.5)
        self.c.drawRightString(W - M, self.y - size, right)
        self.y -= size + 4

    def heading(self, s):
        self.y -= 8
        self._need(24)
        self.text(s.upper(), size=11.5, font="Helvetica-Bold", color=self.accent, gap=3)
        self.c.setStrokeColor(self.accent)
        self.c.line(M, self.y, W - M, self.y)
        self.y -= 6

    def bullet(self, s, size=9.8, width=95):
        words, line, lines = s.split(), "", []
        for w in words:
            if len(line) + len(w) + 1 > width:
                lines.append(line)
                line = w
            else:
                line = f"{line} {w}".strip()
        lines.append(line)
        for i, ln in enumerate(lines):
            self.text(("•  " if i == 0 else "   ") + ln, size=size, x=M + 8, gap=3)

    def links(self, parts, size=9.5):
        """Draw 'a | b | c' with clickable segments: parts = [(label, url|None)]."""
        self._need(size + 6)
        x = M
        self.c.setFont("Helvetica", size)
        for i, (label, url) in enumerate(parts):
            if i:
                self.c.setFillColor(HexColor("#888888"))
                self.c.drawString(x, self.y - size, "  |  ")
                x += self.c.stringWidth("  |  ", "Helvetica", size)
            self.c.setFillColor(HexColor("#222222"))
            self.c.drawString(x, self.y - size, label)
            wid = self.c.stringWidth(label, "Helvetica", size)
            if url:
                self.c.linkURL(url, (x, self.y - size - 2, x + wid, self.y + 2), relative=0)
            x += wid
        self.y -= size + 6

    def save(self):
        self.c.save()


def alex():
    w = Writer(OUT / "alex_sharma_fullstack.pdf")
    w.text("ALEX SHARMA", size=22, font="Helvetica-Bold", gap=6, color=HexColor("#1f3a5f"))
    w.text("Full Stack Developer", size=12, gap=6)
    w.links([("alex.sharma@example.com", "mailto:alex.sharma@example.com"), ("+91 98765 43210", None),
             ("Jaipur, Rajasthan", None), ("LinkedIn", "https://www.linkedin.com/in/alex-sharma-demo"),
             ("GitHub", "https://github.com/alexsharma-demo"), ("alexsharma.dev", "https://alexsharma.dev")])

    w.heading("Summary")
    w.bullet("Full stack developer who enjoys turning ideas into fast, accessible web products. Experienced "
             "with React, Node.js and Python, and comfortable owning features from database schema to UI polish.",
             width=110)
    w.heading("Experience")
    w.row("Software Engineering Intern | Northwind Labs Pvt. Ltd.", "May 2025 – Jul 2025")
    w.text("Bengaluru, India", size=9.5, font="Helvetica-Oblique")
    w.bullet("Built a real-time order tracking dashboard in React and WebSockets used by 40+ operations staff.")
    w.bullet("Reduced API p95 latency by 38% by adding Redis caching and query indexes to the Node.js service.")
    w.bullet("Wrote integration tests with Jest and Supertest, raising coverage of the billing module from 41% to 78%.")
    w.row("Web Developer Intern | Brightpath Education", "Dec 2024 – Feb 2025")
    w.text("Remote", size=9.5, font="Helvetica-Oblique")
    w.bullet("Migrated the marketing site from jQuery to Next.js, improving Lighthouse performance from 62 to 95.")
    w.bullet("Implemented a CMS-driven blog with incremental static regeneration and automated sitemaps.")

    w.heading("Projects")
    w.row("Analytics Dashboard | React, TypeScript, FastAPI, PostgreSQL", "2025")
    w.bullet("Self-serve analytics tool that turns CSV uploads into shareable interactive charts.")
    w.bullet("Implemented role-based access control and scheduled email reports with Celery.")
    w.row("Career Platform | Next.js, Node.js, MongoDB", "2024")
    w.bullet("Job discovery platform for students with resume-based matching and application tracking.")
    w.bullet("Served 1,200+ monthly users from campus during the placement season.")
    w.text("Link: github.com/alexsharma-demo/career-platform", size=9.5, x=M + 8)
    w.row("DevNotes CLI | Python, SQLite", "2023")
    w.bullet("Command-line note manager with full-text search, tags and Markdown export.")

    w.heading("Technical Skills")
    w.text("Languages: JavaScript, TypeScript, Python, Java, SQL", size=9.8)
    w.text("Frontend: React, Next.js, Tailwind CSS, Redux", size=9.8)
    w.text("Backend: Node.js, Express, FastAPI, REST APIs, GraphQL", size=9.8)
    w.text("Databases & Tools: PostgreSQL, MongoDB, Redis, Docker, Git, AWS", size=9.8)

    w.heading("Education")
    w.row("Indian Institute of Information Technology Kota", "2022 – 2026")
    w.text("B.Tech in Computer Science and Engineering | CGPA: 8.7/10", size=9.8)
    w.row("Delhi Public School, Jaipur", "2020 – 2022")
    w.text("Class XII (CBSE) | 94.2%", size=9.8)

    w.heading("Certifications")
    w.bullet("AWS Certified Cloud Practitioner – Amazon Web Services (2025)")
    w.bullet("Meta Front-End Developer Professional Certificate – Coursera (2024)")
    w.heading("Achievements")
    w.bullet("Winner, Smart India Hackathon 2024 (software edition) among 120+ teams.")
    w.bullet("Rated 1850 (Expert) on Codeforces; solved 600+ problems across platforms.")
    w.save()


def priya():
    w = Writer(OUT / "priya_verma_data.pdf", accent="#7a2e3b")
    w.text("Priya Verma", size=20, font="Helvetica-Bold", gap=6)
    w.text("priya.verma@example.org  •  +91-91234-56789  •  github.com/priyaverma-demo  •  Kota, Rajasthan", size=9.5, gap=8)

    w.heading("Education")
    w.row("B.Tech, Electronics and Communication Engineering", "Aug 2023 – Present")
    w.text("Indian Institute of Information Technology Kota  |  CGPA 9.1/10", size=9.8)
    w.bullet("Relevant coursework: Machine Learning, Probability & Statistics, Data Structures, DBMS")

    w.heading("Internships")
    w.row("Data Science Intern, Tidewater Analytics", "Jun 2025 – Aug 2025")
    w.bullet("Built a churn prediction model (XGBoost) with 0.87 ROC-AUC on 250k customer records.")
    w.bullet("Automated weekly KPI reporting with Airflow and Pandas, saving the team about 6 hours a week.")

    w.heading("Projects")
    w.text("Crop Yield Predictor", size=10.5, font="Helvetica-Bold")
    w.text("Tech Stack: Python, scikit-learn, Streamlit", size=9.5, x=M + 8)
    w.bullet("Predicts district-level crop yield from rainfall and soil data; deployed as a Streamlit app.")
    w.text("Lecture Summariser", size=10.5, font="Helvetica-Bold")
    w.text("Tech Stack: PyTorch, Hugging Face Transformers, Flask", size=9.5, x=M + 8)
    w.bullet("Generates timestamped notes from lecture recordings using Whisper and a fine-tuned BART model.")

    w.heading("Skills")
    w.text("Python, R, SQL, Pandas, NumPy, scikit-learn, PyTorch, Tableau, Power BI, Git", size=9.8)

    w.heading("Positions of Responsibility")
    w.bullet("Lead, Data Science Club, IIIT Kota — organised 8 workshops for 300+ students.")
    w.bullet("Finalist, Amazon ML Challenge 2025 (Top 50 nationally).")
    w.save()


def rohan():
    w = Writer(OUT / "rohan_mehta_minimal.pdf", accent="#2f5d3a")
    w.text("Rohan Mehta", size=20, font="Helvetica-Bold", gap=6)
    w.text("rohan.mehta@example.net", size=9.5, gap=8)
    w.heading("Education")
    w.row("Indian Institute of Information Technology Kota", "2024 – 2028")
    w.text("B.Tech in Computer Science and Engineering", size=9.8)
    w.heading("Skills")
    w.text("C++, Python, HTML, CSS, JavaScript", size=9.8)
    w.heading("Projects")
    w.row("Weather Now | JavaScript, OpenWeather API", "2025")
    w.bullet("Responsive weather app with geolocation and a 5-day forecast.")
    w.save()


def jordan():
    """Classic US-style layout: right-aligned dates and locations on every entry line."""
    w = Writer(OUT / "jordan_lee_classic.pdf", accent="#222222")
    w.text("Jordan Lee", size=22, font="Helvetica-Bold")
    w.text("555-010-4477 | jordan.lee@example.edu | linkedin.com/in/jordanlee-demo | github.com/jordanlee-demo", size=9.5)
    w.heading("Education")
    w.row("Lakeside State University", "Austin, TX")
    w.row("Bachelor of Science in Computer Science, Minor in Mathematics", "Aug. 2022 – May 2026",
          font="Helvetica-Oblique", size=9.5)
    w.heading("Experience")
    w.row("Undergraduate Research Assistant", "June 2025 – Present")
    w.row("Lakeside State University", "Austin, TX", font="Helvetica-Oblique", size=9.5)
    w.bullet("Built a REST API with FastAPI and PostgreSQL that stores data from the campus learning management system")
    w.bullet("Created dashboards in React that help instructors spot students who are falling behind")
    w.row("Backend Developer Intern", "May 2024 – Aug. 2024")
    w.row("Harbor Logistics Inc.", "Houston, TX", font="Helvetica-Oblique", size=9.5)
    w.bullet("Rewrote the shipment pricing service in Go, cutting average response time from 420 ms to 90 ms")
    w.heading("Projects")
    w.row("Gitstats | Python, Flask, React, PostgreSQL, Docker", "Jan. 2025 – Present")
    w.bullet("Full-stack app that analyses GitHub contribution data and visualises team activity")
    w.row("Pixel Arena | Java, LibGDX, Gradle", "Feb. 2024 – May 2024")
    w.bullet("2D multiplayer arena game with a custom tick-based networking layer")
    w.heading("Technical Skills")
    w.text("Languages: Java, Python, Go, C/C++, SQL (Postgres), JavaScript, HTML/CSS", size=9.8)
    w.text("Frameworks: React, Node.js, Flask, FastAPI, JUnit", size=9.8)
    w.text("Developer Tools: Git, Docker, GitHub Actions, VS Code", size=9.8)
    w.save()


if __name__ == "__main__":
    alex()
    priya()
    rohan()
    jordan()
    print("Sample resumes written to", OUT)
