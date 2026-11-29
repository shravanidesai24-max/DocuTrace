"""
DocuTrace System Test Suite
Verifies all DAA algorithms and backend services with standalone test inputs.
"""

import sys
import os

# Add parent directory to sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.algorithms.kmp import compute_lps_array, kmp_search
from backend.algorithms.rabin_karp import rabin_karp_search, rabin_karp_passage_matcher
from backend.algorithms.edit_distance import compute_edit_distance
from backend.algorithms.jaccard import compute_jaccard_similarity
from backend.algorithms.hasher import compute_hashes
from backend.algorithms.lcs import compute_lcs, compute_structural_similarity, extract_headings
from backend.algorithms.minhash import MinHashLSH, run_batch_minhash_lsh
from backend.algorithms.image_similarity import compute_phash, hamming_distance, compare_image_pair
from backend.core.crypto_signer import sign_certificate_payload, verify_qr_signature
from backend.core.cert_modifier import generate_visual_ssim_heatmap, perform_complete_certificate_tamper_audit
from backend.database.db import save_certificate_record, get_certificate_record
from backend.core.preprocessor import split_into_sentences, inspect_anomalies
from backend.core.verifier import verify_document_authenticity
from backend.core.engine import compare_two_documents


# Standalone test fixtures for verification
TEST_TEXT_ORIGINAL = (
    "The document tracking system helps researchers detect text duplication, sentence modification, "
    "and structural changes across academic papers. It provides detailed metrics and hash verifications."
)

TEST_TEXT_MODIFIED = (
    "The document tracking platform helps researchers discover text duplication, paragraph alteration, "
    "and structural changes across academic papers. It provides detailed metrics and hash verifications."
)

TEST_TEXT_IDENTICAL = (
    "The document tracking system helps researchers detect text duplication, sentence modification, "
    "and structural changes across academic papers. It provides detailed metrics and hash verifications."
)

TEST_CERT_TAMPERED = (
    "DocuTrace St\u0430te Univ\u0435rsity — Official C\u0435rtific\u0430te of Academic Excellence.\u200B "
    "This certifies distinction honors grade."
)


def test_kmp():
    pattern = "AABAACAABAA"
    lps, trace, comps = compute_lps_array(pattern)
    assert lps == [0, 1, 0, 1, 2, 0, 1, 2, 3, 4, 5], f"LPS failed: {lps}"
    
    text = "The document verification system monitors text similarity and patterns"
    res = kmp_search(text, "text similarity")
    assert res["match_count"] == 1
    assert res["matches"][0] == text.lower().find("text similarity")
    print("[PASS] KMP Algorithm passed all tests.")


def test_rabin_karp():
    text = "The document verification system monitors text similarity and patterns"
    res = rabin_karp_search(text, "verification system")
    assert res["match_count"] == 1
    
    passage_res = rabin_karp_passage_matcher(
        TEST_TEXT_ORIGINAL,
        TEST_TEXT_MODIFIED,
        window_word_size=3
    )
    assert passage_res["total_matches_found"] > 0
    print("[PASS] Rabin-Karp Rolling Hash passed all tests.")


def test_edit_distance():
    # Word level substitution test
    s1 = "The student submits a report"
    s2 = "The student uploads a report"
    res = compute_edit_distance(s1, s2, mode="word")
    assert res["edit_distance"] == 1
    assert res["operations"]["substitutions"] == 1
    assert res["operations"]["matches"] == 4
    assert res["similarity_percentage"] > 75.0
    print("[PASS] Edit Distance (DP) passed all tests.")


def test_jaccard():
    s1 = "classroom equipment internet connectivity campus cleanliness"
    s2 = "classroom equipment internet connectivity campus cleanliness"
    res_identical = compute_jaccard_similarity(s1, s2, n_gram=2)
    assert res_identical["similarity_score"] == 1.0

    s3 = "classroom equipment network connectivity campus hygiene"
    res_similar = compute_jaccard_similarity(s1, s3, n_gram=1)
    assert 0.0 < res_similar["similarity_score"] < 1.0
    print("[PASS] Jaccard Similarity passed all tests.")


def test_hasher():
    t1 = "Hello World"
    t2 = "Hello    World\n"
    h1 = compute_hashes(t1)
    h2 = compute_hashes(t2)
    assert h1["normalized_sha256"] == h2["normalized_sha256"]
    print("[PASS] SHA-256 Duplicate Detector passed all tests.")


