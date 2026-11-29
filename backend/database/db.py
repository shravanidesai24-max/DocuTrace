"""
DocuTrace Database Engine
Persistent SQLite connectivity for enterprise document verification,
cryptographic hash tracking, comparison records, and tamper audit trails.
"""

import os
import json
import sqlite3
import time
from typing import List, Dict, Any, Optional

DB_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DB_PATH = os.path.join(DB_DIR, "docutrace.db")


def get_connection() -> sqlite3.Connection:
    """Creates a thread-safe connection to the SQLite database."""
    conn = sqlite3.connect(DB_PATH, check_same_thread=False, timeout=10.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


def init_db():
    """Initializes the database schema with required tables and indexes."""
    with get_connection() as conn:
        cursor = conn.cursor()

        # 1. Documents Table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS documents (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                filename TEXT NOT NULL,
                category TEXT,
                description TEXT,
                text TEXT NOT NULL,
                metadata_json TEXT,
                raw_sha256 TEXT NOT NULL,
                normalized_sha256 TEXT NOT NULL,
                simhash TEXT,
                word_count INTEGER DEFAULT 0,
                char_count INTEGER DEFAULT 0,
                sentence_count INTEGER DEFAULT 0,
                is_sample INTEGER DEFAULT 0,
                duplicate_of TEXT,
                uploaded_at TEXT NOT NULL
            );
        """)

        # Indexes for fast duplicate lookups and hash queries
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_doc_normalized_sha ON documents(normalized_sha256);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_doc_raw_sha ON documents(raw_sha256);")

        # 2. Comparisons Table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS comparisons (
                id TEXT PRIMARY KEY,
                doc_a_id TEXT,
                doc_b_id TEXT,
                doc_a_name TEXT,
                doc_b_name TEXT,
                similarity_percentage REAL,
                classification TEXT,
                compared_at TEXT NOT NULL,
                summary_json TEXT
            );
        """)

        # 3. Certificates Registry Table (Paper Section VI-B: Entity 2)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS certificates (
                cert_id TEXT PRIMARY KEY,
                recipient_name TEXT NOT NULL,
                program TEXT,
                issue_date TEXT NOT NULL,
                doc_sha256 TEXT NOT NULL,
                signature TEXT NOT NULL,
                signed_payload_json TEXT NOT NULL,
                reference_file_path TEXT,
                registered_at TEXT NOT NULL
            );
        """)

        # Migration-safe columns for the AI certificate verification feature.
        # Existing installations keep working; missing columns are added in place.
        cert_columns = {
            "issuer": "TEXT",
            "grade": "TEXT",
            "file_path": "TEXT",
            "original_filename": "TEXT",
            "mime_type": "TEXT",
            "qr_payload_json": "TEXT",
            "extraction_json": "TEXT",
            "source_sha256": "TEXT",
            "status": "TEXT DEFAULT 'ACTIVE'",
            "updated_at": "TEXT",
        }
        cursor.execute("PRAGMA table_info(certificates)")
        existing_cert_columns = {row[1] for row in cursor.fetchall()}
        for column, sql_type in cert_columns.items():
            if column not in existing_cert_columns:
                cursor.execute(f"ALTER TABLE certificates ADD COLUMN {column} {sql_type};")

        # Full verification-run history (one row per uploaded file checked).
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS certificate_verifications (
                id TEXT PRIMARY KEY,
                cert_id TEXT,
                uploaded_filename TEXT NOT NULL,
                stored_file_path TEXT,
                file_sha256 TEXT,
                verdict TEXT NOT NULL,
                trust_score INTEGER DEFAULT 0,
                risk_score INTEGER DEFAULT 0,
                qr_detected INTEGER DEFAULT 0,
                qr_signature_valid INTEGER DEFAULT 0,
                registry_found INTEGER DEFAULT 0,
                hash_match INTEGER DEFAULT 0,
                ocr_confidence REAL DEFAULT 0.0,
                report_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_certver_cert_id ON certificate_verifications(cert_id);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_certver_created ON certificate_verifications(created_at);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_certver_sha ON certificate_verifications(file_sha256);")

        # 4. Verification Reports Table (Paper Section VI-B: Entity 6)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS verification_reports (
                id TEXT PRIMARY KEY,
                cert_id TEXT,
                uploaded_filename TEXT NOT NULL,
                qr_detected INTEGER DEFAULT 0,
                signature_valid INTEGER DEFAULT 0,
                hash_match INTEGER DEFAULT 0,
                visual_ssim_score REAL DEFAULT 1.0,
                tamper_verdict TEXT NOT NULL,
                findings_json TEXT,
                verified_at TEXT NOT NULL
            );
        """)

        # 5. Extracted Images & Diagrams Table (Paper Section VI-B: Entity 4)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS extracted_images (
                id TEXT PRIMARY KEY,
                doc_id TEXT NOT NULL,
                image_index INTEGER NOT NULL,
                phash TEXT NOT NULL,
                width INTEGER DEFAULT 0,
                height INTEGER DEFAULT 0,
                format TEXT,
                file_path TEXT,
                base64_thumbnail TEXT,
                created_at TEXT NOT NULL
            );
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_img_doc_id ON extracted_images(doc_id);")

        # 6. OCR Preprocessing Results Table (Paper Section VI-B: Entity 5)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS ocr_results (
                id TEXT PRIMARY KEY,
                doc_id TEXT,
                original_filename TEXT NOT NULL,
                deskew_angle REAL DEFAULT 0.0,
                binarization_method TEXT,
                recognized_text TEXT NOT NULL,
                average_confidence REAL DEFAULT 0.0,
                cer_score REAL DEFAULT 0.0,
                word_boxes_json TEXT,
                processed_image_path TEXT,
                created_at TEXT NOT NULL
            );
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_ocr_doc_id ON ocr_results(doc_id);")

        # 7. Audit Logs Table (Tamper-evident system activity log)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_type TEXT NOT NULL,
                entity_id TEXT,
                details TEXT,
                timestamp TEXT NOT NULL
            );
        """)

        conn.commit()


def save_document(doc: Dict[str, Any]) -> None:
    """Inserts or updates a document record in the database."""
    metadata_str = json.dumps(doc.get("metadata", {}))
    hashes = doc.get("hashes", {})
    raw_sha = hashes.get("raw_sha256", "")
    norm_sha = hashes.get("normalized_sha256", "")
    simhash = hashes.get("simhash", "")

    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT OR REPLACE INTO documents (
                id, title, filename, category, description, text, metadata_json,
                raw_sha256, normalized_sha256, simhash, word_count, char_count,
                sentence_count, is_sample, duplicate_of, uploaded_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            doc["id"],
            doc.get("title", doc.get("filename", "Untitled")),
            doc.get("filename", "document.txt"),
            doc.get("category", "Uploaded Document"),
            doc.get("description", ""),
            doc.get("text", ""),
            metadata_str,
            raw_sha,
            norm_sha,
            simhash,
            doc.get("word_count", len(doc.get("text", "").split())),
            doc.get("char_count", len(doc.get("text", ""))),
            doc.get("sentence_count", 0),
            1 if doc.get("is_sample") else 0,
            doc.get("duplicate_of"),
            doc.get("uploaded_at", time.strftime("%Y-%m-%d %H:%M:%S"))
        ))

        # Log audit trail
        cursor.execute("""
            INSERT INTO audit_logs (event_type, entity_id, details, timestamp)
            VALUES (?, ?, ?, ?)
        """, (
            "DOCUMENT_REGISTERED",
            doc["id"],
            f"Stored '{doc.get('title')}' ({doc.get('word_count')} words, SHA-256: {norm_sha[:12]}...)",
            time.strftime("%Y-%m-%d %H:%M:%S")
        ))
        conn.commit()


def get_document(doc_id: str) -> Optional[Dict[str, Any]]:
    """Retrieves a single document by its ID."""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM documents WHERE id = ?", (doc_id,))
        row = cursor.fetchone()
        if not row:
            return None

        metadata = {}
        if row["metadata_json"]:
            try:
                metadata = json.loads(row["metadata_json"])
            except Exception:
                metadata = {}

        return {
            "id": row["id"],
            "title": row["title"],
            "filename": row["filename"],
            "category": row["category"],
            "description": row["description"],
            "text": row["text"],
            "metadata": metadata,
            "hashes": {
                "raw_sha256": row["raw_sha256"],
                "normalized_sha256": row["normalized_sha256"],
                "simhash": row["simhash"]
            },
            "word_count": row["word_count"],
            "char_count": row["char_count"],
            "sentence_count": row["sentence_count"],
            "is_sample": bool(row["is_sample"]),
            "duplicate_of": row["duplicate_of"],
            "uploaded_at": row["uploaded_at"]
        }


def list_documents() -> List[Dict[str, Any]]:
    """Returns a list of all documents in the corpus."""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM documents ORDER BY uploaded_at DESC")
        rows = cursor.fetchall()

        result = []
        for row in rows:
            result.append({
                "id": row["id"],
                "title": row["title"],
                "filename": row["filename"],
                "category": row["category"],
                "word_count": row["word_count"],
                "char_count": row["char_count"],
                "sentence_count": row["sentence_count"],
                "is_sample": bool(row["is_sample"]),
                "raw_sha256": (row["raw_sha256"][:12] + "...") if row["raw_sha256"] else "",
                "normalized_sha256": row["normalized_sha256"],
                "duplicate_of": row["duplicate_of"],
                "uploaded_at": row["uploaded_at"]
            })
        return result


def find_duplicate_by_normalized_sha(normalized_sha: str) -> Optional[str]:
    """Finds existing document ID that shares the exact same normalized SHA-256."""
    if not normalized_sha:
        return None
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM documents WHERE normalized_sha256 = ? LIMIT 1", (normalized_sha,))
        row = cursor.fetchone()
        return row["id"] if row else None


def delete_document(doc_id: str) -> bool:
    """Deletes a document from the database."""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM comparisons WHERE doc_a_id = ? OR doc_b_id = ?", (doc_id, doc_id))
        cursor.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
        deleted = cursor.rowcount > 0
        if deleted:
            cursor.execute("""
                INSERT INTO audit_logs (event_type, entity_id, details, timestamp)
                VALUES (?, ?, ?, ?)
            """, ("DOCUMENT_DELETED", doc_id, f"Document {doc_id} deleted by user", time.strftime("%Y-%m-%d %H:%M:%S")))
        conn.commit()
        return deleted



def clear_all_documents() -> int:
    """Deletes all documents from the database."""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) AS cnt FROM documents")
        count = cursor.fetchone()["cnt"]
        cursor.execute("DELETE FROM documents")
        cursor.execute("""
            INSERT INTO audit_logs (event_type, entity_id, details, timestamp)
            VALUES (?, ?, ?, ?)
        """, ("DATABASE_CLEARED", "ALL", f"Cleared {count} documents", time.strftime("%Y-%m-%d %H:%M:%S")))
        conn.commit()
        return count


def record_comparison(comp_id: str, doc_a_id: str, doc_b_id: str, doc_a_name: str, doc_b_name: str, similarity_pct: float, classification: str, summary: Dict[str, Any]) -> None:
    """Saves a comparison execution result in the comparisons table."""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT OR REPLACE INTO comparisons (
                id, doc_a_id, doc_b_id, doc_a_name, doc_b_name,
                similarity_percentage, classification, compared_at, summary_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            comp_id,
            doc_a_id,
            doc_b_id,
            doc_a_name,
            doc_b_name,
            similarity_pct,
            classification,
            time.strftime("%Y-%m-%d %H:%M:%S"),
            json.dumps(summary)
        ))
        conn.commit()


def get_db_stats() -> Dict[str, Any]:
    """Returns status metrics about the database connection and storage."""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) AS total_docs FROM documents")
        total_docs = cursor.fetchone()["total_docs"]

        cursor.execute("SELECT COUNT(*) AS total_comparisons FROM comparisons")
        total_comparisons = cursor.fetchone()["total_comparisons"]

        cursor.execute("SELECT COUNT(*) AS total_audits FROM audit_logs")
        total_audits = cursor.fetchone()["total_audits"]

        cursor.execute("SELECT COUNT(*) AS total_certs FROM certificates")
        total_certs = cursor.fetchone()["total_certs"]

        cursor.execute("SELECT COUNT(*) AS total_ocr FROM ocr_results")
        total_ocr = cursor.fetchone()["total_ocr"]

        cursor.execute("SELECT COUNT(*) AS total_imgs FROM extracted_images")
        total_imgs = cursor.fetchone()["total_imgs"]

        cursor.execute("SELECT COUNT(*) AS total_reports FROM verification_reports")
        total_reports = cursor.fetchone()["total_reports"]

        file_size_kb = 0
        if os.path.exists(DB_PATH):
            file_size_kb = round(os.path.getsize(DB_PATH) / 1024, 1)

        return {
            "status": "connected",
            "engine": "SQLite 3",
            "database_file": os.path.basename(DB_PATH),
            "database_path": DB_PATH,
            "file_size_kb": file_size_kb,
            "total_documents": total_docs,
            "total_comparisons": total_comparisons,
            "total_certificates": total_certs,
            "total_extracted_images": total_imgs,
            "total_ocr_results": total_ocr,
            "total_verification_reports": total_reports,
            "total_audit_events": total_audits
        }


def save_certificate_record(cert: Dict[str, Any]) -> None:
    """Inserts or updates a registered certificate record."""
    signed_payload = cert.get("signed_payload") or cert.get("qr_payload") or {}
    qr_payload = cert.get("qr_payload") or signed_payload
    file_path = cert.get("file_path") or cert.get("reference_file_path") or ""
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT OR REPLACE INTO certificates (
                cert_id, recipient_name, program, issue_date, doc_sha256,
                signature, signed_payload_json, reference_file_path, registered_at,
                issuer, grade, file_path, original_filename, mime_type,
                qr_payload_json, extraction_json, source_sha256, status, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            cert["cert_id"],
            cert.get("recipient_name") or cert.get("student_name", "Student Recipient"),
            cert.get("program", "Academic Program"),
            cert.get("issue_date", "2024-01-01"),
            cert.get("doc_sha256", ""),
            cert.get("signature", ""),
            json.dumps(signed_payload),
            file_path,
            cert.get("registered_at", now),
            cert.get("issuer", ""),
            cert.get("grade", ""),
            file_path,
            cert.get("original_filename", ""),
            cert.get("mime_type", ""),
            json.dumps(qr_payload),
            json.dumps(cert.get("extraction", {})),
            cert.get("source_sha256", ""),
            cert.get("status", "ACTIVE"),
            cert.get("updated_at", now),
        ))
        cursor.execute("""
            INSERT INTO audit_logs (event_type, entity_id, details, timestamp)
            VALUES (?, ?, ?, ?)
        """, (
            "CERTIFICATE_REGISTERED",
            cert["cert_id"],
            f"Trusted certificate registered for '{cert.get('recipient_name', '')}' "
            f"(SHA-256: {(cert.get('doc_sha256') or '')[:12]}...)",
            now,
        ))
        conn.commit()


def get_certificate_record(cert_id: str) -> Optional[Dict[str, Any]]:
    """Retrieves a registered certificate by unique certificate ID."""
    if not cert_id:
        return None
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM certificates WHERE cert_id = ?", (cert_id,))
        row = cursor.fetchone()
        if not row:
            # Case-insensitive fallback for user-entered ids.
            cursor.execute("SELECT * FROM certificates WHERE LOWER(cert_id) = LOWER(?)", (cert_id,))
            row = cursor.fetchone()
        if not row:
            return None
        d = dict(row)
        for key, fallback in (("signed_payload", "signed_payload_json"), ("qr_payload", "qr_payload_json"),
                              ("extraction", "extraction_json")):
            try:
                value = json.loads(d.get(fallback, "{}") or "{}")
                if isinstance(value, str):
                    try:
                        value = json.loads(value)
                    except json.JSONDecodeError:
                        value = {}
                d[key] = value if isinstance(value, dict) else {}
            except Exception:
                d[key] = {}
        d["file_path"] = d.get("file_path") or d.get("reference_file_path") or ""
        d["reference_file_path"] = d["file_path"]
        if not d.get("issuer"):
            signed_payload = d.get("signed_payload") or {}
            signed_data = signed_payload.get("data", {}) if isinstance(signed_payload, dict) else {}
            d["issuer"] = signed_data.get("issuer", "") if isinstance(signed_data, dict) else ""
        return d


def find_certificate_by_sha(sha256: str) -> Optional[Dict[str, Any]]:
    """Finds a trusted certificate whose master file matches the given SHA-256."""
    if not sha256:
        return None
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT cert_id FROM certificates WHERE LOWER(doc_sha256) = LOWER(?) LIMIT 1", (sha256,))
        row = cursor.fetchone()
        return get_certificate_record(row["cert_id"]) if row else None


def list_certificates() -> List[Dict[str, Any]]:
    """Lists all registered official certificates in SQLite."""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT cert_id, recipient_name, program, issue_date, issuer, grade,
                   doc_sha256, original_filename, registered_at, status, file_path
            FROM certificates ORDER BY registered_at DESC
        """)
        rows = []
        for row in cursor.fetchall():
            d = dict(row)
            d["has_reference_file"] = bool(d.get("file_path") and os.path.isfile(d["file_path"]))
            d.pop("file_path", None)
            rows.append(d)
        return rows


