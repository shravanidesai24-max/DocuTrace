"""
Longest Common Subsequence (LCS) Algorithm
DocuTrace - Structural Document Analysis and DAA Educational Framework
Implements dynamic programming recurrence from Research Paper Section IV-G:
  L(i, j) = 0 if i=0 or j=0
  L(i, j) = 1 + L(i-1, j-1) if A[i-1] == B[j-1]
  L(i, j) = max(L(i-1, j), L(i, j-1)) otherwise
Normalized structural similarity:
  Ss(A, B) = LCS(A, B) / max(|A|, |B|)
"""

import time
import re
from typing import List, Dict, Any, Tuple, Optional


def compute_lcs(
    seq1: List[str],
    seq2: List[str],
    include_matrix: bool = False,
    max_matrix_dim: int = 35
) -> Dict[str, Any]:
    """
    Computes the Longest Common Subsequence between two token sequences (e.g. headings or words).
    
    Returns:
      - lcs_length: Length of LCS
      - lcs_sequence: List of tokens in the common subsequence
      - similarity_score: Normalized score Ss(A, B) = LCS / max(|A|, |B|)
      - cell_computations: Number of table entries evaluated
      - time_ms: Execution duration in milliseconds
      - dp_matrix: Optional truncated 2D matrix for visualization
    """
    start_time = time.perf_counter()
    n = len(seq1)
    m = len(seq2)

    if n == 0 or m == 0:
        elapsed_ms = round((time.perf_counter() - start_time) * 1000, 4)
        return {
            "lcs_length": 0,
            "lcs_sequence": [],
            "similarity_score": 0.0,
            "similarity_percentage": 0.0,
            "seq1_length": n,
            "seq2_length": m,
            "cell_computations": 0,
            "time_ms": elapsed_ms,
            "dp_matrix": []
        }

    # 1. Initialize DP table (n+1) x (m+1)
    dp = [[0] * (m + 1) for _ in range(n + 1)]
    cell_computations = 0

    # 2. Fill DP table according to Paper recurrence
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            cell_computations += 1
            if seq1[i - 1].strip().lower() == seq2[j - 1].strip().lower():
                dp[i][j] = 1 + dp[i - 1][j - 1]
            else:
                dp[i][j] = max(dp[i - 1][j], dp[i][j - 1])

    lcs_length = dp[n][m]

    # 3. Traceback to reconstruct the actual sequence
    lcs_sequence = []
    i, j = n, m
    while i > 0 and j > 0:
        if seq1[i - 1].strip().lower() == seq2[j - 1].strip().lower():
            lcs_sequence.append(seq1[i - 1])
            i -= 1
            j -= 1
        elif dp[i - 1][j] >= dp[i][j - 1]:
            i -= 1
        else:
            j -= 1
    lcs_sequence.reverse()

    # 4. Normalized structural similarity (Equation 3 in paper)
    max_len = max(n, m)
    similarity = lcs_length / max_len if max_len > 0 else 0.0
    elapsed_ms = round((time.perf_counter() - start_time) * 1000, 4)

    # 5. Format DP matrix for UI visualization if requested
    matrix_export = []
    if include_matrix:
        vis_n = min(n, max_matrix_dim)
        vis_m = min(m, max_matrix_dim)
        matrix_export = [
            [dp[r][c] for c in range(vis_m + 1)]
            for r in range(vis_n + 1)
        ]

    return {
        "lcs_length": lcs_length,
        "lcs_sequence": lcs_sequence,
        "similarity_score": round(similarity, 4),
        "similarity_percentage": round(similarity * 100.0, 2),
        "seq1_length": n,
        "seq2_length": m,
        "cell_computations": cell_computations,
        "time_ms": elapsed_ms,
        "dp_matrix": matrix_export,
        "seq1_tokens": seq1[:max_matrix_dim],
        "seq2_tokens": seq2[:max_matrix_dim]
    }


