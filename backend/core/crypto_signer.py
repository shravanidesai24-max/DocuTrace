"""
DocuTrace Cryptographic & Certificate Management Engine
Handles:
  1. Local HMAC-SHA256 signing-key generation & persistence
  2. Digitally Signed QR Payload Creation & Cryptographic Signature Validation
  3. OpenCV QR Code Detection & Localization from uploaded PDF/images
  4. Institutional Certificate Registration & Local Trust-Anchor Management
Paper Reference: Section III-C, Section VI-A, VI-B
"""

import os
import io
import json
import time
import base64
import hashlib
import hmac
from typing import Dict, Any, List, Optional, Tuple

try:
    import cv2
    import numpy as np
    CV2_AVAILABLE = True
except ImportError:
    cv2 = None
    np = None
    CV2_AVAILABLE = False

try:
    import pymupdf as fitz
except ImportError:
    try:
        import fitz
    except ImportError:
        fitz = None

# Local secure keystore directory (Paper Section VI-C: keys stored separate from docs)
KEYSTORE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "keystore")
os.makedirs(KEYSTORE_DIR, exist_ok=True)

MASTER_SECRET_KEY_FILE = os.path.join(KEYSTORE_DIR, "institution_signing_key.key")
PUBLIC_KEY_FILE = os.path.join(KEYSTORE_DIR, "institution_public_key.pub")


def get_or_create_institution_keys() -> Tuple[bytes, str]:
    """
    Initializes the local HMAC signing key and its public fingerprint.
    """
    if os.path.exists(MASTER_SECRET_KEY_FILE):
        with open(MASTER_SECRET_KEY_FILE, "rb") as f:
            secret_key = f.read()
    else:
        # Generate 256-bit cryptographic entropy
        secret_key = os.urandom(32)
        with open(MASTER_SECRET_KEY_FILE, "wb") as f:
            f.write(secret_key)

    # Derive public verification fingerprint
    pub_fingerprint = hashlib.sha256(secret_key + b"::DOCUTRACE_PUBLIC_VERIFY_V1").hexdigest()
    with open(PUBLIC_KEY_FILE, "w", encoding="utf-8") as f:
        f.write(pub_fingerprint)

    return secret_key, pub_fingerprint


INSTITUTION_KEY, INSTITUTION_PUB_FINGERPRINT = get_or_create_institution_keys()


def sign_certificate_payload(
    cert_id: str,
    recipient_name: str,
    issue_date: str,
    doc_sha256: str,
    issuer: str = "DocuTrace Authorized Institution"
) -> Dict[str, Any]:
    """
    Constructs a digitally signed canonical certificate payload.
    Paper Eq. / Section III-C: Generates a digitally signed QR payload.
    """
    payload_data = {
        "cert_id": cert_id.strip(),
        "recipient": recipient_name.strip(),
        "issue_date": issue_date.strip(),
        "doc_hash": doc_sha256.strip(),
        "issuer": issuer.strip()
    }

    # Canonical byte representation for deterministic signing
    canonical_bytes = json.dumps(payload_data, sort_keys=True, separators=(',', ':')).encode("utf-8")
    signature = hmac.new(INSTITUTION_KEY, canonical_bytes, hashlib.sha256).hexdigest()

    signed_qr_envelope = {
        "docutrace_seal": "V1",
        "data": payload_data,
        "sig": signature,
        "key_id": INSTITUTION_PUB_FINGERPRINT[:16]
    }

    # Encode as compact QR string payload
    compact_json = json.dumps(signed_qr_envelope, separators=(',', ':'))
    return {
        "payload": signed_qr_envelope,
        "raw_qr_string": compact_json,
        "signature": signature
    }


def verify_qr_signature(signed_payload: Any) -> Dict[str, Any]:
    """
    Cryptographically validates the digital signature using the local public trust anchor.
    Accepts either a parsed dictionary or a raw JSON string from a QR code.
    """
    if isinstance(signed_payload, str):
        try:
            signed_payload = json.loads(signed_payload)
        except Exception as e:
            return {"valid": False, "reason": f"Malformed JSON in QR string: {str(e)}"}

    if not isinstance(signed_payload, dict):
        return {"valid": False, "reason": "Malformed payload structure (expected JSON dict)"}

    if "data" not in signed_payload or "sig" not in signed_payload:
        return {"valid": False, "reason": "Missing signature envelope or data block"}

    data_block = signed_payload["data"]
    claimed_sig = signed_payload.get("sig", "")

    canonical_bytes = json.dumps(data_block, sort_keys=True, separators=(',', ':')).encode("utf-8")
    expected_sig = hmac.new(INSTITUTION_KEY, canonical_bytes, hashlib.sha256).hexdigest()

    # Constant-time comparison to prevent timing side-channel attacks
    is_valid = hmac.compare_digest(expected_sig, claimed_sig)

    return {
        "valid": is_valid,
        "data": data_block,
        "claimed_sig": claimed_sig,
        "expected_sig": expected_sig,
        "reason": "Cryptographically Authentic Institutional Seal" if is_valid else "INVALID SIGNATURE: QR payload has been tampered with or forged!"
    }


def detect_and_decode_qr_from_image(image_bytes: bytes) -> Dict[str, Any]:
    """
    Uses OpenCV cv2.QRCodeDetector to locate, deskew, and decode QR codes from image bytes.
    Paper Section III-C: Detects and extracts the QR code using OpenCV.
    """
    if not CV2_AVAILABLE or not image_bytes:
        return {"detected": False, "error": "OpenCV not available or empty image"}

    try:
        nparr = np.frombuffer(image_bytes, np.uint8)
        img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        if img is None:
            return {"detected": False, "error": "Failed to decode image"}

        detector = cv2.QRCodeDetector()
        decoded_text, points, _ = detector.detectAndDecode(img)

        if not decoded_text and points is not None:
            # Multi-detector fallback
            multi_detector = cv2.QRCodeDetector()
            retval, decoded_info, _, _ = multi_detector.detectAndDecodeMulti(img)
            if retval and len(decoded_info) > 0 and decoded_info[0]:
                decoded_text = decoded_info[0]

        if not decoded_text:
            return {
                "detected": False,
                "message": "No readable QR code found on document image"
            }

        # Try parsing JSON envelope
        parsed_payload = None
        try:
            parsed_payload = json.loads(decoded_text)
        except Exception:
            parsed_payload = {"raw_text": decoded_text}

        return {
            "detected": True,
            "raw_text": decoded_text,
            "payload": parsed_payload,
            "points": points.tolist() if points is not None else []
        }
    except Exception as e:
        return {"detected": False, "error": str(e)}


def extract_qr_from_pdf_or_image(file_bytes: bytes, filename: str) -> Dict[str, Any]:
    """
    Renders PDF page to image or directly processes image to scan for QR codes.
    """
    lower = filename.lower()
    if lower.endswith(".pdf") and fitz:
        try:
            doc = fitz.open(stream=file_bytes, filetype="pdf")
            if len(doc) > 0:
                # Render Page 1 at 200 DPI for high-precision QR scanning
                page = doc[0]
                pix = page.get_pixmap(dpi=200)
                img_bytes = pix.tobytes("png")
                doc.close()
                return detect_and_decode_qr_from_image(img_bytes)
            doc.close()
        except Exception as e:
            return {"detected": False, "error": f"PDF render error: {e}"}

    return detect_and_decode_qr_from_image(file_bytes)
