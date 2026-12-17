"""LLM path tests. The HTTP call is mocked, so no API key or network is needed."""
from pathlib import Path

from backend.config import Config
from backend.models import Profile, SkillGroup
from backend.services import llm_parser
from backend.services.resume_service import ResumeService

SAMPLE = (Path(__file__).resolve().parent.parent / "samples" / "alex_sharma_fullstack.pdf").read_bytes()


def make_service(tmp_path):
    cfg = Config()
    cfg.output_dir = tmp_path
    cfg.llm_provider, cfg.gemini_api_key = "gemini", "test-key"
    return ResumeService(cfg)


def test_falls_back_to_rules_when_llm_fails(tmp_path, monkeypatch):
    def boom(text, cfg):
        raise llm_parser.LLMError("network down")
    monkeypatch.setattr(llm_parser, "parse_with_llm", boom)
    result = make_service(tmp_path).generate(SAMPLE, "cv.pdf")
    assert result.parser == "rule-based"
    assert result.profile.name == "Alex Sharma"
    assert any("built-in parser" in w for w in result.warnings)


def test_llm_output_is_grounded_and_merged(tmp_path, monkeypatch):
    fake = Profile(name="Alex Sharma", headline="Full Stack Developer",
                   skills=[SkillGroup(category="Languages", items=["Python", "Rust"])])  # Rust is NOT in the resume
    monkeypatch.setattr(llm_parser, "parse_with_llm", lambda text, cfg: fake)
    result = make_service(tmp_path).generate(SAMPLE, "cv.pdf")
    assert result.parser == "llm:gemini"
    assert result.profile.skills[0].items == ["Python"]  # hallucinated skill removed
    assert result.profile.contact.email == "alex.sharma@example.com"  # filled from regex extraction


def test_extract_json_handles_code_fences():
    assert llm_parser._extract_json('```json\n{"name": "A"}\n```') == '{"name": "A"}'
