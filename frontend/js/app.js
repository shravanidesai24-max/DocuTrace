/**
 * DocuTrace — Main Frontend Application Controller
 * Subject: Design and Analysis of Algorithms (DAA)
 */

function escapeHtml(str) {
  if (!str) return "";
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#039;");
}

document.addEventListener("DOMContentLoaded", () => {
  window.app = app;
  window.loadAndRunScenario = (scenarioKey) => app.loadAndRunScenario(scenarioKey);
  app.init();
});


const app = {
  activeTab: "dashboard",
  documents: [],
  selectedFile: null,
  activeVizAlgo: "kmp",

  init() {
    this.setupNavigation();
    this.setupFileUpload();
    this.setupEventListeners();
    this.setupOcrDropzone();
    this.setupCertificateUpload();
    visualizer.init("viz-workspace-container");
    this.loadInitialData();
  },

  showToast(message, type = "info") {
    const existing = document.querySelector(".toast-notification");
    if (existing) existing.remove();

    const toast = document.createElement("div");
    toast.className = `toast-notification toast-${type}`;
    toast.innerHTML = `
      <svg style="width:20px; height:20px; color:${type === 'error' ? 'var(--rose)' : 'var(--emerald)'};" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
        <circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/>
      </svg>
      <span>${message}</span>
    `;
    document.body.appendChild(toast);
    setTimeout(() => {
      toast.style.opacity = "0";
      setTimeout(() => toast.remove(), 300);
    }, 4000);
  },

  setupNavigation() {
    const navItems = document.querySelectorAll(".nav-item");
    navItems.forEach(item => {
      item.addEventListener("click", () => {
        const tab = item.getAttribute("data-tab");
        this.switchTab(tab);
      });
    });
  },

  switchTab(tabId) {
    this.activeTab = tabId;

    // Update active nav button
    document.querySelectorAll(".nav-item").forEach(btn => {
      btn.classList.toggle("active", btn.getAttribute("data-tab") === tabId);
    });

    // Update visible panel
    document.querySelectorAll(".tab-panel").forEach(panel => {
      panel.classList.toggle("active", panel.id === `panel-${tabId}`);
    });

    // Update page heading
    const titles = {
      dashboard: { title: "System Overview & Dashboard", sub: "Intelligent multi-layer verification and similarity analysis platform" },
      upload: { title: "Document Upload & Corpus Manager", sub: "Upload PDF, Word, and text documents into system corpus" },
      compare: { title: "Plagiarism Comparison & Diff Analysis", sub: "Multi-layer text matching and sentence-by-sentence diff analysis" },
      verify: { title: "Document Authenticity & Integrity Audit", sub: "Dedicated authenticity analysis for certificates, signatures, and timestamps" },
      benchmark: { title: "Performance Benchmark Laboratory", sub: "Comparative processing speed and runtime analysis across document sizes" },
      visualizer: { title: "Interactive Analysis Visualizer", sub: "Inspect phrase search tables, dynamic alignment matrices, window slides, and vocabulary overlap" },
      ocr: { title: "OCR Scanning Studio", sub: "8-stage CV preprocessing pipeline: Grayscale, Denoise, CLAHE, Binarize, Deskew, Tesseract/Contour, CER" },
      batch: { title: "Batch Submissions Analysis", sub: "MinHash signatures and LSH band filtering for class-wide similarity detection" },
      certificates: { title: "Certificate Verification Hub", sub: "Register, sign, and verify institutional certificates with cryptographic seals" }
    };

    const heading = titles[tabId] || titles.dashboard;
    document.getElementById("page-heading").textContent = heading.title;
    document.getElementById("page-subheading").textContent = heading.sub;

    if (tabId === "visualizer") {
      this.runVisualizerStep();
    }
    if (tabId === "ocr") {
      this.refreshOcrHistory();
    }
    if (tabId === "certificates") {
      this.refreshCertificateRegistry();
      this.refreshCertificateVerificationHistory();
    }
    if (tabId === "batch") {
      this.populateBatchReferenceControls();
    }
    if (tabId === "dashboard") {
      this.refreshDashboardData();
    }
  },

  openVisualizerAlgo(algo) {
    this.switchTab("visualizer");
    const targetBtn = document.querySelector(`.viz-tab[data-algo="${algo}"]`);
    if (targetBtn) {
      targetBtn.click();
    }
  },

  async refreshDashboardData() {
    try {
      const [health, activity] = await Promise.all([
        api.getHealth(),
        api.getDashboardActivity().catch(() => null)
      ]);
      this.updateDashboardTelemetry(health, activity);
      if (activity) {
        this.renderDashboardActivity(activity);
      }
    } catch (err) {
      console.error("Dashboard refresh error:", err);
    }
  },

  updateDashboardTelemetry(health, activity = null) {
    const db = (health && health.database) ? health.database : {};
    const analytics = (activity && activity.analytics) ? activity.analytics : {};
    const setEl = (id, val) => { const el = document.getElementById(id); if (el) el.textContent = val; };

    setEl("stat-total-certs", db.total_certificates ?? 0);
    const ocrCount = db.total_ocr_results ?? 0;
    const imgCount = db.total_extracted_images ?? 0;
    setEl("stat-ocr-and-imgs", ocrCount + imgCount);

    const avgOcr = analytics.avg_ocr_confidence !== undefined ? `${analytics.avg_ocr_confidence}% Avg Scan Confidence` : `${ocrCount} Scans · ${imgCount} Diagrams`;
    setEl("stat-ocr-imgs-tag", avgOcr);

    const compCount = db.total_comparisons ?? 0;
    const reportCount = db.total_verification_reports ?? 0;
    setEl("stat-total-audits", compCount + reportCount);
    setEl("stat-exact-dups-tag", `Across ${compCount} Comparisons`);
    setEl("stat-audit-summary-tag", `${reportCount} Integrity Audits Logged`);

    if (analytics.avg_similarity_pct !== undefined) {
      setEl("stat-avg-similarity", `${analytics.avg_similarity_pct}%`);
    }

    if (db.file_size_kb !== undefined) {
      setEl("dash-db-size-badge", `Local Vault: ${db.database_file || "docutrace.db"} (${db.file_size_kb} KB)`);
    }
  },

  renderDashboardActivity(activity) {
    const analytics = activity.analytics || {};

    // Similarity Risk Bar
    const highS = analytics.high_risk_comparisons || 0;
    const medS = analytics.medium_risk_comparisons || 0;
    const lowS = analytics.low_risk_comparisons || 0;
    const totS = Math.max(1, highS + medS + lowS);
    const setW = (id, pct) => { const el = document.getElementById(id); if (el) el.style.width = `${pct}%`; };
    const setTxt = (id, txt) => { const el = document.getElementById(id); if (el) el.textContent = txt; };

    setW("dash-bar-sim-high", (highS / totS) * 100);
    setW("dash-bar-sim-med", (medS / totS) * 100);
    setW("dash-bar-sim-low", (lowS / totS) * 100);
    setTxt("dash-bar-sim-label", `${highS} High · ${medS} Med · ${lowS} Low`);

    // Audit Verdicts Bar
    const genA = analytics.genuine_audits || 0;
    const revA = analytics.review_audits || 0;
    const flgA = analytics.flagged_audits || 0;
    const totA = Math.max(1, genA + revA + flgA);
    setW("dash-bar-audit-genuine", (genA / totA) * 100);
    setW("dash-bar-audit-review", (revA / totA) * 100);
    setW("dash-bar-audit-flagged", (flgA / totA) * 100);
    setTxt("dash-bar-audit-label", `${genA} Genuine · ${revA} Review · ${flgA} Flagged`);

    // Recent OCR Scans Snapshot
    const ocrBox = document.getElementById("dash-recent-ocr-list");
    if (ocrBox) {
      const ocrRows = (activity.recent_ocr || []).slice(0, 3);
      ocrBox.innerHTML = ocrRows.length === 0
        ? `<div style="color:var(--text-muted);font-size:0.78rem;">No OCR scans recorded yet.</div>`
        : ocrRows.map(r => {
            const conf = r.average_confidence !== undefined ? Number(r.average_confidence).toFixed(1) + "%" : "—";
            return `<div style="display:flex;justify-content:space-between;align-items:center;padding:0.4rem 0.6rem;border-radius:8px;background:rgba(99,102,241,0.05);border:1px solid rgba(148,163,184,0.15);">
              <span style="font-weight:600;color:var(--text-primary);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:55%;">${escapeHtml(r.filename || r.original_filename || "Scan")}</span>
              <span style="font-size:0.75rem;color:var(--text-muted);">${r.word_count ?? 0} words · <strong style="color:var(--indigo);">${conf}</strong></span>
            </div>`;
          }).join("");
    }

    // Recent Registered Certificates Snapshot
    const certBox = document.getElementById("dash-recent-certs-list");
    if (certBox) {
      const certRows = (activity.recent_certificates || []).slice(0, 3);
      certBox.innerHTML = certRows.length === 0
        ? `<div style="color:var(--text-muted);font-size:0.78rem;">No certificates registered yet.</div>`
        : certRows.map(c => `
            <div style="display:flex;justify-content:space-between;align-items:center;padding:0.4rem 0.6rem;border-radius:8px;background:rgba(16,185,129,0.06);border:1px solid rgba(16,185,129,0.18);">
              <span style="font-weight:600;color:var(--text-primary);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:55%;">${escapeHtml(c.cert_id)} · ${escapeHtml(c.recipient_name || "")}</span>
              <span style="font-size:0.74rem;color:var(--emerald);font-weight:600;">${escapeHtml(c.program || "Verified")}</span>
            </div>
          `).join("");
    }

    // Recent Comparisons Table
    const compBody = document.getElementById("dash-recent-comparisons-tbody");
    if (compBody) {
      const comps = activity.recent_comparisons || [];
      compBody.innerHTML = comps.length === 0
        ? `<tr><td colspan="3" style="text-align:center;padding:1.25rem;color:var(--text-muted);">No comparisons recorded yet</td></tr>`
        : comps.map(c => {
            const sim = Number(c.similarity_percentage || 0).toFixed(1);
            const color = sim >= 70 ? "#ef4444" : sim >= 35 ? "#f59e0b" : "#10b981";
            return `<tr style="border-bottom:1px solid var(--border-light, rgba(148,163,184,0.15));">
              <td style="padding:0.5rem 0.5rem;">
                <div style="font-weight:600;color:var(--text-primary);">${escapeHtml(c.doc_a_name || "Doc A")} &rarr; ${escapeHtml(c.doc_b_name || "Doc B")}</div>
                <div style="font-size:0.72rem;color:var(--text-muted);">${escapeHtml(c.compared_at || "")}</div>
              </td>
              <td style="padding:0.5rem 0.5rem;text-align:center;font-weight:700;color:${color};">${sim}%</td>
              <td style="padding:0.5rem 0.5rem;text-align:center;">
                <button class="btn btn-ghost" style="font-size:0.72rem;padding:0.2rem 0.5rem;" onclick="app.goCompareFromBatch('${escapeHtml(c.doc_a_id || "")}','${escapeHtml(c.doc_b_id || "")}')">Inspect</button>
              </td>
            </tr>`;
          }).join("");
    }

    // Recent Verifications Table
    const verBody = document.getElementById("dash-recent-verifications-tbody");
    if (verBody) {
      const vers = activity.recent_verifications || [];
      verBody.innerHTML = vers.length === 0
        ? `<tr><td colspan="3" style="text-align:center;padding:1.25rem;color:var(--text-muted);">No integrity audits recorded yet</td></tr>`
        : vers.map(v => {
            const verdict = (v.tamper_verdict || "UNKNOWN").replace(/_/g, " ");
            let vColor = "#10b981";
            if (verdict.includes("HIGH RISK")) vColor = "#ef4444";
            else if (verdict.includes("SUSPICIOUS") || verdict.includes("PROBABLE")) vColor = "#f59e0b";
            return `<tr style="border-bottom:1px solid var(--border-light, rgba(148,163,184,0.15));">
              <td style="padding:0.5rem 0.5rem;">
                <div style="font-weight:600;color:var(--text-primary);">${escapeHtml(v.uploaded_filename || v.cert_id || "Document")}</div>
                <div style="font-size:0.72rem;color:var(--text-muted);">${escapeHtml(v.verified_at || "")}</div>
              </td>
              <td style="padding:0.5rem 0.5rem;text-align:center;">
                <span style="padding:0.18rem 0.5rem;border-radius:999px;font-size:0.7rem;font-weight:700;background:${vColor}20;color:${vColor};">${escapeHtml(verdict)}</span>
              </td>
              <td style="padding:0.5rem 0.5rem;text-align:center;font-weight:600;color:${v.flags_count > 0 ? 'var(--amber)' : 'var(--emerald)'};">${v.flags_count ?? 0}</td>
            </tr>`;
          }).join("");
    }
  },

  async loadInitialData() {
    try {
      await Promise.all([
        this.refreshDashboardData(),
        this.refreshDocumentsList()
      ]);

      // Run initial visualizer preview
      this.runVisualizerStep();
    } catch (err) {
      console.error("Initialization error:", err);
      this.showToast("Could not connect to backend server.", "error");
    }
  },

  corpusFilter: "all",

  setCorpusFilter(filterType) {
    this.corpusFilter = filterType;
    document.querySelectorAll(".corpus-filter-btn").forEach(btn => {
      btn.classList.toggle("active", btn.id === `tab-filter-${filterType === "original" ? "orig" : filterType === "suspicious" ? "susp" : "all"}`);
    });
    this.renderCorpusTable();
  },

  isOriginalDoc(d) {
    const cat = (d.category || "").toLowerCase();
    // Respect explicit upload box / database classification first
    if (cat.includes("suspicious") || cat.includes("suspect") || cat.includes("submission") || cat.includes("scanned")) return false;
    if (cat.includes("original") || cat.includes("reference")) return true;
    // Fallback only for legacy uncategorized docs
    const title = (d.title || d.filename || "").toLowerCase();
    return title.includes("original") || title.includes("_01") || title.includes("paper1") || title.includes("master");
  },

  isSuspiciousDoc(d) {
    const cat = (d.category || "").toLowerCase();
    // Respect explicit upload box / database classification first
    if (cat.includes("original") || cat.includes("reference")) return false;
    if (cat.includes("suspicious") || cat.includes("suspect") || cat.includes("submission") || cat.includes("scanned")) return true;
    // Fallback only for legacy uncategorized docs
    return !this.isOriginalDoc(d);
  },

  setDocAsReference(docId) {
    this.switchTab("compare");
    setTimeout(() => {
      const selectA = document.getElementById("select-doc-a");
      if (selectA) selectA.value = docId;
      this.showToast("Selected as Document A (Original Reference)", "success");
    }, 200);
  },

  setDocAsSuspect(docId) {
    this.switchTab("compare");
    setTimeout(() => {
      const selectB = document.getElementById("select-doc-b");
      if (selectB) selectB.value = docId;
      this.showToast("Selected as Document B (Suspicious Target)", "info");
    }, 200);
  },

  async refreshDocumentsList() {
    try {
      const docs = await api.getDocuments();
      this.documents = docs;

      // Update Dashboard Counters
      const totalDocsEl = document.getElementById("stat-total-docs");
      if (totalDocsEl) totalDocsEl.textContent = docs.length;

      const dupCount = docs.filter(d => d.duplicate_of || d.title.includes("Duplicate")).length;
      const exactDupsEl = document.getElementById("stat-exact-dups");
      if (exactDupsEl) exactDupsEl.textContent = dupCount;

      const origCount = docs.filter(d => this.isOriginalDoc(d)).length;
      const suspCount = docs.filter(d => this.isSuspiciousDoc(d)).length;

      const breakdownEl = document.getElementById("stat-orig-susp-breakdown");
      if (breakdownEl) breakdownEl.textContent = `${origCount} Original · ${suspCount} Suspicious`;

      const barOrig = document.getElementById("dash-bar-orig-fill");
      const barCorpusLbl = document.getElementById("dash-bar-corpus-label");
      const totCat = origCount + suspCount;
      if (barOrig) barOrig.style.width = `${totCat > 0 ? (origCount / totCat) * 100 : 50}%`;
      if (barCorpusLbl) barCorpusLbl.textContent = `${origCount} Original / ${suspCount} Suspicious`;

      const filterAllEl = document.getElementById("count-filter-all");
      const filterOrigEl = document.getElementById("count-filter-orig");
      const filterSuspEl = document.getElementById("count-filter-susp");
      if (filterAllEl) filterAllEl.textContent = docs.length;
      if (filterOrigEl) filterOrigEl.textContent = origCount;
      if (filterSuspEl) filterSuspEl.textContent = suspCount;

      // Render Corpus Table
      this.renderCorpusTable();

      // Populate Comparison Dropdowns with Classified Organization
      const selectA = document.getElementById("select-doc-a");
      const selectB = document.getElementById("select-doc-b");
      const selectVerify = document.getElementById("select-verify-doc");

      if (selectA && selectB) {

        // Document A: ONLY Original Reference documents

        const origDocs = docs.filter(d => this.isOriginalDoc(d));

        selectA.innerHTML = origDocs.length === 0

          ? `<option value="">-- Upload an Original Reference document first --</option>`

          : origDocs.map(d => `<option value="${d.id}">📗 ${d.title} (${d.filename})</option>`).join("");



        // Document B: ONLY Suspicious / Submitted documents

        const suspDocs = docs.filter(d => this.isSuspiciousDoc(d));

        selectB.innerHTML = suspDocs.length === 0

          ? `<option value="">-- Upload a Suspicious Submission document first --</option>`

          : suspDocs.map(d => `<option value="${d.id}">📕 ${d.title} (${d.filename})</option>`).join("");

      }


      if (selectVerify) {
        selectVerify.innerHTML = docs.length === 0
          ? `<option value="">-- No documents uploaded yet --</option>`
          : docs.map(d => {
              const prefix = this.isSuspiciousDoc(d) ? "📕 [SUSPECT] " : this.isOriginalDoc(d) ? "📗 [ORIGINAL] " : "";
              return `<option value="${d.id}">${prefix}${d.title} (${d.filename})</option>`;
            }).join("");
      }

      // Pre-select targets
      const { docA, docB } = this.getScenarioDocs();
      if (docA && selectA) selectA.value = docA.id;
      if (docB && selectB) selectB.value = docB.id;
      if (docB && selectVerify) selectVerify.value = docB.id;

      // Populate Visualizer Document Loaders
      const vizSelA = document.getElementById("viz-select-doc-a");
      const vizSelB = document.getElementById("viz-select-doc-b");
      if (vizSelA) {
        const origDocs = docs.filter(d => this.isOriginalDoc(d));
        vizSelA.innerHTML = origDocs.length === 0
          ? `<option value="">-- No Original Docs --</option>`
          : origDocs.map(d => `<option value="${d.id}">📗 ${escapeHtml(d.title)}</option>`).join("");
        if (docA) vizSelA.value = docA.id;
      }
      if (vizSelB) {
        const suspDocs = docs.filter(d => this.isSuspiciousDoc(d));
        vizSelB.innerHTML = suspDocs.length === 0
          ? `<option value="">-- No Suspicious Docs --</option>`
          : suspDocs.map(d => `<option value="${d.id}">📕 ${escapeHtml(d.title)}</option>`).join("");
        if (docB) vizSelB.value = docB.id;
      }

      // Update Dashboard scenario cards
      this.updateScenarioCardsUI();
      this.populateBatchReferenceControls();


    } catch (err) {
      console.error("Error fetching documents:", err);
    }
  },

  renderCorpusTable() {
    const tbody = document.getElementById("corpus-tbody");
    if (!tbody || !this.documents) return;

    let filteredDocs = this.documents;
    if (this.corpusFilter === "original") {
      filteredDocs = this.documents.filter(d => this.isOriginalDoc(d));
    } else if (this.corpusFilter === "suspicious") {
      filteredDocs = this.documents.filter(d => this.isSuspiciousDoc(d));
    }

    if (filteredDocs.length === 0) {
      tbody.innerHTML = `
        <tr>
          <td colspan="5" style="text-align:center; padding:2.5rem; color:var(--text-muted); font-size:0.92rem;">
            <div style="font-weight:600; margin-bottom:0.25rem;">No documents matching current filter (${this.corpusFilter})</div>
            <div style="font-size:0.82rem;">Use the upload forms above to add Original References or Suspicious Submissions.</div>
          </td>
        </tr>
      `;
      return;
    }

    tbody.innerHTML = filteredDocs.map(d => {
      const safeTitle = (d.title || d.filename || 'Untitled').replace(/'/g, "\\'");
      const isOrig = this.isOriginalDoc(d);
      const badgeHtml = isOrig 
        ? `<span class="badge-type-original"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" style="width:11px;height:11px;"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><polyline points="9 12 11 14 15 10"/></svg> ORIGINAL REFERENCE</span>`
        : `<span class="badge-type-suspect"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" style="width:11px;height:11px;"><circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/></svg> SUSPICIOUS SUBMISSION</span>`;

      return `
        <tr>
          <td>
            <div class="table-doc-title">${escapeHtml(d.title)}</div>
            <div class="table-doc-filename" style="color:var(--text-muted); font-size:0.78rem;">${escapeHtml(d.filename)}</div>
          </td>
          <td>${badgeHtml}</td>
          <td><span style="font-weight:600; color:var(--text-primary);">${d.word_count}</span> words</td>
          <td><code class="hash-code" title="${d.raw_sha256}">${(d.raw_sha256 || '').substring(0, 16)}…</code></td>
          <td>
            <div style="display:flex; gap:0.4rem; flex-wrap:wrap; align-items:center;">
              <button class="btn btn-sm btn-doc-action btn-view" onclick="app.viewCompleteDocument('${d.id}')" title="View text and metadata">
                View
              </button>
              <button class="btn btn-sm btn-ghost" style="color:#10b981; font-weight:600; font-size:0.75rem; border:1px solid rgba(16,185,129,0.3);" onclick="app.setDocAsReference('${d.id}')" title="Select as Document A (Original)">
                Set Doc A
              </button>
              <button class="btn btn-sm btn-ghost" style="color:#ef4444; font-weight:600; font-size:0.75rem; border:1px solid rgba(239,68,68,0.3);" onclick="app.setDocAsSuspect('${d.id}')" title="Select as Document B (Suspect)">
                Set Doc B
              </button>
              <button class="btn btn-sm btn-secondary" onclick="app.loadForVerify('${d.id}')" title="Verify authenticity">
                Verify
              </button>
              <button class="btn btn-sm btn-doc-action btn-delete" onclick="app.confirmDeleteDocument('${d.id}', '${safeTitle}')" title="Delete document">
                <svg class="btn-icon-xs" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/></svg>
              </button>
            </div>
          </td>
        </tr>
      `;
    }).join("");
  },

  getScenarioDocs() {
    if (!this.documents || this.documents.length === 0) {
      return {
        docA: null,
        docB: null
      };
    }
    const origDocs = this.documents.filter(d => this.isOriginalDoc(d));
    const suspDocs = this.documents.filter(d => this.isSuspiciousDoc(d));

    const docA = origDocs.find(d => /(_01|paper1|paper_1|01)/i.test(d.title || d.filename)) || origDocs[0] || null;
    const docB = suspDocs.find(d => /(_02|paper2|paper_2|02)/i.test(d.title || d.filename)) || suspDocs[0] || null;

    return { docA, docB };
  },

  updateScenarioCardsUI() {
    const { docA, docB } = this.getScenarioDocs();
    const titleA = docA?.title || "Research_Paper_01";
    const titleB = docB?.title || "Research_Paper_02";

    const idsA = ["sc1-doc-a", "sc2-doc-a", "sc4-doc-a"];
    const idsB = ["sc1-doc-b", "sc2-doc-b", "sc3-doc-b", "sc4-doc-b"];

    idsA.forEach(id => {
      const el = document.getElementById(id);
      if (el) el.textContent = titleA;
    });

    idsB.forEach(id => {
      const el = document.getElementById(id);
      if (el) el.textContent = titleB;
    });
  },

  selectedFileOrig: null,
  selectedFileSusp: null,

  setupFileUpload() {
    // ── ORIGINAL drop zone ──────────────────────────────────────────
    const dropOrig = document.getElementById("file-drop-zone-orig");
    const inputOrig = document.getElementById("file-input-orig");
    const badgeOrig = document.getElementById("selected-file-orig-display");
    const textareaOrig = document.getElementById("upload-orig-text");
    const charOrig = document.getElementById("char-counter-orig");
    const wordOrig = document.getElementById("word-counter-orig");

    if (dropOrig && inputOrig) {
      dropOrig.addEventListener("click", () => inputOrig.click());
      dropOrig.addEventListener("dragover", (e) => { e.preventDefault(); dropOrig.classList.add("dragover"); });
      dropOrig.addEventListener("dragleave", () => dropOrig.classList.remove("dragover"));
      dropOrig.addEventListener("drop", (e) => {
        e.preventDefault(); dropOrig.classList.remove("dragover");
        if (e.dataTransfer.files && e.dataTransfer.files[0]) this.handleFileSelectedOrig(e.dataTransfer.files[0]);
      });
      inputOrig.addEventListener("change", (e) => {
        if (e.target.files && e.target.files[0]) this.handleFileSelectedOrig(e.target.files[0]);
      });
    }
    if (textareaOrig && charOrig && wordOrig) {
      textareaOrig.addEventListener("input", () => {
        const t = textareaOrig.value;
        charOrig.textContent = `${t.length} characters`;
        wordOrig.textContent = `${t.trim() ? t.trim().split(/\s+/).length : 0} words`;
      });
    }

    // ── SUSPICIOUS drop zone ────────────────────────────────────────
    const dropSusp = document.getElementById("file-drop-zone-susp");
    const inputSusp = document.getElementById("file-input-susp");
    const badgeSusp = document.getElementById("selected-file-susp-display");
    const textareaSusp = document.getElementById("upload-susp-text");
    const charSusp = document.getElementById("char-counter-susp");
    const wordSusp = document.getElementById("word-counter-susp");

    if (dropSusp && inputSusp) {
      dropSusp.addEventListener("click", () => inputSusp.click());
      dropSusp.addEventListener("dragover", (e) => { e.preventDefault(); dropSusp.classList.add("dragover"); });
      dropSusp.addEventListener("dragleave", () => dropSusp.classList.remove("dragover"));
      dropSusp.addEventListener("drop", (e) => {
        e.preventDefault(); dropSusp.classList.remove("dragover");
        if (e.dataTransfer.files && e.dataTransfer.files[0]) this.handleFileSelectedSusp(e.dataTransfer.files[0]);
      });
      inputSusp.addEventListener("change", (e) => {
        if (e.target.files && e.target.files[0]) this.handleFileSelectedSusp(e.target.files[0]);
      });
    }
    if (textareaSusp && charSusp && wordSusp) {
      textareaSusp.addEventListener("input", () => {
        const t = textareaSusp.value;
        charSusp.textContent = `${t.length} characters`;
        wordSusp.textContent = `${t.trim() ? t.trim().split(/\s+/).length : 0} words`;
      });
    }
  },

  handleFileSelectedOrig(file) {
    this.selectedFileOrig = file;
    const badge = document.getElementById("selected-file-orig-display");
    if (badge) { badge.style.display = "inline-block"; badge.textContent = `✔ ${file.name} (${(file.size / 1024).toFixed(1)} KB)`; }
    const titleInput = document.getElementById("upload-orig-title");
    if (titleInput && !titleInput.value) titleInput.value = file.name.replace(/\.[^/.]+$/, "");
  },

  handleFileSelectedSusp(file) {
    this.selectedFileSusp = file;
    const badge = document.getElementById("selected-file-susp-display");
    if (badge) { badge.style.display = "inline-block"; badge.textContent = `✔ ${file.name} (${(file.size / 1024).toFixed(1)} KB)`; }
    const titleInput = document.getElementById("upload-susp-title");
    if (titleInput && !titleInput.value) titleInput.value = file.name.replace(/\.[^/.]+$/, "");
  },

  setupEventListeners() {
    // Upload header button
    document.getElementById("btn-header-upload")?.addEventListener("click", () => {
      this.switchTab("upload");
    });

    // Submit ORIGINAL upload form
    document.getElementById("btn-submit-upload-orig")?.addEventListener("click", async () => {
      await this.executeUploadOrig();
    });

    // Submit SUSPICIOUS upload form
    document.getElementById("btn-submit-upload-susp")?.addEventListener("click", async () => {
      await this.executeUploadSusp();
    });

    // Refresh corpus
    document.getElementById("btn-refresh-corpus")?.addEventListener("click", () => {
      this.refreshDocumentsList();
    });

    // Swap documents in comparison
    document.getElementById("btn-swap-docs")?.addEventListener("click", () => {
      const selectA = document.getElementById("select-doc-a");
      const selectB = document.getElementById("select-doc-b");
      if (selectA && selectB) {
        const temp = selectA.value;
        selectA.value = selectB.value;
        selectB.value = temp;
      }
    });

    // Trigger comparison button
    document.getElementById("btn-trigger-compare")?.addEventListener("click", async () => {
      await this.executeComparison();
    });

    // View switcher: PDF Format vs Text Cards
    document.getElementById("btn-view-pdf")?.addEventListener("click", () => {
      this.switchInspectionView("pdf");
    });
    document.getElementById("btn-view-text")?.addEventListener("click", () => {
      this.switchInspectionView("text");
    });

    // Open PDF Fullscreen in New Tab
    document.getElementById("btn-open-pdf-tab")?.addEventListener("click", () => {
      if (this.currentPdfBlobUrl) {
        window.open(this.currentPdfBlobUrl, "_blank");
      } else {
        this.showToast("Inspection PDF preview is not ready yet.", "info");
      }
    });

    // Export PDF Report button
    document.getElementById("btn-export-pdf")?.addEventListener("click", async () => {
      await this.exportInspectionToPdf();
    });

    // Run verification button
    document.getElementById("btn-run-verification")?.addEventListener("click", async () => {
      await this.executeVerification();
    });

    // Benchmark Suite execution
    document.getElementById("btn-run-benchmark")?.addEventListener("click", async () => {
      await this.executeBenchmark();
    });

    // Visualizer Algorithm sub-tabs
    document.querySelectorAll(".viz-tab").forEach(tabBtn => {
      tabBtn.addEventListener("click", () => {
        document.querySelectorAll(".viz-tab").forEach(b => b.classList.remove("active"));
        tabBtn.classList.add("active");
        this.activeVizAlgo = tabBtn.getAttribute("data-algo");

        const labelText1 = document.getElementById("viz-label-text1");
        const labelText2 = document.getElementById("viz-label-text2");
        const groupText2 = document.getElementById("viz-group-text2");
        const input1 = document.getElementById("viz-input-text1");
        const input2 = document.getElementById("viz-input-text2");

        if (this.activeVizAlgo === "kmp" || this.activeVizAlgo === "rabin_karp") {
          groupText2.style.display = "flex";
          if (labelText1) labelText1.textContent = "Original / Source Text";
          if (labelText2) labelText2.textContent = "Phrase / Target Text to Match";
          if (!this._vizLoadedDocs) {
            input1.value = "The Smart Campus System helps students report classroom and facility issues online.";
            input2.value = "Campus System";
          }
        } else if (this.activeVizAlgo === "edit_distance") {
          groupText2.style.display = "flex";
          if (labelText1) labelText1.textContent = "Original Passage";
          if (labelText2) labelText2.textContent = "Suspect / Paraphrased Passage";
          if (!this._vizLoadedDocs) {
            input1.value = "The Smart Campus System helps students report classroom problems";
            input2.value = "The Smart Campus Portal assists students to report issues";
          }
        } else if (this.activeVizAlgo === "jaccard") {
          groupText2.style.display = "flex";
          if (labelText1) labelText1.textContent = "Document A Excerpt";
          if (labelText2) labelText2.textContent = "Document B Excerpt";
          if (!this._vizLoadedDocs) {
            input1.value = "The Smart Campus System helps students report classroom problems efficiently.";
            input2.value = "Smart Campus platform assists students to log complaints and classroom issues.";
          }
        } else if (this.activeVizAlgo === "lcs") {
          groupText2.style.display = "flex";
          if (labelText1) labelText1.textContent = "Document A Headings / Outline";
          if (labelText2) labelText2.textContent = "Document B Headings / Outline";
          if (!this._vizLoadedDocs) {
            input1.value = "1. Introduction\n2. Literature Review\n3. Methodology\n4. Results\n5. Conclusion";
            input2.value = "1. Introduction\n2. Background Study\n3. Methodology\n4. Experimental Results\n5. Conclusion";
          }
        } else if (this.activeVizAlgo === "minhash") {
          groupText2.style.display = "flex";
          if (labelText1) labelText1.textContent = "Document A Text";
          if (labelText2) labelText2.textContent = "Document B Text";
          if (!this._vizLoadedDocs) {
            input1.value = "The smart campus system allows students to report classroom equipment and cleanliness problems.";
            input2.value = "The smart campus portal allows students to report facility equipment and hygiene issues.";
          }
        }

        if (this._vizLoadedDocs) {
          this.loadDocsIntoVisualizer();
        } else {
          this.runVisualizerStep();
        }
      });
    });

    document.getElementById("btn-run-viz-step")?.addEventListener("click", () => {
      this.runVisualizerStep();
    });

    // Toggle Multimodal Structural & Diagram Details
    document.getElementById("toggle-multimodal-details")?.addEventListener("click", () => {
      const content = document.getElementById("multimodal-details-content");
      const btn = document.getElementById("btn-toggle-multimodal-text");
      if (content && btn) {
        const isHidden = content.style.display === "none";
        content.style.display = isHidden ? "block" : "none";
        btn.innerHTML = isHidden ? "Hide Details &uarr;" : "Show Details &darr;";
      }
    });

    // Real-Life DAA Test Scenario Cards Click Handlers
    const scenarioKeys = ["smart_campus", "duplicate", "certificate", "distinct"];
    scenarioKeys.forEach((key, index) => {
      const card = document.getElementById(`card-scenario-${index + 1}`);
      if (card) {
        card.style.cursor = "pointer";
        card.addEventListener("click", (e) => {
          if (e.target.closest(".btn-scenario")) return; // Button already has onclick
          this.loadAndRunScenario(key);
        });
      }
    });
  },

  clearUploadFormOrig() {
    this.selectedFileOrig = null;
    const inp = document.getElementById("file-input-orig");
    if (inp) inp.value = "";
    const badge = document.getElementById("selected-file-orig-display");
    if (badge) badge.style.display = "none";
    const title = document.getElementById("upload-orig-title");
    if (title) title.value = "";
    const text = document.getElementById("upload-orig-text");
    if (text) text.value = "";
    const cc = document.getElementById("char-counter-orig");
    if (cc) cc.textContent = "0 characters";
    const wc = document.getElementById("word-counter-orig");
    if (wc) wc.textContent = "0 words";
  },

  clearUploadFormSusp() {
    this.selectedFileSusp = null;
    const inp = document.getElementById("file-input-susp");
    if (inp) inp.value = "";
    const badge = document.getElementById("selected-file-susp-display");
    if (badge) badge.style.display = "none";
    const title = document.getElementById("upload-susp-title");
    if (title) title.value = "";
    const text = document.getElementById("upload-susp-text");
    if (text) text.value = "";
    const cc = document.getElementById("char-counter-susp");
    if (cc) cc.textContent = "0 characters";
    const wc = document.getElementById("word-counter-susp");
    if (wc) wc.textContent = "0 words";
  },

  async executeUploadOrig() {
    const title = (document.getElementById("upload-orig-title")?.value || "").trim();
    const textContent = (document.getElementById("upload-orig-text")?.value || "").trim();

    if (!this.selectedFileOrig && !textContent) {
      this.showToast("Please select an Original Reference file to upload.", "error");
      return;
    }

    const btn = document.getElementById("btn-submit-upload-orig");
    if (btn) { btn.disabled = true; btn.textContent = "Uploading…"; }

    try {
      this.showToast("Uploading Original Reference document…", "info");
      const res = await api.uploadDocument({
        file: this.selectedFileOrig,
        title: title || (this.selectedFileOrig?.name.replace(/\.[^/.]+$/, "") || "Original Reference"),
        textContent,
        category: "Original Reference"
      });

      if (res.success) {
        this.showToast(`✔ Original Reference "${res.document.title}" added to corpus!`, "success");
        this.clearUploadFormOrig();
        await this.refreshDocumentsList();
        // Auto-select as Doc A in comparison
        const selectA = document.getElementById("select-doc-a");
        if (selectA) selectA.value = res.document.id;
      }
    } catch (err) {
      console.error("Upload Original failed:", err);
      this.showToast("Upload failed: " + err.message, "error");
    } finally {
      if (btn) { btn.disabled = false; btn.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" class="btn-icon"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><polyline points="9 12 11 14 15 10"/></svg> Add as Original Reference Document`; }
    }
  },

  async executeUploadSusp() {
    const title = (document.getElementById("upload-susp-title")?.value || "").trim();
    const textContent = (document.getElementById("upload-susp-text")?.value || "").trim();

    if (!this.selectedFileSusp && !textContent) {
      this.showToast("Please select a Suspicious / Candidate file to upload.", "error");
      return;
    }

    const btn = document.getElementById("btn-submit-upload-susp");
    if (btn) { btn.disabled = true; btn.textContent = "Uploading…"; }

    try {
      this.showToast("Uploading Suspicious / Candidate document…", "info");
      const res = await api.uploadDocument({
        file: this.selectedFileSusp,
        title: title || (this.selectedFileSusp?.name.replace(/\.[^/.]+$/, "") || "Suspicious Submission"),
        textContent,
        category: "Suspicious Submission"
      });

      if (res.success) {
        this.showToast(`⚠ Suspect Document "${res.document.title}" added to corpus!`, "success");
        this.clearUploadFormSusp();
        await this.refreshDocumentsList();
        const selectB = document.getElementById("select-doc-b");
        if (selectB) selectB.value = res.document.id;
        const selectVerify = document.getElementById("select-verify-doc");
        if (selectVerify) selectVerify.value = res.document.id;
      }
    } catch (err) {
      console.error("Upload Suspicious failed:", err);
      this.showToast("Upload failed: " + err.message, "error");
    } finally {
      if (btn) { btn.disabled = false; btn.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" class="btn-icon"><circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/></svg> Add as Suspicious / Candidate Submission`; }
    }
  },

  loadForCompare(docId) {
    this.switchTab("compare");
    const selectB = document.getElementById("select-doc-b");
    if (selectB) {
      selectB.value = docId;
    }
  },

  loadForVerify(docId) {
    this.switchTab("verify");
    const selectVerify = document.getElementById("select-verify-doc");
    if (selectVerify) {
      selectVerify.value = docId;
      this.executeVerification();
    }
  },

  async viewCompleteDocument(docId) {
    this.closeDocViewerModal();
    this.closeDeleteModal();

    try {
      this.showToast("Loading original document...", "info");
      const [doc, preview] = await Promise.all([
        api.getDocument(docId),
        api.getDocumentPreview(docId).catch(() => ({ type: "text", text: "" }))
      ]);

      if (!doc) throw new Error("Document could not be retrieved.");

      const modal = document.createElement("div");
      modal.id = "doc-viewer-modal";
      modal.className = "doc-modal-overlay";

      const rawHash = doc.hashes?.raw_sha256 || doc.raw_sha256 || "N/A";
      const normHash = doc.hashes?.normalized_sha256 || doc.normalized_sha256 || "N/A";
      const fileUrl = `/api/documents/${doc.id}/file`;
      const isDocx = (doc.filename || "").toLowerCase().endsWith(".docx");
      const isPdf = (doc.filename || "").toLowerCase().endsWith(".pdf");

      let originalContentHtml = "";
      if (preview.type === "pdf" || isPdf) {
        originalContentHtml = `
          <div style="background:#ffffff; border-radius:12px; overflow:hidden; border:1px solid var(--border-light); box-shadow:var(--shadow-sm);">
            <iframe src="${fileUrl}" class="doc-orig-iframe"></iframe>
          </div>
        `;
      } else if (preview.type === "docx" && preview.html) {
        originalContentHtml = `
          <div class="doc-orig-wrapper">
            <div class="doc-word-sheet">
              ${preview.html}
            </div>
          </div>
        `;
      } else {
        originalContentHtml = `
          <div class="doc-orig-wrapper">
            <div class="doc-word-sheet">
              <pre style="white-space:pre-wrap; font-family:var(--font-sans); font-size:0.95rem; line-height:1.7;">${escapeHtml(doc.text || "(Document text is empty)")}</pre>
            </div>
          </div>
        `;
      }

      modal.innerHTML = `
        <div class="doc-viewer-box">
          <div class="doc-modal-header">
            <div class="doc-modal-title-wrap">
              <div class="doc-modal-title">
                <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="color:var(--primary);"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/><polyline points="10 9 9 9 8 9"/></svg>
                ${escapeHtml(doc.title || doc.filename)}
              </div>
              <div class="doc-modal-subtitle">
                <span class="scenario-badge badge-indigo">${escapeHtml(doc.category || 'General')}</span>
                <span>📄 ${escapeHtml(doc.filename)}</span>
                <span>🕒 Uploaded: ${doc.uploaded_at || 'Recently'}</span>
                <span>📊 ${doc.word_count || 0} words</span>
              </div>
            </div>

            <div style="display:flex; align-items:center; gap:0.5rem;">
              <a href="${fileUrl}?download=true" class="btn btn-sm btn-primary" title="Download original file" download>
                <svg class="btn-icon-xs" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>
                Download Original
              </a>
              <a href="${fileUrl}" target="_blank" class="btn btn-sm btn-secondary" title="Open original in browser tab">
                <svg class="btn-icon-xs" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/><polyline points="15 3 21 3 21 9"/><line x1="10" y1="14" x2="21" y2="3"/></svg>
                Open in Tab
              </a>
              <button class="doc-modal-close-btn" onclick="app.closeDocViewerModal()" title="Close">&times;</button>
            </div>
          </div>

          <div class="doc-viewer-body">
            <!-- View Mode Tabs -->
            <div class="doc-view-nav">
              <button class="doc-view-tab-btn active" id="tab-btn-orig" onclick="app.switchDocViewTab('orig')">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/></svg>
                Original Document
              </button>
              <button class="doc-view-tab-btn" id="tab-btn-text" onclick="app.switchDocViewTab('text')">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="4 7 4 4 20 4 20 7"/><line x1="9" y1="20" x2="15" y2="20"/><line x1="12" y1="4" x2="12" y2="20"/></svg>
                Extracted Text
              </button>
              <button class="doc-view-tab-btn" id="tab-btn-meta" onclick="app.switchDocViewTab('meta')">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="11" width="18" height="11" rx="2" ry="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/></svg>
                Hashes &amp; Metadata
              </button>
            </div>

            <!-- Panel 1: Original Document (Active by Default) -->
            <div id="doc-view-panel-orig">
              ${originalContentHtml}
            </div>

            <!-- Panel 2: Extracted Text -->
            <div id="doc-view-panel-text" style="display:none;">
              <div class="doc-text-card">
                <div class="doc-text-toolbar">
                  <div style="display:flex; align-items:center; gap:0.5rem;">
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="color:var(--primary);"><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/></svg>
                    <span>Extracted Plain Text</span>
                    <span style="font-weight:500; font-size:0.75rem; color:var(--text-muted);">(${doc.text ? doc.text.length : 0} characters)</span>
                  </div>
                  <button class="doc-copy-btn" id="btn-copy-doc-text" onclick="app.copyFullDocumentText('${doc.id}')">
                    <svg class="btn-icon-xs" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="9" y="9" width="13" height="13" rx="2" ry="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>
                    Copy Plain Text
                  </button>
                </div>
                <div class="doc-text-content" id="doc-full-text-content">${escapeHtml(doc.text || "(This document contains no text)")}</div>
              </div>
            </div>

            <!-- Panel 3: Hashes & Metadata -->
            <div id="doc-view-panel-meta" style="display:none;">
              <!-- Stats Grid -->
              <div class="doc-meta-pills-grid" style="margin-bottom:1rem;">
                <div class="doc-meta-pill-card">
                  <span class="doc-meta-pill-label">Word Count</span>
                  <span class="doc-meta-pill-val">${doc.word_count || (doc.text ? doc.text.trim().split(/\\s+/).length : 0)} words</span>
                </div>
                <div class="doc-meta-pill-card">
                  <span class="doc-meta-pill-label">Character Count</span>
                  <span class="doc-meta-pill-val">${doc.char_count || (doc.text ? doc.text.length : 0)} chars</span>
                </div>
                <div class="doc-meta-pill-card">
                  <span class="doc-meta-pill-label">Sentence Count</span>
                  <span class="doc-meta-pill-val">${doc.sentence_count || 'Analyzed'}</span>
                </div>
                <div class="doc-meta-pill-card">
                  <span class="doc-meta-pill-label">System Doc ID</span>
                  <span class="doc-meta-pill-val" style="font-family:var(--font-mono); font-size:0.85rem;">${doc.id}</span>
                </div>
              </div>

              <!-- Cryptographic Fingerprints -->
              <div class="doc-hash-strip">
                <div class="doc-hash-line">
                  <span class="doc-hash-label">Raw SHA-256 Digest:</span>
                  <code class="doc-hash-val">${rawHash}</code>
                  <button class="doc-copy-btn" onclick="app.copyToClipboard('${rawHash}', this)">Copy Hash</button>
                </div>
                <div class="doc-hash-line">
                  <span class="doc-hash-label">Normalized SHA-256:</span>
                  <code class="doc-hash-val">${normHash}</code>
                  <button class="doc-copy-btn" onclick="app.copyToClipboard('${normHash}', this)">Copy Hash</button>
                </div>
              </div>
            </div>
          </div>

          <div class="doc-modal-footer">
            <button class="btn btn-secondary" onclick="app.closeDocViewerModal()">Close</button>
            <button class="btn btn-secondary" onclick="app.closeDocViewerModal(); app.loadForCompare('${doc.id}')">Compare Document →</button>
            <button class="btn btn-primary" onclick="app.closeDocViewerModal(); app.loadForVerify('${doc.id}')">Run Authenticity Audit →</button>
          </div>
        </div>
      `;

      modal.addEventListener("click", (e) => {
        if (e.target === modal) this.closeDocViewerModal();
      });

      document.body.appendChild(modal);
      this._viewedDocText = doc.text || "";

    } catch (err) {
      console.error("View document error:", err);
      this.showToast(err.message || "Could not view document", "error");
    }
  },

  switchDocViewTab(tabKey) {
    document.querySelectorAll(".doc-view-tab-btn").forEach(b => b.classList.remove("active"));
    const btn = document.getElementById(`tab-btn-${tabKey}`);
    if (btn) btn.classList.add("active");

    const panels = {
      orig: document.getElementById("doc-view-panel-orig"),
      text: document.getElementById("doc-view-panel-text"),
      meta: document.getElementById("doc-view-panel-meta")
    };
    Object.keys(panels).forEach(k => {
      if (panels[k]) panels[k].style.display = (k === tabKey) ? "block" : "none";
    });
  },


  closeDocViewerModal() {
    const existing = document.getElementById("doc-viewer-modal");
    if (existing) existing.remove();
  },

  copyFullDocumentText(docId) {
    if (this._viewedDocText) {
      navigator.clipboard.writeText(this._viewedDocText).then(() => {
        this.showToast("Complete document text copied to clipboard!", "success");
        const btn = document.getElementById("btn-copy-doc-text");
        if (btn) {
          const oldHtml = btn.innerHTML;
          btn.innerHTML = `✓ Copied!`;
          setTimeout(() => { btn.innerHTML = oldHtml; }, 2000);
        }
      }).catch(err => {
        console.error("Clipboard copy failed:", err);
        this.showToast("Could not copy to clipboard", "error");
      });
    }
  },

  copyToClipboard(text, btnEl) {
    navigator.clipboard.writeText(text).then(() => {
      this.showToast("Copied to clipboard!", "success");
      if (btnEl) {
        const oldText = btnEl.textContent;
        btnEl.textContent = "✓ Copied!";
        setTimeout(() => { btnEl.textContent = oldText; }, 1500);
      }
    }).catch(err => {
      this.showToast("Failed to copy", "error");
    });
  },

  confirmDeleteDocument(docId, docTitle) {
    this.closeDeleteModal();
    this.closeDocViewerModal();

    const modal = document.createElement("div");
    modal.id = "doc-delete-modal";
    modal.className = "doc-modal-overlay";
    modal.innerHTML = `
      <div class="doc-delete-box">
        <div class="doc-delete-icon-wrapper">
          <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/><line x1="10" y1="11" x2="10" y2="17"/><line x1="14" y1="11" x2="14" y2="17"/></svg>
        </div>
        <h3 class="doc-delete-title">Delete Document?</h3>
        <p class="doc-delete-msg">
          Are you sure you want to permanently delete <span class="doc-delete-highlight">${escapeHtml(docTitle)}</span> from the document repository?
          <br><br>
          <small style="color:var(--text-light);">This will remove its extracted text, cryptographic hashes, and associated comparison records from the system database.</small>
        </p>
        <div class="doc-delete-actions">
          <button class="btn btn-secondary" onclick="app.closeDeleteModal()">Cancel</button>
          <button class="btn btn-danger" id="btn-confirm-delete" onclick="app.executeDeleteDocument('${docId}', '${docTitle.replace(/'/g, "\\'")}')">
            <svg class="btn-icon-xs" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/></svg>
            Delete Document
          </button>
        </div>
      </div>
    `;

    modal.addEventListener("click", (e) => {
      if (e.target === modal) this.closeDeleteModal();
    });

    document.body.appendChild(modal);
  },

  closeDeleteModal() {
    const existing = document.getElementById("doc-delete-modal");
    if (existing) existing.remove();
  },

  async executeDeleteDocument(docId, docTitle) {
    const btn = document.getElementById("btn-confirm-delete");
    if (btn) {
      btn.disabled = true;
      btn.textContent = "Deleting...";
    }

    try {
      await api.deleteDocument(docId);
      this.closeDeleteModal();
      this.showToast(`Document "${docTitle || docId}" deleted successfully.`, "success");
      await this.refreshDocumentsList();
    } catch (err) {
      console.error("Delete failed:", err);
      this.showToast(err.message || "Failed to delete document", "error");
      if (btn) {
        btn.disabled = false;
        btn.textContent = "Delete Document";
      }
    }
  },


  // =====================================================================
  // SCENARIO DATA — Rich real-world academic documents for each scenario
  // =====================================================================
  SCENARIO_DATA: {
    smart_campus: {
      docA: {
        title: "Smart Campus System — Original Reference Report",
        text: `The Smart Campus System is an innovative solution designed to help students report problems related to classroom equipment, internet connectivity, and campus cleanliness. Students can submit complaints through a centralized web dashboard, which allows administrators to monitor the status of each issue in real-time. The platform supports uploading photos and specifying physical locations using GPS coordinates. A centralized REST API processes all submissions and sends automated notifications to the responsible department. The system uses token-based security to ensure that only authorized users can submit or view sensitive complaint data. Turnaround time for issue resolution has significantly improved since the platform was deployed in the institution. The system was tested extensively using automated scripts and achieved a 99.7% uptime during the academic semester.`
      },
      docB: {
        title: "Smart Campus System — Suspect Paraphrased Submission",
        text: `The Smart Campus Portal is an advanced tool designed to assist students in logging issues related to lecture hall equipment, network connectivity, and the cleanliness of campus facilities. Students can file complaints through a unified web interface, which enables administrators to track the progress of each problem in real-time. The application supports attaching images and indicating exact physical positions using GPS data. A unified REST API handles all submissions and dispatches automated alerts to the relevant department. The platform employs token-based authentication to verify that only registered users can create or access sensitive complaint records. Resolution turnaround time for problems has greatly improved since the portal was introduced in the university. The system underwent thorough testing using automated frameworks and maintained a 99.7% availability throughout the academic year.`
      }
    },
    duplicate: {
      docA: {
        title: "Network Lab Report — Original Reference (Student A)",
        text: `This experiment analyzes the performance of TCP and UDP protocols in a simulated local area network environment. The objective was to measure packet loss, latency, and throughput under varying levels of network congestion. We used the Wireshark tool to capture and analyze network packets in real-time. The experimental setup included three client machines and one server connected via a 100Mbps Ethernet switch. Results showed that UDP achieved higher throughput but suffered significant packet loss at 80% network load, while TCP maintained reliable delivery using its sliding window congestion control mechanism. The experiment concluded that protocol selection must be aligned with application requirements: real-time streaming favors UDP while file transfer applications require TCP reliability guarantees.`
      },
      docB: {
        title: "Assignment_Final_v3.txt — Suspect Resubmission (Student B)",
        text: `This experiment analyzes the performance of TCP and UDP protocols in a simulated local area network environment. The objective was to measure packet loss, latency, and throughput under varying levels of network congestion. We used the Wireshark tool to capture and analyze network packets in real-time. The experimental setup included three client machines and one server connected via a 100Mbps Ethernet switch. Results showed that UDP achieved higher throughput but suffered significant packet loss at 80% network load, while TCP maintained reliable delivery using its sliding window congestion control mechanism. The experiment concluded that protocol selection must be aligned with application requirements: real-time streaming favors UDP while file transfer applications require TCP reliability guarantees.`
      }
    },
    certificate: {
      docA: {
        title: "Academic_Honors_Cert.pdf — Suspect Submitted Credential",
        text: `CERTIFICATE OF ACADEMIC HONORS\nThis certifies that Rаhul Shаrma has successfully completed the Bachelor of Technology program in Computer Science and Engineering with distinction at DocuTrace State University. The student has demonstrated exceptional academic performance and has been awarded the President's Gold Medal for outstanding achievement. This сertificate is issued under the authority of the University Registrar and bears the official digital seal of the institution. Issued on: 15th March 2019. Valid from: June 2020. This document is an official academic credential recognized by the National Board of Higher Education.`
      }
    },
    distinct: {
      docA: {
        title: "Smart Campus Complaint System — Reference Document",
        text: `The Smart Campus System is an innovative solution designed to help students report problems related to classroom equipment, internet connectivity, and campus cleanliness. Students can submit complaints through a centralized web dashboard which allows administrators to monitor the status of each issue in real-time. The platform supports uploading photos and specifying physical locations using GPS coordinates. A centralized REST API processes all submissions and sends automated notifications to the responsible department. Token-based security ensures only authorized users can submit or view complaint data.`
      },
      docB: {
        title: "Decentralized Microgrids Paper — Independent Submission",
        text: `Decentralized microgrid systems offer a transformative approach to electrical energy distribution in remote and semi-urban areas. Unlike traditional centralized power grids, microgrids operate independently using renewable energy sources such as solar photovoltaic panels, wind turbines, and battery storage systems. This paper presents a mathematical optimization model for load balancing within a microgrid cluster using linear programming techniques. Our experiments demonstrate that intelligent energy routing reduces transmission losses by 34% compared to conventional distribution methods. The proposed architecture employs peer-to-peer energy trading protocols based on blockchain verification to ensure transparent and tamper-proof energy exchange between prosumer nodes.`
      }
    }
  },

  async loadAndRunScenario(scenarioKey) {
    const { docA, docB } = this.getScenarioDocs();
    const docAName = docA?.title || "Research_Paper_01";
    const docBName = docB?.title || "Research_Paper_02";

    // Animate the clicked scenario card
    const cardMap = { smart_campus: 1, duplicate: 2, certificate: 3, distinct: 4 };
    const card = document.getElementById(`card-scenario-${cardMap[scenarioKey]}`);
    if (card) {
      card.style.opacity = "0.6";
      card.style.transform = "scale(0.97)";
    }

    // Show the full-screen loading overlay on dashboard
    this.showScenarioModal("loading", scenarioKey, { docAName, docBName });

    try {
      if (scenarioKey === "certificate") {
        // ─── Scenario 3: Authenticity Audit on Suspect Document ───
        this.showToast(`Auditing Suspect Document (${docBName}) for authenticity...`, "info");
        let verifyResult;
        if (docB && docB.id) {
          verifyResult = await api.verifyDocument({ docId: docB.id, filename: docB.filename });
        } else {
          verifyResult = await api.verifyDocument({
            customText: this.SCENARIO_DATA.certificate.docA.text,
            filename: docB?.filename || "Research_Paper2.docx"
          });
        }
        this.lastScenarioVerifyResult = { result: verifyResult, docTitle: docBName, docB };
        this.showScenarioModal("verify_result", scenarioKey, {
          verifyResult,
          docTitle: docBName,
          docAName,
          docBName
        });

      } else {
        // ─── Scenarios 1, 2, 4: Plagiarism & Similarity Comparison ───
        this.showToast(`Comparing Original (${docAName}) vs Suspect (${docBName})...`, "info");

        let compareResult;
        if (docA && docB && docA.id && docB.id) {
          compareResult = await api.compareDocuments({
            docAId: docA.id,
            docBId: docB.id,
            docAName: docAName,
            docBName: docBName,
            jaccardNgram: 2,
            editMode: "word",
            rkWindow: 4
          });
        } else {
          compareResult = await api.compareDocuments({
            customTextA: this.SCENARIO_DATA.smart_campus.docA.text,
            customTextB: this.SCENARIO_DATA.smart_campus.docB.text,
            docAName: docAName,
            docBName: docBName,
            jaccardNgram: 2,
            editMode: "word",
            rkWindow: 4
          });
        }

        this.lastScenarioCompareResult = {
          result: compareResult,
          docAName,
          docBName,
          scenarioKey,
          docA,
          docB
        };

        this.showScenarioModal("compare_result", scenarioKey, {
          compareResult,
          docAName,
          docBName,
          scenarioKey
        });
      }

    } catch (err) {
      console.error("Scenario error:", err);
      this.showScenarioModal("error", scenarioKey, { message: err.message });
    } finally {
      if (card) {
        card.style.opacity = "";
        card.style.transform = "";
      }
    }
  },

  showScenarioModal(state, scenarioKey, data = {}) {
    // Remove existing modal if any
    const existing = document.getElementById("scenario-result-modal");
    if (existing) existing.remove();

    if (state === "loading") {
      const scenarioLabels = {
        smart_campus: `Plagiarism & Diff Test: ${data.docAName || 'Research_Paper_01'} vs ${data.docBName || 'Research_Paper_02'}`,
        duplicate: `Cryptographic SHA-256 Identity Check: ${data.docAName || 'Research_Paper_01'} vs ${data.docBName || 'Research_Paper_02'}`,
        certificate: `Suspect Document Authenticity Audit: ${data.docBName || 'Research_Paper_02'}`,
        distinct: `Lexical Diversity & Originality Verification: ${data.docAName || 'Research_Paper_01'} vs ${data.docBName || 'Research_Paper_02'}`
      };
      const modal = document.createElement("div");
      modal.id = "scenario-result-modal";
      modal.className = "scenario-modal-overlay";
      modal.innerHTML = `
        <div class="scenario-modal-box">
          <div class="scenario-modal-header">
            <div class="scenario-spinner"></div>
            <h2 class="scenario-modal-title">Running Live DAA Analysis</h2>
            <p class="scenario-modal-sub">${scenarioLabels[scenarioKey] || ""}</p>
          </div>
          <div class="scenario-steps">
            <div class="scenario-step active">⚡ Loading documents: ${data.docAName || 'Research_Paper_01'} vs ${data.docBName || 'Research_Paper_02'}...</div>
            <div class="scenario-step">🔐 Computing SHA-256 cryptographic digests in O(N)...</div>
            <div class="scenario-step">🔍 Executing KMP pattern matching (O(N+M))...</div>
            <div class="scenario-step">🪟 Sliding Rabin-Karp rolling hash windows...</div>
            <div class="scenario-step">📊 Calculating Edit Distance dynamic programming matrix...</div>
            <div class="scenario-step">🔗 Computing Jaccard n-gram similarity set overlap...</div>
          </div>
        </div>
      `;
      document.body.appendChild(modal);

      // Animate steps
      let step = 0;
      const steps = modal.querySelectorAll(".scenario-step");
      const interval = setInterval(() => {
        if (step < steps.length) {
          if (step > 0) steps[step - 1].classList.remove("active");
          steps[step].classList.add("active", "done");
          step++;
        } else {
          clearInterval(interval);
        }
      }, 500);
      modal._stepInterval = interval;
      return;
    }

    if (state === "error") {
      const modal = document.createElement("div");
      modal.id = "scenario-result-modal";
      modal.className = "scenario-modal-overlay";
      modal.innerHTML = `
        <div class="scenario-modal-box">
          <div style="text-align:center; padding:2rem;">
            <div style="font-size:3rem; margin-bottom:1rem;">❌</div>
            <h2 style="color:var(--rose); margin-bottom:0.5rem;">Analysis Failed</h2>
            <p style="color:var(--text-muted);">${data.message || "An unexpected error occurred."}</p>
            <button class="btn btn-primary" onclick="document.getElementById('scenario-result-modal').remove()" style="margin-top:1.5rem;">Close</button>
          </div>
        </div>
      `;
      document.body.appendChild(modal);
      return;
    }

    // ─── COMPARISON RESULT MODAL ───
    if (state === "compare_result") {
      const r = data.compareResult;
      const score = r.composite_similarity_percentage;
      const isDup = r.is_exact_duplicate;
      const docAName = data.docAName || r.doc_a_name || "Research_Paper_01";
      const docBName = data.docBName || r.doc_b_name || "Research_Paper_02";

      let verdict = "", verdictColor = "", verdictIcon = "", verdictDetail = "";
      if (isDup) {
        verdict = "EXACT DUPLICATE DETECTED";
        verdictColor = "#f43f5e";
        verdictIcon = "🔴";
        verdictDetail = `SHA-256 hashes are identical. Both documents are byte-for-byte the same. Detected instantaneously via cryptographic hashing O(N).`;
      } else if (score >= 75) {
        verdict = "PLAGIARISM DETECTED";
        verdictColor = "#f43f5e";
        verdictIcon = "🔴";
        verdictDetail = `${score}% composite similarity. Systematic word substitutions detected by Edit Distance DP. Sentence structure preserved.`;
      } else if (score >= 35) {
        verdict = "PARAPHRASING DETECTED";
        verdictColor = "#f59e0b";
        verdictIcon = "🟡";
        verdictDetail = `${score}% similarity between ${docAName} and ${docBName}. KMP and Rabin-Karp found matching phrases, and Edit Distance DP mapped word substitutions.`;
      } else {
        verdict = "ORIGINAL WORK — NO PLAGIARISM";
        verdictColor = "#10b981";
        verdictIcon = "🟢";
        verdictDetail = `Only ${score}% overlap detected. Documents are thematically independent with different authorial structures.`;
      }

      const kmp = r.algorithm_metrics?.kmp_sample_searches || [];
      const rk = r.algorithm_metrics?.rabin_karp || {};
      const ed = r.algorithm_metrics?.edit_distance_dp || {};
      const jac = r.algorithm_metrics?.jaccard_ngram || {};
      const ops = ed.operations || {};
      const subs = r.sentence_matches?.filter(s => s.match_type === "MODIFIED_TEXT" || s.match_type === "EXACT_MATCH").slice(0, 3) || [];

      // Scenario-specific banner callouts
      let scenarioSpecificBanner = "";
      if (scenarioKey === "duplicate") {
        scenarioSpecificBanner = `
          <div style="background: ${isDup ? '#fff1f2' : '#f0fdf4'}; border: 1px solid ${isDup ? '#fecdd3' : '#bbf7d0'}; border-radius: 14px; padding: 1.15rem; margin-bottom: 1.5rem;">
            <div style="display:flex; align-items:center; gap:0.5rem; font-size:0.85rem; font-weight:800; color:${isDup ? '#e11d48' : '#16a34a'}; text-transform:uppercase; letter-spacing:0.04em; margin-bottom:0.5rem;">
              <span>⚡</span> Cryptographic SHA-256 Identity Check — O(N) Linear Time Comparison
            </div>
            <div style="font-size:0.8rem; color:#475569; font-family:var(--font-mono); line-height:1.6; word-break:break-all; background:#ffffff; padding:0.65rem 0.85rem; border-radius:8px; border:1px solid #e2e8f0;">
              <div><strong>Original (${docAName}) Hash:</strong> ${r.hashes?.doc_a?.normalized_sha256 || "—"}</div>
              <div><strong>Suspect (${docBName}) Hash:</strong> ${r.hashes?.doc_b?.normalized_sha256 || "—"}</div>
            </div>
            <p style="font-size:0.82rem; color:#475569; margin-top:0.5rem; line-height:1.5;">
              ${isDup 
                ? "✓ 100% Exact Duplicate: Hashes match byte-for-byte in O(N) linear time." 
                : `✓ Hashes differ: Suspect is NOT an exact byte-for-byte re-upload. DocuTrace's O(N) hashing confirmed different digests in < 1 ms, while deep DAA Edit Distance & KMP analysis revealed ${score}% paraphrased overlap.`}
            </p>
          </div>
        `;
      } else if (scenarioKey === "distinct") {
        scenarioSpecificBanner = `
          <div style="background: #f0fdf4; border: 1px solid #bbf7d0; border-radius: 14px; padding: 1.15rem; margin-bottom: 1.5rem;">
            <div style="display:flex; align-items:center; gap:0.5rem; font-size:0.85rem; font-weight:800; color:#16a34a; text-transform:uppercase; letter-spacing:0.04em; margin-bottom:0.5rem;">
              <span>🌱</span> Authorial Independence & Lexical Diversity Verification
            </div>
            <p style="font-size:0.82rem; color:#334155; margin-top:0.35rem; line-height:1.5;">
              Suspect document (<strong>${docBName}</strong>) contains <strong>${r.stats?.unique_sentences || 0} unique original sentences</strong> and independent vocabulary. DAA algorithms distinguish original research contributions from plagiarized segments, ensuring zero false-positive accusations.
            </p>
          </div>
        `;
      } else {
        scenarioSpecificBanner = `
          <div style="background: #fffbeb; border: 1px solid #fde68a; border-radius: 14px; padding: 1.15rem; margin-bottom: 1.5rem;">
            <div style="display:flex; align-items:center; gap:0.5rem; font-size:0.85rem; font-weight:800; color:#b45309; text-transform:uppercase; letter-spacing:0.04em; margin-bottom:0.5rem;">
              <span>🔍</span> DAA Paraphrasing & Diff Inspection: ${docAName} vs ${docBName}
            </div>
            <p style="font-size:0.82rem; color:#451a03; margin-top:0.35rem; line-height:1.5;">
              Detected <strong>${r.stats?.exact_matching_sentences || 0} exact matching sentences</strong> and <strong>${r.stats?.modified_sentences || 0} modified/substituted sentences</strong>. Edit Distance DP isolated exact word replacements while KMP & Rabin-Karp matched sentence subsequences.
            </p>
          </div>
        `;
      }

      const modal = document.createElement("div");
      modal.id = "scenario-result-modal";
      modal.className = "scenario-modal-overlay";
      modal.innerHTML = `
        <div class="scenario-modal-box scenario-result-box">
          <div class="scenario-result-header">
            <span style="font-size:2.5rem;">${verdictIcon}</span>
            <div>
              <h2 class="scenario-result-verdict" style="color:${verdictColor};">${verdict}</h2>
              <p class="scenario-result-sub">${verdictDetail}</p>
            </div>
          </div>

          <!-- Document Comparison Pairing Banner -->
          <div class="scenario-pairing-banner">
            <div class="pairing-card original-card">
              <div class="pairing-badge-label">
                <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path><polyline points="14 2 14 8 20 8"></polyline></svg>
                Original / Reference Document (Doc A)
              </div>
              <div class="pairing-title">${docAName}</div>
            </div>
            <div class="pairing-vs-circle">VS</div>
            <div class="pairing-card suspect-card">
              <div class="pairing-badge-label">
                <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"></path></svg>
                Suspect / Submitted Document (Doc B)
              </div>
              <div class="pairing-title">${docBName}</div>
            </div>
          </div>

          ${scenarioSpecificBanner}

          <div class="scenario-algo-grid">
            <div class="scenario-algo-card">
              <div class="algo-card-label">🔍 KMP Pattern Match</div>
              <div class="algo-card-value">${kmp.length} phrases checked</div>
              <div class="algo-card-sub">O(N+M) linear time</div>
            </div>
            <div class="scenario-algo-card">
              <div class="algo-card-label">🪟 Rabin-Karp Hash</div>
              <div class="algo-card-value">${rk.total_matches_found || 0} passage matches</div>
              <div class="algo-card-sub">${((rk.passage_similarity_ratio || 0) * 100).toFixed(1)}% word coverage</div>
            </div>
            <div class="scenario-algo-card">
              <div class="algo-card-label">📊 Edit Distance DP</div>
              <div class="algo-card-value">${ops.substitutions || 0} word substitutions</div>
              <div class="algo-card-sub">${ed.similarity_percentage || 0}% DP match</div>
            </div>
            <div class="scenario-algo-card">
              <div class="algo-card-label">🔗 Jaccard N-gram</div>
              <div class="algo-card-value">${jac.cardinality_intersection || 0} / ${jac.cardinality_union || 0} shared</div>
              <div class="algo-card-sub">${jac.similarity_percentage || 0}% set overlap</div>
            </div>
          </div>

          <div class="scenario-score-row">
            <div class="scenario-score-circle" style="--score-color:${verdictColor};">
              <span class="score-big">${score}%</span>
              <span class="score-label">Composite Similarity</span>
            </div>
            <div class="scenario-stats-list">
              <div class="stat-row"><span>✅ Exact matching sentences</span><strong>${r.stats?.exact_matching_sentences || 0}</strong></div>
              <div class="stat-row"><span>🔄 Modified / paraphrased</span><strong>${r.stats?.modified_sentences || 0}</strong></div>
              <div class="stat-row"><span>🆕 Unique original sentences</span><strong>${r.stats?.unique_sentences || 0}</strong></div>
              <div class="stat-row"><span>⚡ Execution time</span><strong>${r.execution_time_ms} ms</strong></div>
            </div>
          </div>

          ${subs.length > 0 ? `
          <div class="scenario-matches-section">
            <div class="matches-section-title">📝 Top Matching Sentence Pairs Found by Algorithm</div>
            ${subs.map(s => `
              <div class="scenario-match-pair">
                <div class="match-pair-badge ${s.match_type === 'EXACT_MATCH' ? 'badge-rose' : 'badge-amber'}">${s.match_type === 'EXACT_MATCH' ? '🔴 Exact Copy' : `🟡 Paraphrased (${s.similarity_percentage}%)`}</div>
                <div class="match-columns">
                  <div class="match-col">
                    <span class="match-col-label" style="color:var(--primary); font-weight:800;">Original / Reference (${docAName})</span>
                    <p>${s.matched_doc_a_sentence || "—"}</p>
                  </div>
                  <div class="match-col">
                    <span class="match-col-label" style="color:#e11d48; font-weight:800;">Suspect / Submitted (${docBName})</span>
                    <p>${s.doc_b_sentence || "—"}</p>
                  </div>
                </div>
                ${(s.diff_highlights || []).filter(h => h.type === "substitution").length > 0 ? `
                <div class="match-substitutions">
                  <span>Word substitutions: </span>
                  ${(s.diff_highlights || []).filter(h => h.type === "substitution").map(h => `<span class="sub-chip"><span style="color:#f87171">${h.from_doc_a}</span> → <span style="color:#fbbf24">${h.to_doc_b}</span></span>`).join("")}
                </div>` : ""}
              </div>
            `).join("")}
          </div>` : ""}

          <div class="scenario-modal-actions">
            <button class="btn btn-secondary" onclick="document.getElementById('scenario-result-modal').remove()">Close</button>
            <button class="btn btn-primary" onclick="app.goToFullAnalysis()">View Full Analysis →</button>
          </div>
        </div>
      `;
      document.body.appendChild(modal);
      modal.addEventListener("click", (e) => { if (e.target === modal) modal.remove(); });
      return;
    }

    // ─── VERIFICATION RESULT MODAL ───
    if (state === "verify_result") {
      const vr = data.verifyResult;
      const score = vr.trust_score;
      const docTitle = data.docTitle || data.docBName || "Research_Paper_02";
      let scoreColor = score >= 85 ? "#10b981" : score >= 65 ? "#f59e0b" : "#f43f5e";
      let riskLabel = vr.risk_level.replace(/_/g, " ");

      const modal = document.createElement("div");
      modal.id = "scenario-result-modal";
      modal.className = "scenario-modal-overlay";
      modal.innerHTML = `
        <div class="scenario-modal-box scenario-result-box">
          <div class="scenario-result-header">
            <span style="font-size:2.5rem;">${score >= 85 ? "✅" : score >= 65 ? "⚠️" : "🚨"}</span>
            <div>
              <h2 class="scenario-result-verdict" style="color:${scoreColor};">${riskLabel}</h2>
              <p class="scenario-result-sub">Multi-vector authenticity audit completed. Trust Score: ${score}/100</p>
            </div>
          </div>

          <!-- Document Under Audit Banner -->
          <div class="scenario-pairing-banner">
            <div class="pairing-card suspect-card" style="width: 100%;">
              <div class="pairing-badge-label">
                <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"></path></svg>
                Suspect / Submitted Document Under Authenticity Audit
              </div>
              <div class="pairing-title">${docTitle}</div>
              <div style="font-size:0.75rem; color:var(--text-muted); margin-top:0.35rem;">
                Target: Audited for Cyrillic/Greek homoglyphs, zero-width spaces, digital signature presence, and metadata timestamp integrity
              </div>
            </div>
          </div>

          <div class="scenario-algo-grid">
            <div class="scenario-algo-card ${vr.anomaly_counts?.homoglyphs > 0 ? 'algo-card-danger' : ''}">
              <div class="algo-card-label">🔤 Homoglyph Scanner</div>
              <div class="algo-card-value">${vr.anomaly_counts?.homoglyphs || 0} Cyrillic/Greek chars</div>
              <div class="algo-card-sub">Linear O(N) character scan</div>
            </div>
            <div class="scenario-algo-card ${vr.anomaly_counts?.zero_width > 0 ? 'algo-card-danger' : ''}">
              <div class="algo-card-label">👁 Zero-Width Detector</div>
              <div class="algo-card-value">${vr.anomaly_counts?.zero_width || 0} invisible chars</div>
              <div class="algo-card-sub">Hash evasion detection</div>
            </div>
            <div class="scenario-algo-card ${vr.has_digital_signature ? '' : 'algo-card-warn'}">
              <div class="algo-card-label">🔏 Digital Signature</div>
              <div class="algo-card-value">${vr.has_digital_signature ? "✓ Present" : "✗ Missing"}</div>
              <div class="algo-card-sub">PKCS#7 ByteRange scan</div>
            </div>
            <div class="scenario-algo-card">
              <div class="algo-card-label">📅 Timestamp Integrity</div>
              <div class="algo-card-value">${(vr.findings || []).some(f => f.code === "TIMESTAMP_PARADOX") ? "⚠ Backdated" : "✓ Consistent"}</div>
              <div class="algo-card-sub">Metadata cross-validation</div>
            </div>
          </div>

          <div class="scenario-score-row">
            <div class="scenario-score-circle" style="--score-color:${scoreColor};">
              <span class="score-big">${score}</span>
              <span class="score-label">Trust Score</span>
            </div>
            <div class="scenario-stats-list">
              ${(vr.findings || []).map(f => `
                <div class="stat-row finding-row">
                  <span class="finding-severity severity-${f.severity?.toLowerCase()}">${f.severity}</span>
                  <span>${f.title}</span>
                </div>
              `).join("") || `<div class="stat-row"><span>✅ No anomalies detected — document verified genuine</span></div>`}
            </div>
          </div>

          <div class="scenario-modal-actions">
            <button class="btn btn-secondary" onclick="document.getElementById('scenario-result-modal').remove()">Close</button>
            <button class="btn btn-primary" onclick="app.goToFullVerify()">View Full Audit →</button>
          </div>
        </div>
      `;
      document.body.appendChild(modal);
      modal.addEventListener("click", (e) => { if (e.target === modal) modal.remove(); });
    }
  },

  goToFullAnalysis() {
    document.getElementById("scenario-result-modal")?.remove();
    this.switchTab("compare");
    if (this.lastScenarioCompareResult) {
      const { docA, docB } = this.getScenarioDocs();
      const selectA = document.getElementById("select-doc-a");
      const selectB = document.getElementById("select-doc-b");
      if (docA && selectA) selectA.value = docA.id;
      if (docB && selectB) selectB.value = docB.id;
      this.renderComparisonResults(this.lastScenarioCompareResult.result);
    }
    setTimeout(() => {
      document.getElementById("compare-results-container")?.scrollIntoView({ behavior: "smooth" });
    }, 150);
  },

  goToFullVerify() {
    document.getElementById("scenario-result-modal")?.remove();
    this.switchTab("verify");
    if (this.lastScenarioVerifyResult) {
      const { docB } = this.getScenarioDocs();
      const selectVerify = document.getElementById("select-verify-doc");
      if (docB && selectVerify) selectVerify.value = docB.id;
      this.renderVerificationResults(this.lastScenarioVerifyResult.result);
    }
    setTimeout(() => {
      document.getElementById("verify-results-container")?.scrollIntoView({ behavior: "smooth" });
    }, 150);
  },

  async executeComparison() {
    const docAId = document.getElementById("select-doc-a").value;
    const docBId = document.getElementById("select-doc-b").value;
    const jaccardNgram = document.getElementById("param-jaccard-ngram").value;
    const editMode = document.getElementById("param-edit-mode").value;
    const rkWindow = document.getElementById("param-rk-window").value;

    if (!docAId || !docBId) {
      this.showToast("Please select two documents to compare.", "error");
      return;
    }

    try {
      this.showToast("Analyzing document similarity and text structure...", "info");
      const result = await api.compareDocuments({
        docAId,
        docBId,
        jaccardNgram,
        editMode,
        rkWindow
      });

      this.renderComparisonResults(result);
      this.showToast(`Comparison completed in ${result.execution_time_ms} ms!`, "success");
    } catch (err) {
      console.error("Comparison error:", err);
      this.showToast(err.message, "error");
    }
  },

  renderComparisonResults(data) {
    this.lastComparisonResult = data;
    const container = document.getElementById("compare-results-container");
    container.style.display = "block";

    // 1. Exact Duplicate Banner
    const dupBanner = document.getElementById("banner-duplicate-status");
    if (data.is_exact_duplicate) {
      dupBanner.style.display = "flex";
      document.getElementById("dup-banner-title").textContent = `Exact Duplicate Document Detected (${data.duplicate_type})!`;
      document.getElementById("dup-banner-desc").textContent = 
        `Both documents produce identical SHA-256 hashes (${data.hashes.doc_a.normalized_sha256.substring(0, 16)}...). No modifications found.`;
    } else {
      dupBanner.style.display = "none";
    }

    // 2. Score Hero Card
    const scoreVal = data.composite_similarity_percentage;
    document.getElementById("display-composite-score").textContent = `${scoreVal}%`;
    
    // Animate circular ring (circumference is 2 * PI * 52 ~ 326.7)
    const progressRing = document.getElementById("score-progress-ring");
    const circumference = 326.7;
    const offset = circumference - (scoreVal / 100) * circumference;
    progressRing.style.strokeDashoffset = offset;

    // Colorize ring based on similarity
    let ringColor = "var(--emerald)";
    let badgeClass = "badge-emerald";
    let narrativeTitle = "Low Plagiarism Overlap";
    let narrativeBody = "The documents are largely distinct and exhibit high originality with minimal textual overlap.";

    if (scoreVal >= 80) {
      ringColor = "var(--rose)";
      badgeClass = "badge-rose";
      narrativeTitle = "Severe Plagiarism / Copied Assignment Detected";
      narrativeBody = "Substantial portions of sentences, phrasing, and structure match the original reference document. Words appear systematically replaced with synonyms.";
    } else if (scoreVal >= 45) {
      ringColor = "var(--amber)";
      badgeClass = "badge-amber";
      narrativeTitle = "Moderate Similarity & Paraphrasing Detected";
      narrativeBody = "Multiple matching word sequences and paraphrased sentences were detected via Dynamic Programming and Rolling Hashes.";
    } else if (scoreVal >= 20) {
      ringColor = "var(--cyan)";
      badgeClass = "badge-cyan";
      narrativeTitle = "Slight Lexical Overlap";
      narrativeBody = "Shared technical keywords or common introductory terms, but original authorial sentence construction.";
    }

    progressRing.style.stroke = ringColor;
    const badgeElem = document.getElementById("display-classification-badge");
    badgeElem.className = `classification-badge ${badgeClass}`;
    badgeElem.textContent = data.classification.replace(/_/g, " ");
    document.getElementById("display-narrative-title").textContent = narrativeTitle;
    document.getElementById("display-narrative-text").textContent = narrativeBody;

    // Stats Chips
    document.getElementById("chip-exact-sentences").textContent = data.stats.exact_matching_sentences;
    document.getElementById("chip-modified-sentences").textContent = data.stats.modified_sentences;
    document.getElementById("chip-unique-sentences").textContent = data.stats.unique_sentences;
    document.getElementById("chip-execution-time").textContent = `${data.execution_time_ms} ms`;

    // 3. Algorithm Breakdown Cards
    const kmpSearches = data.algorithm_metrics.kmp_sample_searches || [];
    const totalKmpComps = kmpSearches.reduce((acc, curr) => acc + (curr.comparisons || 0), 0);
    document.getElementById("kmp-phrases-count").textContent = `${kmpSearches.length} Key Phrases Checked`;
    document.getElementById("kmp-comparisons-count").textContent = `${totalKmpComps} comparisons (O(N+M))`;

    const rk = data.algorithm_metrics.rabin_karp || {};
    document.getElementById("rk-passages-count").textContent = `${rk.total_matches_found || 0} Passage Matches`;
    document.getElementById("rk-coverage-ratio").textContent = `${((rk.passage_similarity_ratio || 0) * 100).toFixed(1)}% Word Overlap`;

    const ed = data.algorithm_metrics.edit_distance_dp || {};
    const ops = ed.operations || {};
    document.getElementById("ed-operations-count").textContent = 
      `${ops.substitutions || 0} subs, ${ops.insertions || 0} ins, ${ops.deletions || 0} dels`;
    document.getElementById("ed-similarity-ratio").textContent = `${ed.similarity_percentage || 0}% DP Match`;

    const jac = data.algorithm_metrics.jaccard_ngram || {};
    document.getElementById("jac-intersection-val").textContent = `${jac.cardinality_intersection || 0} shared / ${jac.cardinality_union || 0} union`;
    document.getElementById("jac-score-val").textContent = `${jac.similarity_percentage || 0}% (${jac.n_gram}-gram)`;

    // Multimodal Framework Updates (Section V, Equation 14 in Paper)
    const mf = data.multimodal_framework || {};
    const comp = mf.components || {};
    const weights = mf.weights || {};

    const stotalElem = document.getElementById("mm-display-stotal");
    if (stotalElem) stotalElem.textContent = `${scoreVal}%`;

    const st = comp.St_textual || {};
    const sp = comp.Sp_passage || {};
    const ss = comp.Ss_structural || {};
    const si = comp.Si_image || {};

    const setBar = (valId, barId, score) => {
      const v = document.getElementById(valId);
      const b = document.getElementById(barId);
      if (v) v.textContent = `${score}%`;
      if (b) b.style.width = `${Math.min(100, score)}%`;
    };

    setBar("mm-st-val", "mm-st-bar", st.percentage || 0);
    setBar("mm-sp-val", "mm-sp-bar", sp.percentage || 0);
    setBar("mm-ss-val", "mm-ss-bar", ss.percentage || 0);
    setBar("mm-si-val", "mm-si-bar", si.percentage || 0);

    const lcsElem = document.getElementById("lcs-length-val");
    if (lcsElem) lcsElem.textContent = `${ss.lcs_length || 0} headings matched`;
    const lcsScoreElem = document.getElementById("lcs-score-val");
    if (lcsScoreElem) lcsScoreElem.textContent = `${ss.percentage || 0}%`;

    const imgCountElem = document.getElementById("img-counts-val");
    if (imgCountElem) imgCountElem.textContent = `${si.doc_a_images || 0} vs ${si.doc_b_images || 0} figures`;
    const imgScoreElem = document.getElementById("img-score-val");
    if (imgScoreElem) imgScoreElem.textContent = `${si.percentage || 0}%`;

    // Populate Structural Headings and Image Gallery in Details Panel
    const structLcs = data.algorithm_metrics?.structural_lcs || {};
    const imgSim = data.algorithm_metrics?.image_similarity || {};
    const mmPanel = document.getElementById("multimodal-details-panel");

    if (mmPanel) {
      mmPanel.style.display = "block";

      // Headings A & B
      const listA = document.getElementById("headings-doc-a-list");
      const listB = document.getElementById("headings-doc-b-list");
      const commonList = document.getElementById("headings-common-lcs-list");
      const lcsSummary = document.getElementById("lcs-match-summary");

      const headingsA = structLcs.headings_a || [];
      const headingsB = structLcs.headings_b || [];
      const lcsSeq = structLcs.lcs_sequence || [];

      if (listA) {
        listA.innerHTML = headingsA.length > 0 
          ? headingsA.map((h, i) => `<div><span style="color:#0284c7; font-weight:600;">${i+1}.</span> ${escapeHtml(h)}</div>`).join("")
          : `<em>No distinct headings detected</em>`;
      }
      if (listB) {
        listB.innerHTML = headingsB.length > 0 
          ? headingsB.map((h, i) => `<div><span style="color:#7c3aed; font-weight:600;">${i+1}.</span> ${escapeHtml(h)}</div>`).join("")
          : `<em>No distinct headings detected</em>`;
      }
      if (commonList) {
        commonList.innerHTML = lcsSeq.length > 0
          ? lcsSeq.map(s => `<span class="badge-emerald" style="padding:0.25rem 0.6rem; font-size:0.8rem; border-radius:6px; font-weight:600;">&bull; ${escapeHtml(s)}</span>`).join(" ")
          : `<em>No common heading subsequence identified</em>`;
      }
      if (lcsSummary) {
        lcsSummary.textContent = `${lcsSeq.length} Common Headings (${structLcs.similarity_percentage || 0}% Structure Match)`;
      }

      // Diagram Gallery
      const diagGallery = document.getElementById("diagram-pairs-gallery");
      const diagTag = document.getElementById("diagrams-summary-tag");
      const matchedPairs = imgSim.matched_pairs || [];

      if (diagTag) {
        diagTag.textContent = `${imgSim.doc_a_image_count || 0} vs ${imgSim.doc_b_image_count || 0} Figures (${matchedPairs.length} Matched)`;
      }

      if (diagGallery) {
        if (matchedPairs.length === 0) {
          diagGallery.innerHTML = `
            <div style="background:var(--bg-surface-2); padding:1rem; border-radius:8px; border:1px solid var(--border-light); font-size:0.83rem; color:var(--text-muted);">
              ${(imgSim.doc_a_image_count || 0) === 0 && (imgSim.doc_b_image_count || 0) === 0
                ? "No embedded diagrams or figures found in Document A or B. Weights were automatically allocated to text and structural analysis."
                : "Diagrams are present but have distinct visual contents with no suspicious reuse."}
            </div>
          `;
        } else {
          diagGallery.innerHTML = matchedPairs.map((p, idx) => `
            <div style="background:var(--bg-surface-2); padding:1rem; border-radius:8px; border:1px solid var(--border-light); display:flex; flex-wrap:wrap; gap:1.25rem; align-items:center;">
              <div style="flex:1; min-width:180px; text-align:center;">
                <div style="font-size:0.75rem; color:#0284c7; font-weight:600; margin-bottom:0.35rem;">Document A (Page ${p.doc_a_page})</div>
                ${p.thumb_a ? `<img src="${p.thumb_a}" style="max-height:140px; max-width:100%; border-radius:6px; border:1px solid var(--border-light);" />` : `<div style="padding:2rem; background:#0002; border-radius:6px;">[Figure ${p.doc_a_image_id}]</div>`}
              </div>
              <div style="text-align:center; min-width:140px;">
                <div style="font-size:1.2rem; font-weight:800; color:${p.similarity_percentage >= 70 ? 'var(--rose)' : 'var(--amber)'};">${p.similarity_percentage}%</div>
                <div style="font-size:0.72rem; color:var(--text-muted); margin-top:0.25rem;">Visual Match</div>
                <div style="font-size:0.7rem; color:var(--text-muted); margin-top:0.35rem;">
                  pHash: ${p.metrics?.phash_similarity ? Math.round(p.metrics.phash_similarity * 100) : '--'}% | SSIM: ${p.metrics?.ssim_score ? Math.round(p.metrics.ssim_score * 100) : '--'}%
                </div>
              </div>
              <div style="flex:1; min-width:180px; text-align:center;">
                <div style="font-size:0.75rem; color:#7c3aed; font-weight:600; margin-bottom:0.35rem;">Document B (Page ${p.doc_b_page})</div>
                ${p.thumb_b ? `<img src="${p.thumb_b}" style="max-height:140px; max-width:100%; border-radius:6px; border:1px solid var(--border-light);" />` : `<div style="padding:2rem; background:#0002; border-radius:6px;">[Figure ${p.doc_b_image_id}]</div>`}
              </div>
            </div>
          `).join("");
        }
      }
    }

    // 4. Dual-Pane Side-by-Side Sentence Alignment Diff
    const alignmentContainer = document.getElementById("sentence-alignment-container");
    const sentenceMatches = data.sentence_matches || [];

    if (sentenceMatches.length === 0) {
      alignmentContainer.innerHTML = `<p style="color:var(--text-muted); text-align:center; padding:1.5rem;">No sentences available for alignment.</p>`;
    } else {
      alignmentContainer.innerHTML = sentenceMatches.map(sm => {
        let badgeType = "pair-unique";
        let badgeLabel = "Unique Content";
        let boxClass = "";

        if (sm.match_type === "EXACT_MATCH") {
          badgeType = "pair-exact";
          badgeLabel = "Exact Duplicate Sentence (100%)";
          boxClass = "highlight-exact";
        } else if (sm.match_type === "MODIFIED_TEXT" || sm.match_type === "PARTIAL_SIMILARITY") {
          badgeType = "pair-modified";
          badgeLabel = `Paraphrased (${sm.similarity_percentage}%)`;
          boxClass = "highlight-modified";
        }

        let diffMutationChips = "";
        if (sm.diff_highlights && sm.diff_highlights.length > 0) {
          const subs = sm.diff_highlights.filter(h => h.type === "substitution");
          if (subs.length > 0) {
            diffMutationChips = `
              <div class="diff-mutations-row">
                <span style="color:var(--amber); font-weight:700;">Word Substitutions Detected:</span>
                ${subs.map(s => `
                  <span class="mutation-chip">
                    <span style="color:#f87171;">${s.from_doc_a}</span> &rarr; <span style="color:#fbbf24;">${s.to_doc_b}</span>
                  </span>
                `).join("")}
              </div>
            `;
          }
        }

        return `
          <div class="sentence-pair-card">
            <div class="sentence-pair-header">
              <span class="pair-badge ${badgeType}">${badgeLabel}</span>
              <span class="pair-similarity">Similarity: ${sm.similarity_percentage}%</span>
            </div>
            <div class="sentence-columns">
              <div class="doc-sentence-box ${boxClass}">
                <span class="sentence-role-tag">${data.doc_a_name} (Reference)</span>
                <div>${sm.matched_doc_a_sentence || '<em style="color:var(--text-muted);">No matching sentence in Doc A</em>'}</div>
              </div>
              <div class="doc-sentence-box ${boxClass}">
                <span class="sentence-role-tag">${data.doc_b_name} (Submitted)</span>
                <div>${sm.doc_b_sentence}</div>
              </div>
            </div>
            ${diffMutationChips}
          </div>
        `;
      }).join("");
    }

    // Render the Sentence-by-Sentence PDF directly in the inspection viewer
    this.renderPdfInspectionPreview(data);

    // Scroll smoothly to results
    container.scrollIntoView({ behavior: "smooth" });
  },

  switchInspectionView(mode) {
    const pdfBtn = document.getElementById("btn-view-pdf");
    const textBtn = document.getElementById("btn-view-text");
    const pdfWrapper = document.getElementById("pdf-viewer-wrapper");
    const textWrapper = document.getElementById("text-view-wrapper");

    if (mode === "pdf") {
      if (pdfBtn) pdfBtn.classList.add("active");
      if (textBtn) textBtn.classList.remove("active");
      if (pdfWrapper) pdfWrapper.style.display = "block";
      if (textWrapper) textWrapper.style.display = "none";
    } else {
      if (textBtn) textBtn.classList.add("active");
      if (pdfBtn) pdfBtn.classList.remove("active");
      if (textWrapper) textWrapper.style.display = "block";
      if (pdfWrapper) pdfWrapper.style.display = "none";
    }
  },

  async fetchInspectionPdfBlob(payload) {
    if (typeof api !== "undefined" && typeof api.exportInspectionPdf === "function") {
      return await api.exportInspectionPdf(payload);
    }
    // Direct robust fallback in case api.js is cached by browser
    const res = await fetch(`${window.location.origin}/api/export-inspection-pdf`, {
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

  async renderPdfInspectionPreview(data) {
    const frame = document.getElementById("pdf-inspection-frame");
    const loading = document.getElementById("pdf-loading-indicator");

    // Make sure PDF view is selected by default
    this.switchInspectionView("pdf");

    if (loading) loading.style.display = "flex";
    if (frame) frame.style.display = "none";

    try {
      const payload = {
        doc_a_name: data.doc_a_name || "Reference Document",
        doc_b_name: data.doc_b_name || "Submitted Document",
        composite_similarity_percentage: data.composite_similarity_percentage || 0,
        classification: data.classification || "ANALYSIS",
        sentence_matches: data.sentence_matches || []
      };

      const blob = await this.fetchInspectionPdfBlob(payload);
      if (this.currentPdfBlobUrl) {
        window.URL.revokeObjectURL(this.currentPdfBlobUrl);
      }
      this.currentPdfBlobUrl = window.URL.createObjectURL(blob);

      if (frame) {
        frame.src = this.currentPdfBlobUrl;
        frame.style.display = "block";
      }
    } catch (err) {
      console.error("Error loading PDF preview:", err);
      if (frame) {
        frame.style.display = "none";
      }
      this.showToast("Could not load inline PDF preview. Please use Download PDF.", "error");
    } finally {
      if (loading) loading.style.display = "none";
    }
  },

  async exportInspectionToPdf() {
    if (!this.lastComparisonResult || !this.lastComparisonResult.sentence_matches) {
      this.showToast("Please run a comparison first before exporting.", "error");
      return;
    }

    const exportBtn = document.getElementById("btn-export-pdf");
    const originalContent = exportBtn ? exportBtn.innerHTML : "";
    if (exportBtn) {
      exportBtn.disabled = true;
      exportBtn.innerHTML = `
        <svg style="animation: spin 1s linear infinite; width:16px; height:16px;" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <circle cx="12" cy="12" r="10" stroke-opacity="0.25"></circle>
          <path d="M4 12a8 8 0 0 1 8-8"></path>
        </svg>
        <span>Generating PDF...</span>
      `;
    }

    try {
      const cleanName = ((this.lastComparisonResult.doc_b_name || "Inspection").replace(/[^a-zA-Z0-9_\-]/g, "_"));
      let blobUrl = this.currentPdfBlobUrl;
      let needRevoke = false;

      if (!blobUrl) {
        this.showToast("Generating Sentence-by-Sentence Plagiarism & Substitution Inspection PDF...", "info");
        const payload = {
          doc_a_name: this.lastComparisonResult.doc_a_name || "Reference Document",
          doc_b_name: this.lastComparisonResult.doc_b_name || "Submitted Document",
          composite_similarity_percentage: this.lastComparisonResult.composite_similarity_percentage || 0,
          classification: this.lastComparisonResult.classification || "ANALYSIS",
          sentence_matches: this.lastComparisonResult.sentence_matches || []
        };
        const blob = await this.fetchInspectionPdfBlob(payload);
        blobUrl = window.URL.createObjectURL(blob);
        needRevoke = true;
      }

      const link = document.createElement("a");
      link.href = blobUrl;
      link.download = `DocuTrace_Plagiarism_Report_${cleanName}.pdf`;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      if (needRevoke) window.URL.revokeObjectURL(blobUrl);

      this.showToast("PDF Inspection Report successfully downloaded!", "success");
    } catch (err) {
      console.error("PDF export error:", err);
      this.showToast(err.message || "Failed to download PDF report", "error");
    } finally {
      if (exportBtn) {
        exportBtn.disabled = false;
        exportBtn.innerHTML = originalContent;
      }
    }
  },

  async executeVerification() {
    const docId = document.getElementById("select-verify-doc").value;
    if (!docId) {
      this.showToast("Please select a document to verify.", "error");
      return;
    }

    try {
      this.showToast("Auditing document metadata, digital seals, and homoglyphs...", "info");
      const res = await api.verifyDocument({ docId });
      this.renderVerificationResults(res);
      this.showToast("Authenticity verification audit complete!", "success");
    } catch (err) {
      console.error("Verification error:", err);
      this.showToast(err.message, "error");
    }
  },

  renderVerificationResults(data) {
    const container = document.getElementById("verify-results-container");
    container.style.display = "block";

    const trustScore = data.trust_score !== undefined ? data.trust_score : 100;
    const isPass = trustScore >= 85;
    const isWarn = trustScore >= 50 && trustScore < 85;
    const isFail = trustScore < 50;

    const banner = document.getElementById("auth-exec-banner");
    const pill = document.getElementById("auth-status-pill");
    const scoreBadge = document.getElementById("display-trust-score-badge");
    const trustBadge = document.getElementById("display-trust-badge");
    const docTitleEl = document.getElementById("auth-verified-doc-title");
    const summaryEl = document.getElementById("display-trust-summary");
    const quickVerdict = document.getElementById("auth-quick-verdict");
    const quickAnomalies = document.getElementById("auth-quick-anomalies");

    if (banner) {
      banner.className = `auth-executive-banner ${isFail ? 'status-high-risk' : isWarn ? 'status-suspicious' : ''}`;
    }
    if (pill) {
      pill.className = `auth-score-pill ${isFail ? 'pill-rose' : isWarn ? 'pill-amber' : ''}`;
    }
    if (scoreBadge) scoreBadge.textContent = `${trustScore}% TRUST SCORE`;
    if (trustBadge) trustBadge.textContent = (data.risk_level || "VERIFIED").replace(/_/g, " ");
    if (docTitleEl) docTitleEl.textContent = data.doc_title || data.filename || "Research_Paper_02";

    let summaryText = "Document exhibits high integrity with verified digital metadata, clean character encodings, and no evasion artifacts.";
    let verdictText = "PASS";
    let verdictColor = "var(--emerald)";

    if (isFail) {
      summaryText = "HIGH RISK OF TAMPERING DETECTED. Document exhibits character evasion techniques, Cyrillic lookalikes, or impossible timestamp modifications.";
      verdictText = "FLAGGED";
      verdictColor = "var(--rose)";
    } else if (isWarn) {
      summaryText = "SUSPICIOUS ATTRIBUTES FOUND. Potential anomalies in creation tools, missing digital seals, or altered passages warrant manual inspection.";
      verdictText = "REVIEW";
      verdictColor = "var(--amber)";
    }

    if (summaryEl) summaryEl.textContent = summaryText;
    if (quickVerdict) {
      quickVerdict.textContent = verdictText;
      quickVerdict.style.color = verdictColor;
    }

    const anomalyCount = (data.anomaly_counts?.homoglyphs || 0) + (data.anomaly_counts?.zero_width || 0);
    if (quickAnomalies) {
      const totalFlags = (data.findings || []).filter(f => f.severity === 'HIGH' || f.severity === 'MEDIUM').length;
      quickAnomalies.textContent = totalFlags === 0 ? "0 Flags" : `${totalFlags} Flag${totalFlags > 1 ? 's' : ''}`;
      quickAnomalies.style.color = totalFlags === 0 ? "var(--emerald)" : isFail ? "var(--rose)" : "var(--amber)";
    }

    // 4 Clean Security Vectors Cards (No Big Symbols)
    const vectorsContainer = document.getElementById("auth-vectors-container");
    if (vectorsContainer) {
      const hasSig = data.has_digital_signature;
      const homoglyphs = data.anomaly_counts?.homoglyphs || 0;
      const zeroWidth = data.anomaly_counts?.zero_width || 0;
      const hasDateParadox = (data.findings || []).some(f => f.code === "TIMESTAMP_PARADOX");
      const origMatch = data.original_match;

      vectorsContainer.innerHTML = `
        <div class="auth-vector-card">
          <div class="auth-vector-card-inner">
            <div class="auth-icon-box ${hasSig ? 'icon-indigo' : 'icon-amber'}">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="11" width="18" height="11" rx="2" ry="2"></rect><path d="M7 11V7a5 5 0 0 1 10 0v4"></path></svg>
            </div>
            <div class="auth-vector-info">
              <div class="auth-vector-top">
                <span class="auth-vector-name">Digital Signature</span>
                <span class="auth-vector-badge ${hasSig ? 'badge-pass' : 'badge-warn'}">${hasSig ? 'SEALED' : 'UNSEALED'}</span>
              </div>
              <div class="auth-vector-val">${hasSig ? '✓ Cryptographic Seal Present' : '— Not Embedded'}</div>
              <div class="auth-vector-sub">PKCS#7 ByteRange / DocuTrace QR seal inspection</div>
            </div>
          </div>
        </div>

        <div class="auth-vector-card">
          <div class="auth-vector-card-inner">
            <div class="auth-icon-box ${homoglyphs === 0 ? 'icon-emerald' : 'icon-rose'}">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="4 7 4 4 20 4 20 7"></polyline><line x1="9" y1="20" x2="15" y2="20"></line><line x1="12" y1="4" x2="12" y2="20"></line></svg>
            </div>
            <div class="auth-vector-info">
              <div class="auth-vector-top">
                <span class="auth-vector-name">Homoglyph Scanner</span>
                <span class="auth-vector-badge ${homoglyphs === 0 ? 'badge-pass' : 'badge-fail'}">${homoglyphs === 0 ? 'CLEAN' : 'FLAGGED'}</span>
              </div>
              <div class="auth-vector-val">${homoglyphs === 0 ? '0 Spoofs Detected' : `${homoglyphs} Cyrillic/Greek Chars`}</div>
              <div class="auth-vector-sub">Cyrillic/Greek lookalike character spoof screening</div>
            </div>
          </div>
        </div>

        <div class="auth-vector-card">
          <div class="auth-vector-card-inner">
            <div class="auth-icon-box ${zeroWidth === 0 ? 'icon-cyan' : 'icon-rose'}">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"></path><circle cx="12" cy="12" r="3"></circle></svg>
            </div>
            <div class="auth-vector-info">
              <div class="auth-vector-top">
                <span class="auth-vector-name">Hidden Characters</span>
                <span class="auth-vector-badge ${zeroWidth === 0 ? 'badge-pass' : 'badge-fail'}">${zeroWidth === 0 ? 'CLEAN' : 'FLAGGED'}</span>
              </div>
              <div class="auth-vector-val">${zeroWidth === 0 ? '0 Zero-Width Chars' : `${zeroWidth} Invisible Chars`}</div>
              <div class="auth-vector-sub">Steganographic hash evasion &amp; plagiarism bypass detection</div>
            </div>
          </div>
        </div>

        <div class="auth-vector-card">
          <div class="auth-vector-card-inner">
            <div class="auth-icon-box ${!hasDateParadox ? 'icon-emerald' : 'icon-rose'}">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="18" rx="2" ry="2"></rect><line x1="16" y1="2" x2="16" y2="6"></line><line x1="8" y1="2" x2="8" y2="6"></line><line x1="3" y1="10" x2="21" y2="10"></line><polyline points="9 16 11 18 15 14"></polyline></svg>
            </div>
            <div class="auth-vector-info">
              <div class="auth-vector-top">
                <span class="auth-vector-name">Timestamp Integrity</span>
                <span class="auth-vector-badge ${!hasDateParadox ? 'badge-pass' : 'badge-fail'}">${!hasDateParadox ? 'VALID' : 'PARADOX'}</span>
              </div>
              <div class="auth-vector-val">${!hasDateParadox ? '✓ Chronologically Valid' : '⚠ Backdated Metadata'}</div>
              <div class="auth-vector-sub">Creation vs modification date chronology check</div>
            </div>
          </div>
        </div>

        ${origMatch ? `
        <div class="auth-vector-card" style="grid-column: 1 / -1;">
          <div class="auth-vector-card-inner">
            <div class="auth-icon-box ${origMatch.found ? (origMatch.similarity >= 0.85 ? 'icon-rose' : origMatch.similarity >= 0.5 ? 'icon-amber' : 'icon-emerald') : 'icon-cyan'}">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/></svg>
            </div>
            <div class="auth-vector-info" style="flex:1;">
              <div class="auth-vector-top">
                <span class="auth-vector-name">Original Document Match</span>
                <span class="auth-vector-badge ${origMatch.found ? (origMatch.similarity >= 0.85 ? 'badge-fail' : origMatch.similarity >= 0.5 ? 'badge-warn' : 'badge-pass') : 'badge-pass'}">
                  ${origMatch.found ? (origMatch.similarity * 100).toFixed(1) + '% OVERLAP' : 'NO MATCH'}
                </span>
              </div>
              <div class="auth-vector-val">
                ${origMatch.found
                  ? `Best match: <strong>${escapeHtml(origMatch.filename || origMatch.title || 'Original')}</strong> — ${(origMatch.similarity * 100).toFixed(1)}% word-level Jaccard similarity`
                  : 'No matching original reference found in corpus'}
              </div>
              <div class="auth-vector-sub">Word-level Jaccard similarity vs corpus original references (Paper Section III-B)</div>
            </div>
          </div>
        </div>` : ''}
      `;
    }

    // Metadata Provenance Table
    const metaTable = document.getElementById("metadata-property-table");
    const m = data.metadata_inspected || {};
    if (metaTable) {
      metaTable.innerHTML = `
        <div class="meta-prop-row">
          <span class="meta-prop-key">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path><polyline points="14 2 14 8 20 8"></polyline></svg>
            Target Document:
          </span>
          <span class="meta-prop-val">${data.doc_title || data.filename}</span>
        </div>
        <div class="meta-prop-row">
          <span class="meta-prop-key">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M13 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z"></path><polyline points="13 2 13 9 20 9"></polyline></svg>
            Original Filename:
          </span>
          <span class="meta-prop-val">${data.filename}</span>
        </div>
        <div class="meta-prop-row">
          <span class="meta-prop-key">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"></path><circle cx="12" cy="7" r="4"></circle></svg>
            Claimed Author:
          </span>
          <span class="meta-prop-val">${m.author || 'None'}</span>
        </div>
        <div class="meta-prop-row">
          <span class="meta-prop-key">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="3" width="20" height="14" rx="2" ry="2"></rect><line x1="8" y1="21" x2="16" y2="21"></line><line x1="12" y1="17" x2="12" y2="21"></line></svg>
            Authoring Software:
          </span>
          <span class="meta-prop-val">${m.creator || m.producer || 'Standard Processing Tool'}</span>
        </div>
        <div class="meta-prop-row">
          <span class="meta-prop-key">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"></circle><polyline points="12 6 12 12 16 14"></polyline></svg>
            Creation Timestamp:
          </span>
          <span class="meta-prop-val">${m.created_date || 'Unspecified'}</span>
        </div>
        <div class="meta-prop-row">
          <span class="meta-prop-key">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"></path><path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z"></path></svg>
            Last Modification Date:
          </span>
          <span class="meta-prop-val">${m.modified_date || 'Unspecified'}</span>
        </div>
      `;
    }

    // Findings List
    const findingsList = document.getElementById("findings-container");
    if (findingsList) {
      if (data.findings && data.findings.length > 0) {
        findingsList.innerHTML = data.findings.map(f => `
          <div class="finding-card severity-${f.severity}">
            <div class="finding-title">
              ${f.severity === 'HIGH' ?
                `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"></circle><line x1="12" y1="8" x2="12" y2="12"></line><line x1="12" y1="16" x2="12.01" y2="16"></line></svg>` :
                f.severity === 'MEDIUM' ?
                `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"></path><line x1="12" y1="9" x2="12" y2="13"></line><line x1="12" y1="17" x2="12.01" y2="17"></line></svg>` :
                `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"></polyline></svg>`
              }
              <span class="auth-vector-badge ${f.severity === 'HIGH' ? 'badge-fail' : f.severity === 'MEDIUM' ? 'badge-warn' : 'badge-pass'}">${f.severity}</span>
              <span>${f.title}</span>
            </div>
            <div class="finding-desc">${f.detail}</div>
            ${f.samples && f.samples.length > 0 ? `
              <div style="margin-top:0.45rem; font-size:0.75rem; font-family:var(--font-mono); color:var(--text-muted); background:rgba(0,0,0,0.03); padding:0.35rem 0.6rem; border-radius:4px;">
                Artifacts: ${f.samples.map(s => `${s.suspicious_char || s.char_name} (pos ${s.position})`).join(", ")}
              </div>
            ` : ''}
          </div>
        `).join("");

      } else {
        findingsList.innerHTML = `
          <div class="finding-card severity-LOW">
            <div class="finding-title">
              <span class="auth-vector-badge badge-pass">PASSED</span>
              <span>Clean Authenticity Audit Ledger</span>
            </div>
            <div class="finding-desc">No tampering indicators, backdated timestamps, or character evasion artifacts discovered in this document.</div>
          </div>
        `;
      }
    }

    // ─── Cryptographic QR & Master Registry Audit Display ───
    const qrContainer = document.getElementById("cert-qr-forensics-container");
    const qrBadge = document.getElementById("qr-status-badge");
    const qrBody = document.getElementById("cert-qr-details-body");
    const qrv = data.qr_verification || {};
    const reg = data.registered_certificate || {};

    if (qrContainer && qrBody) {
      if (qrv.qr_detected || reg.is_registered) {
        qrContainer.style.display = "block";
        const sigValid = qrv.signature_valid;
        if (qrBadge) {
          qrBadge.className = sigValid ? "badge-emerald" : "badge-rose";
          qrBadge.textContent = sigValid ? "DIGITAL SIGNATURE VALID" : "SIGNATURE INVALID / UNTRUSTED";
        }

        const qrData = qrv.data || {};
        const regCert = reg.details || {};

        qrBody.innerHTML = `
          <div style="display:grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 1rem; margin-top: 0.5rem;">
            <div style="background:var(--bg-surface-2); padding:0.85rem; border-radius:8px; border:1px solid var(--border-light);">
              <div style="font-weight:700; font-size:0.85rem; color:#0284c7; margin-bottom:0.5rem; display:flex; align-items:center; gap:0.4rem;">
                <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="3" width="7" height="7"></rect><rect x="14" y="3" width="7" height="7"></rect><rect x="14" y="14" width="7" height="7"></rect><rect x="3" y="14" width="7" height="7"></rect></svg>
                Decoded QR Code &amp; Signature
              </div>
              <div style="font-size:0.8rem; color:var(--text-main); display:flex; flex-direction:column; gap:0.35rem;">
                <div><strong>QR Detected:</strong> ${qrv.qr_detected ? "✓ Yes (OpenCV QR Detector)" : "✗ Not Found"}</div>
                <div><strong>Signature Verification:</strong> <span style="color:${sigValid ? '#059669' : '#dc2626'}; font-weight:700;">${sigValid ? "✓ Authentic Institutional Key" : "✗ Verification Failed"}</span></div>
                <div><strong>Validation Reason:</strong> ${qrv.signature_reason || "Verified"}</div>
                ${qrData.cert_id ? `<div><strong>Certificate ID:</strong> <code>${qrData.cert_id}</code></div>` : ""}
                ${qrData.student_name ? `<div><strong>Recipient / Student:</strong> ${qrData.student_name}</div>` : ""}
                ${qrData.issue_date ? `<div><strong>Issue Date:</strong> ${qrData.issue_date}</div>` : ""}
              </div>
            </div>

            <div style="background:var(--bg-surface-2); padding:0.85rem; border-radius:8px; border:1px solid var(--border-light);">
              <div style="font-weight:700; font-size:0.85rem; color:#7c3aed; margin-bottom:0.5rem; display:flex; align-items:center; gap:0.4rem;">
                <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"></path></svg>
                Institutional Master Registry
              </div>
              <div style="font-size:0.8rem; color:var(--text-main); display:flex; flex-direction:column; gap:0.35rem;">
                <div><strong>Registry Match:</strong> ${reg.is_registered ? "<span style='color:#059669; font-weight:700;'>✓ Found in Master Database</span>" : "<em>Unregistered Certificate</em>"}</div>
                ${regCert.cert_id ? `<div><strong>Registered ID:</strong> <code>${regCert.cert_id}</code></div>` : ""}
                ${regCert.student_name ? `<div><strong>Registered Holder:</strong> ${regCert.student_name}</div>` : ""}
                ${regCert.doc_sha256 ? `<div><strong>Master SHA-256:</strong> <code style="font-size:0.72rem;">${regCert.doc_sha256.substring(0, 20)}...</code></div>` : ""}
                <div><strong>Current File Hash:</strong> <code style="font-size:0.72rem;">${(data.file_sha256 || "").substring(0, 20)}...</code></div>
              </div>
            </div>
          </div>
        `;
      } else {
        qrContainer.style.display = "none";
      }
    }

    // ─── Visual Tampering Heatmap & Font Forensics Display ───
    const hmContainer = document.getElementById("cert-visual-heatmap-container");
    const hmBadge = document.getElementById("heatmap-status-badge");
    const hmBody = document.getElementById("cert-visual-heatmap-body");
    const vf = data.visual_forensics || {};
    const ff = data.font_forensics || {};

    if (hmContainer && hmBody) {
      if (vf.heatmap_base64 || (ff.anomalies && ff.anomalies.length > 0)) {
        hmContainer.style.display = "block";
        const hasTamper = vf.visual_tampering_detected || (vf.altered_regions_count > 0);
        if (hmBadge) {
          hmBadge.className = hasTamper ? "badge-rose" : "badge-emerald";
          hmBadge.textContent = hasTamper ? `${vf.altered_regions_count || 1} ALTERED REGION(S) DETECTED` : "NO VISUAL TAMPERING";
        }

        hmBody.innerHTML = `
          <div style="display:grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 1.25rem;">
            ${vf.heatmap_base64 ? `
              <div style="background:var(--bg-surface-2); padding:0.85rem; border-radius:8px; border:1px solid var(--border-light); text-align:center;">
                <div style="font-weight:700; font-size:0.85rem; color:#dc2626; margin-bottom:0.6rem; text-align:left; display:flex; justify-content:space-between;">
                  <span>Visual SSIM Difference Heatmap</span>
                  <span style="font-size:0.75rem; color:var(--text-muted);">Red outlines = Modified areas</span>
                </div>
                <img src="data:image/jpeg;base64,${vf.heatmap_base64}" alt="SSIM Visual Diff Heatmap" style="max-width:100%; height:auto; border-radius:6px; border:1px solid #e2e8f0; box-shadow:0 2px 8px rgba(0,0,0,0.1);" />
                <div style="display:flex; justify-content:space-between; margin-top:0.6rem; font-size:0.78rem; color:var(--text-muted);">
                  <span>Visual SSIM Index: <strong>${((vf.ssim_score || 0) * 100).toFixed(1)}%</strong></span>
                  <span>Altered Regions: <strong style="color:#dc2626;">${vf.altered_regions_count || 0}</strong></span>
                </div>
              </div>
            ` : ""}

            <div style="display:flex; flex-direction:column; gap:0.75rem;">
              <div style="background:var(--bg-surface-2); padding:0.85rem; border-radius:8px; border:1px solid var(--border-light);">
                <div style="font-weight:700; font-size:0.85rem; color:#f59e0b; margin-bottom:0.4rem;">Typography &amp; Font Forensics</div>
                <div style="font-size:0.8rem; color:var(--text-main); display:flex; flex-direction:column; gap:0.3rem;">
                  <div>Embedded Font Descriptors: <strong>${(ff.embedded_fonts || []).length}</strong></div>
                  <div>Font Inconsistencies: <strong style="color:${(ff.anomalies || []).length > 0 ? '#dc2626' : '#059669'};">${(ff.anomalies || []).length} detected</strong></div>
                  ${(ff.embedded_fonts || []).length > 0 ? `
                    <div style="margin-top:0.35rem; font-size:0.75rem; color:var(--text-muted);">
                      Fonts detected: ${(ff.embedded_fonts || []).slice(0, 5).join(", ")}
                    </div>
                  ` : ""}
                </div>
              </div>

              ${(ff.anomalies || []).length > 0 ? `
                <div style="background:#fff1f2; border:1px solid #fecdd3; border-radius:8px; padding:0.75rem; font-size:0.78rem;">
                  <strong style="color:#dc2626;">Font Anomaly Warnings:</strong>
                  <ul style="margin:0.35rem 0 0 1.2rem; padding:0; color:#991b1b;">
                    ${(ff.anomalies || []).map(a => `<li>${a.detail || a}</li>`).join("")}
                  </ul>
                </div>
              ` : `
                <div style="background:#f0fdf4; border:1px solid #bbf7d0; border-radius:8px; padding:0.75rem; font-size:0.78rem; color:#166534;">
                  ✓ All embedded fonts and typography metrics match standard institutional typesetting without foreign font insertions.
                </div>
              `}
            </div>
          </div>
        `;
      } else {
        hmContainer.style.display = "none";
      }
    }

    container.scrollIntoView({ behavior: "smooth" });
  },

  async executeBenchmark() {
    const tbody = document.getElementById("benchmark-tbody");
    tbody.innerHTML = `
      <tr>
        <td colspan="9" style="text-align: center; padding: 2rem; color: var(--cyan);">
          Running DAA Benchmark Suite (KMP, Rabin-Karp, Edit Distance DP, Jaccard)... Please wait.
        </td>
      </tr>
    `;

    try {
      this.showToast("Executing multi-scale DAA benchmarks...", "info");
      const bench = await api.runBenchmark({ documentSizes: [10, 50, 100, 250, 500], iterations: 3 });
      
      const results = bench.results || [];
      tbody.innerHTML = results.map(r => `
        <tr>
          <td><strong>${r.num_words}</strong> words</td>
          <td>${r.char_count} chars</td>
          <td style="color:var(--cyan); font-weight:700;">${r.kmp_time_ms} ms</td>
          <td>${r.kmp_comparisons}</td>
          <td style="color:#a5b4fc; font-weight:700;">${r.rabin_karp_time_ms} ms</td>
          <td>${r.rabin_karp_hashes}</td>
          <td style="color:var(--amber); font-weight:700;">${r.edit_distance_time_ms} ms <small>(${r.edit_distance_cells} cells)</small></td>
          <td style="color:var(--emerald); font-weight:700;">${r.jaccard_time_ms} ms</td>
          <td><strong>${r.total_similarity_time_ms} ms</strong></td>
        </tr>
      `).join("");

      // Render Charts
      benchmarkCharts.renderMatchingChart("svg-chart-matching", results);
      benchmarkCharts.renderSimilarityChart("svg-chart-similarity", results);
      benchmarkCharts.renderScenarioComparisonChart("svg-chart-scenarios", bench.similarity_scenarios || []);
      benchmarkCharts.renderAccuracyCalibrationChart("svg-chart-calibration", bench.accuracy_calibration || []);

      this.showToast("Benchmark suite executed successfully!", "success");
    } catch (err) {
      console.error("Benchmark error:", err);
      tbody.innerHTML = `<tr><td colspan="9" style="color:var(--rose); text-align:center;">${err.message}</td></tr>`;
      this.showToast(err.message, "error");
    }
  },

  async loadDocsIntoVisualizer() {
    const idA = document.getElementById("viz-select-doc-a")?.value;
    const idB = document.getElementById("viz-select-doc-b")?.value;
    if (!idA && !idB) {
      this.showToast("Please upload documents first to load into Visualizer.", "error");
      return;
    }

    try {
      const [docA, docB] = await Promise.all([
        idA ? api.getDocument(idA).catch(() => null) : Promise.resolve(null),
        idB ? api.getDocument(idB).catch(() => null) : Promise.resolve(null)
      ]);
      const textA = (docA?.text || "").trim();
      const textB = (docB?.text || "").trim();
      const input1 = document.getElementById("viz-input-text1");
      const input2 = document.getElementById("viz-input-text2");

      if (this.activeVizAlgo === "lcs") {
        const extractLines = (txt) => txt.split(/\r?\n/).map(l => l.trim()).filter(l => l.length > 3 && l.length < 70).slice(0, 6).join("\n");
        input1.value = extractLines(textA) || textA.slice(0, 220);
        input2.value = extractLines(textB) || textB.slice(0, 220);
      } else if (this.activeVizAlgo === "kmp" || this.activeVizAlgo === "rabin_karp") {
        const excerpt = (textA || textB).replace(/\s+/g, " ").slice(0, 240);
        input1.value = excerpt;
        const cleanB = (textB || textA).replace(/\s+/g, " ");
        const wordsB = cleanB.split(" ").filter(w => w.length > 2);
        let matchPhrase = "";
        for (let i = 0; i <= wordsB.length - 3; i++) {
          const cand = wordsB.slice(i, i + 3).join(" ");
          if (excerpt.includes(cand)) { matchPhrase = cand; break; }
        }
        if (!matchPhrase) {
          for (let i = 0; i <= wordsB.length - 2; i++) {
            const cand = wordsB.slice(i, i + 2).join(" ");
            if (excerpt.includes(cand)) { matchPhrase = cand; break; }
          }
        }
        input2.value = matchPhrase || excerpt.split(" ").slice(2, 5).join(" ") || wordsB.slice(0, 3).join(" ");
      } else {
        input1.value = textA.replace(/\s+/g, " ").slice(0, 220);
        input2.value = textB.replace(/\s+/g, " ").slice(0, 220);
      }

      this._vizLoadedDocs = true;
      await this.runVisualizerStep();
      this.showToast("Loaded uploaded document excerpts into Visualizer!", "success");
    } catch (err) {
      console.error("Failed to load docs into visualizer:", err);
      this.showToast("Could not load document excerpts: " + err.message, "error");
    }
  },

  async runVisualizerStep() {
    const text1 = document.getElementById("viz-input-text1").value;
    const text2 = document.getElementById("viz-input-text2").value;

    try {
      const res = await api.runAlgoDemo({
        algorithm: this.activeVizAlgo,
        text1,
        text2
      });

      if (this.activeVizAlgo === "kmp") {
        visualizer.renderKMP(res, text1);
      } else if (this.activeVizAlgo === "rabin_karp") {
        visualizer.renderRabinKarp(res, text1);
      } else if (this.activeVizAlgo === "edit_distance") {
        visualizer.renderEditDistance(res);
      } else if (this.activeVizAlgo === "jaccard") {
        visualizer.renderJaccard(res);
      } else if (this.activeVizAlgo === "lcs") {
        visualizer.renderLCS(res);
      } else if (this.activeVizAlgo === "minhash") {
        visualizer.renderMinHash(res);
      }
    } catch (err) {
      console.error("Visualizer error:", err);
    }
  },

  // =====================================================================
  // OCR STUDIO HANDLERS
  // =====================================================================

  setupOcrDropzone() {
    const zone = document.getElementById("ocr-dropzone");
    const fileInput = document.getElementById("ocr-file-input");
    if (!zone || !fileInput) return;

    fileInput.addEventListener("change", () => {
      if (fileInput.files && fileInput.files.length > 0) {
        zone.style.borderColor = "rgba(99,102,241,0.8)";
        const paras = zone.querySelectorAll("p");
        if (paras.length > 0) paras[0].textContent = "File ready: " + fileInput.files[0].name;
      }
    });

    zone.addEventListener("dragover", (e) => {
      e.preventDefault();
      zone.style.borderColor = "rgba(99,102,241,0.9)";
      zone.style.background = "rgba(99,102,241,0.08)";
    });

    zone.addEventListener("dragleave", () => {
      zone.style.borderColor = "rgba(99,102,241,0.5)";
      zone.style.background = "rgba(99,102,241,0.04)";
    });

    zone.addEventListener("drop", (e) => {
      e.preventDefault();
      zone.style.borderColor = "rgba(99,102,241,0.5)";
      zone.style.background = "rgba(99,102,241,0.04)";
      const files = e.dataTransfer.files;
      if (files && files.length > 0) {
        const dt = new DataTransfer();
        dt.items.add(files[0]);
        fileInput.files = dt.files;
        const paras = zone.querySelectorAll("p");
        if (paras.length > 0) paras[0].textContent = "File ready: " + files[0].name;
      }
    });
  },

  _ocrLastResult: null,

  async executeOcrScan() {
    const fileInput = document.getElementById("ocr-file-input");
    const refHint = document.getElementById("ocr-ref-hint").value.trim();
    const btn = document.getElementById("btn-run-ocr");

    if (!fileInput.files || fileInput.files.length === 0) {
      this.showToast("Please select a file first.", "error");
      return;
    }

    const file = fileInput.files[0];
    btn.disabled = true;
    btn.textContent = "Processing…";

    try {
      const result = await api.processOcr({ file, referenceHint: refHint });
      this._ocrLastResult = result;
      this.renderOcrResults(result);
      this.refreshOcrHistory();
      this.showToast("OCR pipeline complete!", "success");
    } catch (err) {
      console.error("OCR error:", err);
      this.showToast("OCR failed: " + err.message, "error");
    } finally {
      btn.disabled = false;
      btn.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" class="btn-icon"><polygon points="5 3 19 12 5 21 5 3"/></svg> Run OCR Pipeline`;
    }
  },

  renderOcrResults(data) {
    // --- Stage Preview Grid ---
    const stagesCard = document.getElementById("ocr-stages-card");
    const stageGrid = document.getElementById("ocr-stage-grid");
    let previewEntries = [];
    if (Array.isArray(data.stage_previews)) {
      const stageLabels = ["Raw Input", "Grayscale", "Denoised", "Contrast Enhanced", "Binarized", "Annotated Output"];
      previewEntries = data.stage_previews.map((b64, i) => ({ label: stageLabels[i] || `Stage ${i + 1}`, b64, stageNum: i + 1 }));
    } else if (data.stage_previews && typeof data.stage_previews === "object") {
      const labelMap = {
        raw_preview: "Raw Input",
        grayscale_preview: "Grayscale (Stage 2)",
        denoised_preview: "Gaussian Denoise (Stage 3)",
        contrast_preview: "Contrast Enhanced (Stage 4)",
        clahe_preview: "CLAHE Contrast (Stage 4)",
        binarized_preview: "Otsu Adaptive Binarized (Stage 5)",
        annotated_preview: "Annotated Bounding Boxes (Stage 7)"
      };
      let idx = 1;
      for (const [key, b64] of Object.entries(data.stage_previews)) {
        if (b64) {
          previewEntries.push({
            label: labelMap[key] || key.replace(/_/g, " "),
            b64,
            stageNum: idx++
          });
        }
      }
    }

    if (previewEntries.length > 0) {
      stageGrid.innerHTML = "";
      previewEntries.forEach(item => {
        const card = document.createElement("div");
        card.style.cssText = "background:rgba(15,23,42,0.5);border:1px solid rgba(99,102,241,0.2);border-radius:10px;overflow:hidden;";
        card.innerHTML = `
          <div style="padding:0.4rem 0.6rem;font-size:0.72rem;font-weight:700;color:var(--indigo);text-transform:uppercase;letter-spacing:0.06em;border-bottom:1px solid rgba(99,102,241,0.15);">
            Stage ${item.stageNum} · ${item.label}
          </div>
          <img src="data:image/jpeg;base64,${item.b64}" style="width:100%;display:block;max-height:160px;object-fit:contain;background:#000;" alt="${item.label}">
        `;
        stageGrid.appendChild(card);
      });
      stagesCard.style.display = "";
    }

    // --- Results Card ---
    const resCard = document.getElementById("ocr-results-card");
    resCard.style.display = "";

    const conf = data.average_confidence_percentage || 0;
    const cer = data.cer !== null && data.cer !== undefined ? data.cer : null;
    const angle = data.deskew_angle || 0;
    const wordBoxes = data.word_boxes || [];

    document.getElementById("ocr-confidence-val").textContent = conf.toFixed(1) + "%";
    document.getElementById("ocr-confidence-bar").style.width = Math.min(conf, 100) + "%";
    document.getElementById("ocr-cer-val").textContent = cer !== null ? (cer * 100).toFixed(1) + "%" : "N/A";
    document.getElementById("ocr-deskew-val").textContent = angle.toFixed(2) + "°";
    document.getElementById("ocr-word-count").textContent = wordBoxes.length;

    // Quality badge
    const badge = document.getElementById("ocr-quality-badge");
    const quality = data.quality_rating || "UNKNOWN";
    const badgeColors = {
      EXCELLENT: { bg: "rgba(16,185,129,0.15)", border: "rgba(16,185,129,0.4)", color: "#10b981" },
      GOOD: { bg: "rgba(99,102,241,0.15)", border: "rgba(99,102,241,0.4)", color: "#6366f1" },
      MODERATE_NOISE: { bg: "rgba(245,158,11,0.15)", border: "rgba(245,158,11,0.4)", color: "#f59e0b" },
      POOR: { bg: "rgba(239,68,68,0.15)", border: "rgba(239,68,68,0.4)", color: "#ef4444" }
    };
    const bc = badgeColors[quality] || badgeColors.MODERATE_NOISE;
    badge.style.cssText = `padding:0.3rem 0.9rem;border-radius:999px;font-size:0.78rem;font-weight:700;letter-spacing:0.04em;background:${bc.bg};border:1px solid ${bc.border};color:${bc.color};`;
    badge.textContent = quality.replace(/_/g, " ");

    // Recognized text
    const textLines = wordBoxes.map(w => w.text).join(" ");
    document.getElementById("ocr-text-output").value = data.recognized_text || textLines || "(no text detected)";

    // Prefill corpus title
    const corpusTitle = document.getElementById("ocr-corpus-title");
    if (!corpusTitle.value) {
      const filename = this._ocrLastResult && this._ocrLastResult.filename ? this._ocrLastResult.filename : "OCR Document";
      corpusTitle.value = filename.replace(/\.[^.]+$/, "");
    }
  },

  async addOcrToCorpus() {
    if (!this._ocrLastResult) {
      this.showToast("Run OCR scan first.", "error");
      return;
    }
    const title = document.getElementById("ocr-corpus-title").value.trim();
    if (!title) {
      this.showToast("Please enter a document title.", "error");
      return;
    }
    const btn = document.getElementById("btn-ocr-add-corpus");
    btn.disabled = true;
    try {
      const payload = {
        title,
        recognized_text: this._ocrLastResult.recognized_text || "",
        filename: this._ocrLastResult.filename || "ocr_scan.png",
        confidence: this._ocrLastResult.average_confidence_percentage,
        cer: this._ocrLastResult.cer,
        word_boxes: this._ocrLastResult.word_boxes || []
      };
      const result = await api.addOcrToCorpus(payload);
      this.showToast(`Added "${title}" to corpus (ID: ${result.doc_id})`, "success");
      await this.refreshDocumentsList();
    } catch (err) {
      this.showToast("Failed to add to corpus: " + err.message, "error");
    } finally {
      btn.disabled = false;
    }
  },

  async refreshOcrHistory() {
    const tbody = document.getElementById("ocr-history-tbody");
    try {
      const results = await api.getOcrResults();
      if (!results || results.length === 0) {
        tbody.innerHTML = `<tr><td colspan="7" style="text-align:center;padding:1.5rem;color:var(--text-muted);">No scans yet — run OCR pipeline above</td></tr>`;
        return;
      }
      tbody.innerHTML = results.map(r => {
        const fname = r.filename || r.original_filename || r.doc_id || "—";
        const confVal = r.average_confidence;
        const conf = confVal !== null && confVal !== undefined ? Number(confVal).toFixed(1) + "%" : "—";
        const cerVal = (r.cer !== null && r.cer !== undefined) ? r.cer : r.cer_score;
        const cer = cerVal !== null && cerVal !== undefined ? (Number(cerVal) * 100).toFixed(1) + "%" : "N/A";
        const words = r.word_count !== null && r.word_count !== undefined ? r.word_count : "—";
        const angle = r.deskew_angle !== null && r.deskew_angle !== undefined ? Number(r.deskew_angle).toFixed(2) + "°" : "0.00°";
        const scannedAt = r.created_at ? new Date(r.created_at).toLocaleString() : "—";

        // Quality badge based on CER
        const cerNum = cerVal !== null && cerVal !== undefined ? Number(cerVal) : null;
        let qualityBadge = "";
        if (cerNum !== null) {
          if (cerNum < 0.08) qualityBadge = `<span style="font-size:0.68rem;font-weight:700;color:#10b981;background:rgba(16,185,129,0.1);border:1px solid rgba(16,185,129,0.3);padding:1px 6px;border-radius:4px;">EXCELLENT</span>`;
          else if (cerNum < 0.20) qualityBadge = `<span style="font-size:0.68rem;font-weight:700;color:#6366f1;background:rgba(99,102,241,0.1);border:1px solid rgba(99,102,241,0.3);padding:1px 6px;border-radius:4px;">GOOD</span>`;
          else qualityBadge = `<span style="font-size:0.68rem;font-weight:700;color:#f59e0b;background:rgba(245,158,11,0.1);border:1px solid rgba(245,158,11,0.3);padding:1px 6px;border-radius:4px;">MODERATE</span>`;
        }

        const recordId = r.id || "";
        return `<tr style="border-bottom:1px solid var(--border-light, rgba(148,163,184,0.18));">
          <td style="padding:0.6rem 0.75rem;color:var(--text-primary);font-weight:500;">${escapeHtml(fname)}</td>
          <td style="padding:0.6rem 0.75rem;text-align:center;color:var(--indigo);font-weight:600;">${conf}</td>
          <td style="padding:0.6rem 0.75rem;text-align:center;">${cer} ${qualityBadge}</td>
          <td style="padding:0.6rem 0.75rem;text-align:center;color:var(--violet);font-weight:600;">${words}</td>
          <td style="padding:0.6rem 0.75rem;text-align:center;color:var(--amber);font-weight:600;">${angle}</td>
          <td style="padding:0.6rem 0.75rem;color:var(--text-muted);font-size:0.78rem;">${scannedAt}</td>
          <td style="padding:0.6rem 0.75rem;text-align:center;">
            ${recordId ? `<button onclick="app.deleteOcrRecord('${escapeHtml(recordId)}')" title="Delete this scan record" style="background:rgba(239,68,68,0.1);border:1px solid rgba(239,68,68,0.3);color:#ef4444;border-radius:4px;padding:2px 8px;font-size:0.72rem;font-weight:600;cursor:pointer;">✕</button>` : ""}
          </td>
        </tr>`;
      }).join("");
    } catch (err) {
      tbody.innerHTML = `<tr><td colspan="7" style="text-align:center;padding:1rem;color:var(--rose);">${err.message}</td></tr>`;
    }
  },

  async deleteOcrRecord(recordId) {
    if (!recordId) return;
    try {
      await api.deleteOcrResult(recordId);
      this.showToast("OCR scan record removed.", "success");
      this.refreshOcrHistory();
    } catch (err) {
      this.showToast("Delete failed: " + err.message, "error");
    }
  },

  // =====================================================================
  // BATCH ANALYSIS HANDLERS
  // =====================================================================

  switchBatchMode(mode) {
    const refPanel = document.getElementById("batch-mode-reference");
    const lshPanel = document.getElementById("batch-mode-lsh");
    const btnRef = document.getElementById("btn-batch-mode-ref");
    const btnLsh = document.getElementById("btn-batch-mode-lsh");

    if (mode === "reference") {
      if (refPanel) refPanel.style.display = "";
      if (lshPanel) lshPanel.style.display = "none";
      if (btnRef) { btnRef.classList.add("btn-primary"); btnRef.classList.remove("btn-ghost"); }
      if (btnLsh) { btnLsh.classList.remove("btn-primary"); btnLsh.classList.add("btn-ghost"); }
      document.getElementById("batch-stats-card").style.display = "none";
      document.getElementById("batch-pairs-card").style.display = "none";
      document.getElementById("batch-matrix-card").style.display = "none";
      this.populateBatchReferenceControls();
    } else {
      if (refPanel) refPanel.style.display = "none";
      if (lshPanel) lshPanel.style.display = "";
      if (btnLsh) { btnLsh.classList.add("btn-primary"); btnLsh.classList.remove("btn-ghost"); }
      if (btnRef) { btnRef.classList.remove("btn-primary"); btnRef.classList.add("btn-ghost"); }
      document.getElementById("batch-ref-stats-card").style.display = "none";
      document.getElementById("batch-ref-results-card").style.display = "none";
    }
  },

  populateBatchReferenceControls() {
    const refSelect = document.getElementById("batch-ref-doc");
    const suspContainer = document.getElementById("batch-suspect-list");
    if (!refSelect || !suspContainer || !this.documents) return;

    const origDocs = this.documents.filter(d => this.isOriginalDoc(d));
    const refCandidates = origDocs.length > 0 ? origDocs : this.documents;

    const prevSelectedRef = refSelect.value;
    if (refCandidates.length === 0) {
      refSelect.innerHTML = `<option value="">-- Upload an Original Reference document first --</option>`;
    } else {
      refSelect.innerHTML = refCandidates.map(d =>
        `<option value="${d.id}">📗 ${escapeHtml(d.title)} (${escapeHtml(d.filename || "")})</option>`
      ).join("");
      if (prevSelectedRef && refCandidates.some(d => d.id === prevSelectedRef)) {
        refSelect.value = prevSelectedRef;
      }
    }

    const selectedRefId = refSelect.value;
    const suspDocs = this.documents.filter(d => this.isSuspiciousDoc(d) && d.id !== selectedRefId);
    const listDocs = suspDocs.length > 0 ? suspDocs : this.documents.filter(d => d.id !== selectedRefId);

    if (listDocs.length === 0) {
      suspContainer.innerHTML = `<div style="color:var(--text-muted);font-size:0.82rem;padding:0.4rem 0;">No suspicious/candidate documents uploaded yet.</div>`;
    } else {
      suspContainer.innerHTML = listDocs.map(d => {
        const badge = this.isSuspiciousDoc(d) ? "📕" : "📄";
        return `
          <label style="display:flex;align-items:center;gap:0.5rem;padding:0.35rem 0.25rem;border-bottom:1px solid var(--border-light, rgba(148,163,184,0.12));cursor:pointer;font-size:0.82rem;color:var(--text-primary);">
            <input type="checkbox" class="batch-suspect-checkbox" value="${d.id}" checked onchange="app.updateBatchSuspectCount()">
            <span style="flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${badge} <strong>${escapeHtml(d.title)}</strong> <span style="color:var(--text-muted);font-size:0.75rem;">(${d.word_count || 0} words)</span></span>
          </label>
        `;
      }).join("");
    }
    this.updateBatchSuspectCount();

    if (!refSelect.dataset.boundBatchChange) {
      refSelect.dataset.boundBatchChange = "1";
      refSelect.addEventListener("change", () => this.populateBatchReferenceControls());
    }
  },

  toggleAllBatchSuspects(checked) {
    document.querySelectorAll(".batch-suspect-checkbox").forEach(cb => { cb.checked = checked; });
    this.updateBatchSuspectCount();
  },

  updateBatchSuspectCount() {
    const count = document.querySelectorAll(".batch-suspect-checkbox:checked").length;
    const el = document.getElementById("batch-suspect-selected-count");
    if (el) el.textContent = count;
  },

  async executeBatchReferenceAnalysis() {
    const referenceDocId = document.getElementById("batch-ref-doc")?.value;
    const threshold = parseFloat(document.getElementById("batch-ref-threshold")?.value || "0.20");
    const suspectDocIds = Array.from(document.querySelectorAll(".batch-suspect-checkbox:checked")).map(cb => cb.value);
    const btn = document.getElementById("btn-run-batch-ref");

    if (!referenceDocId) {
      this.showToast("Please select an Original Reference document first.", "error");
      return;
    }
    if (suspectDocIds.length === 0) {
      this.showToast("Please select at least 1 suspicious document to compare.", "error");
      return;
    }

    btn.disabled = true;
    btn.textContent = `Comparing against ${suspectDocIds.length} documents…`;

    document.getElementById("batch-ref-stats-card").style.display = "none";
    document.getElementById("batch-ref-results-card").style.display = "none";
    document.getElementById("batch-stats-card").style.display = "none";
    document.getElementById("batch-pairs-card").style.display = "none";
    document.getElementById("batch-matrix-card").style.display = "none";

    try {
      const result = await api.batchCompareReference({ referenceDocId, suspectDocIds, threshold });
      this.renderBatchReferenceResults(result);
      this.showToast(`Compared "${result.reference_doc.title}" against ${result.total_suspects_compared} documents!`, "success");
    } catch (err) {
      console.error("1-vs-Many Batch error:", err);
      this.showToast("Batch comparison failed: " + err.message, "error");
    } finally {
      btn.disabled = false;
      btn.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" class="btn-icon"><rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/></svg> Compare Original vs Selected Suspects`;
    }
  },

  renderBatchReferenceResults(data) {
    const refDoc = data.reference_doc || {};
    const rows = data.comparisons || [];

    document.getElementById("batch-ref-summary-subtitle").textContent =
      `Reference: "${refDoc.title}" (${refDoc.word_count || 0} words) compared against ${data.total_suspects_compared} suspicious document(s) in ${data.timing_ms} ms`;

    document.getElementById("batch-ref-stat-count").textContent = data.total_suspects_compared;
    document.getElementById("batch-ref-stat-avgsim").textContent = `${data.average_similarity_pct.toFixed(1)}%`;
    document.getElementById("batch-ref-stat-avgcopied").textContent = `${data.average_copied_pct.toFixed(1)}%`;
    document.getElementById("batch-ref-stat-max").textContent = `${data.max_copied_pct.toFixed(1)}% (${data.flagged_count} flagged)`;
    document.getElementById("batch-ref-stats-card").style.display = "";

    const tbody = document.getElementById("batch-ref-tbody");
    document.getElementById("batch-ref-results-card").style.display = "";

    if (rows.length === 0) {
      tbody.innerHTML = `<tr><td colspan="7" style="text-align:center;padding:1.5rem;color:var(--text-muted);">No documents compared.</td></tr>`;
      return;
    }

    tbody.innerHTML = rows.map((item, i) => {
      let riskColor = "#10b981";
      if (item.risk_level === "HIGH") riskColor = "#ef4444";
      else if (item.risk_level === "MEDIUM") riskColor = "#f59e0b";

      return `<tr style="border-bottom:1px solid var(--border-light, rgba(148,163,184,0.18));">
        <td style="padding:0.55rem 0.75rem;color:var(--text-muted);">${i + 1}</td>
        <td style="padding:0.55rem 0.75rem;color:var(--text-primary);">
          <div style="font-weight:600;">${escapeHtml(item.suspect_title)}</div>
          <div style="font-size:0.74rem;color:var(--text-muted);">${escapeHtml(item.suspect_filename || "")} · ${item.suspect_word_count} words</div>
        </td>
        <td style="padding:0.55rem 0.75rem;text-align:center;font-weight:700;color:${riskColor};">${item.similarity_pct.toFixed(1)}%</td>
        <td style="padding:0.55rem 0.75rem;text-align:center;font-weight:700;color:var(--rose);">${item.copied_pct.toFixed(1)}%</td>
        <td style="padding:0.55rem 0.75rem;text-align:center;color:var(--indigo);font-weight:600;">${item.matched_words}</td>
        <td style="padding:0.55rem 0.75rem;text-align:center;"><span style="padding:0.2rem 0.6rem;border-radius:999px;font-size:0.72rem;font-weight:700;background:${riskColor}22;color:${riskColor};">${item.risk_level}</span></td>
        <td style="padding:0.55rem 0.75rem;text-align:center;">
          <button class="btn btn-ghost" style="font-size:0.75rem;padding:0.25rem 0.6rem;" onclick="app.goCompareFromBatch('${refDoc.id}','${item.suspect_id}')">Compare</button>
        </td>
      </tr>`;
    }).join("");
  },

  async executeBatchAnalysis() {
    const threshold = parseFloat(document.getElementById("batch-threshold").value);
    const numPerm = parseInt(document.getElementById("batch-num-perm").value);
    const numBands = parseInt(document.getElementById("batch-num-bands").value);
    const btn = document.getElementById("btn-run-batch");

    btn.disabled = true;
    btn.textContent = "Analyzing…";

    // Hide old results
    document.getElementById("batch-stats-card").style.display = "none";
    document.getElementById("batch-pairs-card").style.display = "none";
    document.getElementById("batch-matrix-card").style.display = "none";

    try {
      const result = await api.batchCompare({ threshold, numPerm, numBands });
      this.renderBatchResults(result);
      this.showToast("Batch analysis complete!", "success");
    } catch (err) {
      console.error("Batch error:", err);
      this.showToast("Batch analysis failed: " + err.message, "error");
    } finally {
      btn.disabled = false;
      btn.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" class="btn-icon"><rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/></svg> Run Batch Analysis`;
    }
  },

  renderBatchResults(data) {
    const candidates = data.candidate_pairs || [];
    const docs = data.documents || [];
    const totalDocs = data.total_documents || docs.length;
    const exhaustivePairs = totalDocs > 1 ? (totalDocs * (totalDocs - 1)) / 2 : 0;
    const timingMs = data.timing_ms || data.elapsed_ms || 0;

    // Stats card
    document.getElementById("batch-stat-docs").textContent = totalDocs;
    document.getElementById("batch-stat-candidates").textContent = candidates.length;
    document.getElementById("batch-stat-exhaustive").textContent = exhaustivePairs;
    document.getElementById("batch-stat-time").textContent = timingMs ? timingMs.toFixed(1) + " ms" : "—";
    document.getElementById("batch-stats-card").style.display = "";

    // Candidate pairs table
    if (candidates.length === 0) {
      document.getElementById("batch-pairs-card").style.display = "";
      document.getElementById("batch-pairs-tbody").innerHTML =
        `<tr><td colspan="6" style="text-align:center;padding:1.5rem;color:var(--text-muted);">No candidate pairs found above the threshold — try lowering the similarity threshold</td></tr>`;
    } else {
      document.getElementById("batch-pairs-card").style.display = "";
      const sorted = [...candidates].sort((a, b) => (b.estimated_jaccard || b.similarity || 0) - (a.estimated_jaccard || a.similarity || 0));
      document.getElementById("batch-pairs-tbody").innerHTML = sorted.map((pair, i) => {
        const sim = (pair.estimated_jaccard || pair.similarity || 0);
        const simPct = (sim * 100).toFixed(1);
        let risk, riskColor;
        if (sim >= 0.7) { risk = "HIGH"; riskColor = "#ef4444"; }
        else if (sim >= 0.4) { risk = "MEDIUM"; riskColor = "#f59e0b"; }
        else { risk = "LOW"; riskColor = "#10b981"; }
        return `<tr style="border-bottom:1px solid rgba(255,255,255,0.05);">
          <td style="padding:0.5rem 0.75rem;color:var(--text-muted);">${i + 1}</td>
          <td style="padding:0.5rem 0.75rem;color:var(--text-primary);">${pair.doc_a_name || pair.doc_a_id || "Doc A"}</td>
          <td style="padding:0.5rem 0.75rem;color:var(--text-primary);">${pair.doc_b_name || pair.doc_b_id || "Doc B"}</td>
          <td style="padding:0.5rem 0.75rem;text-align:center;font-weight:700;color:${riskColor};">${simPct}%</td>
          <td style="padding:0.5rem 0.75rem;text-align:center;"><span style="padding:0.2rem 0.6rem;border-radius:999px;font-size:0.72rem;font-weight:700;background:${riskColor}22;color:${riskColor};">${risk}</span></td>
          <td style="padding:0.5rem 0.75rem;text-align:center;">
            <button class="btn btn-ghost" style="font-size:0.75rem;padding:0.25rem 0.6rem;" onclick="app.goCompareFromBatch('${pair.doc_a_id}','${pair.doc_b_id}')">Compare</button>
          </td>
        </tr>`;
      }).join("");
    }

    // Similarity Matrix
    if (docs.length >= 2) {
      this.renderBatchMatrix(docs, candidates);
    }
  },

  renderBatchMatrix(docs, candidates) {
    const container = document.getElementById("batch-matrix-container");
    document.getElementById("batch-matrix-card").style.display = "";

    // Build lookup
    const simMap = {};
    candidates.forEach(p => {
      const key = `${p.doc_a_id}_${p.doc_b_id}`;
      const keyR = `${p.doc_b_id}_${p.doc_a_id}`;
      const sim = p.estimated_jaccard || p.similarity || 0;
      simMap[key] = sim;
      simMap[keyR] = sim;
    });

    const cellSize = Math.max(44, Math.min(80, Math.floor(400 / docs.length)));
    let table = `<table style="border-collapse:collapse;font-size:0.72rem;">`;
    // header row
    table += `<tr><th style="padding:0.3rem;"></th>`;
    docs.forEach(d => {
      const name = (d.title || d.id || "").substring(0, 10);
      table += `<th style="padding:0.3rem 0.4rem;color:var(--text-muted);text-align:center;writing-mode:vertical-rl;transform:rotate(180deg);max-height:80px;overflow:hidden;white-space:nowrap;" title="${d.title || d.id}">${name}</th>`;
    });
    table += `</tr>`;

    docs.forEach(rowDoc => {
      table += `<tr>`;
      table += `<th style="padding:0.3rem 0.6rem;color:var(--text-muted);text-align:right;white-space:nowrap;max-width:120px;overflow:hidden;text-overflow:ellipsis;" title="${rowDoc.title || rowDoc.id}">${(rowDoc.title || rowDoc.id || "").substring(0, 12)}</th>`;
      docs.forEach(colDoc => {
        if (rowDoc.id === colDoc.id) {
          table += `<td style="width:${cellSize}px;height:${cellSize}px;background:rgba(99,102,241,0.3);text-align:center;border:1px solid rgba(255,255,255,0.05);color:var(--indigo);font-weight:700;">—</td>`;
        } else {
          const sim = simMap[`${rowDoc.id}_${colDoc.id}`] || 0;
          const pct = (sim * 100).toFixed(0);
          const alpha = sim.toFixed(2);
          let cellColor;
          if (sim >= 0.7) cellColor = `rgba(239,68,68,${alpha})`;
          else if (sim >= 0.4) cellColor = `rgba(245,158,11,${alpha})`;
          else if (sim >= 0.1) cellColor = `rgba(99,102,241,${alpha})`;
          else cellColor = "rgba(255,255,255,0.03)";
          table += `<td style="width:${cellSize}px;height:${cellSize}px;background:${cellColor};text-align:center;border:1px solid rgba(255,255,255,0.05);color:var(--text-primary);" title="${rowDoc.title} vs ${colDoc.title}: ${pct}%">${sim > 0 ? pct + "%" : ""}</td>`;
        }
      });
      table += `</tr>`;
    });
    table += `</table>`;
    container.innerHTML = table;
  },

  goCompareFromBatch(docAId, docBId) {
    this.switchTab("compare");
    setTimeout(() => {
      const selA = document.getElementById("select-doc-a");
      const selB = document.getElementById("select-doc-b");
      if (selA && docAId) selA.value = docAId;
      if (selB && docBId) selB.value = docBId;
      this.showToast("Documents pre-selected — click Compare to run full analysis.", "success");
    }, 300);
  },

  // =====================================================================
  // CERTIFICATE HUB HANDLERS
  // =====================================================================

  // =====================================================================
  // AI CERTIFICATE VERIFICATION HANDLERS
  // =====================================================================

  setupCertificateUpload() {
    const bindDropzone = (zoneId, inputId, metaId, analyzeBtnId) => {
      const zone = document.getElementById(zoneId);
      const input = document.getElementById(inputId);
      const meta = document.getElementById(metaId);
      if (!zone || !input) return;

      const showMeta = () => {
        const file = input.files && input.files[0];
        if (!file) {
          if (meta) meta.style.display = "none";
          if (analyzeBtnId) {
            const b = document.getElementById(analyzeBtnId);
            if (b) b.style.display = "none";
          }
          return;
        }
        if (meta) {
          meta.style.display = "";
          meta.innerHTML = `<strong>${escapeHtml(file.name)}</strong> · ${(file.size / 1024).toFixed(1)} KB · ${escapeHtml(file.type || "unknown type")}`;
        }
        if (analyzeBtnId) {
          const b = document.getElementById(analyzeBtnId);
          if (b) b.style.display = "";
        }
      };

      input.addEventListener("change", showMeta);
      ["dragenter", "dragover"].forEach(evt => zone.addEventListener(evt, e => {
        e.preventDefault();
        zone.classList.add("dragover");
      }));
      ["dragleave", "drop"].forEach(evt => zone.addEventListener(evt, e => {
        e.preventDefault();
        zone.classList.remove("dragover");
      }));
      zone.addEventListener("drop", e => {
        if (e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files.length) {
          try {
            const dt = new DataTransfer();
            dt.items.add(e.dataTransfer.files[0]);
            input.files = dt.files;
          } catch (err) {
            console.warn("Could not attach dropped file:", err);
          }
          showMeta();
        }
      });
    };

    bindDropzone("cert-register-dropzone", "cert-register-file", "cert-register-file-meta", "btn-analyze-cert-file");
    bindDropzone("cert-verify-dropzone", "cert-verify-file", "cert-verify-file-meta", null);
  },

  async analyzeCertificateFileForRegistration() {
    const input = document.getElementById("cert-register-file");
    const file = input && input.files && input.files[0];
    if (!file) {
      this.showToast("Choose a certificate file first.", "error");
      return;
    }
    const btn = document.getElementById("btn-analyze-cert-file");
    const original = btn ? btn.innerHTML : "";
    if (btn) { btn.disabled = true; btn.textContent = "Analyzing\u2026"; }
    try {
      const fd = new FormData();
      fd.append("file", file);
      const result = await api.analyzeCertificateFile(fd);
      const fields = result.fields || {};
      const setIf = (id, value) => {
        if (value === undefined || value === null || value === "") return;
        const el = document.getElementById(id);
        if (el) el.value = value;
      };
      setIf("cert-id", fields.cert_id);
      setIf("cert-student", fields.recipient_name);
      setIf("cert-program", fields.program);
      setIf("cert-date", fields.issue_date);
      setIf("cert-institution", fields.issuer);
      setIf("cert-grade", fields.grade);

      const qr = result.qr || {};
      const meta = document.getElementById("cert-register-file-meta");
      if (meta) {
        meta.style.display = "";
        meta.innerHTML = `<strong>${escapeHtml(file.name)}</strong> · ${escapeHtml(result.validation?.mime_type || "file")} · ` +
          `OCR ${escapeHtml(result.text?.ocr_engine || "n/a")} (${escapeHtml(result.text?.ocr_confidence ?? 0)}%) · ` +
          (qr.detected
            ? `QR: ${qr.signature_valid ? "signed & valid" : escapeHtml(qr.format || "detected")}${qr.cert_id ? " · " + escapeHtml(qr.cert_id) : ""}`
            : "No QR detected — a signed QR will be embedded on registration");
      }
      if (result.warnings && result.warnings.length) {
        this.showToast(result.warnings[0], "info");
      } else {
        this.showToast("Fields extracted. Review them before registering.", "success");
      }
    } catch (err) {
      this.showToast("Analysis failed: " + err.message, "error");
    } finally {
      if (btn) { btn.disabled = false; btn.innerHTML = original; }
    }
  },

  async executeRegisterCertificate() {
    const certId = document.getElementById("cert-id").value.trim();
    const student = document.getElementById("cert-student").value.trim();
    const program = document.getElementById("cert-program").value.trim();
    const issueDate = document.getElementById("cert-date").value;
    const institution = document.getElementById("cert-institution").value.trim();
    const grade = document.getElementById("cert-grade").value.trim();
    const fileInput = document.getElementById("cert-register-file");
    const file = fileInput && fileInput.files && fileInput.files[0];

    if (!file && (!certId || !student)) {
      this.showToast("Select a certificate file or enter the Certificate ID and Recipient Name.", "error");
      return;
    }

    const btn = document.getElementById("btn-register-cert");
    btn.disabled = true;
    btn.textContent = "Registering\u2026";

    try {
      let result;
      if (file) {
        const fd = new FormData();
        fd.append("file", file);
        if (certId) fd.append("cert_id", certId);
        if (student) fd.append("recipient_name", student);
        if (program) fd.append("program", program);
        if (issueDate) fd.append("issue_date", issueDate);
        if (institution) fd.append("issuer", institution);
        if (grade) fd.append("grade", grade);
        result = await api.registerCertificateUpload(fd);
      } else {
        const payload = {
          cert_id: certId,
          recipient_name: student,
          program: program || "General",
          issue_date: issueDate || new Date().toISOString().split("T")[0],
          issuer: institution || "DocuTrace Institution"
        };
        result = await api.registerCertificate(payload);
      }

      const cert = result.certificate || result;
      document.getElementById("cert-register-result").style.display = "";
      document.getElementById("cert-res-id").textContent = cert.cert_id || certId;
      document.getElementById("cert-res-algo").textContent = "HMAC-SHA256";
      document.getElementById("cert-res-hash").textContent = cert.doc_sha256 ? cert.doc_sha256.substring(0, 64) + "\u2026" : "—";
      document.getElementById("cert-res-sig").textContent = (cert.signature || "").substring(0, 64) + "\u2026";

      const extra = document.getElementById("cert-register-extra");
      if (extra) {
        const warnings = (result.warnings || []).map(w => `<div style="color:var(--amber);font-size:0.78rem;margin-top:0.25rem;">⚠ ${escapeHtml(w)}</div>`).join("");
        const qrImg = result.qr_png_data_url
          ? `<div style="margin-top:0.5rem;display:flex;align-items:center;gap:0.7rem;flex-wrap:wrap;">
               <img src="${result.qr_png_data_url}" alt="Signed QR code" style="width:96px;height:96px;border-radius:8px;border:1px solid var(--border-light);background:#fff;padding:4px;">
               <div style="font-size:0.76rem;color:var(--text-muted);">
                 Signed QR seal ${result.sealed ? "embedded into the master file" : "generated (not embedded)"}.<br>
                 <a href="${result.qr_png_data_url}" download="certificate_${escapeHtml(cert.cert_id || certId)}_qr.png" style="color:var(--primary);font-weight:600;">Download QR PNG</a>
                 ${result.file_url ? ` · <a href="${result.file_url}" target="_blank" rel="noopener" style="color:var(--primary);font-weight:600;">Open sealed master</a>` : ""}
               </div>
             </div>`
          : "";
        extra.innerHTML = warnings + qrImg;
      }

      this.showToast(result.message || "Certificate registered!", "success");
      await this.refreshCertificateRegistry();
      await this.refreshCertificateVerificationHistory();

      // Clear form and file selection
      ["cert-id","cert-student","cert-program","cert-date","cert-institution","cert-grade"].forEach(id => {
        const el = document.getElementById(id);
        if (el) el.value = "";
      });
      if (fileInput) fileInput.value = "";
      const meta = document.getElementById("cert-register-file-meta");
      if (meta) meta.style.display = "none";
      const analyzeBtn = document.getElementById("btn-analyze-cert-file");
      if (analyzeBtn) analyzeBtn.style.display = "none";
    } catch (err) {
      console.error("Cert register error:", err);
      this.showToast("Registration failed: " + err.message, "error");
    } finally {
      btn.disabled = false;
      btn.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" class="btn-icon"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg> Sign &amp; Register Certificate`;
    }
  },

  async verifyCertificateFile() {
    const input = document.getElementById("cert-verify-file");
    const file = input && input.files && input.files[0];
    if (!file) {
      this.showToast("Choose a certificate file to verify.", "error");
      return;
    }
    const hint = (document.getElementById("cert-verify-id-hint").value || "").trim();
    const btn = document.getElementById("btn-run-cert-verify");
    const resultDiv = document.getElementById("cert-verify-result");
    const original = btn.innerHTML;
    btn.disabled = true;
    btn.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" class="btn-icon" style="animation:spin 1s linear infinite;"><circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/></svg> Verifying\u2026`;
    resultDiv.style.display = "";
    resultDiv.innerHTML = `<div style="padding:1rem;border-radius:10px;background:var(--bg-surface-2);border:1px solid var(--border-light);color:var(--text-muted);font-size:0.85rem;">
      Running QR decode, OCR field comparison, SHA-256 lookup and tamper analysis for <strong style="color:var(--text-heading);">${escapeHtml(file.name)}</strong>\u2026
    </div>`;

    try {
      const fd = new FormData();
      fd.append("file", file);
      if (hint) fd.append("cert_id", hint);
      const report = await api.verifyCertificateUpload(fd);
      this.renderCertificateVerification(report);
      await this.refreshCertificateVerificationHistory();
      resultDiv.scrollIntoView({ behavior: "smooth", block: "start" });
    } catch (err) {
      console.error("Cert verify error:", err);
      resultDiv.innerHTML = `<div style="padding:1rem;border-radius:10px;background:var(--rose-tint);border:1px solid var(--rose-border);color:#be123c;font-size:0.85rem;">
        <strong>Verification failed:</strong> ${escapeHtml(err.message)}
      </div>`;
      this.showToast("Verification failed: " + err.message, "error");
    } finally {
      btn.disabled = false;
      btn.innerHTML = original;
    }
  },

  certStatusBadge(status) {
    const s = String(status || "NOT_DETECTED").toUpperCase();
    const cls = s.toLowerCase();
    return `<span class="cert-badge ${cls}">${escapeHtml(s.replace(/_/g, " "))}</span>`;
  },

  renderCertificateVerification(r) {
    const resultDiv = document.getElementById("cert-verify-result");
    const verdict = String(r.verdict || "INVALID").toUpperCase();
    const cls = verdict === "VERIFIED" ? "verified" : verdict === "SUSPICIOUS" ? "suspicious" : "invalid";
    const icon = verdict === "VERIFIED" ? "✓" : verdict === "SUSPICIOUS" ? "!" : "✕";
    const trust = Number(r.trust_score || 0);
    const risk = Number(r.risk_score || 0);
    const scoreColor = trust >= 85 ? "var(--emerald)" : trust >= 55 ? "var(--amber)" : "var(--rose)";

    const registry = r.registry || {};
    const qr = r.qr || {};
    const hash = r.hash_check || {};
    const ocr = r.ocr || {};
    const file = r.file || {};

    const kv = (label, value, isCode = false) => `
      <div class="cert-kv">
        <div class="k">${escapeHtml(label)}</div>
        <div class="v">${isCode ? `<code>${escapeHtml(value || "—")}</code>` : escapeHtml(value || "—")}</div>
      </div>`;

    const fieldRows = (r.fields || []).map(f => `
      <tr>
        <td><strong>${escapeHtml(f.label || f.field)}</strong></td>
        <td>${escapeHtml(f.registry_value || "—")}</td>
        <td>${escapeHtml(f.qr_value || "—")}</td>
        <td>
          <div>${escapeHtml(f.ocr_value || "—")}</div>
          ${f.ocr_value ? `<small style="display:block;color:var(--text-muted);margin-top:0.2rem;">${escapeHtml(f.ocr_source || "Extracted text")} · ${Math.round(Number(f.ocr_confidence || 0) * 100)}% extraction confidence</small>` : ""}
        </td>
        <td>${this.certStatusBadge(f.status)}</td>
      </tr>`).join("");

    const checkRows = (r.checks || []).map(c => `
      <tr>
        <td>${escapeHtml(c.check)}</td>
        <td>${this.certStatusBadge(c.status)}</td>
        <td style="color:var(--text-muted);">${escapeHtml(c.detail)}</td>
      </tr>`).join("");

    const mismatches = (r.mismatches || []).map(m => `
      <div class="cert-mismatch-item ${m.severity === "HIGH" ? "high" : ""}">
        <div class="title">${escapeHtml(m.label)} — ${escapeHtml(m.status)} (${escapeHtml(m.source)})</div>
        <div class="detail">${escapeHtml(m.message)}</div>
      </div>`).join("");

    const findings = (r.findings || []).map(f => `
      <div class="cert-mismatch-item ${f.severity === "HIGH" ? "high" : ""}" style="${f.severity === "SUCCESS" ? "border-left-color:var(--emerald);background:#ecfdf5;" : ""}">
        <div class="title">${escapeHtml(f.severity)} — ${escapeHtml(f.title)}</div>
        <div class="detail">${escapeHtml(f.detail)}</div>
      </div>`).join("");

    const recommendations = (r.recommendations || []).map(x => `<li style="margin-bottom:0.3rem;">${escapeHtml(x)}</li>`).join("");

    const tamper = r.tampering || {};
    const visual = tamper.visual || {};
    const ela = tamper.ela || {};
    const metadata = tamper.metadata || {};
    const fonts = tamper.fonts || {};
    const unicode = tamper.unicode || {};
    const quality = tamper.image_quality || {};

    const visualBlock = visual.performed
      ? `<div style="font-size:0.8rem;color:var(--text-body);">
           SSIM: <strong>${escapeHtml(visual.ssim_score)}</strong> · altered area:
           <strong>${escapeHtml(visual.tampered_area_pct)}%</strong> ·
           ${visual.has_visual_tampering ? '<span style="color:var(--rose);font-weight:700;">visual differences detected</span>' : '<span style="color:var(--emerald);font-weight:700;">visually consistent</span>'}
           ${visual.heatmap_base64 ? `<details style="margin-top:0.4rem;"><summary style="cursor:pointer;color:var(--primary);font-weight:600;">Show SSIM heatmap</summary><img class="cert-evidence-thumb" src="${escapeHtml(visual.heatmap_base64)}" alt="SSIM tamper heatmap"></details>` : ""}
         </div>`
      : `<div style="font-size:0.8rem;color:var(--text-muted);">${escapeHtml(visual.reason || "No master reference available for visual comparison.")}</div>`;

    const elaBlock = ela.performed
      ? `<div style="font-size:0.8rem;color:var(--text-body);">
           Mean diff: <strong>${escapeHtml(ela.mean_difference)}</strong> · p99:
           <strong>${escapeHtml(ela.p99_difference)}</strong> · high-error ratio:
           <strong>${(Number(ela.high_error_ratio || 0) * 100).toFixed(2)}%</strong> ·
           ${ela.suspicious ? '<span style="color:var(--amber);font-weight:700;">review suggested</span>' : '<span style="color:var(--emerald);font-weight:700;">no strong anomaly</span>'}
           ${ela.heatmap_data_url ? `<details style="margin-top:0.4rem;"><summary style="cursor:pointer;color:var(--primary);font-weight:600;">Show ELA heatmap</summary><img class="cert-evidence-thumb" src="${escapeHtml(ela.heatmap_data_url)}" alt="Error Level Analysis heatmap"></details>` : ""}
         </div>`
      : `<div style="font-size:0.8rem;color:var(--text-muted);">${escapeHtml(ela.reason || "ELA not available.")}</div>`;

    const metadataFlags = (metadata.flags || []).map(f => `<div style="font-size:0.78rem;color:var(--amber);">⚠ ${escapeHtml(f.title)} — ${escapeHtml(f.detail)}</div>`).join("") || `<div style="font-size:0.78rem;color:var(--emerald);">No metadata anomalies detected.</div>`;
    const fontAnomalies = (fonts.anomalies || []).map(a => `<div style="font-size:0.78rem;color:var(--amber);">⚠ ${escapeHtml(a.detail)}</div>`).join("") || `<div style="font-size:0.78rem;color:var(--emerald);">No font/layout anomalies detected.</div>`;

    resultDiv.innerHTML = `
      <div class="cert-verdict-banner ${cls}">
        <div class="cert-verdict-icon">${icon}</div>
        <div style="flex:1;min-width:0;">
          <div class="cert-verdict-title">${escapeHtml(verdict)}</div>
          <div class="cert-verdict-sub">${escapeHtml(r.summary || "")}</div>
        </div>
      </div>

      <div class="cert-score-row">
        <div style="font-size:0.76rem;font-weight:700;color:var(--text-muted);min-width:74px;">Trust score</div>
        <div class="cert-score-bar"><div class="cert-score-fill" style="width:${Math.max(0, Math.min(100, trust))}%;background:${scoreColor};"></div></div>
        <div class="cert-score-label" style="color:${scoreColor};">${trust}/100</div>
        <div style="font-size:0.76rem;font-weight:700;color:var(--text-muted);">Risk ${risk}/100</div>
      </div>

      <div class="cert-result-grid">
        ${kv("Trusted record", registry.found ? registry.cert_id : "Not found")}
        ${kv("Registry recipient", registry.recipient_name)}
        ${kv("Issuer", registry.issuer)}
        ${kv("Issue date", registry.issue_date)}
        ${kv("QR status", qr.detected ? `${qr.format}${qr.signature_valid ? " · signature valid" : ""}` : "No QR detected")}
        ${kv("QR certificate ID", qr.cert_id)}
        ${kv("SHA-256 check", hash.status === "MATCH" ? "MATCH — byte-identical master" : hash.status === "MISMATCH" ? "MISMATCH" : "Not available")}
        ${kv("Uploaded SHA-256", file.sha256, true)}
        ${kv("OCR engine", `${ocr.engine || "n/a"} · ${ocr.confidence ?? 0}% confidence`)}
        ${kv("File", `${file.filename || r.filename || "—"} · ${((file.size_bytes || 0) / 1024).toFixed(1)} KB`)}
      </div>

      <div class="cert-section-title">Field-by-field comparison</div>
      <div style="overflow-x:auto;">
        <table class="cert-table">
          <thead><tr><th>Field</th><th>Trusted registry</th><th>QR payload</th><th>Printed / OCR</th><th>Status</th></tr></thead>
          <tbody>${fieldRows || `<tr><td colspan="5" style="color:var(--text-muted);">No fields available.</td></tr>`}</tbody>
        </table>
      </div>

      ${mismatches ? `<div class="cert-section-title">Mismatch details</div>${mismatches}` : ""}

      <div class="cert-section-title">Verification checklist</div>
      <div style="overflow-x:auto;">
        <table class="cert-table">
          <thead><tr><th>Check</th><th>Status</th><th>Detail</th></tr></thead>
          <tbody>${checkRows}</tbody>
        </table>
      </div>

      <div class="cert-section-title">Tampering &amp; forensic signals</div>
      <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:0.7rem;">
        <div class="cert-kv"><div class="k">Visual integrity vs master</div><div class="v" style="font-weight:400;">${visualBlock}</div></div>
        <div class="cert-kv"><div class="k">Error Level Analysis (ELA)</div><div class="v" style="font-weight:400;">${elaBlock}</div></div>
        <div class="cert-kv"><div class="k">Metadata forensics</div><div class="v" style="font-weight:400;">${metadataFlags}<div style="color:var(--text-muted);font-size:0.72rem;margin-top:0.25rem;">Producer: ${escapeHtml(metadata.producer || "—")} · Creator: ${escapeHtml(metadata.creator || "—")}</div></div></div>
        <div class="cert-kv"><div class="k">Font &amp; layout</div><div class="v" style="font-weight:400;">${fontAnomalies}</div></div>
        <div class="cert-kv"><div class="k">Unicode integrity</div><div class="v" style="font-weight:400;">Homoglyphs: <strong>${escapeHtml(unicode.homoglyph_count ?? 0)}</strong> · Zero-width: <strong>${escapeHtml(unicode.zero_width_count ?? 0)}</strong></div></div>
        <div class="cert-kv"><div class="k">Image quality</div><div class="v" style="font-weight:400;">${escapeHtml(quality.quality || "n/a")} · Laplacian variance ${escapeHtml(quality.laplacian_variance ?? "—")}</div></div>
      </div>

      ${findings ? `<div class="cert-section-title">Findings</div>${findings}` : ""}
      ${recommendations ? `<div class="cert-section-title">Recommended actions</div><ul style="margin:0 0 0 1.1rem;padding:0;font-size:0.8rem;color:var(--text-body);">${recommendations}</ul>` : ""}

      ${ocr.text ? `<details style="margin-top:0.8rem;"><summary style="cursor:pointer;color:var(--primary);font-size:0.78rem;font-weight:600;">Show extracted OCR / PDF text</summary><pre style="white-space:pre-wrap;word-break:break-word;font-size:0.72rem;background:var(--bg-surface-2);border:1px solid var(--border-light);border-radius:8px;padding:0.6rem;margin-top:0.4rem;max-height:240px;overflow:auto;">${escapeHtml(ocr.text)}</pre></details>` : ""}

      ${qr.raw_text ? `<details style="margin-top:0.5rem;"><summary style="cursor:pointer;color:var(--primary);font-size:0.78rem;font-weight:600;">Show raw QR payload</summary><pre style="white-space:pre-wrap;word-break:break-all;font-size:0.7rem;background:var(--bg-surface-2);border:1px solid var(--border-light);border-radius:8px;padding:0.6rem;margin-top:0.4rem;max-height:180px;overflow:auto;">${escapeHtml(qr.raw_text)}</pre></details>` : ""}

      <div class="cert-report-actions">
        <a class="btn btn-primary" href="${r.report_url}" target="_blank" rel="noopener" style="text-decoration:none;">Download verification report (PDF)</a>
        <a class="btn btn-secondary" href="${r.file_url}" target="_blank" rel="noopener" style="text-decoration:none;">Open uploaded file</a>
        <button class="btn btn-ghost" onclick="app.refreshCertificateVerificationHistory()">Refresh history</button>
      </div>
    `;
  },

  async refreshCertificateVerificationHistory() {
    const tbody = document.getElementById("cert-verification-history-tbody");
    if (!tbody) return;
    try {
      const rows = await api.getCertificateVerifications(25);
      if (!rows || rows.length === 0) {
        tbody.innerHTML = `<tr><td colspan="6" style="text-align:center;padding:1.5rem;color:var(--text-muted);">No certificate verification runs yet</td></tr>`;
        return;
      }
      tbody.innerHTML = rows.map(row => {
        const when = row.created_at ? new Date(row.created_at).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" }) : "—";
        const verdict = String(row.verdict || "INVALID").toUpperCase();
        const trust = Number(row.trust_score || 0);
        const color = verdict === "VERIFIED" ? "var(--emerald)" : verdict === "SUSPICIOUS" ? "var(--amber)" : "var(--rose)";
        return `<tr style="border-bottom:1px solid var(--border-light);">
          <td style="padding:0.55rem 0.75rem;color:var(--text-body);max-width:220px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;" title="${escapeHtml(row.uploaded_filename)}">${escapeHtml(row.uploaded_filename)}</td>
          <td style="padding:0.55rem 0.75rem;color:var(--primary);font-weight:600;">${escapeHtml(row.cert_id || "—")}</td>
          <td style="padding:0.55rem 0.75rem;text-align:center;">${this.certStatusBadge(verdict)}</td>
          <td style="padding:0.55rem 0.75rem;text-align:center;font-weight:700;color:${color};">${trust}/100</td>
          <td style="padding:0.55rem 0.75rem;color:var(--text-muted);white-space:nowrap;">${when}</td>
          <td style="padding:0.55rem 0.75rem;white-space:nowrap;">
            <button onclick="app.viewCertificateVerification('${escapeHtml(row.id)}')" style="background:var(--primary-tint);border:1px solid var(--border-medium);color:var(--primary);padding:0.25rem 0.6rem;border-radius:6px;cursor:pointer;font-size:0.74rem;font-weight:600;">View</button>
            <a href="${row.report_url}" target="_blank" rel="noopener" style="display:inline-block;margin-left:0.3rem;background:var(--bg-surface-2);border:1px solid var(--border-light);color:var(--text-body);padding:0.25rem 0.6rem;border-radius:6px;text-decoration:none;font-size:0.74rem;font-weight:600;">PDF</a>
            <button onclick="app.deleteCertificateVerification('${escapeHtml(row.id)}')" style="margin-left:0.3rem;background:var(--rose-tint);border:1px solid var(--rose-border);color:#be123c;padding:0.25rem 0.55rem;border-radius:6px;cursor:pointer;font-size:0.74rem;font-weight:600;">Delete</button>
          </td>
        </tr>`;
      }).join("");
    } catch (err) {
      tbody.innerHTML = `<tr><td colspan="6" style="text-align:center;padding:1rem;color:var(--rose);">${escapeHtml(err.message)}</td></tr>`;
    }
  },

  async viewCertificateVerification(verificationId) {
    try {
      const report = await api.getCertificateVerification(verificationId);
      const resultDiv = document.getElementById("cert-verify-result");
      resultDiv.style.display = "";
      this.renderCertificateVerification(report);
      document.getElementById("cert-ai-verify-card").scrollIntoView({ behavior: "smooth", block: "start" });
    } catch (err) {
      this.showToast("Could not load report: " + err.message, "error");
    }
  },

  async deleteCertificateVerification(verificationId) {
    if (!confirm("Delete this verification run and its uploaded file?")) return;
    try {
      await api.deleteCertificateVerification(verificationId);
      this.showToast("Verification run deleted.", "success");
      await this.refreshCertificateVerificationHistory();
    } catch (err) {
      this.showToast("Delete failed: " + err.message, "error");
    }
  },

  async refreshCertificateRegistry() {
    const tbody = document.getElementById("cert-registry-tbody");
    try {
      const certs = await api.getCertificates();
      if (!certs || certs.length === 0) {
        tbody.innerHTML = `<tr><td colspan="7" style="text-align:center;padding:2rem;color:var(--text-muted);">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" style="width:28px;height:28px;opacity:0.4;display:block;margin:0 auto 0.5rem;"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg>
          No certificates registered yet — upload a master certificate above to add one.
        </td></tr>`;
        return;
      }
      tbody.innerHTML = certs.map(c => {
        const certId = c.cert_id || c.certificate_id || "—";
        const regAt = c.registered_at ? new Date(c.registered_at).toLocaleString("en-IN", {dateStyle:"medium", timeStyle:"short"}) : "—";
        return `<tr style="border-bottom:1px solid var(--border-light);transition:background 0.15s;" onmouseover="this.style.background='var(--bg-hover)'" onmouseout="this.style.background=''">
          <td style="padding:0.55rem 0.75rem;color:var(--primary);font-weight:700;white-space:nowrap;">${escapeHtml(certId)}</td>
          <td style="padding:0.55rem 0.75rem;color:var(--text-heading);">${escapeHtml(c.recipient_name || "—")}</td>
          <td style="padding:0.55rem 0.75rem;color:var(--text-body);font-size:0.8rem;">${escapeHtml(c.issuer || "—")}</td>
          <td style="padding:0.55rem 0.75rem;color:var(--text-muted);font-size:0.8rem;">${escapeHtml(c.program || "—")}</td>
          <td style="padding:0.55rem 0.75rem;color:var(--text-muted);white-space:nowrap;">${escapeHtml(c.issue_date || "—")}</td>
          <td style="padding:0.55rem 0.75rem;color:var(--text-muted);white-space:nowrap;">${regAt}</td>
          <td style="padding:0.55rem 0.75rem;white-space:nowrap;">
            <button onclick="app.verifyRegisteredCertificate('${escapeHtml(certId)}')" style="background:var(--primary-tint);border:1px solid var(--border-medium);color:var(--primary);padding:0.25rem 0.6rem;border-radius:6px;cursor:pointer;font-size:0.74rem;font-weight:600;">Verify file</button>
            <button onclick="app.openCertificateQr('${escapeHtml(certId)}')" style="margin-left:0.3rem;background:var(--bg-surface-2);border:1px solid var(--border-light);color:var(--text-body);padding:0.25rem 0.6rem;border-radius:6px;cursor:pointer;font-size:0.74rem;font-weight:600;">QR</button>
            <button onclick="app.lookupCertificateById('${escapeHtml(certId)}')" style="margin-left:0.3rem;background:var(--bg-surface-2);border:1px solid var(--border-light);color:var(--text-body);padding:0.25rem 0.6rem;border-radius:6px;cursor:pointer;font-size:0.74rem;font-weight:600;">ID check</button>
          </td>
        </tr>`;
      }).join("");
    } catch (err) {
      tbody.innerHTML = `<tr><td colspan="7" style="text-align:center;padding:1rem;color:var(--rose);">${escapeHtml(err.message)}</td></tr>`;
    }
  },

  async verifyRegisteredCertificate(certId) {
    try {
      const res = await fetch(`/api/certificates/${encodeURIComponent(certId)}/master`);
      if (!res.ok) {
        const errData = await res.json().catch(() => ({}));
        throw new Error(errData.detail || "No master file is stored for this certificate.");
      }
      const blob = await res.blob();
      const ext = blob.type === "application/pdf" ? "pdf" : blob.type === "image/png" ? "png" : "jpg";
      const file = new File([blob], `${certId}_master.${ext}`, { type: blob.type || "application/octet-stream" });
      const input = document.getElementById("cert-verify-file");
      try {
        const dt = new DataTransfer();
        dt.items.add(file);
        input.files = dt.files;
      } catch (err) {
        console.warn("Could not attach master file:", err);
      }
      const meta = document.getElementById("cert-verify-file-meta");
      if (meta) {
        meta.style.display = "";
        meta.innerHTML = `<strong>${escapeHtml(file.name)}</strong> · ${(file.size / 1024).toFixed(1)} KB · loaded from trusted registry`;
      }
      document.getElementById("cert-verify-id-hint").value = certId;
      await this.verifyCertificateFile();
    } catch (err) {
      document.getElementById("cert-verify-id-hint").value = certId;
      document.getElementById("cert-ai-verify-card").scrollIntoView({ behavior: "smooth", block: "start" });
      this.showToast(err.message + " Upload the certificate file manually.", "info");
    }
  },

  openCertificateQr(certId) {
    window.open(`/api/certificates/${encodeURIComponent(certId)}/qr.png`, "_blank", "noopener");
  },

  lookupCertificateById(certId) {
    const input = document.getElementById("cert-lookup-id");
    if (input) input.value = certId;
    this.lookupCertificate();
  },

  /** Called from registry table Verify button — fills lookup input and runs verification */
  verifyFromRow(certId) {
    const inp = document.getElementById("cert-lookup-id");
    if (inp) inp.value = certId;
    this.lookupCertificate();
    // Scroll to verification section
    const section = document.getElementById("cert-lookup-result");
    if (section) setTimeout(() => section.scrollIntoView({behavior:"smooth", block:"center"}), 150);
  },

  async lookupCertificate() {
    const certId = (document.getElementById("cert-lookup-id").value || "").trim();
    const resultDiv = document.getElementById("cert-lookup-result");
    if (!certId) {
      this.showToast("Enter a Certificate ID to verify.", "error");
      return;
    }

    resultDiv.style.display = "";
    resultDiv.style.padding = "1rem";
    resultDiv.innerHTML = `<div style="display:flex;align-items:center;gap:0.6rem;color:var(--text-muted);">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="width:16px;height:16px;animation:spin 1s linear infinite;"><circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/></svg>
      Running cryptographic verification for <strong style="color:var(--text-primary);">${escapeHtml(certId)}</strong>…
    </div>`;

    try {
      const r = await api.verifyCertificate(certId);

      if (!r.found) {
        resultDiv.style.background = "rgba(239,68,68,0.07)";
        resultDiv.style.border = "1px solid rgba(239,68,68,0.25)";
        resultDiv.innerHTML = `
          <div style="display:flex;align-items:center;gap:0.5rem;margin-bottom:0.6rem;">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="width:20px;height:20px;color:var(--rose);flex-shrink:0;"><circle cx="12" cy="12" r="10"/><line x1="15" y1="9" x2="9" y2="15"/><line x1="9" y1="9" x2="15" y2="15"/></svg>
            <strong style="color:var(--rose);font-size:0.95rem;">Certificate Not Found</strong>
          </div>
          <div style="color:var(--text-muted);font-size:0.83rem;">No certificate with ID <code style="color:var(--rose);">"${escapeHtml(certId)}"</code> exists in this DocuTrace registry. It may be fraudulent, forged, or issued by a different system.</div>`;
        return;
      }

      const isValid = r.valid && r.signature_valid;
      const bg = isValid ? "rgba(16,185,129,0.07)" : "rgba(239,68,68,0.07)";
      const border = isValid ? "1px solid rgba(16,185,129,0.25)" : "1px solid rgba(239,68,68,0.25)";
      const verdictColor = isValid ? "var(--emerald)" : "var(--rose)";
      const verdictIcon = isValid
        ? `<path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/>`
        : `<circle cx="12" cy="12" r="10"/><line x1="15" y1="9" x2="9" y2="15"/><line x1="9" y1="9" x2="15" y2="15"/>`;
      const verdictLabel = isValid ? "AUTHENTIC — Cryptographic Seal Valid" : "VERIFICATION FAILED — Signature Invalid";

      // Build checklist rows
      const checks = (r.checks || []).map(ck => {
        const icon = ck.status === "PASS"
          ? `<span style="color:var(--emerald);font-weight:700;">&#10003;</span>`
          : ck.status === "FAIL"
          ? `<span style="color:var(--rose);font-weight:700;">&#10007;</span>`
          : `<span style="color:var(--amber);font-weight:700;">&#9888;</span>`;
        const color = ck.status === "PASS" ? "var(--emerald)" : ck.status === "FAIL" ? "var(--rose)" : "var(--amber)";
        return `<tr style="border-bottom:1px solid rgba(255,255,255,0.05);">
          <td style="padding:0.4rem 0.5rem;">${icon}</td>
          <td style="padding:0.4rem 0.5rem;font-weight:600;color:${color};font-size:0.8rem;">${escapeHtml(ck.check)}</td>
          <td style="padding:0.4rem 0.5rem;color:var(--text-muted);font-size:0.78rem;">${escapeHtml(ck.detail)}</td>
        </tr>`;
      }).join("");

      resultDiv.style.background = bg;
      resultDiv.style.border = border;
      resultDiv.innerHTML = `
        <div style="display:flex;align-items:center;gap:0.5rem;margin-bottom:1rem;">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="width:22px;height:22px;color:${verdictColor};flex-shrink:0;">${verdictIcon}</svg>
          <strong style="color:${verdictColor};font-size:1rem;">${verdictLabel}</strong>
        </div>

        <div style="display:grid;grid-template-columns:1fr 1fr;gap:0.5rem;margin-bottom:1rem;font-size:0.82rem;">
          <div style="background:rgba(255,255,255,0.03);padding:0.5rem 0.75rem;border-radius:7px;">
            <div style="color:var(--text-muted);font-size:0.72rem;margin-bottom:0.2rem;font-weight:600;">CERTIFICATE ID</div>
            <div style="color:var(--indigo);font-weight:700;">${escapeHtml(r.cert_id)}</div>
          </div>
          <div style="background:rgba(255,255,255,0.03);padding:0.5rem 0.75rem;border-radius:7px;">
            <div style="color:var(--text-muted);font-size:0.72rem;margin-bottom:0.2rem;font-weight:600;">RECIPIENT</div>
            <div style="color:var(--text-primary);font-weight:600;">${escapeHtml(r.recipient_name || "—")}</div>
          </div>
          <div style="background:rgba(255,255,255,0.03);padding:0.5rem 0.75rem;border-radius:7px;">
            <div style="color:var(--text-muted);font-size:0.72rem;margin-bottom:0.2rem;font-weight:600;">PROGRAM</div>
            <div style="color:var(--text-primary);">${escapeHtml(r.program || "—")}</div>
          </div>
          <div style="background:rgba(255,255,255,0.03);padding:0.5rem 0.75rem;border-radius:7px;">
            <div style="color:var(--text-muted);font-size:0.72rem;margin-bottom:0.2rem;font-weight:600;">ISSUE DATE</div>
            <div style="color:var(--text-primary);">${escapeHtml(r.issue_date || "—")}</div>
          </div>
          <div style="grid-column:1/-1;background:rgba(255,255,255,0.03);padding:0.5rem 0.75rem;border-radius:7px;">
            <div style="color:var(--text-muted);font-size:0.72rem;margin-bottom:0.2rem;font-weight:600;">DOCUMENT SHA-256 FINGERPRINT</div>
            <code style="color:var(--cyan);font-size:0.72rem;word-break:break-all;">${escapeHtml(r.doc_sha256 || "—")}</code>
          </div>
        </div>

        <div style="margin-bottom:0.75rem;">
          <div style="color:var(--text-muted);font-size:0.72rem;margin-bottom:0.4rem;font-weight:700;letter-spacing:0.04em;">VERIFICATION CHECKLIST</div>
          <table style="width:100%;border-collapse:collapse;font-size:0.81rem;">
            <tbody>${checks}</tbody>
          </table>
        </div>

        <div style="color:var(--text-muted);font-size:0.75rem;border-top:1px solid rgba(255,255,255,0.07);padding-top:0.5rem;margin-top:0.5rem;">
          🔑 Local signing-key fingerprint: <code style="color:var(--violet);">${escapeHtml((r.public_key_fingerprint||"").substring(0,32))}\u2026</code>
          &nbsp;|&nbsp; Algorithm: HMAC-SHA256
          &nbsp;|&nbsp; Sealed: ${r.registered_at ? new Date(r.registered_at).toLocaleString("en-IN") : "—"}
        </div>`;
    } catch (err) {
      resultDiv.style.background = "rgba(239,68,68,0.07)";
      resultDiv.style.border = "1px solid rgba(239,68,68,0.25)";
      resultDiv.innerHTML = `<span style="color:var(--rose);">Error: ${escapeHtml(err.message)}</span>`;
    }
  }
};

// Expose app and scenario runner globally for inline onclick handlers and external callers
window.app = app;
window.loadAndRunScenario = function(scenarioKey) {
  return app.loadAndRunScenario(scenarioKey);
};
