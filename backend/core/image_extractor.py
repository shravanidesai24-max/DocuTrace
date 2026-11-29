"""
Document Image and Diagram Extractor
DocuTrace - Multimodal Document Processing Pipeline
Extracts embedded diagrams, flowcharts, screenshots, and visual figures
from PDF (via PyMuPDF) and DOCX (via zip extraction).
"""

import io
import os
import zipfile
import hashlib
from typing import List, Dict, Any, Optional

try:
    import pymupdf as fitz
except ImportError:
    try:
        import fitz
    except ImportError:
        fitz = None


def extract_images_from_pdf_bytes(pdf_bytes: bytes, max_images: int = 20) -> List[Dict[str, Any]]:
    """
    Extracts embedded raster images and diagrams from PDF bytes using PyMuPDF.
    """
    images: List[Dict[str, Any]] = []
    if not fitz or not pdf_bytes:
        return images

    try:
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        img_idx = 0

        for page_num in range(len(doc)):
            page = doc[page_num]
            image_list = page.get_images(full=True)

            for img_info in image_list:
                if img_idx >= max_images:
                    break

                xref = img_info[0]
                base_image = doc.extract_image(xref)
                image_bytes = base_image["image"]
                image_ext = base_image.get("ext", "png")
                width = base_image.get("width", 0)
                height = base_image.get("height", 0)

                # Filter out tiny icons, decorative bullet points, or hairline dividers
                if width < 50 or height < 50 or len(image_bytes) < 1024:
                    continue

                img_hash = hashlib.sha256(image_bytes).hexdigest()[:16]
                images.append({
                    "id": f"pdf_p{page_num + 1}_img_{img_idx}",
                    "page": page_num + 1,
                    "width": width,
                    "height": height,
                    "extension": image_ext,
                    "size_bytes": len(image_bytes),
                    "hash": img_hash,
                    "bytes": image_bytes
                })
                img_idx += 1

        doc.close()
    except Exception as e:
        print(f"Error extracting images from PDF: {e}")

    return images


def extract_images_from_docx_bytes(docx_bytes: bytes, max_images: int = 20) -> List[Dict[str, Any]]:
    """
    Extracts embedded diagrams and screenshots from DOCX bytes via internal media zip archive.
    """
    images: List[Dict[str, Any]] = []
    if not docx_bytes:
        return images

    try:
        with zipfile.ZipFile(io.BytesIO(docx_bytes)) as z:
            media_files = [f for f in z.namelist() if f.startswith("word/media/")]
            img_idx = 0

            for fpath in media_files:
                if img_idx >= max_images:
                    break

                img_bytes = z.read(fpath)
                ext = fpath.split(".")[-1].lower() if "." in fpath else "png"

                # Filter out small bullet icons
                if len(img_bytes) < 1024:
                    continue

                img_hash = hashlib.sha256(img_bytes).hexdigest()[:16]
                images.append({
                    "id": f"docx_media_{img_idx}",
                    "page": 1,
                    "width": 0,
                    "height": 0,
                    "extension": ext,
                    "size_bytes": len(img_bytes),
                    "hash": img_hash,
                    "bytes": img_bytes
                })
                img_idx += 1
    except Exception as e:
        print(f"Error extracting images from DOCX: {e}")

    return images


def detect_file_type_from_bytes(file_bytes: bytes) -> str:
    """
    Detects document type from magic bytes.
    Returns 'docx', 'pdf', or '' (unknown).
    """
    if not file_bytes or len(file_bytes) < 4:
        return ""
    # DOCX / ODT / PPTX / XLSX are all ZIP archives (magic: PK\x03\x04)
    if file_bytes[:4] == b"\x50\x4b\x03\x04":
        return "docx"
    # PDF starts with %PDF
    if file_bytes[:4] == b"\x25\x50\x44\x46":
        return "pdf"
    return ""


def extract_images_from_document(
    filename: str,
    file_bytes: bytes
) -> List[Dict[str, Any]]:
    """
    Universal extractor: retrieves embedded diagrams and visual figures from any document format.
    Uses magic-byte detection as the primary dispatch strategy so that document titles
    without file extensions (e.g. "WT_IEEE_Paper" vs "WT_IEEE_Paper.docx") always work.
    """
    if not file_bytes:
        return []

    # --- Primary: magic-byte detection (robust, extension-agnostic) ---
    magic_type = detect_file_type_from_bytes(file_bytes)
    if magic_type == "docx":
        return extract_images_from_docx_bytes(file_bytes)
    if magic_type == "pdf":
        return extract_images_from_pdf_bytes(file_bytes)

    # --- Fallback: use filename extension ---
    lower = filename.lower()
    if lower.endswith(".pdf"):
        return extract_images_from_pdf_bytes(file_bytes)
    elif lower.endswith(".docx"):
        return extract_images_from_docx_bytes(file_bytes)
    elif lower.endswith((".png", ".jpg", ".jpeg", ".bmp", ".webp")):
        img_hash = hashlib.sha256(file_bytes).hexdigest()[:16]
        return [{
            "id": "standalone_image_0",
            "page": 1,
            "width": 0,
            "height": 0,
            "extension": lower.split(".")[-1],
            "size_bytes": len(file_bytes),
            "hash": img_hash,
            "bytes": file_bytes
        }]

    return []

