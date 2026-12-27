"""Bounded, shared text extraction for learner documents and chat attachments."""

from __future__ import annotations

import io
import logging
import shutil
import subprocess
import zipfile
from pathlib import PurePosixPath
from typing import Any

logger = logging.getLogger(__name__)

PDF_MIME = "application/pdf"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
ODS_MIME = "application/vnd.oasis.opendocument.spreadsheet"
ODT_MIME = "application/vnd.oasis.opendocument.text"
CSV_MIMES = {"text/csv", "text/tab-separated-values"}
TEXT_MIMES = {"text/plain", "text/markdown"}
IMAGE_MIMES = {"image/png", "image/jpeg", "image/webp", "image/gif"}
MAX_DOCX_ENTRIES = 1000
MAX_DOCX_IMAGE_COUNT = 10
MAX_DOCX_IMAGE_BYTES = 10 * 1024 * 1024
MAX_IMAGE_PIXELS = 30_000_000
MAX_OCR_PAGES = 10
HANDWRITING_IMAGE_PROMPT = (
    "Read this image as a handwritten or printed study document. Transcribe all visible text "
    "accurately, including handwriting. Preserve the original language, line breaks, headings, "
    "lists, labels, symbols, and mathematical equations. If a word or symbol is illegible, write "
    "[unclear] instead of guessing. For diagrams, include visible labels and only relationships "
    "that are clearly shown. Do not answer questions, solve problems, infer missing text, or "
    "invent details. Return only the transcription in useful Markdown."
)


