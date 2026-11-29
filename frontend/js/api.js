/**
 * DocuTrace Frontend API Service
 * Subject: Design and Analysis of Algorithms (DAA)
 */

const API_BASE = window.location.origin;

const api = {
  async getHealth() {
    try {
      const res = await fetch(`${API_BASE}/api/health`);
      return await res.json();
    } catch (err) {
      console.error("Health check error:", err);
      return { status: "offline", error: err.message };
    }
  },

  async getDashboardActivity() {
    const res = await fetch(`${API_BASE}/api/dashboard/activity`);
    if (!res.ok) throw new Error("Failed to load dashboard activity");
    return await res.json();
  },

  async getDocuments() {
    const res = await fetch(`${API_BASE}/api/documents`);
    if (!res.ok) throw new Error("Failed to fetch documents corpus.");
    return await res.json();
  },

  async getDocument(docId) {
    const res = await fetch(`${API_BASE}/api/documents/${docId}`);
    if (!res.ok) throw new Error("Document not found.");
    return await res.json();
  },

  async getDocumentPreview(docId) {
    const res = await fetch(`${API_BASE}/api/documents/${docId}/preview`);
    if (!res.ok) throw new Error("Failed to load document preview.");
    return await res.json();
  },


  async deleteDocument(docId) {
    const res = await fetch(`${API_BASE}/api/documents/${docId}`, {
      method: "DELETE"
    });
    if (!res.ok) throw new Error("Failed to delete document.");
    return await res.json();
  },

  async clearAllDocuments() {
    const res = await fetch(`${API_BASE}/api/documents`, {
      method: "DELETE"
    });
    if (!res.ok) throw new Error("Failed to clear documents repository.");
    return await res.json();
  },

  async uploadDocument({ file, title, textContent, category }) {
    const formData = new FormData();
    if (file) formData.append("file", file);
    if (title) formData.append("title", title);
    if (textContent) formData.append("text_content", textContent);
    if (category) formData.append("category", category);

    const res = await fetch(`${API_BASE}/api/upload`, {
      method: "POST",
      body: formData
    });

    if (!res.ok) {
      const errData = await res.json().catch(() => ({}));
      throw new Error(errData.detail || "Upload failed.");
    }
    return await res.json();
  },

  async compareDocuments({ docAId, docBId, customTextA, customTextB, docAName, docBName, jaccardNgram, editMode, rkWindow }) {
    const payload = {
      doc_a_id: docAId || null,
      doc_b_id: docBId || null,
      custom_text_a: customTextA || null,
      custom_text_b: customTextB || null,
      doc_a_name: docAName || null,
      doc_b_name: docBName || null,
      jaccard_ngram: parseInt(jaccardNgram || 2),
      edit_mode: editMode || "word",
      rabin_karp_window: parseInt(rkWindow || 4)
    };

    const res = await fetch(`${API_BASE}/api/compare`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });

    if (!res.ok) {
      const errData = await res.json().catch(() => ({}));
      throw new Error(errData.detail || "Comparison failed.");
    }
    return await res.json();
  },

  async verifyDocument({ docId, customText, filename, metadata }) {
    const payload = {
      doc_id: docId || null,
      custom_text: customText || null,
      filename: filename || "custom_document.pdf",
      metadata: metadata || null
    };

    const res = await fetch(`${API_BASE}/api/verify`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });

    if (!res.ok) {
      const errData = await res.json().catch(() => ({}));
      throw new Error(errData.detail || "Verification failed.");
    }
    return await res.json();
  },

  async runBenchmark({ documentSizes = [10, 50, 100, 250, 500], iterations = 3 } = {}) {
    const res = await fetch(`${API_BASE}/api/benchmark`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        document_sizes: documentSizes,
        iterations_per_size: iterations
      })
    });

    if (!res.ok) throw new Error("Benchmark suite execution failed.");
    return await res.json();
  },

  async exportInspectionPdf(payload) {
    const res = await fetch(`${API_BASE}/api/export-inspection-pdf`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });

    if (!res.ok) {
      const errData = await res.json().catch(() => ({}));
      throw new Error(errData.detail || "Failed to generate PDF inspection report.");
    }
    return await res.blob();
  },

  async runAlgoDemo({ algorithm, text1, text2, ngram = 2, mode = "word" }) {
    const res = await fetch(`${API_BASE}/api/algorithm-demo`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        algorithm,
        text1,
        text2,
        ngram,
        mode
      })
    });

    if (!res.ok) throw new Error("Algorithm demo execution failed.");
    return await res.json();
  },

  async batchCompare({ docIds = null, threshold = 0.20, numPerm = 100, numBands = 25 } = {}) {
    const res = await fetch(`${API_BASE}/api/batch-compare`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        doc_ids: docIds,
        threshold: threshold,
        num_perm: numPerm,
        num_bands: numBands
      })
    });

    if (!res.ok) {
      const errData = await res.json().catch(() => ({}));
      throw new Error(errData.detail || "Batch comparison failed.");
    }
    return await res.json();
  },

  async batchCompareReference({ referenceDocId, suspectDocIds = null, threshold = 0.20 } = {}) {
    const res = await fetch(`${API_BASE}/api/batch-compare-reference`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        reference_doc_id: referenceDocId,
        suspect_doc_ids: suspectDocIds,
        threshold: threshold
      })
    });

    if (!res.ok) {
      const errData = await res.json().catch(() => ({}));
      throw new Error(errData.detail || "1-vs-Many batch comparison failed.");
    }
    return await res.json();
  },

  async processOcr({ file, referenceHint = "" }) {
    const formData = new FormData();
    formData.append("file", file);
    if (referenceHint) formData.append("reference_hint", referenceHint);

    const res = await fetch(`${API_BASE}/api/ocr/process`, {
      method: "POST",
      body: formData
    });

    if (!res.ok) {
      const errData = await res.json().catch(() => ({}));
      throw new Error(errData.detail || "OCR processing failed.");
    }
    return await res.json();
  },

  async addOcrToCorpus(payload) {
    const res = await fetch(`${API_BASE}/api/ocr/add-to-corpus`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });

    if (!res.ok) {
      const errData = await res.json().catch(() => ({}));
      throw new Error(errData.detail || "Failed to add OCR text to corpus.");
    }
    return await res.json();
  },

  async getOcrResults() {
    const res = await fetch(`${API_BASE}/api/ocr/results`);
    if (!res.ok) throw new Error("Failed to load OCR scan history.");
    return await res.json();
  },

  async deleteOcrResult(ocrId) {
    const res = await fetch(`${API_BASE}/api/ocr/results/${encodeURIComponent(ocrId)}`, { method: "DELETE" });
    if (!res.ok) throw new Error("Failed to delete OCR record.");
    return await res.json();
  },

  async registerCertificate(payload) {
    const res = await fetch(`${API_BASE}/api/certificates/register`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    if (!res.ok) {
      const errData = await res.json().catch(() => ({}));
      throw new Error(errData.detail || "Certificate registration failed.");
    }
    return await res.json();
  },

  async getCertificates() {
    const res = await fetch(`${API_BASE}/api/certificates`);
    if (!res.ok) throw new Error("Failed to load certificates registry.");
    return await res.json();
  },

  async verifyCertificate(certId) {
    const res = await fetch(`${API_BASE}/api/certificates/verify/${encodeURIComponent(certId)}`);
    if (!res.ok) throw new Error("Verification request failed.");
    return await res.json();
  },

  async analyzeCertificateFile(formData) {
    const res = await fetch(`${API_BASE}/api/certificates/analyze-upload`, {
      method: "POST",
      body: formData
    });
    if (!res.ok) {
      const errData = await res.json().catch(() => ({}));
      const detail = typeof errData.detail === "string" ? errData.detail : "Certificate analysis failed.";
      throw new Error(detail);
    }
    return await res.json();
  },

  async registerCertificateUpload(formData) {
    const res = await fetch(`${API_BASE}/api/certificates/register-upload`, {
      method: "POST",
      body: formData
    });
    if (!res.ok) {
      const errData = await res.json().catch(() => ({}));
      const detail = typeof errData.detail === "string" ? errData.detail : "Certificate registration failed.";
      throw new Error(detail);
    }
    return await res.json();
  },

  async verifyCertificateUpload(formData) {
    const res = await fetch(`${API_BASE}/api/certificates/verify-upload`, {
      method: "POST",
      body: formData
    });
    if (!res.ok) {
      const errData = await res.json().catch(() => ({}));
      const detail = typeof errData.detail === "string" ? errData.detail : "Certificate verification failed.";
      throw new Error(detail);
    }
    return await res.json();
  },

  async getCertificateVerifications(limit = 25) {
    const res = await fetch(`${API_BASE}/api/certificates/verifications?limit=${encodeURIComponent(limit)}`);
    if (!res.ok) throw new Error("Failed to load certificate verification history.");
    return await res.json();
  },

  async getCertificateVerification(verificationId) {
    const res = await fetch(`${API_BASE}/api/certificates/verifications/${encodeURIComponent(verificationId)}`);
    if (!res.ok) throw new Error("Failed to load the verification report.");
    return await res.json();
  },

  async deleteCertificateVerification(verificationId) {
    const res = await fetch(`${API_BASE}/api/certificates/verifications/${encodeURIComponent(verificationId)}`, {
      method: "DELETE"
    });
    if (!res.ok) throw new Error("Failed to delete the verification run.");
    return await res.json();
  }
};