def test_authenticity_verifier():
    # Test suspicious certificate with Cyrillic homoglyphs & paradox timestamp
    meta = {
        "author": "Unknown / Modified",
        "creator": "GIMP 2.10 Image Editor",
        "producer": "Canva PDF Export v1.2",
        "created_date": "2025-11-20 10:00:00",
        "modified_date": "2024-01-05 08:30:00"  # Paradoxical backdated timestamp!
    }
    res = verify_document_authenticity(
        filename="Official_Academic_Honors_Certificate.pdf",
        raw_text=TEST_CERT_TAMPERED,
        metadata=meta
    )
    assert res["risk_level"] in ["SUSPICIOUS_ANOMALIES", "HIGH_RISK_ALTERED"]
    assert res["anomaly_counts"]["homoglyphs"] > 0
    assert any(f["code"] == "TIMESTAMP_PARADOX" for f in res["findings"])
    print("[PASS] Authenticity Verification Engine passed all tests.")


def test_lcs():
    # Test LCS on normalized section titles as specified in paper
    h1 = ["Introduction", "Methodology", "Implementation", "Results", "Conclusion"]
    h2 = ["Introduction", "Background", "Methodology", "Results", "Conclusion"]
    res = compute_lcs(h1, h2, include_matrix=True)
    assert res["lcs_length"] == 4  # Introduction, Methodology, Results, Conclusion
    assert res["similarity_percentage"] == 80.0
    assert len(res["lcs_sequence"]) == 4

    # Test raw headings with numbering stripped by compute_structural_similarity
    doc_text_a = "1. Introduction\nContent here.\n2. Methodology\nDetails here.\n3. Results\nFindings."
    doc_text_b = "1. Introduction\nContent.\n2. Background\nContext.\n3. Methodology\nDetails.\n4. Results\nFindings."
    struct_res = compute_structural_similarity(doc_text_a, doc_text_b)
    assert struct_res["lcs_length"] == 3  # Introduction, Methodology, Results
    assert struct_res["similarity_score"] == 0.75  # 3 out of max(3, 4)

    # Regression: Roman numerals & letter prefixes must not strip I/L/M/C/D from heading titles
    roman_a = (
        "I.INTRODUCTION\n"
        "II. LITERATURE REVIEW\n"
        "III. METHODOLOGY\n"
        "A. Image Acquisition\n"
        "C. Image Preprocessing\n"
        ".   VI. RESULTS AND DISCUSSIONS\n"
        "VII. LIMITATIONS\n"
        "IX. CONCLUSION\n"
    )
    roman_b = (
        "I.INTRODUCTION\n"
        "II. LITERATURE REVIEW\n"
        "C. Deep-Learning-Based Object Detection\n"
        "III. METHODOLOGY\n"
        "A. Image Acquisition\n"
        "C. Image Preprocessing\n"
        "VI. RESULTS AND DISCUSSIONS\n"
        "VII. LIMITATIONS\n"
        "IX. CONCLUSION\n"
    )
    roman_res = compute_structural_similarity(roman_a, roman_b)
    assert roman_res["lcs_sequence"] == [
        "INTRODUCTION",
        "LITERATURE REVIEW",
        "METHODOLOGY",
        "Image Acquisition",
        "Image Preprocessing",
        "RESULTS AND DISCUSSIONS",
        "LIMITATIONS",
        "CONCLUSION",
    ], f"Unexpected sequence: {roman_res['lcs_sequence']}"
    print("[PASS] LCS & Structural Similarity passed all tests.")


def test_minhash_lsh():
    # Test MinHash LSH candidate retrieval
    lsh = MinHashLSH(num_perm=100, num_bands=20)
    doc1 = "The smart campus system allows students to report facilities issues in classrooms."
    doc2 = "The smart campus platform allows students to report maintenance issues in classrooms."
    doc3 = "Quantum computing uses superposition and entanglement to solve hard computational physics problems."

    sig1 = lsh.insert("doc1", doc1, k=2)
    sig2 = lsh.insert("doc2", doc2, k=2)
    sig3 = lsh.insert("doc3", doc3, k=2)

    est_j_12 = lsh.estimate_jaccard(sig1, sig2)
    est_j_13 = lsh.estimate_jaccard(sig1, sig3)
    assert est_j_12 > 0.35  # High similarity (same campus topic)
    assert est_j_13 < 0.10  # Unrelated

    # Test batch runner
    batch_res = run_batch_minhash_lsh([
        {"id": "doc1", "text": doc1},
        {"id": "doc2", "text": doc2},
        {"id": "doc3", "text": doc3}
    ], threshold=0.20)
    assert batch_res["exhaustive_pairs_count"] == 3
    assert len(batch_res["candidate_pairs"]) >= 1
    print("[PASS] MinHash & Locality Sensitive Hashing passed all tests.")


