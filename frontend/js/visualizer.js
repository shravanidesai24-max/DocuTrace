/**
 * DocuTrace — Interactive Analysis Visualizer
 * Renders live highlighted text matches, prefix index tables, rolling window
 * scans, paraphrase alignment grids, set overlaps, outline sequences, and fingerprint comparisons.
 */

const visualizer = {
  container: null,

  init(containerId) {
    this.container = document.getElementById(containerId);
  },

  _esc(str) {
    if (str === null || str === undefined) return "";
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#039;");
  },

  _highlightMatches(sourceText, matches, patternLen) {
    if (!sourceText) return '<span style="color:var(--text-muted);">No source text entered.</span>';
    if (!matches || matches.length === 0 || !patternLen) {
      return this._esc(sourceText);
    }
    const sorted = [...matches].sort((a, b) => a - b);
    let out = "";
    let cursor = 0;
    for (const startIdx of sorted) {
      if (startIdx < cursor) continue;
      if (startIdx > cursor) {
        out += this._esc(sourceText.slice(cursor, startIdx));
      }
      const endIdx = Math.min(sourceText.length, startIdx + patternLen);
      out += `<mark class="viz-match-mark">${this._esc(sourceText.slice(startIdx, endIdx))}</mark>`;
      cursor = endIdx;
    }
    if (cursor < sourceText.length) {
      out += this._esc(sourceText.slice(cursor));
    }
    return out;
  },

  renderKMP(data, sourceText = "") {
    if (!this.container) return;
    const lps = data.lps || [];
    const pattern = data.pattern || "";
    const matches = data.matches || [];
    const trace = data.search_trace || [];
    const patPreview = pattern.slice(0, 32);

    const highlightedHtml = this._highlightMatches(sourceText, matches, pattern.length);

    let html = `
      <div class="viz-section">
        <div class="viz-header-row">
          <div>
            <h4 style="color:var(--text-primary); font-size:1.05rem; font-weight:700; margin:0 0 0.25rem 0;">Exact Phrase Matching &amp; Prefix Index</h4>
            <p style="font-size:0.82rem; color:var(--text-muted); margin:0;">
              Highlights exact phrase occurrences in the source document and builds a prefix jump index so mismatched characters never require re-scanning earlier text.
            </p>
          </div>
          <span class="viz-mode-badge">Exact Phrase Engine</span>
        </div>

        <div class="viz-kpi-strip">
          <div class="viz-kpi-card">
            <div class="viz-kpi-label">Matches Found</div>
            <div class="viz-kpi-value" style="color:var(--emerald);">${matches.length}</div>
          </div>
          <div class="viz-kpi-card">
            <div class="viz-kpi-label">Positions</div>
            <div class="viz-kpi-value" style="color:var(--indigo); font-size:0.95rem;">${matches.length ? matches.map(i => `#${i}`).join(", ") : "None"}</div>
          </div>
          <div class="viz-kpi-card">
            <div class="viz-kpi-label">Character Checks</div>
            <div class="viz-kpi-value" style="color:var(--cyan);">${data.comparisons ?? 0}</div>
          </div>
          <div class="viz-kpi-card">
            <div class="viz-kpi-label">Scan Time</div>
            <div class="viz-kpi-value">${data.time_ms ?? 0} ms</div>
          </div>
        </div>

        <div>
          <div style="font-size:0.78rem; font-weight:700; color:var(--text-muted); text-transform:uppercase; letter-spacing:0.04em; margin-bottom:0.4rem;">Detected Phrase Highlight in Source Text</div>
          <div class="viz-source-preview">${highlightedHtml}</div>
        </div>

        <div>
          <div style="font-size:0.78rem; font-weight:700; color:var(--text-muted); text-transform:uppercase; letter-spacing:0.04em; margin-bottom:0.4rem;">
            Prefix Jump Table ${pattern.length > 32 ? "(First 32 characters shown)" : ""}
          </div>
          <div class="lps-table-wrapper">
            <table class="lps-matrix-table">
              <tr>
                <td class="lps-cell">Position</td>
                ${patPreview.split("").map((_, idx) => `<td class="lps-cell lps-header">${idx}</td>`).join("")}
              </tr>
              <tr>
                <td class="lps-cell">Character</td>
                ${patPreview.split("").map(ch => `<td class="lps-cell lps-char">${ch === " " ? "&blank;" : this._esc(ch)}</td>`).join("")}
              </tr>
              <tr>
                <td class="lps-cell">Prefix Score</td>
                ${lps.slice(0, 32).map(val => `<td class="lps-cell lps-val">${val}</td>`).join("")}
              </tr>
            </table>
          </div>
        </div>

        <div>
          <div style="font-size:0.78rem; font-weight:700; color:var(--text-muted); text-transform:uppercase; letter-spacing:0.04em; margin-bottom:0.4rem;">Step-by-Step Scan Trace (First ${Math.min(trace.length, 15)} Steps)</div>
          <div style="display:flex; flex-direction:column; gap:0.4rem; max-height:220px; overflow-y:auto;">
            ${trace.slice(0, 15).map(step => `
              <div style="background:#ffffff; border:1px solid var(--border-light); padding:0.45rem 0.75rem; border-radius:8px; font-size:0.79rem; display:flex; justify-content:space-between; gap:0.5rem; border-left:4px solid ${step.status === 'match' ? 'var(--cyan)' : (step.status === 'full_match' ? 'var(--emerald)' : 'var(--rose)')};">
                <span style="color:var(--text-primary); font-weight:500;">Source [${step.text_idx}] '${this._esc(step.char_text || '')}' vs Target [${step.pat_idx}] '${this._esc(step.char_pat || '')}'</span>
                <span style="color:${step.status === 'match' ? 'var(--cyan)' : (step.status === 'full_match' ? 'var(--emerald)' : 'var(--text-muted)')}; font-weight:700;">${this._esc(step.action)}</span>
              </div>
            `).join("")}
          </div>
        </div>
      </div>
    `;

    this.container.innerHTML = html;
  },

  renderRabinKarp(data, sourceText = "") {
    if (!this.container) return;
    const steps = data.trace_steps || [];
    const pattern = data.pattern || "";
    const matches = data.matches || [];
    const highlightedHtml = this._highlightMatches(sourceText, matches, pattern.length);

    let html = `
      <div class="viz-section">
        <div class="viz-header-row">
          <div>
            <h4 style="color:var(--text-primary); font-size:1.05rem; font-weight:700; margin:0 0 0.25rem 0;">Passage Detection &amp; Sliding Fingerprint Scan</h4>
            <p style="font-size:0.82rem; color:var(--text-muted); margin:0;">
              Slides a fixed-width inspection window across the document and computes a numeric fingerprint for each window — checking exact text only when fingerprints match.
            </p>
          </div>
          <span class="viz-mode-badge">Rolling Fingerprint Engine</span>
        </div>

        <div class="viz-kpi-strip">
          <div class="viz-kpi-card">
            <div class="viz-kpi-label">Target Fingerprint</div>
            <div class="viz-kpi-value" style="color:var(--indigo); font-family:var(--font-mono);">${data.pattern_hash ?? "—"}</div>
          </div>
          <div class="viz-kpi-card">
            <div class="viz-kpi-label">Exact Matches</div>
            <div class="viz-kpi-value" style="color:var(--emerald);">${data.match_count ?? 0}</div>
          </div>
          <div class="viz-kpi-card">
            <div class="viz-kpi-label">Hash Collisions</div>
            <div class="viz-kpi-value" style="color:var(--amber);">${data.spurious_hits ?? 0}</div>
          </div>
          <div class="viz-kpi-card">
            <div class="viz-kpi-label">Windows Scanned</div>
            <div class="viz-kpi-value">${data.hash_calculations ?? steps.length}</div>
          </div>
        </div>

        <div>
          <div style="font-size:0.78rem; font-weight:700; color:var(--text-muted); text-transform:uppercase; letter-spacing:0.04em; margin-bottom:0.4rem;">Matched Passage in Source Text</div>
          <div class="viz-source-preview">${highlightedHtml}</div>
        </div>

        <div>
          <div style="font-size:0.78rem; font-weight:700; color:var(--text-muted); text-transform:uppercase; letter-spacing:0.04em; margin-bottom:0.4rem;">Sliding Window Fingerprints (First ${Math.min(steps.length, 25)})</div>
          <div class="rk-slide-viewer">
            ${steps.slice(0, 25).map(step => `
              <div class="rk-step-row ${step.exact_match ? 'is-match' : ''}">
                <span style="color:var(--text-muted); min-width:74px; font-weight:600;">Win [${step.window_idx}]</span>
                <span class="rk-window-text">"${this._esc(step.window_text)}"</span>
                <span class="rk-hash-badge">Fingerprint: ${step.window_hash}</span>
                ${step.exact_match
                  ? '<span style="color:var(--emerald); font-weight:700; margin-left:auto;">✓ EXACT MATCH</span>'
                  : (step.spurious_hit
                    ? '<span style="color:var(--amber); font-weight:700; margin-left:auto;">Hash Collision (Diff Text)</span>'
                    : '<span style="color:var(--text-muted); margin-left:auto;">Different</span>')}
              </div>
            `).join("")}
          </div>
        </div>
      </div>
    `;

    this.container.innerHTML = html;
  },

  renderEditDistance(data) {
    if (!this.container) return;
    const matrixData = data.dp_matrix;
    const ops = data.operations || {};
    const alignment = data.alignment || [];

    let matrixHtml = "";
    if (matrixData && matrixData.matrix) {
      const rows = matrixData.row_headers || [];
      const cols = matrixData.col_headers || [];
      const mat = matrixData.matrix;
      const pathSet = new Set((matrixData.path || []).map(p => `${p[0]},${p[1]}`));

      matrixHtml = `
        <div>
          <div style="font-size:0.78rem; font-weight:700; color:var(--text-muted); text-transform:uppercase; letter-spacing:0.04em; margin-bottom:0.4rem;">Word-by-Word Alignment Grid (Green Path = Best Match)</div>
          <div class="dp-matrix-container">
            <table class="dp-table">
              <thead>
                <tr>
                  <th>&epsilon;</th>
                  ${cols.map(c => `<th>${this._esc(c)}</th>`).join("")}
                </tr>
              </thead>
              <tbody>
                ${rows.map((r, i) => `
                  <tr>
                    <th>${this._esc(r)}</th>
                    ${mat[i].map((val, j) => {
                      const isPath = pathSet.has(`${i},${j}`);
                      return `<td class="dp-cell ${isPath ? 'in-path' : ''}">${val}</td>`;
                    }).join("")}
                  </tr>
                `).join("")}
              </tbody>
            </table>
          </div>
        </div>
      `;
    }

    let html = `
      <div class="viz-section">
        <div class="viz-header-row">
          <div>
            <h4 style="color:var(--text-primary); font-size:1.05rem; font-weight:700; margin:0 0 0.25rem 0;">Paraphrase &amp; Edit Distance Alignment</h4>
            <p style="font-size:0.82rem; color:var(--text-muted); margin:0;">
              Measures how many word substitutions, insertions, or deletions separate two passages so reworded/paraphrased copies are clearly exposed.
            </p>
          </div>
          <span class="viz-mode-badge">Paraphrase Alignment Engine</span>
        </div>

        <div class="viz-kpi-strip">
          <div class="viz-kpi-card">
            <div class="viz-kpi-label">Similarity Score</div>
            <div class="viz-kpi-value" style="color:var(--emerald);">${data.similarity_percentage ?? 0}%</div>
          </div>
          <div class="viz-kpi-card">
            <div class="viz-kpi-label">Edit Changes Needed</div>
            <div class="viz-kpi-value" style="color:var(--amber);">${data.edit_distance ?? 0}</div>
          </div>
          <div class="viz-kpi-card">
            <div class="viz-kpi-label">Matching Tokens</div>
            <div class="viz-kpi-value" style="color:var(--cyan);">${ops.matches || 0}</div>
          </div>
          <div class="viz-kpi-card">
            <div class="viz-kpi-label">Substitutions / Edits</div>
            <div class="viz-kpi-value" style="color:var(--rose);">${(ops.substitutions || 0) + (ops.insertions || 0) + (ops.deletions || 0)}</div>
          </div>
        </div>

        <div>
          <div style="font-size:0.78rem; font-weight:700; color:var(--text-muted); text-transform:uppercase; letter-spacing:0.04em; margin-bottom:0.4rem;">Token-Level Alignment Breakdown</div>
          <div style="display:flex; flex-wrap:wrap; gap:0.5rem; max-height:200px; overflow-y:auto; padding:0.8rem; background:#ffffff; border:1px solid var(--border-light); border-radius:10px;">
            ${alignment.map(item => `
              <span style="font-size:0.79rem; font-family:var(--font-mono); padding:0.28rem 0.6rem; border-radius:6px; ${
                item.type === 'equal' ? 'background:#ecfdf5; color:#065f46; border:1px solid #a7f3d0; font-weight:600;' :
                (item.type === 'substitution' ? 'background:#fffbeb; color:#b45309; border:1px solid #fde68a; font-weight:600;' :
                'background:#fff1f2; color:#be123c; border:1px solid #fecdd3; font-weight:600;')
              }">
                ${item.token1 ? this._esc(item.token1) : '&empty;'} &rarr; ${item.token2 ? this._esc(item.token2) : '&empty;'} (${this._esc(item.type)})
              </span>
            `).join("")}
          </div>
        </div>

        ${matrixHtml}
      </div>
    `;

    this.container.innerHTML = html;
  },

  renderJaccard(data) {
    if (!this.container) return;

    let html = `
      <div class="viz-section">
        <div class="viz-header-row">
          <div>
            <h4 style="color:var(--text-primary); font-size:1.05rem; font-weight:700; margin:0 0 0.25rem 0;">Vocabulary &amp; Shared Phrase Overlap</h4>
            <p style="font-size:0.82rem; color:var(--text-muted); margin:0;">
              Splits both texts into ${data.n_gram || 2}-word phrases and compares shared phrases against total unique phrases across both documents.
            </p>
          </div>
          <span class="viz-mode-badge">Phrase Overlap Engine</span>
        </div>

        <div class="viz-kpi-strip">
          <div class="viz-kpi-card">
            <div class="viz-kpi-label">Phrase Overlap</div>
            <div class="viz-kpi-value" style="color:var(--emerald);">${data.similarity_percentage ?? 0}%</div>
          </div>
          <div class="viz-kpi-card">
            <div class="viz-kpi-label">Shared Phrases</div>
            <div class="viz-kpi-value" style="color:var(--indigo);">${data.cardinality_intersection ?? 0}</div>
          </div>
          <div class="viz-kpi-card">
            <div class="viz-kpi-label">Total Unique Union</div>
            <div class="viz-kpi-value">${data.cardinality_union ?? 0}</div>
          </div>
          <div class="viz-kpi-card">
            <div class="viz-kpi-label">Divergence Distance</div>
            <div class="viz-kpi-value" style="color:var(--amber);">${data.jaccard_distance ?? 0}</div>
          </div>
        </div>

        <div class="venn-container">
          <div class="venn-card-box">
            <div class="venn-card-title">
              <span style="color:var(--cyan);">Unique to Document A</span>
              <span class="viz-mode-badge" style="padding:0.15rem 0.5rem;">${data.cardinality_A ?? 0} total</span>
            </div>
            <div class="shingle-tokens-cloud">
              ${(data.unique_to_A_samples || []).map(s => `<span class="shingle-tag">"${this._esc(s)}"</span>`).join("")}
              ${(data.unique_to_A_samples || []).length === 0 ? '<span style="color:var(--text-muted); font-size:0.8rem;">No phrases unique to Document A</span>' : ''}
            </div>
          </div>

          <div class="venn-card-box" style="border-color:rgba(16,185,129,0.45); background:#f0fdf4;">
            <div class="venn-card-title">
              <span style="color:#065f46;">Shared Phrases (Overlap)</span>
              <span class="viz-mode-badge" style="color:#065f46; background:#d1fae5; border-color:#6ee7b7; padding:0.15rem 0.5rem;">${data.cardinality_intersection ?? 0} shared</span>
            </div>
            <div class="shingle-tokens-cloud">
              ${(data.shared_samples || []).map(s => `<span class="shingle-tag intersect">"${this._esc(s)}"</span>`).join("")}
              ${(data.shared_samples || []).length === 0 ? '<span style="color:var(--text-muted); font-size:0.8rem;">No shared phrases detected</span>' : ''}
            </div>
          </div>

          <div class="venn-card-box">
            <div class="venn-card-title">
              <span style="color:var(--amber);">Unique to Document B</span>
              <span class="viz-mode-badge" style="padding:0.15rem 0.5rem;">${data.cardinality_B ?? 0} total</span>
            </div>
            <div class="shingle-tokens-cloud">
              ${(data.unique_to_B_samples || []).map(s => `<span class="shingle-tag">"${this._esc(s)}"</span>`).join("")}
              ${(data.unique_to_B_samples || []).length === 0 ? '<span style="color:var(--text-muted); font-size:0.8rem;">No phrases unique to Document B</span>' : ''}
            </div>
          </div>
        </div>
      </div>
    `;

    this.container.innerHTML = html;
  },

  renderLCS(data) {
    if (!this.container) return;
    const dp = data.dp_matrix || [];
    const seq1 = data.seq1_tokens || [];
    const seq2 = data.seq2_tokens || [];
    const lcsSeq = data.lcs_sequence || [];

    let tableHtml = "";
    if (dp.length > 0) {
      tableHtml = `
        <div>
          <div style="font-size:0.78rem; font-weight:700; color:var(--text-muted); text-transform:uppercase; letter-spacing:0.04em; margin-bottom:0.4rem;">Section Sequence Alignment Matrix</div>
          <div class="dp-matrix-wrapper">
            <table class="dp-grid-table">
              <thead>
                <tr>
                  <th class="dp-header-cell"></th>
                  <th class="dp-header-cell">&empty;</th>
                  ${seq2.map(tok => `<th class="dp-header-cell">${this._esc(tok)}</th>`).join("")}
                </tr>
              </thead>
              <tbody>
                ${dp.map((row, rIdx) => `
                  <tr>
                    <th class="dp-header-cell">${rIdx === 0 ? "&empty;" : this._esc(seq1[rIdx - 1])}</th>
                    ${row.map(val => `<td class="dp-cell ${val > 0 ? 'dp-match' : ''}">${val}</td>`).join("")}
                  </tr>
                `).join("")}
              </tbody>
            </table>
          </div>
        </div>
      `;
    }

    let html = `
      <div class="viz-section">
        <div class="viz-header-row">
          <div>
            <h4 style="color:var(--text-primary); font-size:1.05rem; font-weight:700; margin:0 0 0.25rem 0;">Document Outline &amp; Section Ordering Alignment</h4>
            <p style="font-size:0.82rem; color:var(--text-muted); margin:0;">
              Finds the longest ordered sequence of matching headings or sections between two documents even when extra sections are inserted in between.
            </p>
          </div>
          <span class="viz-mode-badge">Structural Outline Engine</span>
        </div>

        <div class="viz-kpi-strip">
          <div class="viz-kpi-card">
            <div class="viz-kpi-label">Structural Match</div>
            <div class="viz-kpi-value" style="color:var(--emerald);">${data.similarity_percentage ?? 0}%</div>
          </div>
          <div class="viz-kpi-card">
            <div class="viz-kpi-label">Aligned Sections</div>
            <div class="viz-kpi-value" style="color:var(--indigo);">${data.lcs_length ?? 0}</div>
          </div>
          <div class="viz-kpi-card">
            <div class="viz-kpi-label">Doc A Headings</div>
            <div class="viz-kpi-value">${data.seq1_length ?? seq1.length}</div>
          </div>
          <div class="viz-kpi-card">
            <div class="viz-kpi-label">Doc B Headings</div>
            <div class="viz-kpi-value">${data.seq2_length ?? seq2.length}</div>
          </div>
        </div>

        <div>
          <div style="font-size:0.78rem; font-weight:700; color:var(--text-muted); text-transform:uppercase; letter-spacing:0.04em; margin-bottom:0.4rem;">Matching Ordered Outline Sequence</div>
          <div style="display:flex; gap:0.5rem; flex-wrap:wrap; padding:0.75rem; background:#ffffff; border:1px solid var(--border-light); border-radius:10px;">
            ${lcsSeq.map((item, idx) => `<span class="shingle-tag intersect">${idx + 1}. ${this._esc(item)}</span>`).join("")}
            ${lcsSeq.length === 0 ? '<span style="color:var(--text-muted); font-size:0.82rem;">No matching ordered sections found</span>' : ''}
          </div>
        </div>

        ${tableHtml}
      </div>
    `;

    this.container.innerHTML = html;
  },

  renderMinHash(data) {
    if (!this.container) return;
    const sig1 = data.signature_1_sample || [];
    const sig2 = data.signature_2_sample || [];
    const sh1 = data.sample_shingles_doc1 || [];
    const sh2 = data.sample_shingles_doc2 || [];

    const slotCount = Math.min(sig1.length, sig2.length, 15);
    let matchSlots = 0;
    let slotsHtml = "";
    for (let i = 0; i < slotCount; i++) {
      const isSame = sig1[i] === sig2[i];
      if (isSame) matchSlots++;
      slotsHtml += `<div class="minhash-slot ${isSame ? 'match' : 'diff'}" title="Slot ${i + 1}: ${sig1[i]} vs ${sig2[i]}">${isSame ? '✓' : '·'}</div>`;
    }

    let html = `
      <div class="viz-section">
        <div class="viz-header-row">
          <div>
            <h4 style="color:var(--text-primary); font-size:1.05rem; font-weight:700; margin:0 0 0.25rem 0;">Fast Document Fingerprinting (MinHash &amp; LSH)</h4>
            <p style="font-size:0.82rem; color:var(--text-muted); margin:0;">
              Converts documents into compact numeric fingerprints so large submission batches can be grouped and screened almost instantaneously.
            </p>
          </div>
          <span class="viz-mode-badge">Batch Screening Engine</span>
        </div>

        <div class="viz-kpi-strip">
          <div class="viz-kpi-card">
            <div class="viz-kpi-label">Estimated Similarity</div>
            <div class="viz-kpi-value" style="color:var(--emerald);">${data.estimated_similarity_percentage ?? 0}%</div>
          </div>
          <div class="viz-kpi-card">
            <div class="viz-kpi-label">Total Hash Slots</div>
            <div class="viz-kpi-value" style="color:var(--indigo);">${data.num_permutations ?? 0}</div>
          </div>
          <div class="viz-kpi-card">
            <div class="viz-kpi-label">LSH Buckets / Bands</div>
            <div class="viz-kpi-value">${data.num_bands ?? 0} (${data.rows_per_band ?? 0} rows/band)</div>
          </div>
          <div class="viz-kpi-card">
            <div class="viz-kpi-label">Sample Slot Matches</div>
            <div class="viz-kpi-value" style="color:var(--cyan);">${matchSlots} / ${slotCount}</div>
          </div>
        </div>

        <div style="background:#ffffff; border:1px solid var(--border-light); border-radius:10px; padding:0.9rem;">
          <div style="font-size:0.78rem; font-weight:700; color:var(--text-muted); text-transform:uppercase; letter-spacing:0.04em;">
            Fingerprint Slot Alignment (Green = Identical Hash Slot Between Doc A &amp; Doc B)
          </div>
          <div class="minhash-band-grid">${slotsHtml}</div>
        </div>

        <div style="display:grid; grid-template-columns:repeat(auto-fit,minmax(260px,1fr)); gap:1rem;">
          <div style="background:#ffffff; border:1px solid var(--border-light); padding:0.85rem; border-radius:10px;">
            <strong style="font-size:0.84rem; color:var(--cyan);">Document A Signature Preview</strong>
            <div style="font-family:var(--font-mono); font-size:0.74rem; color:var(--text-muted); margin-top:0.35rem; word-break:break-all;">
              [${sig1.join(", ")}]
            </div>
            <div style="margin-top:0.6rem; display:flex; flex-wrap:wrap; gap:0.3rem;">
              ${sh1.slice(0, 6).map(s => `<span class="shingle-tag">"${this._esc(s)}"</span>`).join("")}
            </div>
          </div>

          <div style="background:#ffffff; border:1px solid var(--border-light); padding:0.85rem; border-radius:10px;">
            <strong style="font-size:0.84rem; color:var(--amber);">Document B Signature Preview</strong>
            <div style="font-family:var(--font-mono); font-size:0.74rem; color:var(--text-muted); margin-top:0.35rem; word-break:break-all;">
              [${sig2.join(", ")}]
            </div>
            <div style="margin-top:0.6rem; display:flex; flex-wrap:wrap; gap:0.3rem;">
              ${sh2.slice(0, 6).map(s => `<span class="shingle-tag">"${this._esc(s)}"</span>`).join("")}
            </div>
          </div>
        </div>
      </div>
    `;

    this.container.innerHTML = html;
  }
};