def record_verification_report(report: Dict[str, Any]) -> None:
    """Stores certificate integrity verification result."""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT OR REPLACE INTO verification_reports (
                id, cert_id, uploaded_filename, qr_detected, signature_valid,
                hash_match, visual_ssim_score, tamper_verdict, findings_json, verified_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            report.get("id", str(time.time())),
            report.get("cert_id", ""),
            report.get("uploaded_filename", ""),
            1 if report.get("qr_detected") else 0,
            1 if report.get("signature_valid") else 0,
            1 if report.get("hash_match") else 0,
            report.get("visual_ssim_score", 1.0),
            report.get("tamper_verdict", "UNKNOWN"),
            json.dumps(report.get("findings", [])),
            time.strftime("%Y-%m-%d %H:%M:%S")
        ))
        conn.commit()


def save_certificate_verification(report: Dict[str, Any], stored_file_path: str = "") -> str:
    """Persists a full AI certificate verification run (report JSON + searchable summary)."""
    report_id = report.get("id") or f"cv_{int(time.time() * 1000)}"
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT OR REPLACE INTO certificate_verifications (
                id, cert_id, uploaded_filename, stored_file_path, file_sha256,
                verdict, trust_score, risk_score, qr_detected, qr_signature_valid,
                registry_found, hash_match, ocr_confidence, report_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            report_id,
            report.get("registry", {}).get("cert_id") or report.get("qr", {}).get("cert_id") or "",
            report.get("filename", "certificate"),
            stored_file_path,
            report.get("file", {}).get("sha256", ""),
            report.get("verdict", "INVALID"),
            int(report.get("trust_score", 0) or 0),
            int(report.get("risk_score", 0) or 0),
            1 if report.get("qr", {}).get("detected") else 0,
            1 if report.get("qr", {}).get("signature_valid") else 0,
            1 if report.get("registry", {}).get("found") else 0,
            1 if report.get("hash_check", {}).get("match") else 0,
            float(report.get("ocr", {}).get("confidence", 0.0) or 0.0),
            json.dumps(report),
            report.get("created_at", time.strftime("%Y-%m-%d %H:%M:%S")),
        ))
        cursor.execute("""
            INSERT INTO audit_logs (event_type, entity_id, details, timestamp)
            VALUES (?, ?, ?, ?)
        """, (
            "CERTIFICATE_VERIFIED",
            report_id,
            f"Verdict {report.get('verdict')} (trust {report.get('trust_score')}/100) "
            f"for '{report.get('filename')}'",
            time.strftime("%Y-%m-%d %H:%M:%S"),
        ))
        conn.commit()
    return report_id