def test_image_similarity():
    import numpy as np
    import cv2
    # Generate synthetic diagram with geometric corners
    img1 = np.zeros((100, 100, 3), dtype=np.uint8)
    cv2.rectangle(img1, (20, 20), (80, 80), (255, 255, 255), 2)
    cv2.line(img1, (20, 20), (80, 80), (255, 255, 255), 2)
    _, buf1 = cv2.imencode(".png", img1)
    bytes1 = buf1.tobytes()

    # Identical diagram test
    pair_ident = compare_image_pair(bytes1, bytes1)
    assert pair_ident["composite_image_score"] == 1.0
    assert pair_ident["phash_similarity"] == 1.0
    assert pair_ident["hamming_distance"] == 0

    # Slightly modified diagram test (thicker line)
    img2 = np.zeros((100, 100, 3), dtype=np.uint8)
    cv2.rectangle(img2, (20, 20), (80, 80), (255, 255, 255), 3)
    cv2.line(img2, (20, 20), (80, 80), (255, 255, 255), 3)
    _, buf2 = cv2.imencode(".png", img2)
    bytes2 = buf2.tobytes()

    pair_res = compare_image_pair(bytes1, bytes2)
    assert pair_res["composite_image_score"] > 0.60
    assert pair_res["hamming_distance"] < 15
    print("[PASS] Perceptual Hashing & Image Similarity passed all tests.")


def test_comparison_engine():
    res = compare_two_documents(
        "Doc A",
        TEST_TEXT_ORIGINAL,
        "Doc B",
        TEST_TEXT_MODIFIED
    )
    assert res["classification"] in ["HIGH_SIMILARITY_COPIED", "MODERATE_SIMILARITY_PARAPHRASED"]
    assert res["stats"]["modified_sentences"] > 0
    assert "multimodal_framework" in res
    assert "Stotal_score" in res["multimodal_framework"]
    assert "St_textual" in res["multimodal_framework"]["components"]
    assert "Ss_structural" in res["multimodal_framework"]["components"]
    assert "Sp_passage" in res["multimodal_framework"]["components"]
    assert "Si_image" in res["multimodal_framework"]["components"]
    
    # Test exact duplicate
    dup_res = compare_two_documents(
        "Doc A",
        TEST_TEXT_ORIGINAL,
        "Doc A Duplicate",
        TEST_TEXT_IDENTICAL
    )
    assert dup_res["is_exact_duplicate"] is True
    assert dup_res["composite_similarity_percentage"] == 100.0
    print("[PASS] Multimodal Comparison Engine integration passed all tests.")


def test_certificate_tampering_and_qr_verification():
    import numpy as np
    import cv2
    # 1. Test cryptographic signature generation and verification
    cert_id = "VIT-CERT-2024-001"
    sign_result = sign_certificate_payload(
        cert_id=cert_id,
        recipient_name="Balaji Chavan",
        issue_date="2024-05-15",
        doc_sha256="fake_sha256_digest_12345"
    )
    signed_qr_text = sign_result["raw_qr_string"]
    signature = sign_result["signature"]
    assert len(signature) > 16
    assert cert_id in signed_qr_text

    # Verify signature with genuine key
    verif = verify_qr_signature(signed_qr_text)
    assert verif["valid"] is True
    assert verif["data"]["recipient"] == "Balaji Chavan"

    # Verify tampered payload fails
    tampered_qr_text = signed_qr_text.replace("Balaji Chavan", "Malicious Attacker")
    tampered_verif = verify_qr_signature(tampered_qr_text)
    assert tampered_verif["valid"] is False

    # 2. Test Visual SSIM Heatmap Generation
    img_orig = np.ones((200, 300, 3), dtype=np.uint8) * 255
    cv2.putText(img_orig, "GRADE: A+", (30, 100), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 0, 0), 2)
    
    img_tampered = img_orig.copy()
    cv2.rectangle(img_tampered, (150, 70), (220, 110), (255, 255, 255), -1)
    cv2.putText(img_tampered, "O", (160, 100), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 0, 0), 2)

    heatmap_res = generate_visual_ssim_heatmap(img_orig, img_tampered)
    assert heatmap_res["ssim_score"] < 1.0
    assert heatmap_res["altered_regions_count"] >= 1
    assert len(heatmap_res["heatmap_base64"]) > 50

    # 3. Test Database Certificate Registry
    save_certificate_record({
        "cert_id": cert_id,
        "student_name": "Balaji Chavan",
        "issue_date": "2024-05-15",
        "doc_sha256": "fake_sha256_digest_12345",
        "qr_payload": signed_qr_text
    })
    rec = get_certificate_record(cert_id)
    assert rec is not None
    assert rec["recipient_name"] == "Balaji Chavan"
    print("[PASS] Certificate Verification Pipeline & Visual SSIM Heatmap passed all tests.")


