"""Application errors that map cleanly onto HTTP responses."""


class AppError(Exception):
    status_code = 400
    code = "bad_request"

    def __init__(self, message: str, *, code: str | None = None, status_code: int | None = None):
        super().__init__(message)
        self.message = message
        if code:
            self.code = code
        if status_code:
            self.status_code = status_code

    def to_dict(self) -> dict:
        return {"error": {"code": self.code, "message": self.message}}


class InvalidFileError(AppError):
    status_code = 400
    code = "invalid_file"


class FileTooLargeError(AppError):
    status_code = 413
    code = "file_too_large"


class ExtractionError(AppError):
    """The PDF is valid but no usable text could be read (e.g. a scanned image)."""
    status_code = 422
    code = "extraction_failed"


class NotFoundError(AppError):
    status_code = 404
    code = "not_found"
