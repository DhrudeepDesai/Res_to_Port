"""Flask application: REST API + serves the upload UI and generated portfolios."""
from __future__ import annotations

import logging

from flask import Flask, jsonify, request, send_file, send_from_directory
from werkzeug.exceptions import HTTPException, RequestEntityTooLarge

from .config import Config
from .errors import AppError, InvalidFileError, NotFoundError
from .services.llm_parser import llm_enabled
from .services.resume_service import ResumeService

log = logging.getLogger(__name__)


def create_app(cfg: Config | None = None) -> Flask:
    cfg = cfg or Config()
    app = Flask(__name__, static_folder=None)
    # Werkzeug rejects bodies above this before they are read into memory.
    app.config["MAX_CONTENT_LENGTH"] = cfg.max_upload_bytes + 64 * 1024
    service = ResumeService(cfg)
    app.extensions["resume_service"] = service

    # ------------------------------------------------------------------ API
    @app.get("/api/health")
    def health():
        return jsonify(status="ok", parser="llm:" + cfg.llm_provider if llm_enabled(cfg) else "rule-based",
                       max_upload_mb=cfg.max_upload_mb)

    @app.post("/api/portfolios")
    def create_portfolio():
        file = request.files.get("resume")
        if file is None or not file.filename:
            raise InvalidFileError("No file received. Attach a PDF in the 'resume' form field.")
        result = service.generate(file.read(), file.filename)
        return jsonify(
            id=result.id,
            parser=result.parser,
            warnings=result.warnings,
            timings_ms=result.timings_ms,
            sections=result.profile.section_counts(),
            profile=result.profile.model_dump(),
            portfolio_url=f"/portfolio/{result.id}/",
            download_url=f"/api/portfolios/{result.id}/download",
        ), 201

    @app.get("/api/portfolios/<portfolio_id>")
    def get_portfolio(portfolio_id: str):
        profile = service.load_profile(portfolio_id)
        return jsonify(id=portfolio_id, profile=profile.model_dump(), portfolio_url=f"/portfolio/{portfolio_id}/")

    @app.get("/api/portfolios/<portfolio_id>/download")
    def download_portfolio(portfolio_id: str):
        path = service.portfolio_path(portfolio_id)
        profile = service.load_profile(portfolio_id)
        slug = "-".join((profile.name or "portfolio").lower().split())
        slug = "".join(ch for ch in slug if ch.isalnum() or ch == "-") or "portfolio"
        return send_file(path, as_attachment=True, download_name=f"{slug}-portfolio.html", mimetype="text/html")

    # ------------------------------------------------------- generated sites
    @app.get("/portfolio/<portfolio_id>/")
    def view_portfolio(portfolio_id: str):
        return send_file(service.portfolio_path(portfolio_id), mimetype="text/html")

    # ------------------------------------------------------------- frontend
    @app.get("/samples/<path:filename>")
    def sample_resume(filename: str):
        if not filename.lower().endswith(".pdf"):
            raise NotFoundError("Sample not found.")
        return send_from_directory(cfg.samples_dir, filename)

    @app.get("/")
    def index():
        return send_from_directory(cfg.frontend_dir, "index.html")

    @app.get("/<path:filename>")
    def frontend_assets(filename: str):
        return send_from_directory(cfg.frontend_dir, filename)

    # --------------------------------------------------------------- errors
    @app.errorhandler(AppError)
    def handle_app_error(err: AppError):
        return jsonify(err.to_dict()), err.status_code

    @app.errorhandler(RequestEntityTooLarge)
    def handle_too_large(_err):
        return jsonify(error={"code": "file_too_large",
                              "message": f"File is larger than {cfg.max_upload_mb} MB."}), 413

    @app.errorhandler(HTTPException)
    def handle_http(err: HTTPException):
        if request.path.startswith("/api/"):
            return jsonify(error={"code": err.name.lower().replace(" ", "_"), "message": err.description}), err.code
        return err

    @app.errorhandler(Exception)
    def handle_unexpected(err: Exception):
        log.exception("Unhandled error")
        return jsonify(error={"code": "internal_error",
                              "message": "Something went wrong while processing the resume. Please try again."}), 500

    return app
