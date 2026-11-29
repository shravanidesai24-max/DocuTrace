"""
Document Authenticity Verification Engine
DocuTrace - Advanced Verification Module for Certificates & Official Records
Paper Reference: Section III-C (Certificate Integrity Verification) & Section III-D (Certificate Modification Detection)
Combines:
  1. OpenCV QR Code Detection & Localization
  2. Cryptographic Digital Signature Verification (Root-of-Trust)
  3. Original vs Suspect Document Comparison (SHA-256 + Jaccard similarity)
  4. Visual SSIM Pixel Tamper Heatmap & Bounding Box Inspection
  5. PDF Font Resource Analysis & Homoglyph Anomaly Scanning
  6. Metadata Timestamp & Producer Tool Forensics
"""

import os
import hashlib
import time
from typing import Dict, Any, List, Optional

from .preprocessor import inspect_anomalies, normalize_text
from .crypto_signer import extract_qr_from_pdf_or_image, verify_qr_signature
from .cert_modifier import perform_complete_certificate_tamper_audit, render_pdf_page_to_mat
from ..database.db import get_certificate_record, record_verification_report, list_documents as db_list_documents, get_document as db_get_document


# ─── Helpers ───────────────────────────────────────────────────────────────────

def _jaccard_text_similarity(text_a: str, text_b: str) -> float:
    """
    Computes word-level Jaccard similarity between two texts.
    Paper Section III-B: used to quantify how much the suspect deviates from original.
    Returns a float in [0, 1].
    """
    if not text_a or not text_b:
        return 0.0
    set_a = set(normalize_text(text_a).split())
    set_b = set(normalize_text(text_b).split())
    if not set_a and not set_b:
        return 1.0
    intersection = len(set_a & set_b)
    union = len(set_a | set_b)
    return round(intersection / union, 4) if union > 0 else 0.0


def _find_matching_original(suspect_text: str, suspect_sha256: str) -> Optional[Dict[str, Any]]:
    """
    Searches the corpus for the best-matching Original Reference document.
    Priority: exact SHA-256 match → then highest Jaccard word similarity.
    Returns the best-matching original doc dict (with text), or None.
    """
    try:
        all_docs = db_list_documents()
    except Exception:
        return None

    originals = [
        d for d in all_docs
        if (d.get("category") or "").strip().lower() in ("original reference", "original")
    ]
    if not originals:
        return None

    # 1. Try exact normalized SHA-256 match first
    for orig_meta in originals:
        raw_sha = (orig_meta.get("raw_sha256") or "")  # truncated in list_documents
        # For exact match we need the full document record
        full_orig = db_get_document(orig_meta["id"])
        if full_orig and full_orig.get("raw_sha256") == suspect_sha256:
            full_orig["_match_type"] = "EXACT_HASH"
            full_orig["_similarity"] = 1.0
            return full_orig

    # 2. Fall back to best Jaccard text similarity
    best = None
    best_sim = 0.0
    for orig_meta in originals:
        full_orig = db_get_document(orig_meta["id"])
        if not full_orig:
            continue
        orig_text = full_orig.get("text") or ""
        if not orig_text:
            continue
        sim = _jaccard_text_similarity(suspect_text, orig_text)
        if sim > best_sim:
            best_sim = sim
            best = full_orig

    if best and best_sim >= 0.10:  # Minimum 10% word overlap to be considered a match
        best["_match_type"] = "TEXT_SIMILARITY"
        best["_similarity"] = best_sim
        return best

    return None


def _severity_tag(sev: str) -> str:
    """Normalize backend severity codes to frontend-renderable tags."""
    mapping = {
        "CRITICAL": "HIGH",
        "WARNING":  "MEDIUM",
        "INFO":     "LOW",
        "SUCCESS":  "PASS",
        "HIGH":     "HIGH",
        "MEDIUM":   "MEDIUM",
        "LOW":      "LOW",
        "PASS":     "PASS",
    }
    return mapping.get(sev.upper(), "LOW")


# ─── Main Verification Engine ───────────────────────────────────────────────────

