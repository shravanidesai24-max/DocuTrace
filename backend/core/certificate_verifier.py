"""
DocuTrace — AI-Powered Certificate Verification & Tampering Detection Engine
============================================================================

End-to-end engine used by the "Add Certificate" / Certificate Verification Hub.

It performs REAL verification only — it never labels a certificate authentic
without a matching record in the trusted issuer registry.

Pipeline
--------
1.  File validation (extension + magic bytes + size limits)
2.  SHA-256 fingerprint of the exact uploaded bytes
3.  Native PDF text extraction + Tesseract OCR (PDF / JPG / PNG)
4.  QR detection & decoding (all PDF pages, multiple image pre-processing variants)
5.  QR signature verification against the local institutional trust anchor
6.  Trusted registry lookup (QR cert id -> OCR cert id -> optional user hint)
7.  Field-by-field comparison: recipient name, certificate id, issue date,
    issuer, program, grade (registry vs QR vs OCR)
8.  SHA-256 comparison against the registered master file (where available)
9.  Tamper detection: SSIM heatmap vs master, Error Level Analysis (ELA),
    PDF font/layout anomalies, metadata forensics, Unicode homoglyphs,
    zero-width characters and image-quality diagnostics
10. Verdict + trust score + human-readable mismatch details + report payload

The module is deliberately defensive: every optional engine degrades to a
clear "not available" state instead of inventing a result.
"""

from __future__ import annotations

import base64
import difflib
import hashlib
import io
import json
import os
import re
import time
import unicodedata
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, urlparse

import cv2
import numpy as np

try:
    import pymupdf as fitz
except ImportError:  # pragma: no cover
    try:
        import fitz  # type: ignore
    except ImportError:
        fitz = None

try:
    import pytesseract
except ImportError:  # pragma: no cover
    pytesseract = None

try:
    from PIL import Image
except ImportError:  # pragma: no cover
    Image = None

try:
    import qrcode
except ImportError:  # pragma: no cover
    qrcode = None

from .crypto_signer import (
    INSTITUTION_PUB_FINGERPRINT,
    sign_certificate_payload,
    verify_qr_signature,
)
from .ocr_engine import check_tesseract_installed, rasterize_input_to_mat
from .preprocessor import inspect_anomalies
from .text_extractor import extract_text_and_metadata
from .cert_modifier import (
    extract_pdf_font_and_layout_structures,
    generate_visual_ssim_heatmap,
)


# ──────────────────────────────────────────────────────────────────────────────
# Constants
# ──────────────────────────────────────────────────────────────────────────────

MAX_CERTIFICATE_BYTES = 20 * 1024 * 1024  # 20 MB

ALLOWED_EXTENSIONS = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
}

MAGIC_SIGNATURES = {
    "pdf": (b"%PDF", "application/pdf", ".pdf"),
    "png": (b"\x89PNG\r\n\x1a\n", "image/png", ".png"),
    "jpeg": (b"\xff\xd8\xff", "image/jpeg", ".jpg"),
}

SUSPICIOUS_EDITORS = {
    "ilovepdf": "iLovePDF online converter",
    "smallpdf": "SmallPDF online editor",
    "sejda": "Sejda PDF editor",
    "pdf2go": "PDF2Go online tool",
    "sodapdf": "SodaPDF editor",
    "pdffiller": "PDFfiller form editor",
    "photoshop": "Adobe Photoshop (image editor)",
    "gimp": "GIMP image editor",
    "canva": "Canva design tool",
    "pixlr": "Pixlr online image editor",
    "photopea": "Photopea image editor",
}

NAME_STOPWORDS = {
    "certificate", "certifies", "certify", "awarded", "presented", "conferred",
    "university", "college", "institute", "institution", "academy", "school",
    "program", "programme", "course", "degree", "grade", "gpa", "cgpa",
    "date", "issued", "issue", "id", "signature", "registrar", "director", "principal",
    "dean", "verify", "verification", "this", "that", "has", "have", "for",
    "successfully", "completed", "completion", "of", "the", "and", "with",
    "honors", "honours", "distinction", "excellence", "academic", "board",
    "examination", "session", "year", "month", "certificate id", "cert id",
}

TITLE_PREFIXES = re.compile(
    r"^(?:mr|mrs|ms|miss|dr|prof|professor|sri|smt|shri|kumari)\.?\s+",
    re.IGNORECASE,
)
NAME_SUFFIXES = re.compile(r"\s+(?:jr|sr|phd|md|esq|iii|ii|iv)\.?$", re.IGNORECASE)


# ──────────────────────────────────────────────────────────────────────────────
# Validation helpers
# ──────────────────────────────────────────────────────────────────────────────


class CertificateValidationError(ValueError):
    """Raised when an uploaded certificate file fails validation."""


def validate_certificate_file(filename: str, file_bytes: bytes) -> Dict[str, Any]:
    """Validates extension, magic bytes and size. Returns canonical metadata."""
    safe_name = os.path.basename(filename or "certificate")
    ext = os.path.splitext(safe_name)[1].lower()

    if not file_bytes:
        raise CertificateValidationError("The uploaded file is empty.")
    if len(file_bytes) > MAX_CERTIFICATE_BYTES:
        raise CertificateValidationError(
            f"File is too large ({len(file_bytes) / (1024 * 1024):.1f} MB). "
            f"Maximum allowed size is {MAX_CERTIFICATE_BYTES // (1024 * 1024)} MB."
        )
    if ext not in ALLOWED_EXTENSIONS:
        raise CertificateValidationError(
            "Unsupported file type. Please upload a PDF, PNG, JPG or JPEG certificate."
        )

    detected = None
    for kind, (magic, mime, canonical_ext) in MAGIC_SIGNATURES.items():
        if file_bytes.startswith(magic):
            detected = (kind, mime, canonical_ext)
            break

    # Some PDFs have leading whitespace/junk before %PDF; scan the first 1 KB.
    if detected is None and b"%PDF" in file_bytes[:1024]:
        detected = ("pdf", "application/pdf", ".pdf")

    if detected is None:
        raise CertificateValidationError(
            "The file content does not match its extension. "
            "It is not a valid PDF, PNG or JPEG file."
        )

    kind, mime, canonical_ext = detected
    compatible_extensions = {
        "pdf": {".pdf"},
        "png": {".png"},
        "jpeg": {".jpg", ".jpeg"},
    }
    if ext not in compatible_extensions[kind]:
        raise CertificateValidationError(
            "The file content does not match its extension. "
            "Please upload a PDF, PNG or JPEG with the correct file extension."
        )

    return {
        "filename": safe_name,
        "extension": ext,
        "kind": kind,
        "mime_type": mime,
        "size_bytes": len(file_bytes),
        "sha256": hashlib.sha256(file_bytes).hexdigest(),
    }


def safe_storage_name(filename: str, prefix: str = "cert") -> str:
    """Produces a collision-free, path-traversal-safe storage filename."""
    base = os.path.basename(filename or "certificate")
    stem, ext = os.path.splitext(base)
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", stem).strip("._-")[:60] or "certificate"
    return f"{prefix}_{int(time.time() * 1000)}_{uuid.uuid4().hex[:10]}_{stem}{ext.lower()}"


# Backwards-compatible private alias.
_safe_storage_name = safe_storage_name


# ──────────────────────────────────────────────────────────────────────────────
# Text normalisation / comparison
# ──────────────────────────────────────────────────────────────────────────────


def normalize_text(value: Any) -> str:
    if value is None:
        return ""
    text = unicodedata.normalize("NFKC", str(value))
    text = text.replace("\u00a0", " ").replace("\u200b", "")
    return re.sub(r"\s+", " ", text).strip()


def normalize_block(value: Any) -> str:
    """Normalises whitespace but preserves line breaks (needed for field heuristics)."""
    if value is None:
        return ""
    text = unicodedata.normalize("NFKC", str(value))
    text = text.replace("\u00a0", " ").replace("\u200b", "")
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


def normalize_identifier(value: Any) -> str:
    return re.sub(r"[^A-Z0-9]", "", normalize_text(value).upper())