def normalize_heading_title(heading: str) -> str:
    """
    Strips leading numbering/bullet prefixes (e.g. '1.', '1.2', 'II.', 'I.', 'C.', 'Section 2:')
    using delimiter/whitespace boundaries so characters from the heading title itself
    (such as I, L, M, C, D) are never stripped.
    """
    text = re.sub(r"^[.\s#*•\u2022\-]+(?=[A-Za-z0-9])", "", heading.strip()).strip()
    if not text:
        return ""

    prefix_patterns = [
        # 'Section 2:', 'Chapter IV -', 'Part 1'
        re.compile(r"^(?:section|chapter|part)\s+[0-9ivxlcdm]+(?:\.[0-9]+)*\s*[:.\-–)]\s*", re.IGNORECASE),
        re.compile(r"^(?:section|chapter|part)\s+[0-9ivxlcdm]+(?:\.[0-9]+)*\s+", re.IGNORECASE),
        # Numeric outline markers: '1.', '1.2.3', '2)', '1:' (handles '1.Introduction' and '1. Introduction')
        re.compile(r"^\d+(?:\.\d+)*\s*[.):\-–]\s*"),
        re.compile(r"^\d+(?:\.\d+)*\s+(?=[A-Za-z])"),
        # Valid Roman numerals followed by a punctuation delimiter (handles 'I.INTRODUCTION', 'I . Introduction', 'VII. LIMITATIONS')
        re.compile(r"^(?=[IVXLCDM]+\s*[.):\-–])M{0,3}(?:CM|CD|D?C{0,3})(?:XC|XL|L?X{0,3})(?:IX|IV|V?I{0,3})\s*[.):\-–]\s*", re.IGNORECASE),
        # Single-letter outline markers: 'A. Image Acquisition', 'B. Scope', 'C) Testing'
        re.compile(r"^[A-Za-z][.)]\s+"),
        # Uppercase Roman numerals followed purely by whitespace: 'IV METHODOLOGY'
        re.compile(r"^(?=[IVXLCDM]+\s+)M{0,3}(?:CM|CD|D?C{0,3})(?:XC|XL|L?X{0,3})(?:IX|IV|V?I{0,3})\s+"),
    ]

    for pat in prefix_patterns:
        stripped = pat.sub("", text, count=1).strip()
        if stripped and stripped != text:
            text = stripped
            break

    text = re.sub(r"\s+", " ", text).strip(" :-\t\r\n")
    return text


