import re
from collections import Counter
from functools import lru_cache
from pathlib import Path

import fitz
from docx import Document as DocxDocument
from lingua import Language, LanguageDetectorBuilder

from app.config import settings


SUPPORTED_EXTENSIONS = {".txt", ".pdf", ".docx", ".png", ".jpg", ".jpeg"}

_RULE_LINE = re.compile(r"[_\-=·.\s]{3,}")
_PAGE_NUMBER = re.compile(r"\d{1,5}")


def clean_pages(pages: list[str]) -> str:
    """Join page texts, dropping what is page furniture rather than content.

    Running headers and footers repeat on most pages; left in, they end up in
    every chunk and drown out what the chunk is actually about.
    """
    line_pages = Counter(
        line.strip()
        for page in pages
        for line in set(page.splitlines())
        if line.strip()
    )
    repeated = {
        line
        for line, count in line_pages.items()
        if len(pages) >= 3 and count >= 0.6 * len(pages)
    }

    cleaned = []
    for page in pages:
        lines = [line.strip() for line in page.splitlines()]
        lines = [
            line
            for line in lines
            if line and line not in repeated and not _RULE_LINE.fullmatch(line)
        ]
        # A bare number at the very top or bottom of a page is its page number.
        if lines and _PAGE_NUMBER.fullmatch(lines[0]):
            lines = lines[1:]
        if lines and _PAGE_NUMBER.fullmatch(lines[-1]):
            lines = lines[:-1]
        cleaned.append("\n".join(lines))
    return "\n".join(cleaned)


class OCRUnavailableError(RuntimeError):
    """Image OCR is not installed (e.g. on small hosted deployments)."""


class DocumentProcessor:
    def __init__(self):
        self._ocr_reader = None

        self.language_detector = shared_language_detector()

    @staticmethod
    def build_language_detector():
        builder = LanguageDetectorBuilder.from_languages(
            Language.ENGLISH,
            Language.GERMAN,
            Language.FRENCH,
            Language.SPANISH,
        )
        # Low-accuracy mode uses ~45 MB instead of ~215 MB, for small hosts.
        if settings.LANGUAGE_DETECTION_LOW_MEMORY:
            builder = builder.with_low_accuracy_mode()
        return builder.build()

    @property
    def ocr_reader(self):
        # EasyOCR loads large models, so only pay for it on the first image.
        if self._ocr_reader is None:
            try:
                from easyocr import Reader
            except ImportError as exc:
                raise OCRUnavailableError(
                    "Reading text from images is not available on this server."
                ) from exc

            self._ocr_reader = Reader(["en"], gpu=False)
        return self._ocr_reader

    def extract_text(self, file_path: str) -> str:
        path = Path(file_path)

        suffix = path.suffix.lower()

        if suffix == ".txt":
            return path.read_text(errors="ignore")

        elif suffix == ".pdf":
            return self.extract_pdf_text(file_path)

        elif suffix == ".docx":
            return self.extract_docx_text(file_path)

        elif suffix in [".png", ".jpg", ".jpeg"]:
            return self.extract_image_text(file_path)

        return ""

    def extract_pdf_text(self, file_path: str) -> str:
        with fitz.open(file_path) as document:
            pages = [page.get_text() for page in document]
        return clean_pages(pages)

    def extract_docx_text(self, file_path: str) -> str:
        document = DocxDocument(file_path)

        return "\n".join(
            [paragraph.text for paragraph in document.paragraphs]
        )

    def extract_image_text(self, file_path: str) -> str:
        results = self.ocr_reader.readtext(file_path)

        return "\n".join([result[1] for result in results])

    def detect_language(self, text: str) -> str:
        if not text.strip():
            return "unknown"

        detected = self.language_detector.detect_language_of(text)

        if not detected:
            return "unknown"

        return detected.iso_code_639_1.name.lower()

@lru_cache(maxsize=1)
def shared_language_detector():
    """One detector per process: each holds its language models in memory."""
    return DocumentProcessor.build_language_detector()


def detect_language(text: str) -> str:
    """ISO 639-1 code of the text's language, or "unknown"; shared with the query path."""
    if not text.strip():
        return "unknown"
    detected = shared_language_detector().detect_language_of(text)
    return detected.iso_code_639_1.name.lower() if detected else "unknown"
