"""05 · processor - parse raw binary formats to plain text, once.

    raw/<prefix>/file.pdf|docx|pptx  --parse-->  processed/<prefix>/file.json

Called by the ingestion pipeline (09) so PDFs/DOCX/PPTX are parsed a single
time, not on every vector-store rebuild. document_loader.py (04) then reads
the JSON back. .txt needs no parsing and is handled directly in (04).
"""

import io
import json
import logging
from pathlib import PurePosixPath

from docx import Document as DocxReader
from google.cloud import storage
from pptx import Presentation
from pypdf import PdfReader

from hr_assistant import config
from hr_assistant.document_loader import extract_policy_category

logger = logging.getLogger(__name__)

_RAW_TO_PROCESSED = {
    config.GCS_PREFIX: config.PROCESSED_HR_PREFIX,
    config.NOISE_GCS_PREFIX: config.PROCESSED_NOISE_PREFIX,
}


def _parse_pdf(raw_bytes: bytes) -> str:
    reader = PdfReader(io.BytesIO(raw_bytes))
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def _parse_docx(raw_bytes: bytes) -> str:
    doc = DocxReader(io.BytesIO(raw_bytes))
    return "\n".join(p.text for p in doc.paragraphs)


def _parse_pptx(raw_bytes: bytes) -> str:
    prs = Presentation(io.BytesIO(raw_bytes))
    lines = []
    for slide in prs.slides:
        if slide.shapes.title is not None:
            lines.append(slide.shapes.title.text)
        for shape in slide.shapes:
            if shape.has_text_frame and shape != slide.shapes.title:
                lines.append(shape.text_frame.text)
    return "\n".join(lines)


_PARSERS = {".pdf": _parse_pdf, ".docx": _parse_docx, ".pptx": _parse_pptx}


def parse_blob(blob) -> str:
    """Download a blob and return its plain text, dispatching on extension.
    .txt decodes directly; other formats go through the matching parser."""
    ext = PurePosixPath(blob.name).suffix.lower()
    if ext == ".txt":
        return blob.download_as_text()
    parser = _PARSERS.get(ext)
    if parser is None:
        raise ValueError(f"No parser registered for file extension {ext!r} ({blob.name})")
    return parser(blob.download_as_bytes())


def process_raw_to_json(bucket_name: str = config.GCS_BUCKET_NAME) -> int:
    """Parse supported raw files and write nonblank records to GCS.

    Reject conflicting destination names before uploading any records.
    Returns how many records were written.

    The record holds exactly what load_processed_documents_from_gcs() reads
    back: source, policy_category, text, raw_gcs_path.
    """
    client = storage.Client(project=config.PROJECT_ID)
    bucket = client.bucket(bucket_name)

    candidates = {}
    for raw_prefix, processed_prefix in _RAW_TO_PROCESSED.items():
        for blob in bucket.list_blobs(prefix=raw_prefix):
            filename = blob.name.rsplit("/", 1)[-1]
            path = PurePosixPath(filename)
            suffix = path.suffix.lower()
            if suffix != ".txt" and suffix not in _PARSERS:
                continue
            processed_name = f"{processed_prefix}{path.stem}.json"
            if processed_name in candidates:
                previous, _ = candidates[processed_name]
                raise ValueError(
                    f"{previous.name!r} and {blob.name!r} map to the same processed object "
                    f"{processed_name!r}."
                )
            candidates[processed_name] = (blob, filename)

    count = 0
    for processed_name, (blob, filename) in candidates.items():
        text = parse_blob(blob)
        if not text.strip():
            logger.warning("Skipping document with no extractable text: %s", blob.name)
            continue
        record = {
            "source": filename,
            "policy_category": extract_policy_category(text),
            "text": text,
            "raw_gcs_path": f"gs://{bucket_name}/{blob.name}",
        }
        processed_blob = bucket.blob(processed_name)
        processed_blob.upload_from_string(
            json.dumps(record, indent=2), content_type="application/json"
        )
        logger.info("  %s -> %s", blob.name, processed_name)
        count += 1
    return count