def test_certificate_verification_requires_ocr_matches():
    import hashlib
    import numpy as np
    import cv2
    from unittest.mock import patch
    from backend.core import certificate_verifier as verifier

    first_fields = verifier.extract_certificate_fields(
        "Certificate ID: COURSE-01\n"
        "Recipient Name: Ada Lovelace\n"
        "Issue Date: 2025-05-12\n"
        "Issuer: Example University\n"
        "Course Title: Applied Data Analysis\n"
        "Grade: A+\n"
        "Institutions or organizations may, at their discretion, provide certificates.\n"
        "allests-to learners and organizations are listed in the footer.\n"
        "Attendance was recorded on August 1, 2025."
    )
    second_fields = verifier.extract_certificate_fields(
        "Certificate Number: COURSE-02\n"
        "Presented to Morgan Jones\n"
        "Awarded on 2025-06-02\n"
        "Issued by Open Learning Institute\n"
        "Program: Machine Learning Foundations"
    )
    assert verifier._field_value(first_fields, "cert_id") == "COURSE-01"
    assert verifier._field_value(first_fields, "recipient_name") == "Ada Lovelace"
    assert verifier._field_value(first_fields, "issue_date") == "2025-05-12"
    assert verifier._field_value(first_fields, "issuer") == "Example University"
    assert verifier._field_value(first_fields, "program") == "Applied Data Analysis"
    assert verifier._field_value(first_fields, "grade") == "A+"
    assert verifier._field_value(second_fields, "cert_id") == "COURSE-02"
    assert verifier._field_value(second_fields, "recipient_name") == "Morgan Jones"
    assert verifier._field_value(second_fields, "program") == "Machine Learning Foundations"
    assert verifier.extract_certificate_fields(
        "Course completion details and organization updates.\n"
        "The certificate was dated August 1, 2025.\n"
        "allests-to"
    ) == {}

    image = np.full((120, 420, 3), 255, dtype=np.uint8)
    _, encoded = cv2.imencode(".png", image)
    file_bytes = encoded.tobytes()
    file_hash = hashlib.sha256(file_bytes).hexdigest()
    fields = {
        "cert_id": "CERT-2025-001",
        "recipient": "Alice Smith",
        "issue_date": "2025-05-12",
        "issuer": "Example University",
    }
    signed_qr = sign_certificate_payload(
        cert_id=fields["cert_id"],
        recipient_name=fields["recipient"],
        issue_date=fields["issue_date"],
        issuer=fields["issuer"],
        doc_sha256=file_hash,
    )
    qr_result = {
        "detected": True,
        "chosen": {
            "format": "DOCUTRACE_SIGNED_JSON",
            "cert_id": fields["cert_id"],
            "data": signed_qr["payload"]["data"],
            "payload": signed_qr["payload"],
            "signature": {"valid": True, "reason": "valid"},
        },
        "codes": [],
        "pages_scanned": 1,
    }
    registry = {
        "cert_id": fields["cert_id"],
        "recipient_name": fields["recipient"],
        "issue_date": fields["issue_date"],
        "issuer": fields["issuer"],
        "doc_sha256": file_hash,
        "status": "ACTIVE",
    }
    original_text = (
        "This is to certify that Alice Smith has completed the course.\n"
        "Certificate ID: CERT-2025-001\n"
        "Issued on 2025-05-12\n"
        "Issued by Example University"
    )

    def extracted_text(text, native_text=None, ocr_text=None):
        native_text = text if native_text is None else native_text
        ocr_text = text if ocr_text is None else ocr_text
        return {
            "primary_text": native_text or ocr_text,
            "combined_text": "\n".join(part for part in (native_text, ocr_text) if part),
            "native_text": native_text,
            "ocr_text": ocr_text,
            "ocr_available": True,
            "ocr_confidence": 96,
            "ocr_engine": "test fixture",
            "ocr_word_count": len(ocr_text.split()),
            "pdf_metadata": {},
            "image_mat": image,
        }

    with (
        patch.object(verifier, "extract_certificate_text", return_value=extracted_text(original_text)),
        patch.object(verifier, "scan_qr_codes", return_value=qr_result),
    ):
        verified = verifier.verify_certificate_file(
            file_bytes, "certificate.png", lambda cert_id: registry
        )
    assert verified["verdict"] == "VERIFIED", verified["summary"]

    changed_name_text = original_text.replace("Alice Smith", "Morgan Jones")
    with (
        patch.object(verifier, "extract_certificate_text", return_value=extracted_text(changed_name_text)),
        patch.object(verifier, "scan_qr_codes", return_value=qr_result),
    ):
        changed_name = verifier.verify_certificate_file(
            file_bytes, "certificate.png", lambda cert_id: registry
        )
    assert changed_name["qr"]["signature_valid"] is True
    assert changed_name["verdict"] == "SUSPICIOUS"
    assert any(m["field"] == "recipient_name" for m in changed_name["mismatches"])

    with (
        patch.object(
            verifier,
            "extract_certificate_text",
            return_value=extracted_text(original_text, native_text=original_text, ocr_text=changed_name_text),
        ),
        patch.object(verifier, "scan_qr_codes", return_value=qr_result),
    ):
        conflicting_text = verifier.verify_certificate_file(
            file_bytes, "certificate.png", lambda cert_id: registry
        )
    recipient_row = next(row for row in conflicting_text["fields"] if row["field"] == "recipient_name")
    assert recipient_row["ocr_value"] == "Morgan Jones"
    assert recipient_row["ocr_source"] == "Tesseract OCR"
    assert any(m["source"] == "OCR vs PDF text layer" for m in conflicting_text["mismatches"])
    assert conflicting_text["verdict"] == "SUSPICIOUS"

    with (
        patch.object(verifier, "extract_certificate_text", return_value=extracted_text("")),
        patch.object(verifier, "scan_qr_codes", return_value=qr_result),
    ):
        missing_fields = verifier.verify_certificate_file(
            file_bytes, "certificate.png", lambda cert_id: registry
        )
    assert missing_fields["verdict"] == "SUSPICIOUS"
    assert all(
        row["ocr_value"] is None
        for row in missing_fields["fields"][:4]
    )
    assert all(
        row["status"] == "NOT_DETECTED"
        for row in missing_fields["fields"][:4]
    )

    with (
        patch.object(verifier, "extract_certificate_text", return_value=extracted_text(original_text)),
        patch.object(verifier, "scan_qr_codes", return_value=qr_result),
    ):
        untrusted = verifier.verify_certificate_file(
            file_bytes, "certificate.png", lambda cert_id: None
        )
    assert untrusted["verdict"] == "INVALID"
    assert untrusted["registry"]["found"] is False

    try:
        verifier.validate_certificate_file("certificate.jpg", file_bytes)
    except verifier.CertificateValidationError:
        pass
    else:
        raise AssertionError("Mismatched extension and file content should be rejected.")

    print("[PASS] Certificate trust, OCR match and file validation regressions passed.")


