import io

from pypdf import PdfReader
from pypdf.errors import PdfReadError


class PdfError(ValueError):
    pass


def extract_text(pdf_bytes: bytes) -> str:
    """Return the plain text of a PDF, raising PdfError if it can't be read."""
    try:
        reader = PdfReader(io.BytesIO(pdf_bytes))
        text = "\n".join((page.extract_text() or "") for page in reader.pages)
    except (PdfReadError, ValueError, KeyError) as exc:
        raise PdfError(f"Could not read PDF: {exc}") from exc

    text = text.strip()
    if not text:
        raise PdfError("PDF has no extractable text (is it a scanned image?)")
    return text