class DocumentExtractionError(Exception):
    """A safe, actionable document extraction failure."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def extract_document_text(
    data: bytes,
    *,
    filename: str,
    content_type: str | None = None,
    max_chars: int = 40_000,
    max_pages: int = 30,
    max_archive_bytes: int = 50 * 1024 * 1024,
    ocr_languages: str = "eng",
    ocr_timeout_seconds: float = 20.0,
    ocr_dpi: int = 150,
) -> str:
    """Extract text from supported documents, OCR-ing scanned pages and embedded images."""
    if not data:
        raise DocumentExtractionError(
            "DOCUMENT_EXTRACTION_FAILED", "The uploaded document is empty."
        )
    if max_chars <= 0 or max_pages <= 0 or max_archive_bytes <= 0:
        raise ValueError("Document extraction limits must be positive.")
    if ocr_timeout_seconds <= 0 or ocr_dpi <= 0:
        raise ValueError("OCR timeout and DPI must be positive.")

    mime = (content_type or "").split(";", maxsplit=1)[0].strip().lower()
    suffix = PurePosixPath(filename).suffix.lower()
    if mime == PDF_MIME or suffix == ".pdf":
        return _extract_pdf(
            data,
            max_chars=max_chars,
            max_pages=max_pages,
            ocr_languages=ocr_languages,
            ocr_timeout_seconds=ocr_timeout_seconds,
            ocr_dpi=ocr_dpi,
        )[:max_chars]
    if mime == DOCX_MIME or suffix == ".docx":
        return _extract_docx(
            data,
            max_chars=max_chars,
            max_archive_bytes=max_archive_bytes,
            ocr_languages=ocr_languages,
            ocr_timeout_seconds=ocr_timeout_seconds,
        )[:max_chars]
    if mime == ODT_MIME or suffix == ".odt":
        return _extract_odt(
            data,
            max_chars=max_chars,
            max_archive_bytes=max_archive_bytes,
        )[:max_chars]
    if mime == XLSX_MIME or suffix == ".xlsx":
        from api.api.v1.chat import _extract_xlsx_text

        text = _extract_xlsx_text(data)
        if not text:
            raise DocumentExtractionError(
                "DOCUMENT_EXTRACTION_FAILED",
                "The XLSX spreadsheet could not be read or has no cell values.",
            )
        return text[:max_chars]
    if mime == ODS_MIME or suffix == ".ods":
        from api.api.v1.chat import _extract_ods_text

        text = _extract_ods_text(data)
        if not text:
            raise DocumentExtractionError(
                "DOCUMENT_EXTRACTION_FAILED",
                "The ODS spreadsheet could not be read or has no cell values.",
            )
        return text[:max_chars]
    if mime in CSV_MIMES or suffix in {".csv", ".tsv"}:
        from api.api.v1.chat import _extract_csv_text

        delimiter = "\t" if (mime == "text/tab-separated-values" or suffix == ".tsv") else ","
        return _extract_csv_text(data, delimiter=delimiter)[:max_chars]
    if mime in IMAGE_MIMES or suffix in {".png", ".jpg", ".jpeg", ".webp", ".gif"}:
        image_mime = (
            mime
            if mime in IMAGE_MIMES
            else {
                ".png": "image/png",
                ".jpg": "image/jpeg",
                ".jpeg": "image/jpeg",
                ".webp": "image/webp",
                ".gif": "image/gif",
            }.get(suffix, "image/png")
        )
        recognized = _recognize_image_with_gemini(
            data,
            mime_type=image_mime,
            max_chars=max_chars,
        )
        if recognized and recognized.strip():
            return recognized.strip()[:max_chars]
        return _ocr_image(
            data,
            languages=ocr_languages,
            timeout_seconds=ocr_timeout_seconds,
        )[:max_chars]
    if mime in TEXT_MIMES or suffix in {".txt", ".md", ".markdown"}:
        try:
            return data.decode("utf-8-sig")[:max_chars]
        except UnicodeDecodeError as exc:
            raise DocumentExtractionError(
                "DOCUMENT_EXTRACTION_FAILED", "Text documents must use UTF-8 encoding."
            ) from exc

    raise DocumentExtractionError(
        "UNSUPPORTED_DOCUMENT_TYPE",
        "This document format is not supported for text extraction.",
    )


def _extract_pdf(
    data: bytes,
    *,
    max_chars: int,
    max_pages: int,
    ocr_languages: str,
    ocr_timeout_seconds: float,
    ocr_dpi: int,
) -> str:
    try:
        import fitz  # type: ignore[import-untyped]
    except ImportError as exc:
        raise DocumentExtractionError(
            "DOCUMENT_EXTRACTION_UNAVAILABLE",
            "PDF extraction is unavailable because PyMuPDF is not installed.",
        ) from exc

    try:
        document = fitz.open(stream=data, filetype="pdf")
        try:
            page_count = min(len(document), max_pages)
            sections: list[str] = []
            remaining = max_chars
            ocr_page_count = 0
            for index in range(page_count):
                page = document[index]
                page_text = page.get_text()
                text = page_text.strip() if isinstance(page_text, str) else ""
                if not text:
                    ocr_page_count += 1
                    if ocr_page_count > MAX_OCR_PAGES:
                        raise DocumentExtractionError(
                            "DOCUMENT_OCR_PAGE_LIMIT",
                            f"OCR is limited to {MAX_OCR_PAGES} scanned pages per document. "
                            "Split the PDF into smaller files and retry.",
                        )
                    pixmap = _render_pdf_page(page, fitz, dpi=ocr_dpi)
                    png_bytes = pixmap.tobytes("png")
                    if shutil.which("tesseract"):
                        text = _ocr_image(
                            png_bytes,
                            languages=ocr_languages,
                            timeout_seconds=ocr_timeout_seconds,
                        )
                    else:
                        text = _recognize_image_with_gemini(
                            png_bytes,
                            mime_type="image/png",
                            max_chars=remaining,
                        )
                        if not text:
                            text = _ocr_image(
                                png_bytes,
                                languages=ocr_languages,
                                timeout_seconds=ocr_timeout_seconds,
                            )
                if text:
                    section = f"[PDF page {index + 1}]\n{text}"[:remaining]
                    if section:
                        sections.append(section)
                        remaining -= len(section)
                if remaining <= 0:
                    break
            return "\n\n".join(sections).strip()
        finally:
            document.close()
    except DocumentExtractionError:
        raise
    except Exception as exc:
        logger.exception("PDF document extraction failed")
        raise DocumentExtractionError(
            "DOCUMENT_EXTRACTION_FAILED",
            "The PDF could not be read. Try exporting the document again.",
        ) from exc


def _render_pdf_page(page: Any, fitz: Any, *, dpi: int) -> Any:
    rect = page.rect
    width = float(rect.width)
    height = float(rect.height)
    if width <= 0 or height <= 0:
        raise DocumentExtractionError(
            "DOCUMENT_EXTRACTION_FAILED", "The PDF contains a page with invalid dimensions."
        )
    scale = min(dpi / 72.0, (MAX_IMAGE_PIXELS / (width * height)) ** 0.5)
    return page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)


def _recognize_image_with_gemini(data: bytes, *, mime_type: str, max_chars: int) -> str:
    """Use vision recognition for handwriting before falling back to conventional OCR."""
    from api.core.config import settings

    if not settings.gemini_api_key:
        return ""
    try:
        import google.genai as genai  # type: ignore[import-untyped]
        from google.genai import types as gtypes  # type: ignore[import-untyped]

        client = genai.Client(api_key=settings.gemini_api_key)
        image_part = gtypes.Part.from_bytes(data=data, mime_type=mime_type)
        prompt = HANDWRITING_IMAGE_PROMPT
        response = client.models.generate_content(
            model=settings.gemini_model or "gemini-2.5-flash",
            contents=[image_part, prompt],
            config=gtypes.GenerateContentConfig(temperature=0),
        )
        return (getattr(response, "text", None) or "").strip()[:max_chars]
    except Exception:
        logger.exception("Gemini handwritten-image recognition failed; falling back to OCR")
        return ""


def _ocr_image(data: bytes, *, languages: str, timeout_seconds: float) -> str:
    binary = shutil.which("tesseract")
    if not binary:
        raise DocumentExtractionError(
            "DOCUMENT_OCR_UNAVAILABLE",
            "OCR is not available on this server. Install Tesseract OCR and retry the document.",
        )
    try:
        result = subprocess.run(
            [binary, "stdin", "stdout", "-l", languages, "--psm", "3"],
            input=data,
            capture_output=True,
            check=False,
            timeout=timeout_seconds,
        )
    except subprocess.TimeoutExpired as exc:
        raise DocumentExtractionError(
            "DOCUMENT_OCR_TIMEOUT",
            "OCR took too long to process this page. Try a smaller or clearer document.",
        ) from exc
    except OSError as exc:
        raise DocumentExtractionError(
            "DOCUMENT_OCR_UNAVAILABLE", "The OCR engine could not be started on this server."
        ) from exc

    if result.returncode != 0:
        logger.warning("Tesseract OCR failed: %s", result.stderr[:500].decode("utf-8", "replace"))
        raise DocumentExtractionError(
            "DOCUMENT_OCR_FAILED",
            "OCR could not read this image. Try a clearer scan or a different file.",
        )
    return result.stdout.decode("utf-8", errors="replace").strip()


def _extract_docx(
    data: bytes,
    *,
    max_chars: int,
    max_archive_bytes: int,
    ocr_languages: str,
    ocr_timeout_seconds: float,
) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            infos = archive.infolist()
            total_size = sum(info.file_size for info in infos)
            if len(infos) > MAX_DOCX_ENTRIES or total_size > max_archive_bytes:
                raise DocumentExtractionError(
                    "DOCUMENT_EXTRACTION_FAILED",
                    "The DOCX archive exceeds the document processing limits.",
                )
            if "word/document.xml" not in archive.namelist():
                raise DocumentExtractionError(
                    "DOCUMENT_EXTRACTION_FAILED", "The DOCX file is invalid or incomplete."
                )

            from docx import Document  # type: ignore[import-untyped]

            document = Document(io.BytesIO(data))
            blocks: list[str] = []
            for paragraph in document.paragraphs:
                value = (paragraph.text or "").strip()
                if value:
                    blocks.append(value)
            for table in document.tables:
                for row in table.rows:
                    cells = [(cell.text or "").strip().replace("\n", " ") for cell in row.cells]
                    if any(cells):
                        blocks.append(" | ".join(cells))

            docx_image_mimes = {
                ".png": "image/png",
                ".jpg": "image/jpeg",
                ".jpeg": "image/jpeg",
                ".tif": "image/tiff",
                ".tiff": "image/tiff",
                ".bmp": "image/bmp",
            }
            image_count = 0
            for info in infos:
                media_path = PurePosixPath(info.filename)
                suffix = media_path.suffix.lower()
                if not info.filename.startswith("word/media/") or suffix not in docx_image_mimes:
                    continue
                image_count += 1
                if image_count > MAX_DOCX_IMAGE_COUNT:
                    logger.warning("DOCX image OCR capped at %d images", MAX_DOCX_IMAGE_COUNT)
                    break
                if info.file_size > MAX_DOCX_IMAGE_BYTES:
                    logger.warning("Skipping oversized embedded DOCX image")
                    continue
                image_bytes = archive.read(info)
                image_text = ""
                try:
                    image_text = _ocr_image(
                        image_bytes,
                        languages=ocr_languages,
                        timeout_seconds=ocr_timeout_seconds,
                    )
                except DocumentExtractionError as exc:
                    if exc.code != "DOCUMENT_OCR_UNAVAILABLE":
                        raise
                    image_text = _recognize_image_with_gemini(
                        image_bytes,
                        mime_type=docx_image_mimes[suffix],
                        max_chars=max_chars,
                    )
                    if not image_text:
                        if blocks:
                            logger.warning(
                                "Skipping embedded DOCX image %s because OCR is unavailable",
                                info.filename,
                            )
                            continue
                        raise
                if image_text:
                    blocks.append(f"[Embedded image {image_count}]\n{image_text}")

            return "\n".join(blocks).strip()[:max_chars]
    except DocumentExtractionError:
        raise
    except (zipfile.BadZipFile, KeyError, ValueError) as exc:
        raise DocumentExtractionError(
            "DOCUMENT_EXTRACTION_FAILED", "The DOCX file is invalid or could not be opened."
        ) from exc
    except ImportError as exc:
        raise DocumentExtractionError(
            "DOCUMENT_EXTRACTION_UNAVAILABLE",
            "DOCX extraction is unavailable because python-docx is not installed.",
        ) from exc


def _extract_odt(
    data: bytes,
    *,
    max_chars: int,
    max_archive_bytes: int,
) -> str:
    """Extract paragraphs, headings, lists, and table rows from an .odt document."""
    from xml.etree import ElementTree

    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            infos = archive.infolist()
            total_size = sum(info.file_size for info in infos)
            if len(infos) > MAX_DOCX_ENTRIES or total_size > max_archive_bytes:
                raise DocumentExtractionError(
                    "DOCUMENT_EXTRACTION_FAILED",
                    "The ODT archive exceeds the document processing limits.",
                )
            if "content.xml" not in archive.namelist():
                raise DocumentExtractionError(
                    "DOCUMENT_EXTRACTION_FAILED", "The ODT file is invalid or incomplete."
                )
            root = ElementTree.fromstring(archive.read("content.xml"))
            blocks: list[str] = []
            for element in root.iter():
                if element.tag.endswith(("}p", "}h")):
                    text = "".join(element.itertext()).strip()
                    if text:
                        blocks.append(text)
            return "\n".join(blocks).strip()[:max_chars]
    except DocumentExtractionError:
        raise
    except (zipfile.BadZipFile, ElementTree.ParseError, KeyError, ValueError) as exc:
        raise DocumentExtractionError(
            "DOCUMENT_EXTRACTION_FAILED", "The ODT file is invalid or could not be opened."
        ) from exc