def get_certificate_verification(verification_id: str) -> Optional[Dict[str, Any]]:
    """Returns one stored verification run including the full report JSON."""
    if not verification_id:
        return None
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM certificate_verifications WHERE id = ?", (verification_id,))
        row = cursor.fetchone()
        if not row:
            return None
        d = dict(row)
        try:
            d["report"] = json.loads(d.get("report_json", "{}") or "{}")
        except Exception:
            d["report"] = {}
        return d


def list_certificate_verifications(limit: int = 25) -> List[Dict[str, Any]]:
    """Lists recent certificate verification runs (summary only)."""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, cert_id, uploaded_filename, file_sha256, verdict, trust_score,
                   risk_score, qr_detected, qr_signature_valid, registry_found,
                   hash_match, ocr_confidence, created_at
            FROM certificate_verifications
            ORDER BY created_at DESC, rowid DESC
            LIMIT ?
        """, (max(1, min(200, limit)),))
        return [dict(r) for r in cursor.fetchall()]


def delete_certificate_verification(verification_id: str) -> bool:
    """Deletes a verification run and its stored uploaded file."""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT stored_file_path FROM certificate_verifications WHERE id = ?", (verification_id,))
        row = cursor.fetchone()
        if not row:
            return False
        path = row["stored_file_path"]
        cursor.execute("DELETE FROM certificate_verifications WHERE id = ?", (verification_id,))
        conn.commit()
    if path and os.path.isfile(path):
        try:
            os.remove(path)
        except Exception:
            pass
    return True


def save_extracted_image(img_data: Dict[str, Any]) -> None:
    """Stores an extracted document diagram/figure record with its pHash."""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT OR REPLACE INTO extracted_images (
                id, doc_id, image_index, phash, width, height, format,
                file_path, base64_thumbnail, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            img_data.get("id", f"img_{int(time.time()*1000)}"),
            img_data["doc_id"],
            img_data.get("image_index", 0),
            img_data.get("phash", ""),
            img_data.get("width", 0),
            img_data.get("height", 0),
            img_data.get("format", "PNG"),
            img_data.get("file_path", ""),
            img_data.get("base64_thumbnail", ""),
            img_data.get("created_at", time.strftime("%Y-%m-%d %H:%M:%S"))
        ))
        conn.commit()


def get_extracted_images_for_doc(doc_id: str) -> List[Dict[str, Any]]:
    """Retrieves all extracted figures and diagrams associated with a document."""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM extracted_images WHERE doc_id = ? ORDER BY image_index ASC", (doc_id,))
        return [dict(r) for r in cursor.fetchall()]


def save_ocr_result(ocr_data: Dict[str, Any]) -> str:
    """Stores the result of an 8-stage OCR scan."""
    ocr_id = ocr_data.get("id", f"ocr_{int(time.time()*1000)}")
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT OR REPLACE INTO ocr_results (
                id, doc_id, original_filename, deskew_angle, binarization_method,
                recognized_text, average_confidence, cer_score, word_boxes_json,
                processed_image_path, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            ocr_id,
            ocr_data.get("doc_id"),
            ocr_data.get("original_filename", "scanned_assignment.png"),
            ocr_data.get("deskew_angle", 0.0),
            ocr_data.get("binarization_method", "OTSU_ADAPTIVE"),
            ocr_data.get("recognized_text", ""),
            ocr_data.get("average_confidence", 0.0),
            ocr_data.get("cer_score", 0.0),
            json.dumps(ocr_data.get("word_bounding_boxes", [])),
            ocr_data.get("processed_image_path", ""),
            ocr_data.get("created_at", time.strftime("%Y-%m-%d %H:%M:%S"))
        ))
        conn.commit()
    return ocr_id


def get_ocr_result(ocr_id: str) -> Optional[Dict[str, Any]]:
    """Retrieves an OCR scan record by ID."""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM ocr_results WHERE id = ?", (ocr_id,))
        row = cursor.fetchone()
        if not row:
            return None
        d = dict(row)
        try:
            d["word_bounding_boxes"] = json.loads(d.get("word_boxes_json", "[]"))
        except Exception:
            d["word_bounding_boxes"] = []
        return d


def list_ocr_results(limit: int = 50) -> List[Dict[str, Any]]:
    """Lists recent OCR scans with processing metrics."""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, doc_id, original_filename, deskew_angle, average_confidence,
                   cer_score, recognized_text, word_boxes_json, created_at
            FROM ocr_results ORDER BY created_at DESC LIMIT ?
        """, (limit,))
        results = []
        for r in cursor.fetchall():
            d = dict(r)
            text = d.pop("recognized_text", "") or ""
            boxes_raw = d.pop("word_boxes_json", "[]") or "[]"
            word_count = len(text.split()) if text.strip() else 0
            if word_count == 0:
                try:
                    word_count = len(json.loads(boxes_raw))
                except Exception:
                    word_count = 0
            d["filename"] = d.get("original_filename")
            d["cer"] = d.get("cer_score")
            d["word_count"] = word_count
            results.append(d)
        return results


