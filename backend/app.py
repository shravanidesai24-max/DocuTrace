"""
DocuTrace — Intelligent Document Verification & Similarity Detection System
FastAPI Backend Server
Subject: Design and Analysis of Algorithms (DAA)
"""

import os
import sys
import uuid
import time
import random
import base64
import hashlib
import json
from typing import List, Dict, Any, Optional
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Response, Body
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .algorithms.kmp import kmp_search, compute_lps_array
from .algorithms.rabin_karp import rabin_karp_search, rabin_karp_passage_matcher
from .algorithms.edit_distance import compute_edit_distance
from .algorithms.jaccard import compute_jaccard_similarity
from .algorithms.hasher import compute_hashes
from .algorithms.lcs import compute_lcs, compute_structural_similarity, extract_headings
from .algorithms.minhash import MinHashLSH, run_batch_minhash_lsh
from .algorithms.image_similarity import compare_image_pair, compute_phash
from .core.text_extractor import extract_text_and_metadata
from .core.preprocessor import split_into_sentences, normalize_text
from .core.verifier import verify_document_authenticity
from .core.engine import compare_two_documents
from .core.pdf_generator import generate_inspection_pdf
from .core.ocr_engine import run_8stage_ocr_pipeline, compute_cer
from .samples.sample_docs import SAMPLE_DOCUMENTS
from .database.db import (
    init_db,
    save_document,
    get_document as db_get_document,
    list_documents as db_list_documents,
    delete_document as db_delete_document,
    clear_all_documents as db_clear_all_documents,
    find_duplicate_by_normalized_sha,
    record_comparison,
    get_db_stats,
    save_certificate_record,
    get_certificate_record,
    list_certificates,
    save_ocr_result,
    get_ocr_result,
    list_ocr_results,
    save_extracted_image,
    get_dashboard_activity,
    record_verification_report,
    find_certificate_by_sha,
    save_certificate_verification,
    get_certificate_verification,
    list_certificate_verifications,
    delete_certificate_verification,
)
from .core.crypto_signer import sign_certificate_payload, verify_qr_signature, INSTITUTION_PUB_FINGERPRINT
from .core.certificate_verifier import (
    CertificateValidationError,
    MAX_CERTIFICATE_BYTES,
    analyze_certificate_file as _analyze_certificate_file,
    generate_qr_png,
    prepare_certificate_registration,
    qr_png_data_url,
    safe_storage_name,
    verify_certificate_file,
    validate_certificate_file,
)
from .core.certificate_report import generate_certificate_verification_pdf

# Initialize FastAPI App
app = FastAPI(
    title="DocuTrace API",
    description="Intelligent Document Verification & Similarity Detection System (DAA Subject Project)",
    version="1.0.0"
)

# Enable CORS for development flexibility
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Prevent browser from serving stale cached assets
@app.middleware("http")
async def add_no_cache_headers(request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    return response

# Initialize SQLite Database & Tables
init_db()

# Preload any sample documents if defined
for sample_id, sample in SAMPLE_DOCUMENTS.items():
    if not db_get_document(sample_id):
        text = sample["text"]
        hashes = compute_hashes(text)
        save_document({
            "id": sample_id,
            "title": sample["title"],
            "filename": sample["filename"],
            "category": sample["category"],
            "description": sample["description"],
            "text": text,
            "metadata": sample["metadata"],
            "hashes": hashes,
            "word_count": len(text.split()),
            "char_count": len(text),
            "sentence_count": len(split_into_sentences(text)),
            "is_sample": True,
            "uploaded_at": "Preloaded Academic Sample"
        })


# Models for API requests
class CompareRequest(BaseModel):
    doc_a_id: Optional[str] = None
    doc_b_id: Optional[str] = None
    custom_text_a: Optional[str] = None
    custom_text_b: Optional[str] = None
    doc_a_name: Optional[str] = None
    doc_b_name: Optional[str] = None
    jaccard_ngram: int = 2
    edit_mode: str = "word"
    rabin_karp_window: int = 4
    # Multimodal weight calibration (Section V, Equation 14: wt + wi + ws + wp = 1.0)
    wt: Optional[float] = None
    wi: Optional[float] = None
    ws: Optional[float] = None
    wp: Optional[float] = None


class BatchCompareRequest(BaseModel):
    doc_ids: Optional[List[str]] = None
    threshold: Optional[float] = 0.25
    num_perm: Optional[int] = 100
    num_bands: Optional[int] = 20


class BatchReferenceCompareRequest(BaseModel):
    reference_doc_id: str
    suspect_doc_ids: Optional[List[str]] = None
    threshold: Optional[float] = 0.20


class ExportPdfRequest(BaseModel):
    doc_a_name: Optional[str] = "Reference Document"
    doc_b_name: Optional[str] = "Submitted Document"
    composite_similarity_percentage: Optional[float] = 0.0
    classification: Optional[str] = "ANALYSIS"
    sentence_matches: List[Dict[str, Any]] = []
    multimodal_framework: Optional[Dict[str, Any]] = None


class VerifyRequest(BaseModel):
    doc_id: Optional[str] = None
    custom_text: Optional[str] = None
    filename: Optional[str] = "custom_document.pdf"
    metadata: Optional[Dict[str, Any]] = None
    cert_id: Optional[str] = None


class RegisterCertRequest(BaseModel):
    cert_id: str
    recipient_name: str
    program: Optional[str] = "Bachelor of Engineering"
    issue_date: str
    doc_sha256: Optional[str] = ""
    issuer: Optional[str] = "DocuTrace Authorized Institution"
    file_bytes_b64: Optional[str] = None


class BenchmarkRequest(BaseModel):
    document_sizes: List[int] = [10, 50, 100, 250, 500]
    iterations_per_size: int = 3


class AlgoDemoRequest(BaseModel):
    algorithm: str  # "kmp", "rabin_karp", "edit_distance", "jaccard"
    text1: str
    text2: Optional[str] = ""
    ngram: Optional[int] = 2
    mode: Optional[str] = "word"


@app.get("/api/health")
def health_check():
    db_stats = get_db_stats()
    return {
        "status": "active",
        "service": "DocuTrace Engine",
        "database": db_stats,
        "documents_in_db": db_stats["total_documents"]
    }


@app.get("/api/database/stats")
def database_stats():
    return get_db_stats()


@app.get("/api/dashboard/activity")
def dashboard_activity():
    return get_dashboard_activity(limit=6)


@app.get("/api/samples")
def get_sample_documents():
    return list(SAMPLE_DOCUMENTS.values())


UPLOAD_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "uploads")
CERT_MASTER_DIR = os.path.join(UPLOAD_DIR, "certificates", "masters")
CERT_VERIFY_DIR = os.path.join(UPLOAD_DIR, "certificates", "verifications")
os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(CERT_MASTER_DIR, exist_ok=True)
os.makedirs(CERT_VERIFY_DIR, exist_ok=True)


def find_document_file(doc_id: str, filename: str = "") -> Optional[str]:
    """Finds original file on disk in uploads or project directories."""
    # 1. Match in uploads/ with doc_id prefix
    if os.path.exists(UPLOAD_DIR):
        for f in os.listdir(UPLOAD_DIR):
            if f.startswith(f"{doc_id}_") or f == filename or f == f"{doc_id}.bin":
                return os.path.join(UPLOAD_DIR, f)

    # 2. Match in test_documents/
    test_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "test_documents")
    if filename and os.path.exists(test_dir):
        candidate = os.path.join(test_dir, filename)
        if os.path.exists(candidate):
            return candidate

    # 3. Fallback check user desktop or common paths if filename matches
    if filename:
        desktop_paths = [
            os.path.expanduser(r"~\OneDrive\Desktop"),
            os.path.expanduser(r"~\Desktop"),
            os.path.expanduser(r"~\Downloads")
        ]
        for dp in desktop_paths:
            candidate = os.path.join(dp, filename)
            if os.path.exists(candidate):
                return candidate

    return None


