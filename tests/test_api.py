"""API tests: the full upload -> portfolio flow plus error handling."""
import io
from pathlib import Path

import pytest
from reportlab.pdfgen import canvas

from backend.app import create_app
from backend.config import Config

SAMPLES = Path(__file__).resolve().parent.parent / "samples"


@pytest.fixture()
def client(tmp_path):
    cfg = Config()
    cfg.output_dir = tmp_path
    cfg.llm_provider = ""  # tests never call an external API
    app = create_app(cfg)
    app.testing = True
    return app.test_client()


def upload(client, data: bytes, name="resume.pdf"):
    return client.post("/api/portfolios", data={"resume": (io.BytesIO(data), name)},
                       content_type="multipart/form-data")


def test_health(client):
    assert client.get("/api/health").get_json()["status"] == "ok"


def test_end_to_end(client):
    res = upload(client, (SAMPLES / "alex_sharma_fullstack.pdf").read_bytes())
    assert res.status_code == 201
    body = res.get_json()
    assert body["profile"]["name"] == "Alex Sharma"
    assert body["sections"]["projects"] == 3

    page = client.get(body["portfolio_url"])
    assert page.status_code == 200
    html = page.get_data(as_text=True)
    assert "Alex" in html and "Analytics Dashboard" in html and 'id="experience"' in html

    dl = client.get(body["download_url"])
    assert dl.status_code == 200
    assert "attachment" in dl.headers["Content-Disposition"]
    assert "alex-sharma-portfolio.html" in dl.headers["Content-Disposition"]

    again = client.get(f"/api/portfolios/{body['id']}")
    assert again.get_json()["profile"]["name"] == "Alex Sharma"


def test_missing_sections_are_not_rendered(client):
    body = upload(client, (SAMPLES / "rohan_mehta_minimal.pdf").read_bytes()).get_json()
    html = client.get(body["portfolio_url"]).get_data(as_text=True)
    assert 'id="experience"' not in html
    assert 'id="recognition"' not in html
    assert 'id="about"' not in html
    assert 'id="projects"' in html


def test_rejects_non_pdf_extension(client):
    res = upload(client, b"hello", name="resume.docx")
    assert res.status_code == 400
    assert res.get_json()["error"]["code"] == "invalid_file"


def test_rejects_fake_pdf(client):
    res = upload(client, b"this is not really a pdf", name="resume.pdf")
    assert res.status_code == 400
    assert "not a valid PDF" in res.get_json()["error"]["message"]


def test_rejects_corrupt_pdf(client):
    res = upload(client, b"%PDF-1.7\n garbage garbage", name="resume.pdf")
    assert res.status_code == 400


def test_rejects_empty_and_missing(client):
    assert upload(client, b"").status_code == 400
    assert client.post("/api/portfolios").status_code == 400


def test_rejects_scanned_pdf_without_text(client):
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    c.rect(100, 100, 300, 400, fill=1)  # an "image" with no text layer
    c.save()
    res = upload(client, buf.getvalue())
    assert res.status_code == 422
    assert res.get_json()["error"]["code"] == "extraction_failed"


def test_rejects_oversized_file(client):
    big = b"%PDF-1.4\n" + b"0" * (6 * 1024 * 1024)
    assert upload(client, big).status_code == 413


def test_unknown_portfolio_and_path_traversal(client):
    assert client.get("/portfolio/000000000000/").status_code == 404
    assert client.get("/api/portfolios/..%2F..%2Fetc/download").status_code == 404


def test_html_is_escaped(client, tmp_path):
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    y = 800
    for line in ["<script>alert(1)</script> Doe", "PROJECTS", "Evil <img src=x onerror=alert(1)> | React",
                 "• Did things to test escaping of user content safely.", "SKILLS", "Python, Go"]:
        c.drawString(50, y, line)
        y -= 20
    c.save()
    body = upload(client, buf.getvalue()).get_json()
    html = client.get(body["portfolio_url"]).get_data(as_text=True)
    assert "<img src=x" not in html
    assert "<script>alert" not in html