def get_dashboard_activity(limit: int = 6) -> Dict[str, Any]:
    """Returns recent comparisons, verification reports, OCR scans, and live analytics for the Dashboard."""
    with get_connection() as conn:
        cursor = conn.cursor()

        cursor.execute("""
            SELECT id, doc_a_id, doc_b_id, doc_a_name, doc_b_name,
                   similarity_percentage, classification, compared_at
            FROM comparisons ORDER BY rowid DESC LIMIT ?
        """, (limit,))
        recent_comparisons = [dict(r) for r in cursor.fetchall()]

        cursor.execute("""
            SELECT similarity_percentage FROM comparisons
        """)
        all_sims = [float(r["similarity_percentage"] or 0.0) for r in cursor.fetchall()]
        high_sim = sum(1 for s in all_sims if s >= 70.0)
        med_sim = sum(1 for s in all_sims if 35.0 <= s < 70.0)
        low_sim = sum(1 for s in all_sims if s < 35.0)
        avg_sim = round(sum(all_sims) / max(1, len(all_sims)), 1) if all_sims else 0.0

        cursor.execute("""
            SELECT id, cert_id, uploaded_filename, qr_detected, signature_valid,
                   hash_match, tamper_verdict, findings_json, verified_at
            FROM verification_reports ORDER BY rowid DESC LIMIT ?
        """, (limit,))
        recent_verifications = []
        for r in cursor.fetchall():
            d = dict(r)
            try:
                findings = json.loads(d.pop("findings_json", "[]") or "[]")
            except Exception:
                findings = []
            d["flags_count"] = len([f for f in findings if f.get("severity") != "SUCCESS"])
            recent_verifications.append(d)

        cursor.execute("SELECT tamper_verdict FROM verification_reports")
        all_verdicts = [r["tamper_verdict"] or "" for r in cursor.fetchall()]
        genuine_audits = sum(1 for v in all_verdicts if "VERIFIED_GENUINE" in v)
        review_audits = sum(1 for v in all_verdicts if v in ("PROBABLE_GENUINE", "SUSPICIOUS_ANOMALIES"))
        flagged_audits = sum(1 for v in all_verdicts if "HIGH_RISK" in v)

        cursor.execute("SELECT average_confidence FROM ocr_results")
        ocr_confs = [float(r["average_confidence"] or 0.0) for r in cursor.fetchall()]
        avg_ocr_conf = round(sum(ocr_confs) / max(1, len(ocr_confs)), 1) if ocr_confs else 0.0

    recent_ocr = list_ocr_results(limit=5)
    recent_certs = list_certificates()[:5]

    return {
        "recent_comparisons": recent_comparisons,
        "recent_verifications": recent_verifications,
        "recent_ocr": recent_ocr,
        "recent_certificates": recent_certs,
        "analytics": {
            "avg_similarity_pct": avg_sim,
            "high_risk_comparisons": high_sim,
            "medium_risk_comparisons": med_sim,
            "low_risk_comparisons": low_sim,
            "total_comparisons_logged": len(all_sims),
            "genuine_audits": genuine_audits,
            "review_audits": review_audits,
            "flagged_audits": flagged_audits,
            "total_audits_logged": len(all_verdicts),
            "avg_ocr_confidence": avg_ocr_conf
        }
    }