def extract_headings(text: str) -> List[str]:
    """
    Extracts structured heading and section sequence from document text.
    Handles:
      - Numbered sections: '1. Introduction', '1.1 Background', 'Section 2:'
      - Roman numerals: 'I.INTRODUCTION', 'I . Introduction', 'IV. METHODOLOGY'
      - Lettered subsections: 'A. Image Acquisition', 'C. Image Preprocessing'
      - Markdown headers: '# Title', '## Section'
      - Uppercase section banners: 'ABSTRACT', 'CONCLUSION', 'REFERENCES'
    """
    headings: List[str] = []
    lines = text.splitlines()

    caption_guard = re.compile(r"^(?:fig(?:ure)?|table|algorithm|equation)\b", re.IGNORECASE)

    # Common academic heading indicators
    patterns = [
        re.compile(r"^\s*([0-9]+(?:\.[0-9]+)*\s*\.)\s*([A-Za-z][A-Za-z0-9\s\-_&,:()]{2,80})$"),
        re.compile(r"^\s*([0-9]+(?:\.[0-9]+)*)\s+([A-Za-z][A-Za-z0-9\s\-_&,:()]{2,80})$"),
        re.compile(r"^\s*(?=[IVXLCDM]+\s*\.)(M{0,3}(?:CM|CD|D?C{0,3})(?:XC|XL|L?X{0,3})(?:IX|IV|V?I{0,3})\s*\.)\s*([A-Za-z][A-Za-z0-9\s\-_&,:()]{2,80})$", re.IGNORECASE),
        re.compile(r"^\s*(?=[IVXLCDM]+\s+)(M{0,3}(?:CM|CD|D?C{0,3})(?:XC|XL|L?X{0,3})(?:IX|IV|V?I{0,3}))\s+([A-Za-z][A-Za-z0-9\s\-_&,:()]{2,80})$"),
        re.compile(r"^\s*([A-Z]\.)\s+([A-Za-z][A-Za-z0-9\s\-_&,:()]{2,80})$"),
        re.compile(r"^\s*#{1,4}\s+([A-Za-z0-9\s\-_&,:()]{3,80})$"),
        re.compile(r"^\s*(Section|Chapter|Part)\s+[0-9IVXLCDM]+[:\-]?\s*([A-Za-z0-9\s\-_&,:()]{3,80})$", re.IGNORECASE),
    ]

    known_academic_titles = {
        "abstract", "introduction", "related work", "literature review",
        "background", "problem statement", "objectives", "methodology",
        "proposed system", "system architecture", "algorithm",
        "implementation", "experimental evaluation", "experiments",
        "results", "results and discussion", "results and discussions", "discussion",
        "limitations", "future scope", "conclusion", "future work",
        "references", "acknowledgment", "acknowledgments", "appendix"
    }

    for raw_line in lines:
        # Clean stray leading dot/whitespace artifacts (e.g. '.   VI. RESULTS AND DISCUSSIONS')
        line = re.sub(r"^[\.\s]+(?=[A-Za-z0-9#])", "", raw_line.strip()).strip()
        if not line or len(line) > 80 or caption_guard.match(line):
            continue

        matched = False
        for p in patterns:
            m = p.match(line)
            if m:
                clean_title = re.sub(r"\s+", " ", line.strip("# \t\r\n"))
                headings.append(clean_title)
                matched = True
                break

        if not matched:
            clean_lower = normalize_heading_title(line).lower()
            if clean_lower in known_academic_titles:
                headings.append(re.sub(r"\s+", " ", line))
            elif line.isupper() and 4 <= len(line) <= 40 and not any(ch in line for ch in ",;()=:"):
                headings.append(re.sub(r"\s+", " ", line))

    return headings


def compute_structural_similarity(text_a: str, text_b: str) -> Dict[str, Any]:
    """
    Compares document organizations and section sequences using the Longest Common Subsequence (LCS).
    Fulfills Section III-G and Section IV-G of the DocuTrace paper.
    """
    headings_a = extract_headings(text_a)
    headings_b = extract_headings(text_b)

    # Strip numbering/prefix markers safely without removing letters from the title words
    norm_a = [normalize_heading_title(h) for h in headings_a]
    norm_b = [normalize_heading_title(h) for h in headings_b]

    # Filter out empty entries
    norm_a = [h for h in norm_a if h]
    norm_b = [h for h in norm_b if h]

    if not norm_a or not norm_b:
        # Fallback to paragraph sequence sample if no explicit headings were found
        paras_a = [p[:40].strip() for p in text_a.split("\n\n") if len(p.strip()) > 30][:15]
        paras_b = [p[:40].strip() for p in text_b.split("\n\n") if len(p.strip()) > 30][:15]
        if paras_a and paras_b:
            lcs_res = compute_lcs(paras_a, paras_b, include_matrix=True)
            lcs_res["mode"] = "paragraph_sequence_fallback"
            lcs_res["headings_a"] = paras_a
            lcs_res["headings_b"] = paras_b
            return lcs_res

        return {
            "lcs_length": 0,
            "lcs_sequence": [],
            "similarity_score": 0.0,
            "similarity_percentage": 0.0,
            "headings_a": headings_a,
            "headings_b": headings_b,
            "mode": "none_detected",
            "time_ms": 0.0,
            "cell_computations": 0,
            "dp_matrix": []
        }

    lcs_res = compute_lcs(norm_a, norm_b, include_matrix=True)
    lcs_res["mode"] = "headings_lcs"
    lcs_res["headings_a"] = headings_a
    lcs_res["headings_b"] = headings_b
    return lcs_res