def verify_document_authenticity(
    filename: str,
    raw_text: str,
    metadata: Dict[str, Any],
    file_bytes: bytes = b"",
    cert_id: Optional[str] = None
) -> Dict[str, Any]:
    """
    Performs comprehensive multi-vector authenticity analysis on a document or certificate.

    For ORIGINAL REFERENCE documents:
      - Acts as a provenance audit: checks digital seal, metadata integrity, encoding purity.
      - Does NOT penalize for missing QR seal (originals are master references, not submitted copies).

    For SUSPICIOUS SUBMISSION documents:
      - Finds best-matching original in corpus using SHA-256 / Jaccard similarity.
      - Computes text-level similarity score to quantify degree of modification.
      - Flags: exact copy (possible plagiarism), partial modification, or unrelated submission.
      - Runs all forensic vectors: homoglyphs, zero-width, timestamp, metadata producer.

    Paper Section III-C & III-D: QR code detection, signature verification, SSIM heatmap.
    """
    findings: List[Dict[str, Any]] = []
    trust_score = 100

    doc_category = (metadata.get("_category") or "").strip().lower()
    is_suspect = "suspicious" in doc_category or "suspect" in doc_category
    is_original = "original" in doc_category

    # Compute file SHA-256
    file_sha256 = (
        hashlib.sha256(file_bytes).hexdigest()
        if file_bytes
        else hashlib.sha256(raw_text.encode("utf-8")).hexdigest()
    )

    # ── 1. Text Evasion Scanning (Homoglyphs & Zero-Width) ──────────────────────
    # Paper Section III-D: detect character substitution evasion techniques
    anomalies = inspect_anomalies(raw_text)

    if anomalies["zero_width_count"] > 0:
        deduction = min(35, anomalies["zero_width_count"] * 5)
        trust_score -= deduction
        findings.append({
            "code": "ZWSP_EVASION",
            "severity": _severity_tag("CRITICAL"),
            "title": "Hidden Zero-Width Characters Detected",
            "detail": (
                f"Found {anomalies['zero_width_count']} invisible characters (Zero-Width Space / Non-Joiner / BOM). "
                "These are commonly inserted to alter file hash fingerprints or evade plagiarism detection systems."
            ),
            "samples": anomalies["zero_width_details"]
        })

    if anomalies["homoglyph_count"] > 0:
        deduction = min(40, anomalies["homoglyph_count"] * 8)
        trust_score -= deduction
        findings.append({
            "code": "HOMOGLYPH_SPOOFING",
            "severity": _severity_tag("CRITICAL"),
            "title": "Unicode Homoglyph Spoofing Detected",
            "detail": (
                f"Found {anomalies['homoglyph_count']} Cyrillic or Greek lookalike characters embedded in Latin words. "
                "This technique replaces standard letters (e.g., 'a' → Cyrillic 'а') to fool string-match plagiarism detectors."
            ),
            "samples": anomalies["homoglyph_details"]
        })

    # ── 2. QR Code Detection & Cryptographic Signature Verification ─────────────
    # Paper Section III-C: scan for DocuTrace-signed QR envelope
    qr_result = {"detected": False}
    qr_sig_result = {"valid": False}
    detected_cert_id = cert_id

    if file_bytes:
        qr_result = extract_qr_from_pdf_or_image(file_bytes, filename)
        if qr_result.get("detected"):
            payload = qr_result.get("payload", {})
            if isinstance(payload, dict) and "sig" in payload:
                qr_sig_result = verify_qr_signature(payload)
                data_block = payload.get("data", {})
                detected_cert_id = data_block.get("cert_id", detected_cert_id)

                if qr_sig_result["valid"]:
                    findings.append({
                        "code": "CRYPTOGRAPHIC_SIGNATURE_VALID",
                        "severity": _severity_tag("SUCCESS"),
                        "title": "Cryptographically Authentic Institutional Seal",
                        "detail": (
                            f"Digital signature verified for Certificate ID '{detected_cert_id}'. "
                            "Payload integrity guaranteed by institutional HMAC-SHA256 root-of-trust."
                        )
                    })
                else:
                    trust_score -= 50
                    findings.append({
                        "code": "CRYPTOGRAPHIC_SIGNATURE_TAMPERED",
                        "severity": _severity_tag("CRITICAL"),
                        "title": "Digital Signature Invalid — QR Code Forged",
                        "detail": (
                            "The HMAC-SHA256 signature in the QR payload does NOT match the institutional key. "
                            "The certificate data has been altered or the QR code was fraudulently copied from another document."
                        )
                    })
            else:
                findings.append({
                    "code": "PLAIN_QR_DETECTED",
                    "severity": _severity_tag("INFO"),
                    "title": "Plain QR Code Detected (No DocuTrace Seal)",
                    "detail": "A QR code was found on the document, but it does not carry a DocuTrace cryptographic envelope."
                })

    # ── 3. Certificate Registry Lookup ──────────────────────────────────────────
    registered_cert = None
    if detected_cert_id:
        registered_cert = get_certificate_record(detected_cert_id)

    # ── 4. Certificate Visual & Font Forensics (SSIM Heatmap) ─────────────────
    # Paper Section III-D: pixel-level tamper detection
    visual_audit = {"ssim_score": 1.0, "has_visual_tampering": False, "heatmap_base64": ""}
    font_audit = {"fonts_used": [], "anomalies": []}

    if registered_cert:
        ref_hash = registered_cert.get("doc_sha256", "")
        if ref_hash and file_sha256 == ref_hash:
            findings.append({
                "code": "EXACT_HASH_MATCH",
                "severity": _severity_tag("SUCCESS"),
                "title": "File Hash Matches Official Certificate Registry",
                "detail": f"SHA-256 of uploaded file matches the registered master certificate ({ref_hash[:16]}…). File is byte-identical to the original."
            })
        elif ref_hash:
            trust_score -= 30
            findings.append({
                "code": "HASH_MISMATCH",
                "severity": _severity_tag("WARNING"),
                "title": "Document Hash Differs from Master Certificate Record",
                "detail": "The file SHA-256 does not match the registered master. The document may have been edited after issuance."
            })

        # Visual SSIM heatmap comparison
        ref_path = registered_cert.get("reference_file_path", "")
        ref_bytes = b""
        if ref_path and os.path.exists(ref_path):
            try:
                with open(ref_path, "rb") as rf:
                    ref_bytes = rf.read()
            except Exception:
                pass

        if ref_bytes and file_bytes:
            audit_res = perform_complete_certificate_tamper_audit(
                uploaded_bytes=file_bytes,
                uploaded_filename=filename,
                reference_bytes=ref_bytes,
                reference_filename=os.path.basename(ref_path)
            )
            visual_audit = audit_res.get("visual_audit", visual_audit)
            font_audit = audit_res.get("font_audit", font_audit)

            if visual_audit.get("has_visual_tampering"):
                trust_score -= 35
                findings.append({
                    "code": "VISUAL_TAMPER_HEATMAP",
                    "severity": _severity_tag("CRITICAL"),
                    "title": "Visual Alterations Detected via SSIM Difference Heatmap",
                    "detail": (
                        f"Structural pixel differences identified — {visual_audit.get('tampered_area_pct', 0):.1f}% of document area altered, "
                        f"{visual_audit.get('tampered_regions_count', 0)} modified regions. See heatmap below."
                    ),
                    "regions": visual_audit.get("tampered_regions", [])
                })

            for fa in font_audit.get("anomalies", []):
                trust_score -= 20
                findings.append({
                    "code": fa["type"],
                    "severity": _severity_tag(fa["severity"]),
                    "title": "Suspicious Font Inconsistency",
                    "detail": fa["detail"]
                })
    else:
        # Independent font audit for PDFs not in cert registry
        if file_bytes and filename.lower().endswith(".pdf"):
            from .cert_modifier import extract_pdf_font_and_layout_structures
            font_audit = extract_pdf_font_and_layout_structures(file_bytes)
            for fa in font_audit.get("anomalies", []):
                trust_score -= 20
                findings.append({
                    "code": fa["type"],
                    "severity": _severity_tag(fa["severity"]),
                    "title": "Font Resource Anomaly",
                    "detail": fa["detail"]
                })

    # ── 5. Original vs Suspect Comparison ───────────────────────────────────────
    # Core of the research paper: match suspect against corpus originals
    original_match = None
    similarity_to_original = None

    if is_suspect:
        original_match = _find_matching_original(raw_text, file_sha256)

        if original_match:
            sim = original_match.get("_similarity", 0.0)
            match_type = original_match.get("_match_type", "TEXT_SIMILARITY")
            orig_name = original_match.get("filename") or original_match.get("title") or "Unknown Original"
            similarity_to_original = sim

            if match_type == "EXACT_HASH":
                # Perfect byte-for-byte copy of original — could be legitimate or plagiarism
                findings.append({
                    "code": "EXACT_COPY_OF_ORIGINAL",
                    "severity": _severity_tag("WARNING"),
                    "title": "Exact Copy of Original Reference Document",
                    "detail": (
                        f"This submission is a byte-identical copy of original document '{orig_name}'. "
                        "If submitted as own work, this constitutes plagiarism. No modifications were made."
                    )
                })
                trust_score -= 20
            elif sim >= 0.85:
                # Very high overlap — minor edits to original
                trust_score -= 25
                findings.append({
                    "code": "HIGH_SIMILARITY_TO_ORIGINAL",
                    "severity": _severity_tag("WARNING"),
                    "title": f"High Textual Overlap with Original ({sim*100:.1f}%)",
                    "detail": (
                        f"This suspect document is {sim*100:.1f}% similar (Jaccard word-level) to original '{orig_name}'. "
                        "Minor word substitutions or reformatting detected. Document appears to be a modified copy."
                    )
                })
            elif sim >= 0.50:
                # Moderate overlap — significant sections shared
                trust_score -= 15
                findings.append({
                    "code": "MODERATE_SIMILARITY_TO_ORIGINAL",
                    "severity": _severity_tag("WARNING"),
                    "title": f"Moderate Textual Overlap with Original ({sim*100:.1f}%)",
                    "detail": (
                        f"Approximately {sim*100:.1f}% of words match original document '{orig_name}'. "
                        "Significant shared content detected — suspect document may contain plagiarised sections."
                    )
                })
            elif sim >= 0.10:
                findings.append({
                    "code": "LOW_SIMILARITY_TO_ORIGINAL",
                    "severity": _severity_tag("INFO"),
                    "title": f"Low Textual Overlap with Best-Match Original ({sim*100:.1f}%)",
                    "detail": (
                        f"Closest matching original is '{orig_name}' with only {sim*100:.1f}% word overlap. "
                        "Content is largely different from corpus originals."
                    )
                })
        else:
            findings.append({
                "code": "NO_ORIGINAL_MATCH",
                "severity": _severity_tag("INFO"),
                "title": "No Matching Original Reference Found in Corpus",
                "detail": (
                    "No original reference document in the corpus closely matches this submission. "
                    "Upload the corresponding original document via Upload & Corpus for a full comparison."
                )
            })

    # ── 6. PDF Digital Seal & Metadata Producer Forensics ─────────────────────
    pdf_sig_present = bool(file_bytes and b"/ByteRange" in file_bytes and b"/Sig" in file_bytes)
    has_digital_signature = bool(pdf_sig_present or qr_sig_result.get("valid"))

    # Only flag missing seal for suspect documents — originals are reference docs, not certified submissions
    if not has_digital_signature and is_suspect and not registered_cert:
        trust_score -= 15
        findings.append({
            "code": "UNSEALED_SUBMISSION",
            "severity": _severity_tag("WARNING"),
            "title": "Suspect Document Has No Cryptographic Seal",
            "detail": (
                "This suspicious submission carries no embedded PKCS#7 digital signature or DocuTrace QR seal. "
                "Authentic institutional documents are typically digitally sealed at issuance."
            )
        })

    # Metadata producer tool detection
    producer_str = f"{metadata.get('producer', '')} {metadata.get('creator', '')}".lower()
    suspicious_editors = {
        "ilovepdf": "iLovePDF online converter",
        "smallpdf": "SmallPDF online converter",
        "sejda": "Sejda PDF editor",
        "pdf2go": "PDF2Go online tool",
        "sodapdf": "SodaPDF editor",
        "pdffiller": "PDFfiller form editor",
        "photoshop": "Adobe Photoshop (image editor)",
        "gimp": "GIMP image editor",
        "canva": "Canva design tool"
    }
    matched_editor = None
    matched_editor_name = None
    for key, label in suspicious_editors.items():
        if key in producer_str:
            matched_editor = key
            matched_editor_name = label
            break

    if matched_editor:
        trust_score -= 20
        findings.append({
            "code": "SUSPICIOUS_PRODUCER_TOOL",
            "severity": _severity_tag("WARNING"),
            "title": f"External PDF Re-packager Detected: {matched_editor_name}",
            "detail": (
                f"Document metadata reveals post-creation processing by '{matched_editor_name}' "
                f"(Producer: {metadata.get('producer') or metadata.get('creator')}). "
                "Legitimate institutional documents are typically generated directly by authoring tools without online conversion."
            )
        })

    if metadata.get("_duplicate_of"):
        trust_score -= 20
        findings.append({
            "code": "CORPUS_DUPLICATE_MATCH",
            "severity": _severity_tag("WARNING"),
            "title": "Exact Content Duplicate of Existing Corpus Document",
            "detail": f"Normalized text content is identical to an existing document already in the corpus (ID: {metadata.get('_duplicate_of')})."
        })

    # ── 7. Metadata Timestamp Sanity Check ──────────────────────────────────────
    # Paper Section III-D: detect backdated or impossible timestamps
    created_date = metadata.get("created_date", "")
    modified_date = metadata.get("modified_date", "")
    if created_date and modified_date and modified_date < created_date and created_date != modified_date:
        trust_score -= 25
        findings.append({
            "code": "TIMESTAMP_PARADOX",
            "severity": _severity_tag("WARNING"),
            "title": "Metadata Timestamp Paradox — Possible Backdating",
            "detail": (
                f"Modification date ({modified_date}) precedes creation date ({created_date}). "
                "This is physically impossible in legitimate documents and strongly indicates manual metadata tampering."
            )
        })

    # ── 8. Positive Verdict for Clean Original Reference ────────────────────────
    if is_original and not findings:
        findings.append({
            "code": "ORIGINAL_REFERENCE_CLEAN",
            "severity": _severity_tag("SUCCESS"),
            "title": "Original Reference Document — No Anomalies Detected",
            "detail": "This document is registered as an Original Reference. No encoding anomalies, metadata inconsistencies, or tampering indicators were found."
        })
    elif is_original and trust_score >= 70:
        findings.insert(0, {
            "code": "ORIGINAL_REFERENCE_REGISTERED",
            "severity": _severity_tag("SUCCESS"),
            "title": "Registered Original Reference Document",
            "detail": "This document is a master reference in the DocuTrace corpus. Minor audit flags (if any) are noted below."
        })

    # ── Final Scoring ─────────────────────────────────────────────────────────
    trust_score = max(0, min(100, trust_score))

    if trust_score >= 85:
        risk_level = "VERIFIED_GENUINE"
    elif trust_score >= 65:
        risk_level = "PROBABLE_GENUINE"
    elif trust_score >= 40:
        risk_level = "SUSPICIOUS_ANOMALIES"
    else:
        risk_level = "HIGH_RISK_ALTERED"

    # ── Persist Verification Report ──────────────────────────────────────────
    report_record = {
        "id": f"vr_{int(time.time()*1000)}",
        "cert_id": detected_cert_id or "",
        "uploaded_filename": filename,
        "qr_detected": qr_result.get("detected", False),
        "signature_valid": qr_sig_result.get("valid", False),
        "hash_match": registered_cert is not None and (file_sha256 == registered_cert.get("doc_sha256")),
        "visual_ssim_score": visual_audit.get("ssim_score", 1.0),
        "tamper_verdict": risk_level,
        "findings": findings
    }
    record_verification_report(report_record)

    return {
        "filename": filename,
        "cert_id": detected_cert_id,
        "trust_score": trust_score,
        "risk_level": risk_level,
        "doc_category": doc_category,
        "is_original": is_original,
        "is_suspect": is_suspect,
        "has_digital_signature": has_digital_signature,
        "file_sha256": file_sha256,
        "anomaly_counts": {
            "homoglyphs": anomalies["homoglyph_count"],
            "zero_width": anomalies["zero_width_count"],
            "total_anomalies": anomalies["homoglyph_count"] + anomalies["zero_width_count"]
        },
        "original_match": {
            "found": original_match is not None,
            "filename": (original_match or {}).get("filename"),
            "title": (original_match or {}).get("title"),
            "similarity": similarity_to_original,
            "match_type": (original_match or {}).get("_match_type")
        } if is_suspect else None,
        "qr_verification": {
            "qr_detected": qr_result.get("detected", False),
            "signature_valid": qr_sig_result.get("valid", False),
            "signature_reason": qr_sig_result.get("reason", "No cryptographic envelope found"),
            "data": qr_sig_result.get("data") or qr_result.get("payload")
        },
        "registered_certificate": {
            "is_registered": registered_cert is not None,
            "details": registered_cert
        },
        "visual_forensics": visual_audit,
        "font_forensics": font_audit,
        "findings": findings,
        "metadata_inspected": metadata
    }