@app.get("/api/documents")
def list_documents():
    return db_list_documents()


@app.get("/api/documents/{doc_id}")
def get_document(doc_id: str):
    doc = db_get_document(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    return doc


@app.get("/api/documents/{doc_id}/file")
def get_document_file(doc_id: str, download: bool = False):
    """Streams the raw original file with proper MIME type."""
    doc = db_get_document(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    filename = doc["filename"]
    fpath = find_document_file(doc_id, filename)

    if not fpath or not os.path.exists(fpath):
        # Fallback: create temporary text file from stored text
        fpath = os.path.join(UPLOAD_DIR, f"{doc_id}_{filename}")
        with open(fpath, "w", encoding="utf-8") as tf:
            tf.write(doc.get("text", ""))

    lower = filename.lower()
    if lower.endswith(".pdf"):
        media_type = "application/pdf"
    elif lower.endswith(".docx"):
        media_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    elif lower.endswith(".txt"):
        media_type = "text/plain; charset=utf-8"
    else:
        media_type = "application/octet-stream"

    content_disposition = f"attachment; filename=\"{filename}\"" if download else f"inline; filename=\"{filename}\""
    return FileResponse(
        path=fpath,
        media_type=media_type,
        filename=filename,
        headers={"Content-Disposition": content_disposition}
    )


@app.get("/api/documents/{doc_id}/preview")
def get_document_preview(doc_id: str):
    """Provides formatted preview for viewing original document."""
    doc = db_get_document(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    filename = doc["filename"]
    fpath = find_document_file(doc_id, filename)
    lower = filename.lower()

    if lower.endswith(".pdf"):
        return {
            "type": "pdf",
            "filename": filename,
            "title": doc["title"],
            "url": f"/api/documents/{doc_id}/file",
            "word_count": doc["word_count"],
            "char_count": doc["char_count"]
        }

    elif lower.endswith(".docx") and fpath and os.path.exists(fpath):
        try:
            import mammoth
            with open(fpath, "rb") as docx_file:
                conv = mammoth.convert_to_html(docx_file)
                return {
                    "type": "docx",
                    "filename": filename,
                    "title": doc["title"],
                    "html": conv.value,
                    "url": f"/api/documents/{doc_id}/file",
                    "word_count": doc["word_count"],
                    "char_count": doc["char_count"]
                }
        except Exception:
            pass

    return {
        "type": "text",
        "filename": filename,
        "title": doc["title"],
        "text": doc.get("text", ""),
        "url": f"/api/documents/{doc_id}/file",
        "word_count": doc["word_count"],
        "char_count": doc["char_count"]
    }


@app.delete("/api/documents/{doc_id}")
def delete_document(doc_id: str):
    fpath = find_document_file(doc_id, "")
    if fpath and os.path.exists(fpath):
        try:
            os.remove(fpath)
        except Exception:
            pass
    success = db_delete_document(doc_id)
    if not success:
        raise HTTPException(status_code=404, detail="Document not found")
    return {"message": "Document deleted successfully", "id": doc_id}


@app.delete("/api/documents")
def clear_all_documents():
    count = db_clear_all_documents()
    return {"message": "All documents removed successfully", "count": count}



@app.post("/api/upload")
async def upload_document(
    file: Optional[UploadFile] = File(None),
    title: Optional[str] = Form(None),
    text_content: Optional[str] = Form(None),
    category: Optional[str] = Form("Uploaded Document")
):
    """
    Handles file upload (PDF, DOCX, TXT) or raw pasted text.
    """
    doc_id = str(uuid.uuid4())[:8]
    raw_text = ""
    filename = "Pasted_Text_Submission.txt"
    file_bytes = b""
    metadata: Dict[str, Any] = {}

    if file:
        filename = file.filename or "uploaded_file.txt"
        file_bytes = await file.read()
        extracted = extract_text_and_metadata(filename, file_bytes)
        raw_text = extracted["text"]
        metadata = extracted["metadata"]
        try:
            save_path = os.path.join(UPLOAD_DIR, f"{doc_id}_{filename}")
            with open(save_path, "wb") as f_out:
                f_out.write(file_bytes)
        except Exception as e:
            print(f"Error saving file: {e}")
    elif text_content:
        raw_text = text_content
        file_bytes = text_content.encode("utf-8")
        metadata = {
            "filename": filename,
            "file_size_bytes": len(file_bytes),
            "pages_or_sections": 1,
            "author": "Manual Entry",
            "created_date": time.strftime("%Y-%m-%d %H:%M:%S")
        }
        try:
            save_path = os.path.join(UPLOAD_DIR, f"{doc_id}_{filename}")
            with open(save_path, "wb") as f_out:
                f_out.write(file_bytes)
        except Exception as e:
            print(f"Error saving text file: {e}")
    else:
        raise HTTPException(status_code=400, detail="Either a file or text_content must be provided.")

    if not raw_text.strip():
        raise HTTPException(status_code=400, detail="Document contains no extractable text.")

    hashes = compute_hashes(file_bytes if file_bytes else raw_text)
    doc_title = title.strip() if title and title.strip() else filename

    # Check for exact duplicate in SQLite database
    duplicate_of = find_duplicate_by_normalized_sha(hashes["normalized_sha256"])

    doc_entry = {
        "id": doc_id,
        "title": doc_title,
        "filename": filename,
        "category": category,
        "description": f"User upload on {time.strftime('%Y-%m-%d %H:%M')}",
        "text": raw_text,
        "file_bytes": file_bytes,
        "metadata": metadata,
        "hashes": hashes,
        "word_count": len(raw_text.split()),
        "char_count": len(raw_text),
        "sentence_count": len(split_into_sentences(raw_text)),
        "is_sample": False,
        "duplicate_of": duplicate_of,
        "uploaded_at": time.strftime("%Y-%m-%d %H:%M:%S")
    }

    save_document(doc_entry)

    return {
        "success": True,
        "document": {
            "id": doc_id,
            "title": doc_title,
            "filename": filename,
            "word_count": doc_entry["word_count"],
            "char_count": doc_entry["char_count"],
            "sentence_count": doc_entry["sentence_count"],
            "duplicate_of": duplicate_of,
            "hashes": hashes
        }
    }


@app.post("/api/compare")
def compare_documents(req: CompareRequest):
    """
    Compares two documents using Multimodal Similarity Detection:
    Stotal = wt*St + wi*Si + ws*Ss + wp*Sp (Equation 14).
    Orchestrates KMP, Rabin-Karp, Edit Distance (DP), Jaccard, LCS, pHash/SSIM/ORB, and SHA-256.
    """
    doc_a_name = req.doc_a_name or "Document A (Reference / Original)"
    doc_a_text = ""
    doc_b_name = req.doc_b_name or "Document B (Suspect / Submitted)"
    doc_b_text = ""
    doc_a_bytes = b""
    doc_b_bytes = b""
    doc_a_filename = ""
    doc_b_filename = ""

    if req.doc_a_id:
        doc_a = db_get_document(req.doc_a_id)
        if not doc_a:
            raise HTTPException(status_code=404, detail="Document A not found")
        doc_a_name = doc_a["title"]
        doc_a_text = doc_a["text"]
        doc_a_filename = doc_a.get("filename", "")
        fpath_a = find_document_file(req.doc_a_id, doc_a_filename)
        if fpath_a and os.path.exists(fpath_a):
            try:
                with open(fpath_a, "rb") as fa:
                    doc_a_bytes = fa.read()
            except Exception:
                pass
    elif req.custom_text_a:
        doc_a_text = req.custom_text_a
        doc_a_bytes = req.custom_text_a.encode("utf-8")
        if req.doc_a_name:
            doc_a_name = req.doc_a_name

    if req.doc_b_id:
        doc_b = db_get_document(req.doc_b_id)
        if not doc_b:
            raise HTTPException(status_code=404, detail="Document B not found")
        doc_b_name = doc_b["title"]
        doc_b_text = doc_b["text"]
        doc_b_filename = doc_b.get("filename", "")
        fpath_b = find_document_file(req.doc_b_id, doc_b_filename)
        if fpath_b and os.path.exists(fpath_b):
            try:
                with open(fpath_b, "rb") as fb:
                    doc_b_bytes = fb.read()
            except Exception:
                pass
    elif req.custom_text_b:
        doc_b_text = req.custom_text_b
        doc_b_bytes = req.custom_text_b.encode("utf-8")
        if req.doc_b_name:
            doc_b_name = req.doc_b_name

    if not doc_a_text.strip() or not doc_b_text.strip():
        raise HTTPException(status_code=400, detail="Both documents must contain non-empty text.")

    custom_weights = None
    if any(w is not None for w in [req.wt, req.wi, req.ws, req.wp]):
        custom_weights = {
            "wt": req.wt if req.wt is not None else 0.40,
            "wi": req.wi if req.wi is not None else 0.20,
            "ws": req.ws if req.ws is not None else 0.15,
            "wp": req.wp if req.wp is not None else 0.25
        }

    result = compare_two_documents(
        doc_a_name=doc_a_name,
        doc_a_text=doc_a_text,
        doc_b_name=doc_b_name,
        doc_b_text=doc_b_text,
        jaccard_ngram=req.jaccard_ngram,
        edit_mode=req.edit_mode,
        rabin_karp_window=req.rabin_karp_window,
        doc_a_bytes=doc_a_bytes,
        doc_b_bytes=doc_b_bytes,
        doc_a_filename=doc_a_filename,
        doc_b_filename=doc_b_filename,
        custom_weights=custom_weights
    )

    # Record comparison in database
    comp_id = str(uuid.uuid4())[:8]
    record_comparison(
        comp_id=comp_id,
        doc_a_id=req.doc_a_id or "custom_a",
        doc_b_id=req.doc_b_id or "custom_b",
        doc_a_name=doc_a_name,
        doc_b_name=doc_b_name,
        similarity_pct=result.get("composite_similarity_percentage", 0.0),
        classification=result.get("classification", "ANALYSIS"),
        summary={
            "execution_time_ms": result.get("execution_time_ms", 0),
            "sentence_count": len(result.get("sentence_matches", [])),
            "multimodal": result.get("multimodal_framework", {})
        }
    )

    return result


@app.post("/api/batch-compare")
def batch_compare(req: BatchCompareRequest):
    """
    Executes MinHash and Locality Sensitive Hashing (LSH) candidate retrieval
    across a batch of assignments as specified in Section IV-G and Equation (13).
    Reduces K*(K-1)/2 comparisons to sub-quadratic candidate pairs.
    """
    all_docs = db_list_documents()
    target_docs = []

    if req.doc_ids and len(req.doc_ids) > 0:
        id_set = set(req.doc_ids)
        target_docs = [d for d in all_docs if d["id"] in id_set]
    else:
        target_docs = all_docs

    if len(target_docs) < 2:
        raise HTTPException(status_code=400, detail="At least 2 documents are required in the corpus for batch comparison.")

    # Load full text for each document (db_list_documents omits text for speed)
    docs_payload = []
    for d in target_docs:
        full_doc = db_get_document(d["id"])
        text = (full_doc or {}).get("text", "") or ""
        docs_payload.append({"id": d["id"], "title": d["title"], "text": text})

    res = run_batch_minhash_lsh(
        documents=docs_payload,
        threshold=req.threshold or 0.25,
        num_perm=req.num_perm or 100,
        num_bands=req.num_bands or 20
    )

    # Enrich candidate pairs with titles & include document list for heatmap matrix
    doc_map = {d["id"]: d["title"] for d in target_docs}
    for item in res["candidate_pairs"]:
        item["doc_a_name"] = doc_map.get(item["doc_a_id"], item["doc_a_id"])
        item["doc_b_name"] = doc_map.get(item["doc_b_id"], item["doc_b_id"])

    res["documents"] = [{"id": d["id"], "title": d["title"]} for d in target_docs]
    return res


@app.post("/api/batch-compare-reference")
def batch_compare_reference(req: BatchReferenceCompareRequest):
    """
    1-vs-Many Batch Analysis: compares ONE Original Reference document against
    multiple (10+) Suspicious / Submitted documents and computes per-document
    similarity, copied data %, matched words, and overall class/batch averages.
    """
    import re
    start_time = time.perf_counter()

    ref_doc = db_get_document(req.reference_doc_id)
    if not ref_doc:
        raise HTTPException(status_code=404, detail="Reference document not found.")

    ref_text = normalize_text(ref_doc.get("text", "") or "")
    ref_words = re.findall(r"\b[a-zA-Z0-9]+\b", ref_text.lower())
    if not ref_words:
        raise HTTPException(status_code=400, detail="Reference document has no readable text.")

    ref_shingles = {" ".join(ref_words[i:i + 2]) for i in range(len(ref_words) - 1)} if len(ref_words) >= 2 else set(ref_words)
    ref_word_set = set(ref_words)
    ref_sents = {normalize_text(s).lower() for s in split_into_sentences(ref_doc.get("text", "") or "") if len(s.strip()) > 15}

    all_docs = db_list_documents()
    if req.suspect_doc_ids and len(req.suspect_doc_ids) > 0:
        id_set = set(req.suspect_doc_ids)
        suspect_metas = [d for d in all_docs if d["id"] in id_set and d["id"] != req.reference_doc_id]
    else:
        suspect_metas = [d for d in all_docs if d["id"] != req.reference_doc_id]

    if not suspect_metas:
        raise HTTPException(status_code=400, detail="Please select at least 1 suspicious/candidate document to compare.")

    threshold_pct = (req.threshold or 0.20) * 100.0
    comparisons = []

    for meta in suspect_metas:
        sdoc = db_get_document(meta["id"])
        if not sdoc:
            continue
        raw_s_text = sdoc.get("text", "") or ""
        s_text = normalize_text(raw_s_text)
        s_words = re.findall(r"\b[a-zA-Z0-9]+\b", s_text.lower())
        s_shingles = {" ".join(s_words[i:i + 2]) for i in range(len(s_words) - 1)} if len(s_words) >= 2 else set(s_words)
        s_word_set = set(s_words)
        s_sents = {normalize_text(s).lower() for s in split_into_sentences(raw_s_text) if len(s.strip()) > 15}

        shingle_inter = len(ref_shingles & s_shingles)
        shingle_union = len(ref_shingles | s_shingles)

        jaccard_pct = round((shingle_inter / max(1, shingle_union)) * 100.0, 1)
        # Copied % = how much of the Original Reference's phrases appear in the Suspect document
        copied_pct = round((shingle_inter / max(1, len(ref_shingles))) * 100.0, 1)
        # Suspect's own content that came from Original
        suspect_from_orig_pct = round((shingle_inter / max(1, len(s_shingles))) * 100.0, 1) if s_shingles else 0.0
        matched_words = len(ref_word_set & s_word_set)
        exact_sent_matches = len(ref_sents & s_sents)

        # Overall similarity blends Jaccard and phrase containment
        overall_sim_pct = round(max(jaccard_pct, (jaccard_pct * 0.5 + copied_pct * 0.5)), 1)

        if overall_sim_pct >= 60.0 or copied_pct >= 60.0:
            risk = "HIGH"
        elif overall_sim_pct >= threshold_pct or copied_pct >= threshold_pct:
            risk = "MEDIUM"
        else:
            risk = "LOW"

        comparisons.append({
            "suspect_id": sdoc["id"],
            "suspect_title": sdoc["title"],
            "suspect_filename": sdoc.get("filename", ""),
            "suspect_word_count": len(s_words),
            "similarity_pct": overall_sim_pct,
            "jaccard_pct": jaccard_pct,
            "copied_pct": copied_pct,
            "suspect_from_orig_pct": suspect_from_orig_pct,
            "matched_words": matched_words,
            "exact_sentence_matches": exact_sent_matches,
            "risk_level": risk,
            "flagged": overall_sim_pct >= threshold_pct or copied_pct >= threshold_pct
        })

    comparisons.sort(key=lambda x: (x["copied_pct"], x["similarity_pct"]), reverse=True)

    count = len(comparisons)
    avg_similarity = round(sum(c["similarity_pct"] for c in comparisons) / max(1, count), 1)
    avg_copied = round(sum(c["copied_pct"] for c in comparisons) / max(1, count), 1)
    max_similarity = round(max((c["similarity_pct"] for c in comparisons), default=0.0), 1)
    max_copied = round(max((c["copied_pct"] for c in comparisons), default=0.0), 1)
    flagged_count = sum(1 for c in comparisons if c["flagged"])
    elapsed_ms = round((time.perf_counter() - start_time) * 1000.0, 2)

    return {
        "reference_doc": {
            "id": ref_doc["id"],
            "title": ref_doc["title"],
            "filename": ref_doc.get("filename", ""),
            "word_count": len(ref_words)
        },
        "total_suspects_compared": count,
        "flagged_count": flagged_count,
        "average_similarity_pct": avg_similarity,
        "average_copied_pct": avg_copied,
        "max_similarity_pct": max_similarity,
        "max_copied_pct": max_copied,
        "threshold_pct": round(threshold_pct, 1),
        "timing_ms": elapsed_ms,
        "comparisons": comparisons
    }


@app.post("/api/export-inspection-pdf")
def export_inspection_pdf(req: ExportPdfRequest):
    """
    Generates and downloads a PDF report for the Sentence-by-Sentence Plagiarism & Substitution Inspection.
    """
    pdf_bytes = generate_inspection_pdf(
        doc_a_name=req.doc_a_name or "Reference Document",
        doc_b_name=req.doc_b_name or "Submitted Document",
        composite_similarity_percentage=req.composite_similarity_percentage or 0.0,
        classification=req.classification or "ANALYSIS",
        sentence_matches=req.sentence_matches or [],
        multimodal_framework=req.multimodal_framework
    )

    clean_name = "".join(c for c in (req.doc_b_name or "Inspection") if c.isalnum() or c in ("-", "_")).strip()
    if not clean_name:
        clean_name = "Inspection"
    filename = f"DocuTrace_Plagiarism_Report_{clean_name}.pdf"

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"'
        }
    )


@app.post("/api/verify")
def verify_document(req: VerifyRequest):
    """
    Runs the Authenticity Verification module on a document.
    """
    filename = req.filename or "unknown.pdf"
    doc_title = filename
    metadata = {}
    file_bytes = b""
    if req.doc_id:
        doc = db_get_document(req.doc_id)
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found")
        text = doc["text"]
        filename = doc["filename"]
        doc_title = doc["title"]
        metadata = dict(doc.get("metadata", {}) or {})
        metadata["_category"] = doc.get("category", "")
        if doc.get("duplicate_of"):
            metadata["_duplicate_of"] = doc.get("duplicate_of")
        file_bytes = doc.get("file_bytes", b"")
        if not file_bytes and filename:
            upload_path = os.path.join(UPLOAD_DIR, f"{doc['id']}_{filename}")
            if os.path.isfile(upload_path):
                with open(upload_path, "rb") as uf:
                    file_bytes = uf.read()
    elif req.custom_text:
        text = req.custom_text

    if not text.strip():
        raise HTTPException(status_code=400, detail="Document text is required for verification.")

    result = verify_document_authenticity(
        filename=filename,
        raw_text=text,
        metadata=metadata,
        file_bytes=file_bytes,
        cert_id=req.cert_id
    )
    result["doc_title"] = doc_title
    result["filename"] = filename
    result["doc_id"] = req.doc_id
    return result


@app.get("/api/certificates")
def get_registered_certificates():
    """Returns list of registered institutional reference certificates."""
    return list_certificates()


@app.post("/api/certificates/register")
def register_official_certificate(req: RegisterCertRequest):
    """
    Registers an authentic certificate, computes its SHA-256, generates a digitally
    signed QR payload, and archives the master reference in SQLite.
    Paper Section III-C: 'Administrator stores the original certificate and generates a digitally signed QR payload'.
    """
    cert_id = req.cert_id.strip()
    if not cert_id:
        raise HTTPException(status_code=400, detail="Certificate ID is required.")

    # Determine file hash
    ref_file_path = ""
    file_bytes = b""
    if req.file_bytes_b64:
        try:
            file_bytes = base64.b64decode(req.file_bytes_b64)
            ref_file_path = os.path.join(UPLOAD_DIR, f"master_cert_{cert_id}.bin")
            with open(ref_file_path, "wb") as mf:
                mf.write(file_bytes)
        except Exception as e:
            print(f"Error saving cert binary: {e}")

    doc_sha256 = req.doc_sha256.strip()
    if not doc_sha256 and file_bytes:
        doc_sha256 = hashlib.sha256(file_bytes).hexdigest()

    # Generate digitally signed payload
    signed_pack = sign_certificate_payload(
        cert_id=cert_id,
        recipient_name=req.recipient_name,
        issue_date=req.issue_date,
        doc_sha256=doc_sha256 or "PENDING_MASTER_UPLOAD",
        issuer=req.issuer or "DocuTrace Authorized Institution"
    )

    cert_record = {
        "cert_id": cert_id,
        "recipient_name": req.recipient_name,
        "program": req.program,
        "issue_date": req.issue_date,
        "issuer": req.issuer or "DocuTrace Authorized Institution",
        "doc_sha256": doc_sha256,
        "source_sha256": doc_sha256,
        "signature": signed_pack["signature"],
        "signed_payload": signed_pack["payload"],
        "qr_payload": signed_pack["payload"],
        "reference_file_path": ref_file_path,
        "file_path": ref_file_path,
        "original_filename": os.path.basename(ref_file_path) if ref_file_path else "",
        "mime_type": "application/octet-stream",
        "status": "ACTIVE",
    }
    save_certificate_record(cert_record)

    return {
        "success": True,
        "message": f"Certificate '{cert_id}' registered successfully with cryptographic seal.",
        "certificate": cert_record,
        "qr_raw_string": signed_pack["raw_qr_string"],
        "qr_png_data_url": qr_png_data_url(signed_pack["raw_qr_string"]),
        "public_key_fingerprint": INSTITUTION_PUB_FINGERPRINT
    }



@app.get("/api/certificates/verify/{cert_id}")
def verify_certificate_by_id(cert_id: str):
    """
    Cryptographically verifies a registered certificate by re-computing its HMAC-SHA256
    signature against the stored signed payload and comparing with the stored signature.
    Returns full verification report: registry status, signature validity, and all cert metadata.
    """
    cert = get_certificate_record(cert_id)
    if not cert:
        return {
            "found": False,
            "valid": False,
            "cert_id": cert_id,
            "verdict": "NOT_FOUND",
            "message": f"Certificate '{cert_id}' is not registered in this DocuTrace instance.",
            "details": []
        }

    # Re-verify cryptographic signature using stored signed payload
    signed_payload = cert.get("signed_payload") or {}
    sig_result = verify_qr_signature(signed_payload) if signed_payload else {"valid": False, "reason": "No signed payload stored"}

    sig_valid = sig_result.get("valid", False)
    has_doc_hash = bool(cert.get("doc_sha256") and cert.get("doc_sha256") not in ("", "PENDING_MASTER_UPLOAD"))

    # Build verification checks list
    checks = [
        {
            "check": "Registry Lookup",
            "status": "PASS",
            "detail": f"Certificate found in DocuTrace registry (registered {cert.get('registered_at', 'unknown')})"
        },
        {
            "check": "Cryptographic Signature",
            "status": "PASS" if sig_valid else "FAIL",
            "detail": sig_result.get("reason", "Signature verification completed")
        },
        {
            "check": "Issuer Seal",
            "status": "PASS" if signed_payload.get("key_id") else "WARN",
            "detail": f"Key ID: {signed_payload.get('key_id', 'N/A')} | Algorithm: HMAC-SHA256"
        },
        {
            "check": "Document Hash",
            "status": "PASS" if has_doc_hash else "WARN",
            "detail": f"SHA-256: {cert.get('doc_sha256', '')[:48]}{'...' if cert.get('doc_sha256','') else 'No hash on file'}"
        }
    ]

    all_pass = sig_valid
    verdict = "AUTHENTIC" if all_pass else ("TAMPERED" if not sig_valid and cert else "INCOMPLETE")

    return {
        "found": True,
        "valid": all_pass,
        "cert_id": cert.get("cert_id"),
        "recipient_name": cert.get("recipient_name"),
        "program": cert.get("program"),
        "issue_date": cert.get("issue_date"),
        "doc_sha256": cert.get("doc_sha256", ""),
        "signature": cert.get("signature", ""),
        "registered_at": cert.get("registered_at"),
        "verdict": verdict,
        "signature_valid": sig_valid,
        "checks": checks,
        "message": "Certificate is authentic — cryptographic seal verified." if all_pass else "Certificate signature could not be verified.",
        "public_key_fingerprint": INSTITUTION_PUB_FINGERPRINT[:32]
    }


# =============================================================================
# AI CERTIFICATE VERIFICATION & TAMPERING DETECTION
# =============================================================================


async def _read_certificate_upload(file: UploadFile) -> bytes:
    """Reads an upload in bounded chunks and rejects oversized files."""
    chunks = []
    total_size = 0
    while True:
        chunk_size = min(1024 * 1024, MAX_CERTIFICATE_BYTES + 1 - total_size)
        chunk = await file.read(chunk_size)
        if not chunk:
            break
        total_size += len(chunk)
        if total_size > MAX_CERTIFICATE_BYTES:
            raise HTTPException(
                status_code=413,
                detail=f"File is too large. Maximum allowed size is {MAX_CERTIFICATE_BYTES // (1024 * 1024)} MB.",
            )
        chunks.append(chunk)
    return b"".join(chunks)


def _persist_certificate_bytes(data: bytes, filename: str, directory: str, prefix: str) -> str:
    os.makedirs(directory, exist_ok=True)
    path = os.path.join(directory, safe_storage_name(filename, prefix))
    with open(path, "wb") as handle:
        handle.write(data)
    return path


@app.post("/api/certificates/analyze-upload")
async def analyze_certificate_upload(file: UploadFile = File(...)):
    """
    Extracts OCR fields and QR information from a master certificate file so the
    registration form can be auto-filled. This does NOT verify authenticity.
    """
    data = await _read_certificate_upload(file)
    try:
        result = _analyze_certificate_file(data, file.filename or "certificate")
    except CertificateValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Certificate analysis failed: {exc}")
    return result


@app.post("/api/certificates/register-upload")
async def register_certificate_upload(
    file: UploadFile = File(...),
    cert_id: Optional[str] = Form(None),
    recipient_name: Optional[str] = Form(None),
    program: Optional[str] = Form(None),
    issue_date: Optional[str] = Form(None),
    issuer: Optional[str] = Form(None),
    grade: Optional[str] = Form(None),
    overwrite: bool = Form(False),
):
    """
    Registers a TRUSTED master certificate from a PDF/JPG/PNG upload.

    The file is validated, OCR/QR fields are extracted, an existing DocuTrace QR
    is verified, and (when no signed QR exists) a new signed QR seal is embedded.
    The sealed master and its SHA-256 are stored in the trusted registry.
    """
    data = await _read_certificate_upload(file)
    filename = file.filename or "certificate"
    form_fields = {
        "cert_id": (cert_id or "").strip() or None,
        "recipient_name": (recipient_name or "").strip() or None,
        "program": (program or "").strip() or None,
        "issue_date": (issue_date or "").strip() or None,
        "issuer": (issuer or "").strip() or None,
        "grade": (grade or "").strip() or None,
    }

    try:
        prepared = prepare_certificate_registration(data, filename, form_fields, overwrite=overwrite)
    except CertificateValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Certificate registration failed: {exc}")

    final_id = str(prepared["fields"]["cert_id"]).strip()
    existing = get_certificate_record(final_id)
    if existing and not overwrite:
        raise HTTPException(
            status_code=409,
            detail=(
                f"Certificate ID '{final_id}' is already registered. "
                "Use a different ID or enable overwrite to replace the trusted record."
            ),
        )

    duplicate_file = find_certificate_by_sha(prepared["doc_sha256"])
    if duplicate_file and duplicate_file.get("cert_id") != final_id and not overwrite:
        raise HTTPException(
            status_code=409,
            detail=(
                f"This exact file is already registered as certificate '{duplicate_file.get('cert_id')}'. "
                "Registering the same file under a different ID is blocked."
            ),
        )

    stored_path = _persist_certificate_bytes(
        prepared["sealed_bytes"], prepared["sealed_filename"], CERT_MASTER_DIR, "master"
    )

    if existing and overwrite:
        old_path = existing.get("file_path") or existing.get("reference_file_path")
        if old_path and os.path.isfile(old_path) and os.path.abspath(old_path) != os.path.abspath(stored_path):
            try:
                os.remove(old_path)
            except Exception:
                pass

    payload = prepared["signed_payload"] or {}
    cert_record = {
        "cert_id": final_id,
        "recipient_name": prepared["fields"]["recipient_name"],
        "program": prepared["fields"].get("program") or "",
        "issue_date": prepared["fields"]["issue_date"],
        "issuer": prepared["fields"].get("issuer") or "",
        "grade": prepared["fields"].get("grade") or "",
        "doc_sha256": prepared["doc_sha256"],
        "source_sha256": prepared["source_sha256"],
        "signature": payload.get("sig", ""),
        "signed_payload": payload,
        "qr_payload": payload,
        "reference_file_path": stored_path,
        "file_path": stored_path,
        "original_filename": prepared["sealed_filename"],
        "mime_type": prepared["sealed_mime"],
        "extraction": {
            "uploaded_filename": prepared["validation"]["filename"],
            "sealed": prepared["sealed"],
            "ocr_fields": prepared["ocr_fields"],
            "ocr_confidence": prepared["text_info"].get("ocr_confidence", 0),
            "ocr_engine": prepared["text_info"].get("ocr_engine"),
            "text_source": prepared["text_info"].get("text_source"),
            "existing_qr": prepared["existing_qr"],
        },
        "status": "ACTIVE",
        "registered_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    save_certificate_record(cert_record)

    return {
        "success": True,
        "message": (
            f"Certificate '{final_id}' registered and sealed successfully."
            if prepared["sealed"]
            else f"Certificate '{final_id}' registered. The signed QR is available for download."
        ),
        "certificate": cert_record,
        "fields": prepared["fields"],
        "qr_raw_string": prepared["raw_qr_string"],
        "qr_png_data_url": prepared["qr_png_data_url"],
        "sealed": prepared["sealed"],
        "warnings": prepared["warnings"],
        "file_url": f"/api/certificates/{final_id}/master",
        "public_key_fingerprint": INSTITUTION_PUB_FINGERPRINT,
    }


@app.post("/api/certificates/verify-upload")
async def verify_certificate_upload(
    file: UploadFile = File(...),
    cert_id: Optional[str] = Form(None),
):
    """
    Runs the full AI verification pipeline on an uploaded certificate:
    QR check, trusted registry lookup, OCR field comparison, SHA-256 check and
    tamper forensics. Returns VERIFIED / SUSPICIOUS / INVALID with details.
    """
    data = await _read_certificate_upload(file)
    filename = file.filename or "certificate"
    try:
        report = verify_certificate_file(
            data,
            filename,
            lookup_fn=get_certificate_record,
            hint_cert_id=(cert_id or "").strip() or None,
        )
    except CertificateValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Certificate verification failed: {exc}")

    stored_path = _persist_certificate_bytes(data, filename, CERT_VERIFY_DIR, "verify")
    report["report_url"] = f"/api/certificates/verifications/{report['id']}/report.pdf"
    report["file_url"] = f"/api/certificates/verifications/{report['id']}/file"
    save_certificate_verification(report, stored_path)

    # Mirror a compact summary into the existing verification_reports table so
    # the dashboard's activity feed and analytics continue to work unchanged.
    try:
        record_verification_report({
            "id": report["id"],
            "cert_id": report.get("registry", {}).get("cert_id") or report.get("qr", {}).get("cert_id") or "",
            "uploaded_filename": filename,
            "qr_detected": report.get("qr", {}).get("detected", False),
            "signature_valid": report.get("qr", {}).get("signature_valid", False),
            "hash_match": report.get("hash_check", {}).get("match", False),
            "visual_ssim_score": report.get("tampering", {}).get("visual", {}).get("ssim_score", 0.0),
            "tamper_verdict": {
                "VERIFIED": "VERIFIED_GENUINE",
                "SUSPICIOUS": "SUSPICIOUS_ANOMALIES",
                "INVALID": "HIGH_RISK_ALTERED",
            }.get(report.get("verdict", "INVALID"), "SUSPICIOUS_ANOMALIES"),
            "findings": report.get("findings", []),
        })
    except Exception as exc:
        print(f"Warning: could not mirror verification summary: {exc}")

    return report


@app.get("/api/certificates/verifications")
def get_certificate_verifications(limit: int = 25):
    """Returns recent certificate verification runs."""
    rows = list_certificate_verifications(limit=limit)
    for row in rows:
        row["report_url"] = f"/api/certificates/verifications/{row['id']}/report.pdf"
        row["file_url"] = f"/api/certificates/verifications/{row['id']}/file"
    return rows


@app.get("/api/certificates/verifications/{verification_id}")
def get_certificate_verification_detail(verification_id: str):
    record = get_certificate_verification(verification_id)
    if not record:
        raise HTTPException(status_code=404, detail="Verification report not found.")
    report = record.get("report") or {}
    report["report_url"] = f"/api/certificates/verifications/{verification_id}/report.pdf"
    report["file_url"] = f"/api/certificates/verifications/{verification_id}/file"
    return report


@app.get("/api/certificates/verifications/{verification_id}/report.pdf")
def download_certificate_verification_report(verification_id: str):
    record = get_certificate_verification(verification_id)
    if not record:
        raise HTTPException(status_code=404, detail="Verification report not found.")
    report = record.get("report") or {}
    try:
        pdf_bytes = generate_certificate_verification_pdf(report)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Report generation failed: {exc}")
    safe_id = "".join(ch for ch in verification_id if ch.isalnum() or ch in ("-", "_")) or "report"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="DocuTrace_Certificate_Report_{safe_id}.pdf"'},
    )


@app.get("/api/certificates/verifications/{verification_id}/file")
def get_certificate_verification_file(verification_id: str):
    record = get_certificate_verification(verification_id)
    if not record:
        raise HTTPException(status_code=404, detail="Verification report not found.")
    path = record.get("stored_file_path")
    if not path or not os.path.isfile(path):
        raise HTTPException(status_code=404, detail="Uploaded file is no longer available.")
    report = record.get("report") or {}
    media_type = report.get("file", {}).get("mime_type") or "application/octet-stream"
    return FileResponse(path=path, media_type=media_type, filename=record.get("uploaded_filename") or "certificate")


@app.delete("/api/certificates/verifications/{verification_id}")
def delete_certificate_verification_run(verification_id: str):
    if not delete_certificate_verification(verification_id):
        raise HTTPException(status_code=404, detail="Verification report not found.")
    return {"success": True, "message": "Verification run deleted."}


@app.get("/api/certificates/{cert_id}/qr.png")
def get_certificate_qr_image(cert_id: str):
    cert = get_certificate_record(cert_id)
    if not cert:
        raise HTTPException(status_code=404, detail="Certificate not found.")
    payload = cert.get("qr_payload") or cert.get("signed_payload") or {}
    raw = json.dumps(payload, separators=(",", ":")) if payload else ""
    png = generate_qr_png(raw) if raw else None
    if not png:
        raise HTTPException(status_code=404, detail="No QR payload is stored for this certificate.")
    return Response(content=png, media_type="image/png")


@app.get("/api/certificates/{cert_id}/master")
def get_certificate_master_file(cert_id: str):
    cert = get_certificate_record(cert_id)
    if not cert:
        raise HTTPException(status_code=404, detail="Certificate not found.")
    path = cert.get("file_path") or cert.get("reference_file_path")
    if not path or not os.path.isfile(path):
        raise HTTPException(status_code=404, detail="No master file is stored for this certificate.")
    media_type = cert.get("mime_type") or "application/octet-stream"
    filename = cert.get("original_filename") or os.path.basename(path)
    return FileResponse(path=path, media_type=media_type, filename=filename)


@app.post("/api/benchmark")
def run_performance_benchmarks(req: BenchmarkRequest):
    """
    Generates experimental evaluation and performance comparison table as requested in Section 7.
    Evaluates KMP, Rabin-Karp, Edit Distance (DP), and Jaccard across varied document sizes.
    """
    # Sample vocabulary for synthetic document generation
    vocab = [
        "the", "smart", "campus", "system", "helps", "students", "report", "problems",
        "related", "to", "classroom", "equipment", "internet", "connectivity", "and",
        "cleanliness", "real-time", "dashboard", "administrators", "monitor", "complaints",
        "resolution", "status", "photos", "physical", "locations", "gps", "coordinates",
        "architecture", "centralized", "rest", "api", "automated", "notification",
        "security", "tokens", "access", "control", "turnaround", "testing", "academic"
    ]

    results_table = []

    for size in req.document_sizes:
        # Generate two documents of 'size' words with controlled ~40% overlap
        words_a = [random.choice(vocab) for _ in range(size)]
        words_b = list(words_a)
        # Mutate 40% of words in doc B
        num_mutations = max(1, int(size * 0.4))
        for _ in range(num_mutations):
            idx = random.randint(0, size - 1)
            words_b[idx] = random.choice(vocab) + "_mod"

        text_a = " ".join(words_a)
        text_b = " ".join(words_b)

        # Select a search pattern from text_a (e.g. 4 words)
        pattern_words = words_a[min(2, len(words_a) - 1):min(6, len(words_a))]
        pattern = " ".join(pattern_words) if pattern_words else "smart campus"

        # 1. KMP Benchmark
        kmp_times = []
        kmp_comparisons = 0
        for _ in range(req.iterations_per_size):
            res_kmp = kmp_search(text_a, pattern)
            kmp_times.append(res_kmp["time_ms"])
            kmp_comparisons = res_kmp["comparisons"]
        avg_kmp_time = round(sum(kmp_times) / len(kmp_times), 4)

        # 2. Rabin-Karp Benchmark
        rk_times = []
        rk_hashes = 0
        for _ in range(req.iterations_per_size):
            res_rk = rabin_karp_search(text_a, pattern)
            rk_times.append(res_rk["time_ms"])
            rk_hashes = res_rk["hash_calculations"]
        avg_rk_time = round(sum(rk_times) / len(rk_times), 4)

        # 3. Dynamic Programming Edit Distance Benchmark
        # (For Edit Distance, if size > 150, sample first 120 words to keep O(N*M) response snappy)
        eval_size = min(size, 100)
        sub_a = " ".join(words_a[:eval_size])
        sub_b = " ".join(words_b[:eval_size])

        ed_times = []
        ed_cell_comps = 0
        for _ in range(req.iterations_per_size):
            res_ed = compute_edit_distance(sub_a, sub_b, mode="word", include_full_matrix=False)
            ed_times.append(res_ed["time_ms"])
            ed_cell_comps = res_ed["cell_computations"]
        avg_ed_time = round(sum(ed_times) / len(ed_times), 4)

        # 4. Jaccard Similarity Benchmark
        jac_times = []
        for _ in range(req.iterations_per_size):
            res_jac = compute_jaccard_similarity(text_a, text_b, n_gram=2, mode="word")
            jac_times.append(res_jac["time_ms"])
        avg_jac_time = round(sum(jac_times) / len(jac_times), 4)

        total_similarity_time = round(avg_ed_time + avg_jac_time, 4)

        results_table.append({
            "num_words": size,
            "char_count": len(text_a),
            "kmp_time_ms": avg_kmp_time,
            "kmp_comparisons": kmp_comparisons,
            "rabin_karp_time_ms": avg_rk_time,
            "rabin_karp_hashes": rk_hashes,
            "edit_distance_time_ms": avg_ed_time,
            "edit_distance_cells": ed_cell_comps,
            "jaccard_time_ms": avg_jac_time,
            "total_similarity_time_ms": total_similarity_time,
            "eval_words_for_dp": eval_size
        })

    # 5. Similarity Quality & Accuracy Benchmarks (Multi-Algorithm vs Single-Method)
    base_sents = [
        "The smart campus platform enables students to report facility issues online.",
        "Automated routing assigns each complaint to the responsible maintenance team.",
        "Real-time tracking dashboards provide transparent resolution updates for administrators.",
        "Text normalization removes formatting noise before computing similarity metrics.",
        "Rolling hash fingerprints detect copied multi-word passages across submissions.",
        "Dynamic programming alignment exposes synonym substitutions and paraphrased edits."
    ]
    ref_doc = "\n".join(base_sents)

    paraphrase_doc = "\n".join([
        "The smart campus system allows students to report facility issues online today.",
        "Automated routing assigns every complaint to the right maintenance staff.",
        "Real-time tracking dashboards give clear resolution updates for administrators.",
        "Text normalization removes formatting clutter prior to computing similarity scores.",
        "Rolling hash fingerprints identify copied multi-word passages across submissions.",
        "Dynamic programming alignment reveals synonym substitutions and paraphrased edits."
    ])

    reordered_doc = "\n".join([
        "Dynamic programming alignment exposes synonym substitutions and paraphrased edits.",
        "Rolling hash fingerprints detect copied multi-word passages across submissions.",
        "Text normalization removes formatting noise before computing similarity metrics.",
        "Real-time tracking dashboards provide transparent resolution updates for administrators.",
        "Automated routing assigns each complaint to the responsible maintenance team.",
        "The smart campus platform enables students to report facility issues online."
    ])

    original_doc = "\n".join([
        "Quantum entanglement enables secure key distribution across optical fiber networks.",
        "Superconducting qubits require cryogenic cooling below twenty millikelvin.",
        "Error-correcting surface codes preserve logical state coherence over time.",
        "Laser interferometers measure phase shifts inside vacuum chambers.",
        "Photodetectors record single-photon arrival timestamps with picosecond precision.",
        "Cryostat telemetry monitors thermal stability during long calibration runs."
    ])

    scenario_defs = [
        ("Exact Copy", ref_doc),
        ("Paraphrased", paraphrase_doc),
        ("Reordered", reordered_doc),
        ("Original Work", original_doc),
    ]

    similarity_scenarios = []
    for label, cand_text in scenario_defs:
        cmp_res = compare_two_documents(
            doc_a_name="Reference",
            doc_a_text=ref_doc,
            doc_b_name=label,
            doc_b_text=cand_text,
            jaccard_ngram=2,
            edit_mode="word",
            rabin_karp_window=4
        )
        total_b_s = max(1, cmp_res["stats"]["doc_b_sentence_count"])
        exact_only = round((cmp_res["stats"]["exact_matching_sentences"] / total_b_s) * 100.0, 1)
        vocab_only = round(float(cmp_res["algorithm_metrics"]["jaccard_ngram"]["similarity_percentage"]), 1)
        docutrace_score = round(float(cmp_res["composite_similarity_percentage"]), 1)
        similarity_scenarios.append({
            "scenario": label,
            "exact_only_pct": exact_only,
            "vocab_only_pct": vocab_only,
            "docutrace_score_pct": docutrace_score
        })

    # 6. Accuracy Calibration Curve across 0%, 25%, 50%, 75%, 100% controlled overlap
    pool_copied = [
        "Students submit maintenance requests with location details and priority tags.",
        "The backend validates incoming reports and stores cryptographic hashes in SQLite.",
        "Automated classifiers prioritize urgent electrical and water safety hazards.",
        "Staff members update ticket progress from pending to resolved in real time.",
        "Historical complaint logs help administrators plan preventive campus maintenance.",
        "Duplicate submissions are flagged automatically using rolling hash fingerprints.",
        "Edit distance alignment highlights subtle paraphrasing across student reports.",
        "Visual comparison inspects embedded diagrams for unauthorized figure reuse."
    ]
    pool_edited = [
        "Learners file facility tickets including room location and urgency labels.",
        "The server checks new submissions and saves SHA-256 digests in local storage.",
        "Rule-based engines rank critical power and plumbing safety risks first.",
        "Technicians change issue status from queued to completed live.",
        "Archived maintenance records assist managers in scheduling proactive repairs.",
        "Repeated tickets get detected automatically via sliding window fingerprints.",
        "Word alignment exposes minor rewording across submitted assignments.",
        "Image analysis checks attached charts for uncredited diagram copying."
    ]
    pool_unique = [
        "Marine biologists study coral reef resilience under rising ocean temperatures.",
        "Tidal currents distribute nutrients across coastal mangrove ecosystems.",
        "Satellite altimetry tracks seasonal sea-level variations worldwide.",
        "Acoustic buoys monitor whale migration corridors in deep ocean trenches.",
        "Phytoplankton blooms drive primary productivity in polar marine waters.",
        "Autonomous gliders sample salinity and dissolved oxygen profiles.",
        "Sediment cores preserve centuries of estuarine climate records.",
        "Estuarine wetlands buffer shorelines against severe storm surges."
    ]

    cal_ref = "\n".join(pool_copied)
    accuracy_calibration = []
    for target_pct in (0, 25, 50, 75, 100):
        k_copy = int(round(len(pool_copied) * (target_pct / 100.0)))
        # Mix half exact and half lightly paraphrased for realistic plagiarism behavior
        cand_lines = []
        for idx in range(k_copy):
            cand_lines.append(pool_copied[idx] if idx % 2 == 0 else pool_edited[idx])
        for idx in range(k_copy, len(pool_copied)):
            cand_lines.append(pool_unique[idx])
        cal_res = compare_two_documents(
            doc_a_name="CalRef",
            doc_a_text=cal_ref,
            doc_b_name=f"Cal_{target_pct}",
            doc_b_text="\n".join(cand_lines),
            jaccard_ngram=2,
            edit_mode="word",
            rabin_karp_window=4
        )
        total_cal_s = max(1, cal_res["stats"]["doc_b_sentence_count"])
        exact_cal = round((cal_res["stats"]["exact_matching_sentences"] / total_cal_s) * 100.0, 1)
        accuracy_calibration.append({
            "target_overlap_pct": target_pct,
            "exact_only_pct": exact_cal,
            "docutrace_score_pct": round(float(cal_res["composite_similarity_percentage"]), 1)
        })

    return {
        "benchmark_summary": "Design and Analysis of Algorithms (DAA) Experimental Evaluation",
        "description": "Comparative runtime analysis of string matching (KMP vs Rabin-Karp) and similarity metrics (Edit Distance vs Jaccard).",
        "results": results_table,
        "similarity_scenarios": similarity_scenarios,
        "accuracy_calibration": accuracy_calibration,
        "theoretical_complexities": {
            "KMP": {"time": "O(N + M)", "space": "O(M)", "description": "Linear time pattern matching via LPS array"},
            "Rabin_Karp": {"time": "Average O(N + M), Worst O(N * M)", "space": "O(1)", "description": "Rolling polynomial hash matching"},
            "Edit_Distance": {"time": "O(N * M)", "space": "O(N * M) or O(min(N,M))", "description": "2D dynamic programming grid"},
            "Jaccard_Similarity": {"time": "O(N + M)", "space": "O(|A| + |B|)", "description": "Set intersection and union on shingles"},
            "LCS_Structural": {"time": "O(N * M)", "space": "O(N * M)", "description": "Longest Common Subsequence for heading/paragraph structure"},
            "MinHash_LSH": {"time": "O(N + M * P)", "space": "O(K * B)", "description": "Sub-quadratic candidate retrieval for batch assignments"}
        }
    }


@app.post("/api/algorithm-demo")
def algorithm_demo(req: AlgoDemoRequest):
    """
    Dedicated educational DAA playground endpoint that generates step-by-step
    data structures and matrices for visualization.
    """
    algo = req.algorithm.lower().replace("-", "_")

    if algo == "kmp":
        pattern = req.text2 if req.text2 else req.text1
        text = req.text1
        res = kmp_search(text=text, pattern=pattern, max_trace_steps=100)
        return res

    elif algo in ["rabin_karp", "rk"]:
        pattern = req.text2 if req.text2 else req.text1
        text = req.text1
        res = rabin_karp_search(text=text, pattern=pattern, max_trace_steps=100)
        return res

    elif algo in ["edit_distance", "levenshtein"]:
        mode = req.mode or "char"
        res = compute_edit_distance(
            seq1=req.text1,
            seq2=req.text2 or req.text1,
            mode=mode,
            include_full_matrix=True,
            max_matrix_dim=40
        )
        return res

    elif algo == "jaccard":
        res = compute_jaccard_similarity(
            text1=req.text1,
            text2=req.text2 or "",
            n_gram=req.ngram or 2,
            mode=req.mode or "word"
        )
        return res

    elif algo in ["lcs", "longest_common_subsequence"]:
        # Parse into lines or tokens
        tokens1 = [t.strip() for t in req.text1.split("\n") if t.strip()]
        tokens2 = [t.strip() for t in (req.text2 or "").split("\n") if t.strip()]
        if not tokens1 or not tokens2 or len(tokens1) <= 1:
            tokens1 = req.text1.split()
            tokens2 = (req.text2 or "").split()
        res = compute_lcs(
            seq1=tokens1,
            seq2=tokens2,
            include_matrix=True,
            max_matrix_dim=35
        )
        return res

    elif algo in ["minhash", "lsh"]:
        k = req.ngram or 3
        lsh = MinHashLSH(num_perm=60, num_bands=12)
        sig1 = lsh.compute_minhash_signature(req.text1, k=k)
        sig2 = lsh.compute_minhash_signature(req.text2 or "", k=k)
        est_j = lsh.estimate_jaccard(sig1, sig2)
        shingles1 = list(lsh._shingle(req.text1, k=k))[:15]
        shingles2 = list(lsh._shingle(req.text2 or "", k=k))[:15]
        return {
            "algorithm": "MinHash & LSH",
            "shingle_k": k,
            "estimated_jaccard": est_j,
            "estimated_similarity_percentage": round(est_j * 100, 1),
            "signature_1_sample": sig1[:15],
            "signature_2_sample": sig2[:15],
            "num_permutations": len(sig1),
            "num_bands": lsh.num_bands,
            "rows_per_band": lsh.rows_per_band,
            "sample_shingles_doc1": shingles1,
            "sample_shingles_doc2": shingles2
        }

    else:
        raise HTTPException(status_code=400, detail=f"Unsupported algorithm '{req.algorithm}'.")


# ─── OCR STUDIO & 8-STAGE PREPROCESSING ENDPOINTS ───

@app.post("/api/ocr/process")
async def process_scanned_assignment(
    file: UploadFile = File(...),
    reference_hint: Optional[str] = Form(None)
):
    """
    Executes the 8-Stage Computer Vision & OCR pipeline on an assignment scan/image.
    Paper Section IV-B & IV-C.
    """
    filename = file.filename or "scanned_assignment.png"
    file_bytes = await file.read()

    ocr_report = run_8stage_ocr_pipeline(file_bytes, filename, text_hint=reference_hint)
    if not ocr_report.get("success"):
        raise HTTPException(status_code=400, detail=ocr_report.get("error", "OCR preprocessing failed"))

    # Save to SQLite ocr_results table
    ocr_id = save_ocr_result({
        "original_filename": filename,
        "deskew_angle": ocr_report["deskew_angle"],
        "binarization_method": "OTSU_ADAPTIVE",
        "recognized_text": ocr_report["extracted_text"],
        "average_confidence": ocr_report["average_confidence_percentage"],
        "cer_score": ocr_report["character_error_rate"],
        "word_bounding_boxes": ocr_report.get("word_bounding_boxes", [])
    })

    ocr_report["ocr_record_id"] = ocr_id
    return ocr_report


@app.post("/api/ocr/add-to-corpus")
def add_ocr_result_to_corpus(payload: Dict[str, Any] = Body(...)):
    """
    Directly registers OCR-extracted text into the document repository for plagiarism audits.
    """
    text = (payload.get("text") or payload.get("recognized_text") or payload.get("extracted_text") or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="Cannot add empty OCR text to corpus.")

    title = payload.get("title") or f"OCR Scan — {payload.get('filename', 'Assignment')}"
    category = payload.get("category", "Scanned Assignment")
    doc_id = str(uuid.uuid4())[:8]

    hashes = compute_hashes(text)
    word_count = len(text.split())
    char_count = len(text)
    sentences = split_into_sentences(text)

    doc_record = {
        "id": doc_id,
        "title": title,
        "filename": payload.get("filename", "scanned_ocr.txt"),
        "category": category,
        "description": f"Transcribed via 8-Stage CV & OCR pipeline (Quality: {payload.get('quality', 'EXCELLENT')})",
        "text": text,
        "hashes": hashes,
        "word_count": word_count,
        "char_count": char_count,
        "sentence_count": len(sentences),
        "is_sample": False,
        "duplicate_of": None,
        "metadata": {
            "source": "OCR_STUDIO",
            "cer_score": payload.get("cer", 0.0),
            "confidence": payload.get("confidence", 95.0),
            "deskew_angle": payload.get("deskew_angle", 0.0)
        }
    }
    save_document(doc_record)
    return {"message": "OCR Document added to repository successfully", "doc_id": doc_id, "title": title}


@app.get("/api/ocr/results")
def get_recent_ocr_scans():
    """Returns recent OCR scan logs from the local database."""
    return list_ocr_results(limit=25)


@app.delete("/api/ocr/results/{ocr_id}")
def delete_ocr_scan_record(ocr_id: str):
    """Deletes a specific OCR scan record by ID."""
    with __import__('sqlite3').connect(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docutrace.db")) as conn:
        conn.execute("DELETE FROM ocr_results WHERE id = ?", (ocr_id,))
        conn.commit()
    return {"success": True, "message": f"OCR record '{ocr_id}' deleted."}


# Mount static files directory for frontend
static_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "frontend")
if os.path.exists(static_dir):
    app.mount("/", StaticFiles(directory=static_dir, html=True), name="frontend")