def test_ocr_8stage_pipeline():
    import numpy as np
    import cv2
    from backend.core.ocr_engine import run_8stage_ocr_pipeline, compute_cer

    # 1. CER calculation test
    cer = compute_cer("DocuTrace Architecture", "DocuTrace Architexture")
    assert 0.0 < cer < 0.20, f"CER unexpected: {cer}"

    # 2. Run synthetic document through full 8-stage pipeline
    img = np.ones((250, 450, 3), dtype=np.uint8) * 255
    cv2.putText(img, "DocuTrace Assignment Submission", (25, 70), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 0), 2)
    cv2.putText(img, "Algorithms for Academic Integrity", (25, 130), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 2)
    cv2.putText(img, "Student: Balaji Chavan", (25, 190), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 1)
    
    _, buf = cv2.imencode(".png", img)
    result = run_8stage_ocr_pipeline(buf.tobytes(), "assignment_page1.png", text_hint="DocuTrace Assignment Submission")
    assert result["success"] is True
    assert "stage_previews" in result
    assert len(result["stage_previews"]) >= 5
    assert result["average_confidence_percentage"] > 0
    assert "word_bounding_boxes" in result
    assert len(result["word_bounding_boxes"]) > 0
    print("[PASS] Assignment OCR 8-Stage CV Preprocessing passed all tests.")


