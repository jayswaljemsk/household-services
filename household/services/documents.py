"""Checks on files that professionals upload."""

from dataclasses import dataclass

from flask import current_app
from werkzeug.datastructures import FileStorage
from werkzeug.utils import secure_filename

from ..errors import InvalidInput

# The type is decided by the first bytes of the file, never by its name.
SIGNATURES = {
    b"%PDF-": ("application/pdf", "pdf"),
    b"\x89PNG\r\n\x1a\n": ("image/png", "png"),
    b"\xff\xd8\xff": ("image/jpeg", "jpg"),
}


@dataclass(frozen=True)
class CheckedFile:
    filename: str
    content_type: str
    data: bytes

    def as_columns(self) -> dict:
        return {
            "filename": self.filename,
            "content_type": self.content_type,
            "size_bytes": len(self.data),
            "data": self.data,
        }


def check_upload(upload: FileStorage | None) -> CheckedFile:
    if not upload or not upload.filename:
        raise InvalidInput("Attach a PDF, PNG or JPG that shows your ID or certificate.")

    limit = current_app.config["MAX_DOCUMENT_BYTES"]
    data = upload.stream.read(limit + 1)
    if len(data) > limit:
        raise InvalidInput(f"The file is too big. The limit is {limit // (1024 * 1024)} MB.")

    for signature, (content_type, extension) in SIGNATURES.items():
        if data.startswith(signature):
            stem = secure_filename(upload.filename).rsplit(".", 1)[0][:80] or "document"
            return CheckedFile(f"{stem}.{extension}", content_type, data)
    raise InvalidInput("That file is not a PDF, PNG or JPG.")