def normalize_name(value: Any) -> str:
    text = unicodedata.normalize("NFKD", normalize_text(value))
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = TITLE_PREFIXES.sub("", text)
    text = NAME_SUFFIXES.sub("", text)
    text = text.lower()
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def name_similarity(a: Any, b: Any) -> float:
    """Robust name similarity in [0, 1] (character + token based)."""
    na, nb = normalize_name(a), normalize_name(b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    char_ratio = difflib.SequenceMatcher(None, na, nb).ratio()
    ta, tb = set(na.split()), set(nb.split())
    token_ratio = len(ta & tb) / max(1, len(ta | tb))
    sorted_a, sorted_b = " ".join(sorted(ta)), " ".join(sorted(tb))
    sorted_ratio = difflib.SequenceMatcher(None, sorted_a, sorted_b).ratio()
    return round(max(char_ratio, token_ratio, sorted_ratio), 4)


def text_similarity(a: Any, b: Any) -> float:
    na, nb = normalize_text(a).lower(), normalize_text(b).lower()
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    return round(difflib.SequenceMatcher(None, na, nb).ratio(), 4)


DATE_FORMATS = [
    "%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d",
    "%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y",
    "%d-%b-%Y", "%d %b %Y", "%d %B %Y",
    "%b %d, %Y", "%B %d, %Y", "%b %d %Y", "%B %d %Y",
    "%m/%d/%Y", "%m-%d-%Y",
    "%d %b, %Y", "%d %B, %Y",
]


def parse_date(value: Any) -> Optional[str]:
    """Normalises a date string to ISO YYYY-MM-DD when possible."""
    if value is None:
        return None
    text = normalize_text(value)
    if not text:
        return None

    # PDF metadata style: D:20240131120000Z
    m = re.search(r"D:(\d{4})(\d{2})(\d{2})", text)
    if m:
        try:
            return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3))).strftime("%Y-%m-%d")
        except ValueError:
            pass

    # EXIF style: 2024:05:01 12:00:00
    m = re.search(r"(\d{4}):(\d{2}):(\d{2})", text)
    if m:
        try:
            return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3))).strftime("%Y-%m-%d")
        except ValueError:
            pass

    # Extract the first date-like substring.
    match = re.search(
        r"(\d{4}[-/.]\d{1,2}[-/.]\d{1,2}"
        r"|\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}"
        r"|\d{1,2}\s+[A-Za-z]{3,9},?\s+\d{4}"
        r"|[A-Za-z]{3,9}\s+\d{1,2},?\s+\d{4})",
        text,
    )
    candidate = match.group(1) if match else text
    candidate = candidate.replace(".", "-").replace("/", "-")

    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(candidate, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue

    # Last resort: try the raw value.
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None


# ──────────────────────────────────────────────────────────────────────────────
# OCR / native text extraction
# ──────────────────────────────────────────────────────────────────────────────


def _ensure_tesseract() -> bool:
    if pytesseract is None:
        return False
    return check_tesseract_installed()


def _ocr_lines_from_data(data: Dict[str, Any]) -> str:
    """Reconstructs line breaks from pytesseract image_to_data output."""
    lines: Dict[Tuple[int, int, int], List[str]] = {}
    for i, word in enumerate(data.get("text", [])):
        word = (word or "").strip()
        if not word:
            continue
        try:
            conf = float(data["conf"][i])
        except (TypeError, ValueError):
            conf = -1
        if conf < 0:
            continue
        key = (
            int(data.get("block_num", [0] * len(data["text"]))[i]),
            int(data.get("par_num", [0] * len(data["text"]))[i]),
            int(data.get("line_num", [0] * len(data["text"]))[i]),
        )
        lines.setdefault(key, []).append(word)
    return "\n".join(" ".join(words) for _, words in sorted(lines.items()))


def _run_tesseract(mat: np.ndarray) -> Dict[str, Any]:
    """Runs Tesseract on a few pre-processed variants and keeps the best result."""
    if not _ensure_tesseract() or mat is None:
        return {
            "available": False,
            "text": "",
            "confidence": 0.0,
            "word_count": 0,
            "engine": "unavailable",
        }

    gray = cv2.cvtColor(mat, cv2.COLOR_BGR2GRAY) if mat.ndim == 3 else mat
    h, w = gray.shape[:2]
    if w < 1600:
        scale = 1600.0 / max(1, w)
        gray = cv2.resize(gray, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_CUBIC)

    _, otsu = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
    adaptive = cv2.adaptiveThreshold(
        gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 15
    )

    best = {"text": "", "confidence": 0.0, "word_count": 0, "psm": None}
    for image, psm in ((gray, 6), (otsu, 6), (adaptive, 6), (gray, 4), (otsu, 4)):
        try:
            data = pytesseract.image_to_data(
                image,
                config=f"--oem 3 --psm {psm}",
                output_type=pytesseract.Output.DICT,
            )
        except Exception:
            continue

        confs: List[float] = []
        words: List[str] = []
        for i, word in enumerate(data.get("text", [])):
            word = (word or "").strip()
            if not word:
                continue
            try:
                conf = float(data["conf"][i])
            except (TypeError, ValueError):
                conf = -1
            if conf > 0:
                confs.append(conf)
                words.append(word)

        if not words:
            continue
        text = _ocr_lines_from_data(data)
        avg_conf = sum(confs) / len(confs)
        # Prefer more recognised words, then confidence.
        score = len(words) * (avg_conf / 100.0)
        best_score = best["word_count"] * (best["confidence"] / 100.0)
        if score > best_score:
            best = {
                "text": text,
                "confidence": round(avg_conf, 2),
                "word_count": len(words),
                "psm": psm,
            }

    return {
        "available": True,
        "text": best["text"],
        "confidence": best["confidence"],
        "word_count": best["word_count"],
        "engine": f"Tesseract 5 (PSM {best['psm'] or 6})",
    }


def extract_certificate_text(file_bytes: bytes, filename: str) -> Dict[str, Any]:
    """Extracts native PDF text and Tesseract OCR text, then selects the primary source."""
    lower = (filename or "").lower()
    native_text = ""
    pdf_meta: Dict[str, Any] = {}
    pages = 1

    if lower.endswith(".pdf"):
        try:
            extracted = extract_text_and_metadata(filename, file_bytes)
            native_text = extracted.get("text", "") or ""
            pdf_meta = extracted.get("metadata", {}) or {}
            pages = int(pdf_meta.get("pages_or_sections", 1) or 1)
        except Exception as exc:
            pdf_meta = {"extraction_error": str(exc)}

    mat, raster_msg = rasterize_input_to_mat(file_bytes, filename)
    ocr = _run_tesseract(mat) if mat is not None else {
        "available": False,
        "text": "",
        "confidence": 0.0,
        "word_count": 0,
        "engine": "unavailable",
    }

    native_clean = normalize_text(native_text)
    ocr_clean = normalize_text(ocr.get("text", ""))

    if len(native_clean) >= 40:
        primary = native_text
        source = "PDF_TEXT_LAYER"
    elif ocr_clean:
        primary = ocr.get("text", "")
        source = "TESSERACT_OCR"
    elif native_clean:
        primary = native_text
        source = "PDF_TEXT_LAYER_LOW"
    else:
        primary = ""
        source = "NONE"

    combined_parts = [native_text.strip(), ocr.get("text", "").strip()]
    combined = "\n".join(p for p in combined_parts if p)

    return {
        "primary_text": primary,
        "native_text": native_text,
        "ocr_text": ocr.get("text", ""),
        "combined_text": combined,
        "text_source": source,
        "ocr_available": bool(ocr.get("available")),
        "ocr_confidence": float(ocr.get("confidence", 0.0) or 0.0),
        "ocr_word_count": int(ocr.get("word_count", 0) or 0),
        "ocr_engine": ocr.get("engine", "unavailable"),
        "pages": pages,
        "raster_message": raster_msg,
        "pdf_metadata": pdf_meta,
        "image_mat": mat,
    }


# ──────────────────────────────────────────────────────────────────────────────
# Field extraction
# ──────────────────────────────────────────────────────────────────────────────


def _first_match(patterns: List[str], text: str, flags: int = re.IGNORECASE) -> Optional[str]:
    for pattern in patterns:
        match = re.search(pattern, text, flags)
        if match:
            value = (match.group(1) or "").strip(" \t\r\n:;,-")
            if value:
                return value
    return None


def _first_labeled_value(text: str, labels: str, allow_space: bool = False) -> Optional[str]:
    label_re = re.compile(rf"^\s*(?:{labels})(?P<tail>.*)$", re.IGNORECASE)
    for index, raw_line in enumerate(normalize_block(text).splitlines()):
        line = normalize_text(raw_line)
        match = label_re.match(line)
        if not match:
            continue
        tail = match.group("tail")
        if tail.startswith((":", "#", "-")):
            value = tail[1:].strip()
        elif allow_space and tail[:1].isspace():
            value = tail.strip()
        elif not tail.strip():
            value = next(
                (normalize_text(candidate) for candidate in normalize_block(text).splitlines()[index + 1:] if normalize_text(candidate)),
                "",
            )
        else:
            continue
        value = re.split(r"\s*[|•]\s*", value, maxsplit=1)[0].strip(" \t\r\n:;,-")
        if value:
            return value
    return None


def _clean_name(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    value = re.sub(r"\s+", " ", value).strip(" \t\r\n:;,-")
    value = re.split(
        r"\s+(?:has|have|who|successfully|completed|dated|bearing)\b",
        value,
        maxsplit=1,
        flags=re.IGNORECASE,
    )[0].strip(" .,;:-")
    words = value.split()
    if not 2 <= len(words) <= 6 or len(value) > 80:
        return None
    if any(not all(char.isalpha() or char in ".'’-‐" for char in word.strip(".'’-‐")) for word in words):
        return None
    if any(word.lower() in NAME_STOPWORDS for word in words):
        return None
    return value[:120] or None


def extract_certificate_fields(text: str, fallback_text: str = "") -> Dict[str, Any]:
    """Extracts clearly labelled fields and conservative, context-based name/issuer values."""
    text = normalize_block(text)
    fields: Dict[str, Any] = {}

    cert_id = _first_labeled_value(
        text,
        r"(?:certificate|cert)\s*(?:id|no\.?|number|#)|serial\s*(?:no\.?|number|id)|registration\s*(?:no\.?|number|id)",
        allow_space=True,
    )
    if cert_id:
        match = re.match(r"([A-Za-z0-9][A-Za-z0-9._/\-]{2,40})(?:\s|$)", cert_id)
        if match and not re.fullmatch(r"(?:19|20)\d{2}", match.group(1)):
            fields["cert_id"] = {"value": match.group(1).strip(".,;:"), "confidence": 0.94}

    name = _clean_name(_first_labeled_value(
        text,
        r"(?:recipient(?:'s)?\s*name|student\s*name|candidate\s*name|full\s*name|name)",
    ))
    name_confidence = 0.94
    if not name:
        context_name = _first_match(
            [
                r"\b(?:this is to certify that|certify that|awarded to|presented to|conferred upon)\s+"
                r"(.+?)(?=\s+(?:has|have|who|for|successfully|completed)\b|[,.!?;]|$)"
            ],
            text,
            re.IGNORECASE,
        )
        name = _clean_name(context_name)
        name_confidence = 0.82
    if name:
        fields["recipient_name"] = {"value": name, "confidence": name_confidence}

    date_value = _first_labeled_value(
        text,
        r"(?:issue\s*date|date\s*of\s*issue|issued\s*on|date\s*issued|awarded\s*on|dated|date)",
        allow_space=True,
    )
    date_pattern = (
        r"\b(?:\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}|\d{4}[-/.]\d{1,2}[-/.]\d{1,2}|"
        r"[A-Za-z]{3,9}\s+\d{1,2},?\s+\d{4}|\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4})\b"
    )
    date_match = re.search(date_pattern, date_value or "")
    if date_match:
        date_raw = normalize_text(date_match.group(0))
        fields["issue_date"] = {
            "value": parse_date(date_raw) or date_raw,
            "raw": date_raw,
            "confidence": 0.94,
        }

    issuer = _first_labeled_value(
        text,
        r"(?:issued\s+by|awarded\s+by|presented\s+by)",
        allow_space=True,
    )
    issuer_confidence = 0.92
    if not issuer:
        issuer = _first_labeled_value(
            text,
            r"(?:issuing\s+institution|issuer|institution|organisation|organization)",
        )
    if not issuer:
        org_suffix = (
            r"(?:University|College|Institute|Institution|Academy|School|Council|Board|"
            r"Foundation|Technology|Technologies|Polytechnic)"
        )
        for raw_line in text.splitlines():
            line = normalize_text(raw_line).strip(" .,;:-")
            words = line.split()
            if (
                2 <= len(words) <= 10
                and len(line) <= 90
                and re.search(rf"\b{org_suffix}\s*$", line, re.IGNORECASE)
                and not re.search(r"\b(?:may|should|because|therefore|organizations?)\b", line, re.IGNORECASE)
            ):
                issuer = line
                issuer_confidence = 0.70
                break
    if issuer:
        issuer = re.split(r"\s+(?:certificate|date|signature|registrar|director)\b", issuer, maxsplit=1, flags=re.IGNORECASE)[0]
        issuer = issuer.strip(" .,;:-")[:120]
        if issuer:
            fields["issuer"] = {"value": issuer, "confidence": issuer_confidence}

    program = _first_labeled_value(
        text,
        r"(?:program(?:me)?(?:\s+name)?|course(?:\s+(?:name|title))?|degree|speciali[sz]ation|discipline)",
    )
    if program:
        program = normalize_text(program).strip(" .,;:-")
        if 3 <= len(program) <= 120:
            fields["program"] = {"value": program, "confidence": 0.92}

    grade = _first_labeled_value(text, r"(?:grade|gpa|cgpa|percentage|marks|score)")
    if grade:
        grade_match = re.match(
            r"^(?:[A-F][+-]?|PASS|FAIL|[0-9]{1,3}(?:\.[0-9]{1,2})?\s*%?)(?=\s|$)",
            grade,
            re.IGNORECASE,
        )
        if grade_match:
            fields["grade"] = {"value": normalize_text(grade_match.group(0)), "confidence": 0.92}

    if fallback_text:
        for key, entry in extract_certificate_fields(fallback_text).items():
            fields.setdefault(key, entry)
    return fields


def _extract_fields_from_sources(
    text_info: Dict[str, Any],
) -> Tuple[Dict[str, Any], Dict[str, Any], str, str]:
    ocr_text = normalize_block(text_info.get("ocr_text") or "")
    native_text = normalize_block(text_info.get("native_text") or "")
    if not ocr_text and not native_text:
        native_text = normalize_block(text_info.get("primary_text") or text_info.get("combined_text") or "")

    ocr_candidates = extract_certificate_fields(ocr_text) if ocr_text else {}
    native_fields = extract_certificate_fields(native_text) if native_text else {}
    fields: Dict[str, Any] = {}
    for key in FIELD_LABELS:
        if key in ocr_candidates:
            fields[key] = {**ocr_candidates[key], "source": "Tesseract OCR"}
        elif key in native_fields:
            fields[key] = {**native_fields[key], "source": "PDF text layer"}

    if ocr_text and native_text:
        source_summary = "Tesseract OCR with PDF text-layer cross-check"
    elif ocr_text:
        source_summary = "Tesseract OCR"
    elif native_text:
        source_summary = "PDF text layer"
    else:
        source_summary = text_info.get("text_source") or "Unavailable"
    field_text = ocr_text or native_text
    return fields, native_fields, field_text, source_summary


def _field_value(fields: Dict[str, Any], key: str) -> Optional[str]:
    entry = fields.get(key)
    if not entry:
        return None
    if isinstance(entry, dict):
        return entry.get("value")
    return str(entry)


# ──────────────────────────────────────────────────────────────────────────────
# QR detection / decoding
# ──────────────────────────────────────────────────────────────────────────────


def _qr_image_variants(mat: np.ndarray) -> List[np.ndarray]:
    variants: List[np.ndarray] = []
    if mat is None:
        return variants
    variants.append(mat)
    gray = cv2.cvtColor(mat, cv2.COLOR_BGR2GRAY) if mat.ndim == 3 else mat
    variants.append(gray)
    h, w = gray.shape[:2]
    for scale in (2.0, 3.0):
        if w * scale <= 5000:
            variants.append(cv2.resize(gray, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_CUBIC))
    _, otsu = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
    variants.append(otsu)
    variants.append(cv2.bitwise_not(otsu))
    return variants


def _decode_qr_variants(mat: np.ndarray) -> List[str]:
    decoded: List[str] = []
    detector = cv2.QRCodeDetector()
    for variant in _qr_image_variants(mat):
        try:
            ok, values, _, _ = detector.detectAndDecodeMulti(variant)
            if ok and values:
                decoded.extend([v for v in values if v])
        except Exception:
            pass
        try:
            value, _, _ = detector.detectAndDecode(variant)
            if value:
                decoded.append(value)
        except Exception:
            pass
        if decoded:
            # Keep scanning variants to catch a second (DocuTrace) QR.
            continue
    # De-duplicate while preserving order.
    seen = set()
    result = []
    for value in decoded:
        if value not in seen:
            seen.add(value)
            result.append(value)
    return result


def parse_qr_payload(raw_text: str) -> Dict[str, Any]:
    """Parses DocuTrace JSON envelopes, plain JSON, verification URLs and raw text."""
    raw = (raw_text or "").strip()
    if not raw:
        return {"format": "EMPTY", "cert_id": None, "payload": None, "raw_text": raw}

    # 1. JSON envelope
    try:
        payload = json.loads(raw)
        if isinstance(payload, dict):
            if "data" in payload and "sig" in payload:
                data = payload.get("data") or {}
                return {
                    "format": "DOCUTRACE_SIGNED_JSON",
                    "cert_id": data.get("cert_id") or data.get("certificate_id"),
                    "payload": payload,
                    "data": data,
                    "raw_text": raw,
                }
            cert_id = (
                payload.get("cert_id")
                or payload.get("certificate_id")
                or payload.get("certificateId")
                or (payload.get("data") or {}).get("cert_id")
            )
            return {
                "format": "JSON",
                "cert_id": cert_id,
                "payload": payload,
                "data": payload,
                "raw_text": raw,
            }
    except Exception:
        pass

    # 2. URL
    try:
        parsed = urlparse(raw)
        if parsed.scheme in ("http", "https"):
            query = parse_qs(parsed.query)
            for key in ("cert_id", "certificate_id", "cert", "id", "certificateId"):
                if query.get(key):
                    return {
                        "format": "VERIFICATION_URL",
                        "cert_id": query[key][0],
                        "payload": {"url": raw, "cert_id": query[key][0]},
                        "data": {"cert_id": query[key][0], "url": raw},
                        "raw_text": raw,
                    }
            # Last path segment as a fallback.
            segments = [s for s in parsed.path.split("/") if s]
            if segments:
                return {
                    "format": "VERIFICATION_URL",
                    "cert_id": segments[-1],
                    "payload": {"url": raw, "cert_id": segments[-1]},
                    "data": {"cert_id": segments[-1], "url": raw},
                    "raw_text": raw,
                }
    except Exception:
        pass

    # 3. Raw text containing a certificate id
    match = re.search(
        r"(?:certificate|cert)\s*(?:no\.?|number|id|#)?\s*[:\-]?\s*([A-Z0-9][A-Z0-9._/\-]{2,40})",
        raw,
        re.IGNORECASE,
    )
    return {
        "format": "TEXT",
        "cert_id": match.group(1) if match else None,
        "payload": {"raw_text": raw},
        "data": {"raw_text": raw},
        "raw_text": raw,
    }


def scan_qr_codes(file_bytes: bytes, filename: str, max_pages: int = 5) -> Dict[str, Any]:
    """Scans all pages of a PDF (or an image) for QR codes."""
    lower = (filename or "").lower()
    mats: List[Tuple[int, np.ndarray]] = []

    if lower.endswith(".pdf") and fitz is not None:
        try:
            doc = fitz.open(stream=file_bytes, filetype="pdf")
            for idx in range(min(len(doc), max_pages)):
                page = doc[idx]
                pix = page.get_pixmap(dpi=220)
                arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape((pix.height, pix.width, pix.n))
                if pix.n == 4:
                    arr = cv2.cvtColor(arr, cv2.COLOR_RGBA2BGR)
                elif pix.n == 3:
                    arr = cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)
                else:
                    arr = cv2.cvtColor(arr, cv2.COLOR_GRAY2BGR)
                mats.append((idx + 1, arr))
            doc.close()
        except Exception as exc:
            return {
                "detected": False,
                "error": f"PDF rendering failed: {exc}",
                "codes": [],
                "pages_scanned": 0,
            }
    else:
        mat, _ = rasterize_input_to_mat(file_bytes, filename)
        if mat is not None:
            mats.append((1, mat))

    codes: List[Dict[str, Any]] = []
    for page_num, mat in mats:
        for raw in _decode_qr_variants(mat):
            parsed = parse_qr_payload(raw)
            code = {"page": page_num, **parsed}
            if parsed.get("format") == "DOCUTRACE_SIGNED_JSON":
                sig = verify_qr_signature(parsed.get("payload"))
                code["signature"] = sig
                code["cert_id"] = (sig.get("data") or {}).get("cert_id") or parsed.get("cert_id")
            codes.append(code)

    # Prefer a DocuTrace-signed QR, then any QR carrying a cert id.
    chosen = None
    for code in codes:
        if code.get("format") == "DOCUTRACE_SIGNED_JSON":
            chosen = code
            break
    if chosen is None:
        for code in codes:
            if code.get("cert_id"):
                chosen = code
                break
    if chosen is None and codes:
        chosen = codes[0]

    return {
        "detected": chosen is not None,
        "chosen": chosen,
        "codes": codes,
        "pages_scanned": len(mats),
        "error": None,
    }


# ──────────────────────────────────────────────────────────────────────────────
# QR generation / sealing
# ──────────────────────────────────────────────────────────────────────────────


def generate_qr_png(payload_text: str) -> Optional[bytes]:
    if qrcode is None:
        return None
    try:
        qr = qrcode.QRCode(
            version=None,
            error_correction=qrcode.constants.ERROR_CORRECT_M,
            box_size=10,
            border=2,
        )
        qr.add_data(payload_text)
        qr.make(fit=True)
        image = qr.make_image(fill_color="black", back_color="white").convert("RGB")
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        return buffer.getvalue()
    except Exception:
        return None


def qr_png_data_url(payload_text: str) -> str:
    png = generate_qr_png(payload_text)
    if not png:
        return ""
    return "data:image/png;base64," + base64.b64encode(png).decode("ascii")


def embed_qr_into_file(
    file_bytes: bytes,
    filename: str,
    qr_png: bytes,
) -> Tuple[bytes, str, str, bool]:
    """
    Embeds a QR image into the certificate. Returns
    (new_bytes, new_filename, mime_type, embedded).
    """
    lower = (filename or "").lower()

    if lower.endswith(".pdf") and fitz is not None:
        try:
            doc = fitz.open(stream=file_bytes, filetype="pdf")
            if len(doc) == 0:
                doc.close()
                return file_bytes, filename, "application/pdf", False
            page = doc[0]
            rect = page.rect
            size = min(150.0, max(80.0, min(rect.width, rect.height) * 0.24))
            margin = 18.0
            target = fitz.Rect(
                rect.x1 - size - margin,
                rect.y1 - size - margin,
                rect.x1 - margin,
                rect.y1 - margin,
            )
            page.insert_image(target, stream=qr_png, keep_proportion=True)
            new_bytes = doc.tobytes(garbage=3, deflate=True)
            doc.close()
            return new_bytes, filename, "application/pdf", True
        except Exception:
            return file_bytes, filename, "application/pdf", False

    if Image is not None and lower.endswith((".png", ".jpg", ".jpeg")):
        try:
            image = Image.open(io.BytesIO(file_bytes)).convert("RGB")
            qr_image = Image.open(io.BytesIO(qr_png)).convert("RGB")
            side = max(160, min(420, min(image.width, image.height) // 3))
            qr_image = qr_image.resize((side, side), Image.LANCZOS)
            margin = max(14, side // 10)
            pad = 6
            x = image.width - side - margin
            y = image.height - side - margin
            # White backing plate keeps the QR readable on dark artwork.
            from PIL import ImageDraw
            draw = ImageDraw.Draw(image)
            draw.rectangle(
                [x - pad, y - pad, x + side + pad, y + side + pad],
                fill="white",
            )
            image.paste(qr_image, (x, y))
            buffer = io.BytesIO()
            image.save(buffer, format="PNG", optimize=True)
            new_name = os.path.splitext(filename)[0] + "_sealed.png"
            return buffer.getvalue(), new_name, "image/png", True
        except Exception:
            return file_bytes, filename, ALLOWED_EXTENSIONS.get(os.path.splitext(lower)[1], "image/png"), False

    return file_bytes, filename, ALLOWED_EXTENSIONS.get(os.path.splitext(lower)[1], "application/octet-stream"), False


# ──────────────────────────────────────────────────────────────────────────────
# Metadata / tamper forensics
# ──────────────────────────────────────────────────────────────────────────────


def _metadata_forensics(file_bytes: bytes, filename: str, pdf_meta: Dict[str, Any]) -> Dict[str, Any]:
    flags: List[Dict[str, str]] = []
    producer = normalize_text(pdf_meta.get("producer") or "")
    creator = normalize_text(pdf_meta.get("creator") or "")
    created = normalize_text(pdf_meta.get("created_date") or "")
    modified = normalize_text(pdf_meta.get("modified_date") or "")

    exif: Dict[str, Any] = {}
    if Image is not None and not filename.lower().endswith(".pdf"):
        try:
            with Image.open(io.BytesIO(file_bytes)) as image:
                raw_exif = image.getexif()
                if raw_exif:
                    exif = {str(k): str(v) for k, v in raw_exif.items()}
                    software = raw_exif.get(305) or raw_exif.get(11)
                    if software:
                        creator = creator or normalize_text(software)
                    for key in (306, 36867, 36868):
                        if raw_exif.get(key):
                            value = normalize_text(raw_exif.get(key))
                            if key == 36867:
                                created = created or value
                            elif key == 36868:
                                modified = modified or value
                            else:
                                modified = modified or value
        except Exception:
            exif = {}

    combined_tool = f"{producer} {creator}".lower()
    matched_editor = None
    matched_label = None
    for key, label in SUSPICIOUS_EDITORS.items():
        if key in combined_tool:
            matched_editor = key
            matched_label = label
            break
    if matched_editor:
        flags.append({
            "code": "SUSPICIOUS_EDITOR",
            "severity": "MEDIUM",
            "title": f"External editor detected: {matched_label}",
            "detail": (
                f"Metadata shows the file passed through '{matched_label}'. "
                "Institutional certificates are normally generated directly by the issuer's system."
            ),
        })

    created_iso = parse_date(created)
    modified_iso = parse_date(modified)
    if created_iso and modified_iso and modified_iso < created_iso:
        flags.append({
            "code": "TIMESTAMP_PARADOX",
            "severity": "MEDIUM",
            "title": "Impossible metadata timestamps",
            "detail": (
                f"Modification date ({modified_iso}) precedes creation date ({created_iso}). "
                "This usually indicates manual metadata editing or backdating."
            ),
        })

    return {
        "producer": producer or "Not specified",
        "creator": creator or "Not specified",
        "created_date": created or "Not specified",
        "modified_date": modified or "Not specified",
        "exif": exif,
        "flags": flags,
    }


def _ela_forensics(mat: Optional[np.ndarray]) -> Dict[str, Any]:
    """Error Level Analysis: recompress and measure localised error differences."""
    if mat is None:
        return {"performed": False, "reason": "No raster image available."}
    try:
        gray = cv2.cvtColor(mat, cv2.COLOR_BGR2GRAY) if mat.ndim == 3 else mat
        ok, encoded = cv2.imencode(".jpg", mat, [cv2.IMWRITE_JPEG_QUALITY, 90])
        if not ok:
            return {"performed": False, "reason": "JPEG re-encoding failed."}
        recompressed = cv2.imdecode(encoded, cv2.IMREAD_COLOR)
        if recompressed is None:
            return {"performed": False, "reason": "JPEG re-decoding failed."}
        gray_re = cv2.cvtColor(recompressed, cv2.COLOR_BGR2GRAY) if recompressed.ndim == 3 else recompressed
        diff = cv2.absdiff(gray, gray_re)
        amplified = np.clip(diff.astype(np.int16) * 15, 0, 255).astype(np.uint8)

        mean_diff = float(np.mean(diff))
        p95 = float(np.percentile(diff, 95))
        p99 = float(np.percentile(diff, 99))
        high_ratio = float(np.mean(diff > 32))

        # Conservative threshold: flag only strong, localised recompression error.
        suspicious = bool(p99 >= 55 and high_ratio >= 0.04 and mean_diff >= 2.0)
        score = min(100, int(mean_diff * 6 + high_ratio * 120 + max(0.0, p99 - 35) * 0.9))

        heat = cv2.applyColorMap(amplified, cv2.COLORMAP_JET)
        h, w = heat.shape[:2]
        if w > 520:
            scale = 520.0 / w
            heat = cv2.resize(heat, (520, max(1, int(h * scale))), interpolation=cv2.INTER_AREA)
        ok_heat, heat_buf = cv2.imencode(".jpg", heat, [cv2.IMWRITE_JPEG_QUALITY, 80])
        heatmap = (
            "data:image/jpeg;base64," + base64.b64encode(heat_buf).decode("ascii")
            if ok_heat else ""
        )

        return {
            "performed": True,
            "mean_difference": round(mean_diff, 2),
            "p95_difference": round(p95, 2),
            "p99_difference": round(p99, 2),
            "high_error_ratio": round(high_ratio, 4),
            "suspicious": suspicious,
            "score": score,
            "heatmap_data_url": heatmap,
            "note": (
                "ELA highlights regions that respond differently to JPEG recompression. "
                "It is a review signal, not proof of tampering."
            ),
        }
    except Exception as exc:
        return {"performed": False, "reason": f"ELA failed: {exc}"}


def _image_quality(mat: Optional[np.ndarray]) -> Dict[str, Any]:
    if mat is None:
        return {"available": False}
    try:
        gray = cv2.cvtColor(mat, cv2.COLOR_BGR2GRAY) if mat.ndim == 3 else mat
        variance = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        return {
            "available": True,
            "laplacian_variance": round(variance, 2),
            "quality": "SHARP" if variance >= 120 else "ACCEPTABLE" if variance >= 45 else "BLURRY",
            "blurry": variance < 45,
            "width": int(mat.shape[1]),
            "height": int(mat.shape[0]),
        }
    except Exception:
        return {"available": False}


# ──────────────────────────────────────────────────────────────────────────────
# Field comparison
# ──────────────────────────────────────────────────────────────────────────────


FIELD_LABELS = {
    "cert_id": "Certificate ID",
    "recipient_name": "Recipient Name",
    "issue_date": "Issue Date",
    "issuer": "Issuing Institution",
    "program": "Program / Course",
    "grade": "Grade / GPA",
}

FIELD_SEVERITY = {
    "cert_id": "HIGH",
    "recipient_name": "HIGH",
    "issue_date": "MEDIUM",
    "issuer": "MEDIUM",
    "program": "LOW",
    "grade": "LOW",
}

STATUS_RANK = {"MATCH": 0, "NOT_DETECTED": 1, "PARTIAL": 2, "MISMATCH": 3}


def _compare_single(field: str, registry_value: Optional[str], observed_value: Optional[str]) -> Dict[str, Any]:
    if not observed_value:
        return {"status": "NOT_DETECTED", "similarity": None, "detail": "Not detected in the uploaded document."}
    if not registry_value:
        return {"status": "NOT_DETECTED", "similarity": None, "detail": "No value stored in the trusted registry."}

    if field == "cert_id":
        match = normalize_identifier(registry_value) == normalize_identifier(observed_value)
        return {
            "status": "MATCH" if match else "MISMATCH",
            "similarity": 1.0 if match else 0.0,
            "detail": "Identifiers are identical." if match else "Identifiers differ.",
        }

    if field == "issue_date":
        reg_iso = parse_date(registry_value)
        obs_iso = parse_date(observed_value)
        if reg_iso and obs_iso:
            match = reg_iso == obs_iso
            return {
                "status": "MATCH" if match else "MISMATCH",
                "similarity": 1.0 if match else 0.0,
                "detail": f"Normalised dates: {reg_iso} vs {obs_iso}.",
            }
        match = normalize_text(registry_value).lower() == normalize_text(observed_value).lower()
        return {
            "status": "MATCH" if match else "MISMATCH",
            "similarity": 1.0 if match else 0.0,
            "detail": "Date strings are identical." if match else "Date strings differ.",
        }

    if field == "recipient_name":
        sim = name_similarity(registry_value, observed_value)
        if sim >= 0.88:
            status = "MATCH"
        elif sim >= 0.72:
            status = "PARTIAL"
        else:
            status = "MISMATCH"
        return {"status": status, "similarity": sim, "detail": f"Name similarity {sim * 100:.1f}%."}

    sim = text_similarity(registry_value, observed_value)
    if sim >= 0.85:
        status = "MATCH"
    elif sim >= 0.70:
        status = "PARTIAL"
    else:
        status = "MISMATCH"
    return {"status": status, "similarity": sim, "detail": f"Text similarity {sim * 100:.1f}%."}


def _build_field_comparison(
    registry: Optional[Dict[str, Any]],
    qr_data: Optional[Dict[str, Any]],
    ocr_fields: Dict[str, Any],
    native_fields: Optional[Dict[str, Any]] = None,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    rows: List[Dict[str, Any]] = []
    mismatches: List[Dict[str, Any]] = []

    reg = registry or {}
    qr = qr_data or {}
    native = native_fields or {}

    for field, label in FIELD_LABELS.items():
        registry_value = (
            reg.get(field)
            or reg.get("recipient_name" if field == "recipient_name" else field)
        )
        qr_value = qr.get(field) or qr.get("recipient" if field == "recipient_name" else field)
        ocr_value = _field_value(ocr_fields, field)
        ocr_entry = ocr_fields.get(field) if isinstance(ocr_fields.get(field), dict) else {}
        ocr_source = ocr_entry.get("source") or "OCR / text layer"
        ocr_confidence = ocr_entry.get("confidence")
        native_value = _field_value(native, field)

        comparisons: List[Dict[str, Any]] = []
        if qr_value:
            comparisons.append({"source": "QR payload", "value": qr_value, **_compare_single(field, registry_value, qr_value)})
        comparisons.append({
            "source": ocr_source,
            "value": ocr_value,
            **_compare_single(field, registry_value, ocr_value),
        })
        if qr_value and ocr_value:
            comparisons.append({"source": "QR vs printed", "value": ocr_value, **_compare_single(field, qr_value, ocr_value)})
        if ocr_source == "Tesseract OCR" and ocr_value and native_value:
            source_comparison = _compare_single(field, native_value, ocr_value)
            if source_comparison["status"] != "MATCH":
                comparisons.append({
                    "source": "OCR vs PDF text layer",
                    "value": ocr_value,
                    "reference_value": native_value,
                    **source_comparison,
                })

        worst_status = "NOT_DETECTED"
        for comp in comparisons:
            if STATUS_RANK.get(comp["status"], 0) > STATUS_RANK.get(worst_status, 0):
                worst_status = comp["status"]

        row = {
            "field": field,
            "label": label,
            "registry_value": registry_value,
            "qr_value": qr_value,
            "ocr_value": ocr_value,
            "ocr_source": ocr_source,
            "ocr_confidence": ocr_confidence,
            "native_value": native_value,
            "status": worst_status,
            "severity": FIELD_SEVERITY.get(field, "LOW"),
            "comparisons": comparisons,
        }
        rows.append(row)

        for comp in comparisons:
            if comp["status"] in ("MISMATCH", "PARTIAL"):
                message = comp["detail"]
                if comp["source"] == "OCR vs PDF text layer":
                    message = (
                        f"Tesseract OCR reads '{comp['value']}' while the PDF text layer says "
                        f"'{comp.get('reference_value')}'. The visual text and embedded text disagree."
                    )
                elif field == "recipient_name" and comp["source"] in ("Tesseract OCR", "PDF text layer", "OCR / text layer"):
                    message = (
                        "The recipient name printed on the certificate does not match the trusted "
                        "registry record, even if the QR code still points to the original certificate. "
                        f"Registry: '{registry_value}' | Printed/OCR: '{comp['value']}'. {message}"
                    )
                elif field == "cert_id" and comp["source"] in ("Tesseract OCR", "PDF text layer", "OCR / text layer"):
                    message = (
                        "The certificate ID printed on the document differs from the trusted record. "
                        f"Registry: '{registry_value}' | Printed/OCR: '{comp['value']}'."
                    )
                elif field == "issue_date":
                    message = (
                        f"The issue date does not match. Registry: '{registry_value}' | "
                        f"Observed ({comp['source']}): '{comp['value']}'."
                    )
                mismatches.append({
                    "field": field,
                    "label": label,
                    "severity": FIELD_SEVERITY.get(field, "LOW"),
                    "status": comp["status"],
                    "source": comp["source"],
                    "registry_value": registry_value,
                    "observed_value": comp["value"],
                    "similarity": comp.get("similarity"),
                    "message": message,
                })

    return rows, mismatches


# ──────────────────────────────────────────────────────────────────────────────
# Main verification
# ──────────────────────────────────────────────────────────────────────────────


def _add_check(checks: List[Dict[str, Any]], check: str, status: str, detail: str) -> None:
    checks.append({"check": check, "status": status, "detail": detail})


def _load_reference_bytes(registry: Optional[Dict[str, Any]]) -> Tuple[bytes, str]:
    if not registry:
        return b"", ""
    path = registry.get("file_path") or registry.get("reference_file_path") or ""
    if path and os.path.isfile(path):
        try:
            with open(path, "rb") as handle:
                return handle.read(), os.path.basename(path)
        except Exception:
            return b"", ""
    return b"", ""


def verify_certificate_file(
    file_bytes: bytes,
    filename: str,
    lookup_fn,
    hint_cert_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Runs the complete verification pipeline and returns a persisted-ready report.

    ``lookup_fn`` must accept a certificate id and return the trusted registry
    record (or None). No authenticity is inferred without that record.
    """
    started = time.time()
    validation = validate_certificate_file(filename, file_bytes)

    text_info = extract_certificate_text(file_bytes, filename)
    primary_text = text_info["primary_text"]
    combined_text = text_info["combined_text"]
    ocr_fields, native_fields, field_text, field_source_summary = _extract_fields_from_sources(text_info)

    qr_scan = scan_qr_codes(file_bytes, filename)
    qr_code = qr_scan.get("chosen") or {}
    qr_data = qr_code.get("data") if isinstance(qr_code.get("data"), dict) else None
    qr_cert_id = qr_code.get("cert_id")
    ocr_cert_id = _field_value(ocr_fields, "cert_id")

    # ── Trusted registry lookup ──────────────────────────────────────────────
    lookup_order = [
        ("QR payload", qr_cert_id),
        ("OCR / text layer", ocr_cert_id),
        ("User hint", hint_cert_id),
    ]
    registry = None
    lookup_source = None
    lookup_id = None
    attempted: List[str] = []
    for source, candidate in lookup_order:
        if not candidate:
            continue
        candidate = normalize_text(candidate)
        if candidate in attempted:
            continue
        attempted.append(candidate)
        record = lookup_fn(candidate)
        if record:
            registry = record
            lookup_source = source
            lookup_id = candidate
            break

    # Identity conflict means the document points at two DIFFERENT trusted records.
    # A plain OCR misread of the id is handled as a field mismatch instead of a hard failure.
    identity_conflict = False
    conflict_detail = ""
    if qr_cert_id and ocr_cert_id and normalize_identifier(qr_cert_id) != normalize_identifier(ocr_cert_id):
        other_record = lookup_fn(ocr_cert_id)
        if other_record and registry and normalize_identifier(other_record.get("cert_id", "")) != normalize_identifier(
            registry.get("cert_id", "")
        ):
            identity_conflict = True
            conflict_detail = (
                f"The QR code references trusted record '{registry.get('cert_id')}', while the printed/OCR "
                f"certificate ID '{ocr_cert_id}' belongs to a different trusted record "
                f"'{other_record.get('cert_id')}'."
            )

    hint_mismatch = bool(
        hint_cert_id
        and registry
        and normalize_identifier(hint_cert_id) != normalize_identifier(registry.get("cert_id", ""))
    )

    # ── QR signature / seal status ───────────────────────────────────────────
    qr_detected = bool(qr_scan.get("detected"))
    qr_format = qr_code.get("format") or "NONE"
    signature = qr_code.get("signature") or {}
    signature_valid = bool(signature.get("valid"))
    signature_reason = signature.get("reason") or (
        "No DocuTrace signature envelope in the QR code."
        if qr_detected else "No QR code detected."
    )
    signed_qr = qr_format == "DOCUTRACE_SIGNED_JSON"

    # ── SHA-256 comparison ───────────────────────────────────────────────────
    uploaded_sha = validation["sha256"]
    registry_sha = normalize_text((registry or {}).get("doc_sha256") or "")
    hash_available = bool(registry_sha and registry_sha.upper() not in ("PENDING_MASTER_UPLOAD", "N/A"))
    hash_match = bool(hash_available and registry_sha.lower() == uploaded_sha.lower())
    hash_status = "NOT_AVAILABLE" if not hash_available else ("MATCH" if hash_match else "MISMATCH")

    # ── Field comparison ─────────────────────────────────────────────────────
    field_rows, mismatches = _build_field_comparison(registry, qr_data, ocr_fields, native_fields)
    by_field = {row["field"]: row for row in field_rows}

    name_row = by_field.get("recipient_name", {})
    date_row = by_field.get("issue_date", {})
    issuer_row = by_field.get("issuer", {})
    cert_row = by_field.get("cert_id", {})
    program_row = by_field.get("program", {})

    # ── Tamper forensics ─────────────────────────────────────────────────────
    mat = text_info.get("image_mat")
    ela = _ela_forensics(mat)
    quality = _image_quality(mat)
    metadata = _metadata_forensics(file_bytes, filename, text_info.get("pdf_metadata", {}))

    font_audit: Dict[str, Any] = {"fonts_used": [], "anomalies": []}
    if filename.lower().endswith(".pdf"):
        try:
            font_audit = extract_pdf_font_and_layout_structures(file_bytes)
        except Exception as exc:
            font_audit = {"fonts_used": [], "anomalies": [], "error": str(exc)}

    anomaly_scan = inspect_anomalies(combined_text or field_text or primary_text)

    visual_audit: Dict[str, Any] = {
        "performed": False,
        "reason": "No registered master file available for visual comparison.",
    }
    reference_bytes, reference_name = _load_reference_bytes(registry)
    if reference_bytes:
        try:
            ref_mat, _ = rasterize_input_to_mat(reference_bytes, reference_name)
            if ref_mat is not None and mat is not None:
                visual_audit = generate_visual_ssim_heatmap(ref_mat, mat)
                visual_audit["performed"] = True
                visual_audit["reference_filename"] = reference_name
            else:
                visual_audit = {"performed": False, "reason": "Reference file could not be rasterised."}
        except Exception as exc:
            visual_audit = {"performed": False, "reason": f"Visual comparison failed: {exc}"}

    # ── Risk / trust scoring ─────────────────────────────────────────────────
    risk = 0
    blockers: List[str] = []
    warnings: List[str] = []

    if not registry:
        risk += 85
        blockers.append("No trusted issuer record matches this certificate.")
    if not qr_detected:
        risk += 20
        warnings.append("No QR code was detected, so the issuer seal could not be verified.")
    elif signed_qr and not signature_valid:
        risk += 60
        blockers.append("The QR code's cryptographic signature is invalid or forged.")
    elif not signed_qr:
        risk += 12
        warnings.append("The QR code is not a DocuTrace signed envelope; registry/hash checks are relied upon.")

    if identity_conflict:
        risk += 50
        blockers.append(conflict_detail)
    if hint_mismatch:
        risk += 10
        warnings.append(
            f"The supplied certificate ID '{hint_cert_id}' does not match the trusted record "
            f"'{registry.get('cert_id')}' referenced by the document."
        )

    if registry:
        if cert_row.get("status") == "MISMATCH":
            risk += 45
            warnings.append("The printed certificate ID differs from the trusted record.")
        elif cert_row.get("status") == "PARTIAL":
            risk += 20
            warnings.append("The printed certificate ID only partially matches the trusted record.")

        if name_row.get("status") == "MISMATCH":
            risk += 35
            warnings.append("The printed recipient name differs from the trusted record.")
        elif name_row.get("status") == "PARTIAL":
            risk += 15
            warnings.append("The printed recipient name only partially matches the trusted record.")

        if date_row.get("status") == "MISMATCH":
            risk += 15
            warnings.append("The printed issue date differs from the trusted record.")
        elif date_row.get("status") == "PARTIAL":
            risk += 8
            warnings.append("The printed issue date only partially matches the trusted record.")

        if issuer_row.get("status") == "MISMATCH":
            risk += 12
            warnings.append("The printed issuer differs from the trusted record.")
        elif issuer_row.get("status") == "PARTIAL":
            risk += 6
            warnings.append("The printed issuer only partially matches the trusted record.")

        if program_row.get("status") == "MISMATCH":
            risk += 8
            warnings.append("The printed program/course differs from the trusted record.")
        elif program_row.get("status") == "PARTIAL":
            risk += 4
            warnings.append("The printed program/course only partially matches the trusted record.")

        if hash_status == "MISMATCH":
            risk += 25
            warnings.append(
                "The uploaded file's SHA-256 does not match the registered master file "
                "(the document may be a re-saved, re-photographed or edited copy)."
            )
        elif hash_status == "NOT_AVAILABLE":
            warnings.append("The trusted record has no master-file SHA-256 on file; hash comparison was skipped.")

    if visual_audit.get("has_visual_tampering"):
        risk += 30
        warnings.append(
            f"Visual differences were detected against the registered master "
            f"({visual_audit.get('tampered_area_pct', 0)}% of the page area)."
        )
    if ela.get("suspicious"):
        risk += 12
        warnings.append("Error Level Analysis found localised recompression anomalies.")

    for flag in metadata.get("flags", []):
        risk += 12 if flag.get("severity") == "MEDIUM" else 6
        warnings.append(flag.get("title", "Metadata anomaly"))

    for anomaly in font_audit.get("anomalies", []):
        risk += 8
        warnings.append(anomaly.get("detail", "Font anomaly"))

    if anomaly_scan.get("homoglyph_count", 0) > 0:
        risk += 12
        warnings.append(
            f"{anomaly_scan['homoglyph_count']} Unicode homoglyph character(s) were found in the text."
        )
    if anomaly_scan.get("zero_width_count", 0) > 0:
        risk += 10
        warnings.append(
            f"{anomaly_scan['zero_width_count']} hidden zero-width character(s) were found in the text."
        )

    if not text_info.get("ocr_available") and not text_info.get("native_text"):
        risk += 15
        warnings.append("OCR and PDF text extraction were unavailable; printed fields could not be read.")
    if quality.get("blurry"):
        risk += 5
        warnings.append("The uploaded image is blurry; OCR confidence may be reduced.")
    if registry and not all(row.get("ocr_value") for row in (cert_row, name_row, date_row, issuer_row)):
        risk += 15
        warnings.append(
            "One or more required fields were not detected in the printed text; the certificate cannot be fully verified."
        )

    risk = max(0, min(100, risk))
    trust_score = max(0, 100 - risk)

    # ── Verdict ──────────────────────────────────────────────────────────────
    qr_ok = bool(
        qr_detected
        and (
            signature_valid
            or (
                qr_cert_id
                and registry
                and normalize_identifier(qr_cert_id) == normalize_identifier(registry.get("cert_id", ""))
                and hash_match
            )
        )
    )
    fields_ok = all(
        row.get("status") == "MATCH"
        and bool(row.get("ocr_value"))
        and float(row.get("ocr_confidence") or 0) >= 0.80
        for row in (cert_row, name_row, date_row, issuer_row)
    )
    has_high_mismatch = any(m.get("severity") == "HIGH" for m in mismatches)
    tamper_flags = bool(
        visual_audit.get("has_visual_tampering")
        or ela.get("suspicious")
        or metadata.get("flags")
        or font_audit.get("anomalies")
        or anomaly_scan.get("homoglyph_count", 0)
        or anomaly_scan.get("zero_width_count", 0)
    )

    if not registry or (signed_qr and not signature_valid) or identity_conflict:
        verdict = "INVALID"
    elif (
        qr_ok
        and trust_score >= 88
        and not has_high_mismatch
        and fields_ok
        and not tamper_flags
        and hash_status != "MISMATCH"
    ):
        verdict = "VERIFIED"
    else:
        verdict = "SUSPICIOUS"

    if verdict == "VERIFIED":
        summary = (
            f"Certificate '{registry.get('cert_id')}' verified against the trusted issuer registry. "
            "The QR seal is valid, the printed fields match the registry, and no tampering indicators were found."
        )
        if hash_status == "MATCH":
            summary += " The uploaded file is byte-identical to the registered master (SHA-256 match)."
        elif hash_status == "NOT_AVAILABLE":
            summary += " No master-file hash was stored, so hash comparison was skipped."
    elif verdict == "SUSPICIOUS":
        top = warnings[:3] if warnings else ["One or more checks require human review."]
        summary = (
            f"A trusted record was found for '{registry.get('cert_id') if registry else 'this certificate'}', "
            "but the certificate cannot be confirmed as authentic without review: " + " ".join(top)
        )
    else:
        if not registry:
            summary = (
                "INVALID: no trusted issuer record matches the QR code, printed certificate ID or supplied ID. "
                "Authenticity cannot be claimed without a trusted registry record."
            )
        elif signed_qr and not signature_valid:
            summary = (
                "INVALID: the QR code's cryptographic signature does not match the institutional trust anchor. "
                "The QR payload has been altered or forged."
            )
        else:
            summary = f"INVALID: {conflict_detail or 'the document identity conflicts with the trusted registry.'}"

    # ── Checks list ──────────────────────────────────────────────────────────
    checks: List[Dict[str, Any]] = []
    _add_check(checks, "File validation", "PASS",
               f"Accepted {validation['kind'].upper()} file ({validation['size_bytes'] / 1024:.1f} KB).")
    _add_check(
        checks, "Trusted registry record",
        "PASS" if registry else "FAIL",
        f"Matched via {lookup_source}: {registry.get('cert_id')}." if registry
        else "No matching record in the trusted issuer registry.",
    )
    _add_check(
        checks, "QR code detected",
        "PASS" if qr_detected else "FAIL",
        f"Decoded {len(qr_scan.get('codes', []))} QR code(s) across {qr_scan.get('pages_scanned', 0)} page(s)."
        if qr_detected else (qr_scan.get("error") or "No readable QR code found."),
    )
    if qr_detected:
        _add_check(
            checks, "QR signature",
            "PASS" if signature_valid else ("FAIL" if signed_qr else "WARN"),
            signature_reason,
        )
    else:
        _add_check(checks, "QR signature", "NOT_AVAILABLE", "No QR code to verify.")
    _add_check(
        checks, "Certificate ID match",
        "PASS" if cert_row.get("status") == "MATCH" else ("WARN" if cert_row.get("status") == "NOT_DETECTED" else "FAIL"),
        f"Registry: {cert_row.get('registry_value') or '—'} | Printed: {cert_row.get('ocr_value') or 'not detected'}.",
    )
    _add_check(
        checks, "Recipient name match",
        "PASS" if name_row.get("status") == "MATCH" else ("WARN" if name_row.get("status") == "NOT_DETECTED" else "FAIL"),
        f"Registry: {name_row.get('registry_value') or '—'} | Printed: {name_row.get('ocr_value') or 'not detected'}.",
    )
    _add_check(
        checks, "Issue date match",
        "PASS" if date_row.get("status") == "MATCH" else ("WARN" if date_row.get("status") == "NOT_DETECTED" else "FAIL"),
        f"Registry: {date_row.get('registry_value') or '—'} | Printed: {date_row.get('ocr_value') or 'not detected'}.",
    )
    _add_check(
        checks, "Issuer match",
        "PASS" if issuer_row.get("status") == "MATCH" else ("WARN" if issuer_row.get("status") == "NOT_DETECTED" else "FAIL"),
        f"Registry: {issuer_row.get('registry_value') or '—'} | Printed: {issuer_row.get('ocr_value') or 'not detected'}.",
    )
    _add_check(
        checks, "SHA-256 hash",
        "PASS" if hash_status == "MATCH" else ("WARN" if hash_status == "NOT_AVAILABLE" else "FAIL"),
        f"Uploaded: {uploaded_sha[:32]}… | Registry: {registry_sha[:32] + '…' if registry_sha else 'not stored'}",
    )
    if visual_audit.get("performed"):
        _add_check(
            checks, "Visual integrity vs master",
            "FAIL" if visual_audit.get("has_visual_tampering") else "PASS",
            f"SSIM {visual_audit.get('ssim_score', 0):.4f}; altered area {visual_audit.get('tampered_area_pct', 0)}%.",
        )
    else:
        _add_check(checks, "Visual integrity vs master", "NOT_AVAILABLE",
                   visual_audit.get("reason", "No master reference available."))
    _add_check(
        checks, "Metadata integrity",
        "WARN" if metadata.get("flags") else "PASS",
        "; ".join(flag.get("title", "") for flag in metadata.get("flags", [])) or "No metadata anomalies detected.",
    )
    _add_check(
        checks, "Unicode integrity",
        "WARN" if anomaly_scan.get("homoglyph_count", 0) or anomaly_scan.get("zero_width_count", 0) else "PASS",
        f"Homoglyphs: {anomaly_scan.get('homoglyph_count', 0)} | Zero-width: {anomaly_scan.get('zero_width_count', 0)}.",
    )
    _add_check(
        checks, "OCR quality",
        "PASS" if text_info.get("ocr_confidence", 0) >= 70 else ("WARN" if text_info.get("ocr_available") else "NOT_AVAILABLE"),
        f"{text_info.get('ocr_engine')} | confidence {text_info.get('ocr_confidence', 0)}% | source {text_info.get('text_source')}.",
    )

    # ── Findings ─────────────────────────────────────────────────────────────
    findings: List[Dict[str, Any]] = []
    if verdict == "VERIFIED":
        findings.append({
            "code": "VERIFIED_TRUSTED_RECORD",
            "severity": "SUCCESS",
            "title": "Verified against trusted issuer record",
            "detail": summary,
        })
    for mismatch in mismatches:
        findings.append({
            "code": f"FIELD_MISMATCH_{mismatch['field'].upper()}",
            "severity": "HIGH" if mismatch["severity"] == "HIGH" else "MEDIUM",
            "title": f"{mismatch['label']} mismatch",
            "detail": mismatch["message"],
        })
    if not registry:
        findings.append({
            "code": "NO_TRUSTED_RECORD",
            "severity": "HIGH",
            "title": "No trusted issuer record",
            "detail": "No registry record matches the QR payload, printed certificate ID or supplied ID. The system does not claim authenticity without a trusted record.",
        })
    if signed_qr and not signature_valid:
        findings.append({
            "code": "INVALID_QR_SIGNATURE",
            "severity": "HIGH",
            "title": "QR signature invalid",
            "detail": signature_reason,
        })
    if identity_conflict:
        findings.append({
            "code": "IDENTITY_CONFLICT",
            "severity": "HIGH",
            "title": "Document identity conflict",
            "detail": conflict_detail,
        })
    for flag in metadata.get("flags", []):
        findings.append({
            "code": flag.get("code", "METADATA_ANOMALY"),
            "severity": flag.get("severity", "MEDIUM"),
            "title": flag.get("title", "Metadata anomaly"),
            "detail": flag.get("detail", ""),
        })
    if visual_audit.get("has_visual_tampering"):
        findings.append({
            "code": "VISUAL_TAMPERING",
            "severity": "HIGH",
            "title": "Visual alterations detected",
            "detail": f"SSIM comparison against the registered master found altered regions ({visual_audit.get('tampered_area_pct', 0)}% of the page).",
            "regions": visual_audit.get("tampered_regions", []),
        })
    if ela.get("suspicious"):
        findings.append({
            "code": "ELA_ANOMALY",
            "severity": "MEDIUM",
            "title": "Error Level Analysis anomaly",
            "detail": "Localised recompression differences were detected. Review the ELA heatmap alongside the other signals.",
        })
    if font_audit.get("anomalies"):
        for anomaly in font_audit["anomalies"]:
            findings.append({
                "code": anomaly.get("type", "FONT_ANOMALY"),
                "severity": anomaly.get("severity", "MEDIUM"),
                "title": "Font/layout inconsistency",
                "detail": anomaly.get("detail", ""),
            })
    if anomaly_scan.get("homoglyph_count", 0) or anomaly_scan.get("zero_width_count", 0):
        findings.append({
            "code": "UNICODE_EVASION",
            "severity": "MEDIUM",
            "title": "Unicode evasion characters detected",
            "detail": (
                f"Homoglyphs: {anomaly_scan.get('homoglyph_count', 0)}, "
                f"zero-width: {anomaly_scan.get('zero_width_count', 0)}. "
                "These can be used to make altered text look identical to the original."
            ),
        })

    recommendations: List[str] = []
    if verdict == "VERIFIED":
        recommendations.append("Accept the certificate. The trusted registry record, QR seal, printed fields and file hash are consistent.")
    elif verdict == "SUSPICIOUS":
        recommendations.append("Do not treat the certificate as verified yet. Review the mismatch details and contact the issuing institution.")
        if any(m["field"] == "recipient_name" for m in mismatches):
            recommendations.append("Ask the issuer to confirm the recipient name; the printed name differs even though the QR code may be unchanged.")
        if hash_status == "MISMATCH":
            recommendations.append("Request the original issued file or a fresh copy directly from the issuer.")
        if tamper_flags:
            recommendations.append("Inspect the ELA/SSIM evidence and the original master certificate before accepting.")
    else:
        recommendations.append("Reject or escalate the certificate until a trusted issuer record and valid QR seal can be produced.")
        recommendations.append("Do not claim authenticity based on the document alone; only a trusted registry match can confirm it.")

    report_id = f"cv_{int(time.time() * 1000)}_{hashlib.sha256((uploaded_sha + filename).encode()).hexdigest()[:6]}"
    created_at = time.strftime("%Y-%m-%d %H:%M:%S")

    report = {
        "id": report_id,
        "created_at": created_at,
        "verdict": verdict,
        "trust_score": trust_score,
        "risk_score": risk,
        "summary": summary,
        "filename": validation["filename"],
        "file": {
            "filename": validation["filename"],
            "mime_type": validation["mime_type"],
            "size_bytes": validation["size_bytes"],
            "sha256": uploaded_sha,
            "kind": validation["kind"],
        },
        "registry": {
            "found": registry is not None,
            "lookup_source": lookup_source,
            "lookup_id": lookup_id,
            "cert_id": (registry or {}).get("cert_id"),
            "recipient_name": (registry or {}).get("recipient_name"),
            "program": (registry or {}).get("program"),
            "issue_date": (registry or {}).get("issue_date"),
            "issuer": (registry or {}).get("issuer") or (registry or {}).get("signed_payload", {}).get("data", {}).get("issuer"),
            "grade": (registry or {}).get("grade"),
            "doc_sha256": (registry or {}).get("doc_sha256"),
            "registered_at": (registry or {}).get("registered_at"),
        },
        "qr": {
            "detected": qr_detected,
            "format": qr_format,
            "cert_id": qr_cert_id,
            "raw_text": qr_code.get("raw_text"),
            "data": qr_data,
            "signature_valid": signature_valid,
            "signature_reason": signature_reason,
            "pages_scanned": qr_scan.get("pages_scanned", 0),
            "codes_found": len(qr_scan.get("codes", [])),
        },
        "ocr": {
            "available": text_info.get("ocr_available", False),
            "engine": text_info.get("ocr_engine"),
            "confidence": text_info.get("ocr_confidence", 0.0),
            "word_count": text_info.get("ocr_word_count", 0),
            "text_source": field_source_summary,
            "text": (field_text or primary_text or combined_text or "")[:6000],
            "fields": {k: v for k, v in ocr_fields.items()},
        },
        "fields": field_rows,
        "mismatches": mismatches,
        "hash_check": {
            "status": hash_status,
            "uploaded_sha256": uploaded_sha,
            "registry_sha256": registry_sha,
            "available": hash_available,
            "match": hash_match,
        },
        "tampering": {
            "visual": visual_audit,
            "ela": ela,
            "metadata": metadata,
            "fonts": font_audit,
            "unicode": anomaly_scan,
            "image_quality": quality,
        },
        "checks": checks,
        "findings": findings,
        "warnings": warnings,
        "blockers": blockers,
        "recommendations": recommendations,
        "public_key_fingerprint": INSTITUTION_PUB_FINGERPRINT,
        "processing_ms": round((time.time() - started) * 1000, 1),
    }
    return report


# ──────────────────────────────────────────────────────────────────────────────
# Preview / auto-fill helper
# ──────────────────────────────────────────────────────────────────────────────


def analyze_certificate_file(file_bytes: bytes, filename: str) -> Dict[str, Any]:
    """
    Lightweight analysis used to auto-fill the registration form.

    This does NOT verify authenticity. It only reports what was extracted so an
    administrator can review/correct values before registering a trusted record.
    """
    validation = validate_certificate_file(filename, file_bytes)
    text_info = extract_certificate_text(file_bytes, filename)
    ocr_fields, _, field_text, field_source_summary = _extract_fields_from_sources(text_info)
    qr_scan = scan_qr_codes(file_bytes, filename)
    qr_code = qr_scan.get("chosen") or {}
    qr_data = qr_code.get("data") if isinstance(qr_code.get("data"), dict) else {}
    signature = qr_code.get("signature") or {}

    flat_fields = {key: _field_value(ocr_fields, key) for key in FIELD_LABELS}
    if qr_data:
        for key in FIELD_LABELS:
            qr_value = qr_data.get(key) or qr_data.get("recipient" if key == "recipient_name" else key)
            if qr_value and not flat_fields.get(key):
                flat_fields[key] = qr_value

    warnings: List[str] = []
    if not text_info.get("ocr_available") and not text_info.get("native_text"):
        warnings.append("OCR and PDF text extraction were unavailable; enter fields manually.")
    if not qr_scan.get("detected"):
        warnings.append("No QR code detected. A signed DocuTrace QR can be embedded when you register.")

    return {
        "success": True,
        "validation": validation,
        "fields": flat_fields,
        "fields_with_confidence": ocr_fields,
        "qr": {
            "detected": bool(qr_scan.get("detected")),
            "format": qr_code.get("format") or "NONE",
            "cert_id": qr_code.get("cert_id"),
            "raw_text": qr_code.get("raw_text"),
            "data": qr_data,
            "signature_valid": bool(signature.get("valid")),
            "signature_reason": signature.get("reason"),
            "pages_scanned": qr_scan.get("pages_scanned", 0),
        },
        "text": {
            "source": field_source_summary,
            "ocr_available": text_info.get("ocr_available"),
            "ocr_confidence": text_info.get("ocr_confidence", 0.0),
            "ocr_engine": text_info.get("ocr_engine"),
            "word_count": text_info.get("ocr_word_count", 0),
            "preview": (field_text or text_info.get("primary_text") or "")[:1500],
        },
        "warnings": warnings,
    }


# ──────────────────────────────────────────────────────────────────────────────
# Registration helper
# ──────────────────────────────────────────────────────────────────────────────


def prepare_certificate_registration(
    file_bytes: bytes,
    filename: str,
    form_fields: Dict[str, Any],
    overwrite: bool = False,
    existing_lookup=None,
) -> Dict[str, Any]:
    """
    Validates an uploaded master certificate, extracts fields, verifies any
    existing DocuTrace QR, and seals the file with a signed QR when necessary.

    Returns everything needed to persist a trusted registry record.
    """
    validation = validate_certificate_file(filename, file_bytes)
    text_info = extract_certificate_text(file_bytes, filename)
    ocr_fields, _, _, _ = _extract_fields_from_sources(text_info)
    qr_scan = scan_qr_codes(file_bytes, filename)
    qr_code = qr_scan.get("chosen") or {}
    qr_data = qr_code.get("data") if isinstance(qr_code.get("data"), dict) else {}
    signed_qr = qr_code.get("format") == "DOCUTRACE_SIGNED_JSON"
    signature = qr_code.get("signature") or {}
    signature_valid = bool(signature.get("valid"))

    warnings: List[str] = []

    # If the master already carries a valid DocuTrace QR, its signed identity is authoritative.
    if signed_qr and signature_valid:
        authoritative = {
            "cert_id": qr_data.get("cert_id"),
            "recipient_name": qr_data.get("recipient"),
            "issue_date": qr_data.get("issue_date"),
            "issuer": qr_data.get("issuer"),
        }
        conflicts = []
        for key, label in (
            ("cert_id", "Certificate ID"),
            ("recipient_name", "Recipient name"),
            ("issue_date", "Issue date"),
            ("issuer", "Issuer"),
        ):
            supplied = normalize_text(form_fields.get(key) or "")
            signed = normalize_text(authoritative.get(key) or "")
            if supplied and signed:
                if key == "recipient_name":
                    same = name_similarity(supplied, signed) >= 0.88
                elif key == "issue_date":
                    same = (parse_date(supplied) or supplied.lower()) == (parse_date(signed) or signed.lower())
                elif key == "issuer":
                    same = text_similarity(supplied, signed) >= 0.85
                else:
                    same = normalize_identifier(supplied) == normalize_identifier(signed)
                if not same:
                    conflicts.append(f"{label}: form says '{supplied}' but signed QR says '{signed}'.")
        if conflicts:
            raise CertificateValidationError(
                "The uploaded certificate contains a valid signed QR whose identity conflicts with the form: "
                + " ".join(conflicts)
                + " Use the signed values or re-issue the certificate."
            )
        final_fields = {
            "cert_id": authoritative["cert_id"],
            "recipient_name": authoritative["recipient_name"],
            "issue_date": authoritative["issue_date"],
            "issuer": authoritative["issuer"] or form_fields.get("issuer"),
            "program": form_fields.get("program") or _field_value(ocr_fields, "program"),
            "grade": form_fields.get("grade") or _field_value(ocr_fields, "grade"),
        }
        payload = qr_code.get("payload")
        raw_qr_string = qr_code.get("raw_text")
        qr_png = generate_qr_png(raw_qr_string or json.dumps(payload))
        sealed_bytes = file_bytes
        sealed_filename = validation["filename"]
        sealed_mime = validation["mime_type"]
        sealed = False
        source_sha = validation["sha256"]
    else:
        if signed_qr and not signature_valid:
            raise CertificateValidationError(
                "The uploaded certificate contains a DocuTrace QR with an INVALID signature. "
                "Re-registering a tampered file is blocked. Upload the original issuer file or a clean copy."
            )
        if qr_code.get("cert_id"):
            warnings.append(
                f"A non-signed QR code was found (cert id '{qr_code.get('cert_id')}'). "
                "A new signed DocuTrace QR seal will be embedded."
            )

        final_fields = {
            "cert_id": form_fields.get("cert_id") or qr_data.get("cert_id") or _field_value(ocr_fields, "cert_id"),
            "recipient_name": form_fields.get("recipient_name") or _field_value(ocr_fields, "recipient_name"),
            "issue_date": form_fields.get("issue_date") or _field_value(ocr_fields, "issue_date"),
            "issuer": form_fields.get("issuer") or _field_value(ocr_fields, "issuer"),
            "program": form_fields.get("program") or _field_value(ocr_fields, "program"),
            "grade": form_fields.get("grade") or _field_value(ocr_fields, "grade"),
        }

        missing = [label for key, label in (
            ("cert_id", "Certificate ID"),
            ("recipient_name", "Recipient name"),
            ("issue_date", "Issue date"),
        ) if not final_fields.get(key)]
        if missing:
            raise CertificateValidationError(
                "Could not determine required certificate fields: " + ", ".join(missing)
                + ". Enter them manually or upload a clearer certificate."
            )

        # Normalise the date for storage and signing.
        final_fields["issue_date"] = parse_date(final_fields["issue_date"]) or final_fields["issue_date"]
        if not final_fields.get("issuer"):
            final_fields["issuer"] = "Unspecified Issuer"
            warnings.append("No issuer was found in the form, OCR text or QR payload; the record uses 'Unspecified Issuer'.")

        source_sha = validation["sha256"]
        payload_pack = sign_certificate_payload(
            cert_id=str(final_fields["cert_id"]),
            recipient_name=str(final_fields["recipient_name"]),
            issue_date=str(final_fields["issue_date"]),
            doc_sha256=source_sha,
            issuer=str(final_fields["issuer"]),
        )
        payload = payload_pack["payload"]
        raw_qr_string = payload_pack["raw_qr_string"]
        qr_png = generate_qr_png(raw_qr_string)
        if qr_png:
            sealed_bytes, sealed_filename, sealed_mime, sealed = embed_qr_into_file(
                file_bytes, validation["filename"], qr_png
            )
        else:
            sealed_bytes, sealed_filename, sealed_mime, sealed = file_bytes, validation["filename"], validation["mime_type"], False
            warnings.append("QR generation is unavailable; the certificate was registered without an embedded QR.")

        if not sealed:
            warnings.append(
                "The QR seal could not be embedded into the uploaded file. The signed QR is stored in the "
                "registry and returned for download, but verifying this exact file may report a missing QR."
            )

    sealed_sha = hashlib.sha256(sealed_bytes).hexdigest()

    return {
        "validation": validation,
        "fields": final_fields,
        "ocr_fields": ocr_fields,
        "text_info": text_info,
        "qr_scan": qr_scan,
        "signed_payload": payload,
        "raw_qr_string": raw_qr_string,
        "qr_png_data_url": qr_png_data_url(raw_qr_string) if raw_qr_string else "",
        "sealed_bytes": sealed_bytes,
        "sealed_filename": sealed_filename,
        "sealed_mime": sealed_mime,
        "sealed": sealed,
        "source_sha256": source_sha,
        "doc_sha256": sealed_sha,
        "warnings": warnings,
        "existing_qr": {
            "detected": qr_scan.get("detected"),
            "format": qr_code.get("format"),
            "cert_id": qr_code.get("cert_id"),
            "signature_valid": signature_valid,
        },
    }