def test_database_entities():
    from backend.database.db import (
        init_db,
        save_ocr_result,
        list_ocr_results,
        save_extracted_image,
        get_extracted_images_for_doc,
        record_verification_report,
        list_certificates
    )

    init_db()

    # 1. Test OCR Results Entity
    ocr_id = save_ocr_result({
        "original_filename": "assignment_test.png",
        "deskew_angle": 0.45,
        "binarization_method": "OTSU_ADAPTIVE",
        "recognized_text": "DocuTrace OCR Entity Verification",
        "average_confidence": 94.2,
        "cer_score": 0.035,
        "word_bounding_boxes": [{"text": "DocuTrace", "confidence": 95, "x": 10, "y": 10, "width": 50, "height": 20}]
    })
    assert ocr_id is not None
    history = list_ocr_results(limit=10)
    assert any(h["original_filename"] == "assignment_test.png" for h in history)

    # 2. Test Extracted Images Entity
    save_extracted_image({
        "doc_id": "test_doc_entity",
        "image_index": 0,
        "phash": "a1b2c3d4e5f60718",
        "width": 300,
        "height": 200,
        "format": "png",
        "file_size": 12450,
        "thumbnail_base64": "fake_b64"
    })
    doc_imgs = get_extracted_images_for_doc("test_doc_entity")
    assert len(doc_imgs) >= 1
    assert doc_imgs[0]["phash"] == "a1b2c3d4e5f60718"

    # 3. Test Verification Reports Entity
    record_verification_report({
        "id": "report_entity_test",
        "cert_id": "CERT-ENTITY-001",
        "uploaded_filename": "tampered_cert.pdf",
        "qr_detected": True,
        "signature_valid": True,
        "hash_match": False,
        "visual_ssim_score": 0.82,
        "tamper_verdict": "FLAGGED_MODIFIED",
        "findings": ["Visual region discrepancy detected in Grade banner"]
    })

    # 4. Test Certificates Entity
    certs = list_certificates()
    assert isinstance(certs, list)

    print("[PASS] Local Database Schema (All 6 Entities) passed all tests.")


def test_pdf_inspection_report():
    from backend.core.pdf_generator import generate_inspection_pdf
    pdf_buf = generate_inspection_pdf(
        doc_a_name="Assignment_StudentA.pdf",
        doc_b_name="Assignment_StudentB.pdf",
        composite_similarity_percentage=84.5,
        classification="HIGH_SIMILARITY_COPIED",
        sentence_matches=[
            {
                "sentence_a": "The algorithm computes the longest common subsequence.",
                "sentence_b": "The algorithm computes the longest common subsequence.",
                "similarity_percentage": 100.0,
                "match_type": "EXACT_MATCH",
                "status": "identical"
            },
            {
                "sentence_a": "Students utilize dynamic programming for optimal matching.",
                "sentence_b": "Researchers apply dynamic programming for optimal alignment.",
                "similarity_percentage": 78.5,
                "match_type": "MODIFIED_TEXT",
                "status": "modified",
                "mutations": ["Word substitution: 'Students utilize' -> 'Researchers apply'"]
            }
        ]
    )
    assert len(pdf_buf) > 500, "PDF buffer is too small"
    assert pdf_buf.startswith(b"%PDF"), "Generated output is not a valid PDF header"
    print("[PASS] PDF Inspection Report (ReportLab) passed all tests.")


if __name__ == "__main__":
    print("\n--- Running DocuTrace DAA Verification Suite ---")
    test_kmp()
    test_rabin_karp()
    test_edit_distance()
    test_jaccard()
    test_hasher()
    test_lcs()
    test_minhash_lsh()
    test_image_similarity()
    test_certificate_tampering_and_qr_verification()
    test_certificate_verification_requires_ocr_matches()
    test_authenticity_verifier()
    test_comparison_engine()
    test_ocr_8stage_pipeline()
    test_database_entities()
    test_pdf_inspection_report()
    print("--- ALL 14 RESEARCH PAPER SPECIFICATIONS AND MODULES VERIFIED SUCCESSFULLY! ---\n")
