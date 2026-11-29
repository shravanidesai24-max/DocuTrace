"""
DocuTrace Comparison Engine
Orchestrates Multimodal Assignment Similarity Detection:
  Stotal = wt*St + wi*Si + ws*Ss + wp*Sp  (Research Paper Equation 14)
Where:
  St = Textual Similarity (Jaccard + Sentence Alignment Levenshtein)
  Si = Image & Diagram Similarity (pHash Hamming + SSIM + ORB)
  Ss = Structural Similarity (Heading Sequence LCS)
  Sp = Passage Similarity (Rabin-Karp Rolling Hash)
"""

import time
from typing import Dict, Any, List, Tuple, Optional
from ..algorithms.kmp import kmp_search
from ..algorithms.rabin_karp import rabin_karp_search, rabin_karp_passage_matcher
from ..algorithms.edit_distance import compute_edit_distance
from ..algorithms.jaccard import compute_jaccard_similarity
from ..algorithms.hasher import compute_hashes
from ..algorithms.lcs import compute_structural_similarity
from ..algorithms.image_similarity import compare_document_image_collections
from .image_extractor import extract_images_from_document
from .preprocessor import split_into_sentences, normalize_text


def compare_two_documents(
    doc_a_name: str,
    doc_a_text: str,
    doc_b_name: str,
    doc_b_text: str,
    jaccard_ngram: int = 2,
    edit_mode: str = "word",
    rabin_karp_window: int = 4,
    doc_a_bytes: bytes = b"",
    doc_b_bytes: bytes = b"",
    doc_a_filename: str = "",
    doc_b_filename: str = "",
    custom_weights: Optional[Dict[str, float]] = None
) -> Dict[str, Any]:
    """
    Performs comprehensive multimodal comparison between Document A and Document B
    strictly following Section V and Equation (14) of the DocuTrace Research Paper:
      Stotal = wt*St + wi*Si + ws*Ss + wp*Sp
    """
    start_total_time = time.perf_counter()

    # 1. Exact Duplicate Analysis via SHA-256 Hashes (Section IV-E)
    hash_a = compute_hashes(doc_a_bytes if doc_a_bytes else doc_a_text)
    hash_b = compute_hashes(doc_b_bytes if doc_b_bytes else doc_b_text)

    is_exact_binary_duplicate = (hash_a["raw_sha256"] == hash_b["raw_sha256"])
    is_exact_text_duplicate = (hash_a["normalized_sha256"] == hash_b["normalized_sha256"])

    # 2. Preprocessing & Sentence Extraction
    sentences_a = split_into_sentences(doc_a_text)
    sentences_b = split_into_sentences(doc_b_text)

    words_a = doc_a_text.split()
    words_b = doc_b_text.split()

    # 3. Dynamic Programming Edit Distance on overall documents (Section IV-C)
    sample_a = " ".join(words_a[:70])
    sample_b = " ".join(words_b[:70])
    dp_result = compute_edit_distance(
        sample_a,
        sample_b,
        mode=edit_mode,
        include_full_matrix=True,
        max_matrix_dim=35
    )

    # 4. Jaccard Similarity on n-grams (Section IV-D)
    jaccard_1gram = compute_jaccard_similarity(doc_a_text, doc_b_text, n_gram=1, mode="word")
    jaccard_ngram_res = compute_jaccard_similarity(doc_a_text, doc_b_text, n_gram=jaccard_ngram, mode="word")

    # 5. Rabin-Karp Rolling Hash Passage Matcher -> Sp (Section IV-B)
    rabin_karp_res = rabin_karp_passage_matcher(
        doc_a=doc_a_text,
        doc_b=doc_b_text,
        window_word_size=rabin_karp_window
    )
    s_p = float(rabin_karp_res.get("passage_similarity_ratio", 0.0))

    # 6. Structural Assignment Similarity -> Ss (Section III-G, IV-G)
    structural_res = compute_structural_similarity(doc_a_text, doc_b_text)
    s_s = float(structural_res.get("similarity_score", 0.0))

    # 7. Image and Reused Diagram Similarity -> Si (Section III-F, IV-F)
    # Use doc_a_filename (with extension) if provided; fallback to doc_a_name.
    # image_extractor uses magic-byte detection as primary dispatch anyway, so this
    # mainly ensures correct behavior when bytes magic fails (e.g. text files).
    img_name_a = doc_a_filename if doc_a_filename else doc_a_name
    img_name_b = doc_b_filename if doc_b_filename else doc_b_name
    images_a = extract_images_from_document(img_name_a, doc_a_bytes) if doc_a_bytes else []
    images_b = extract_images_from_document(img_name_b, doc_b_bytes) if doc_b_bytes else []

    image_comparison_res = compare_document_image_collections(images_a, images_b)
    s_i = float(image_comparison_res.get("image_similarity_score", 0.0))
    has_diagrams = len(images_a) > 0 or len(images_b) > 0

    # 8. Sentence-by-Sentence Alignment & Mutation Detection (Section IV-A & IV-C)
    sentence_matches: List[Dict[str, Any]] = []
    kmp_benchmarks: List[Dict[str, Any]] = []
    exact_sentence_matches_count = 0
    modified_sentence_matches_count = 0
    unique_sentence_count = 0

    # Pre-index Document A sentences for O(1) exact match & fast token-overlap pruning
    from collections import Counter
    exact_map_a: Dict[str, Tuple[int, str]] = {}
    tokens_a_info: List[Tuple[int, str, str, int, Counter]] = []
    for idx_a, s_a in enumerate(sentences_a):
        clean_sa = normalize_text(s_a)
        if not clean_sa:
            continue
        if clean_sa not in exact_map_a:
            exact_map_a[clean_sa] = (idx_a, s_a)
        toks_a = s_a.lower().split()
        if toks_a:
            tokens_a_info.append((idx_a, s_a, clean_sa, len(toks_a), Counter(toks_a)))

    for idx_b, s_b in enumerate(sentences_b):
        clean_sb = normalize_text(s_b)
        best_match_idx_a = -1
        best_similarity = 0.0
        best_sentence_a = ""
        best_edit_ops = None
        best_diff_details = None

        if not clean_sb:
            continue

        # Fast O(1) exact normalized sentence match
        if clean_sb in exact_map_a:
            best_match_idx_a, best_sentence_a = exact_map_a[clean_sb]
            best_similarity = 1.0
            best_edit_ops = {"matches": len(s_b.split()), "substitutions": 0, "insertions": 0, "deletions": 0}
        else:
            toks_b = s_b.lower().split()
            len_b = len(toks_b)
            cnt_b = Counter(toks_b)
            for idx_a, s_a, clean_sa, len_a, cnt_a in tokens_a_info:
                max_len = len_a if len_a >= len_b else len_b
                if max_len == 0:
                    continue
                # Exact mathematical upper bound: similarity <= multiset_overlap / max(len_a, len_b)
                overlap = sum(min(cnt_b[w], cnt_a[w]) for w in cnt_b if w in cnt_a)
                max_possible_sim = overlap / max_len
                if max_possible_sim <= best_similarity or max_possible_sim < 0.30:
                    continue

                pair_edit = compute_edit_distance(s_a, s_b, mode="word", include_full_matrix=False)
                if pair_edit["similarity_score"] > best_similarity:
                    best_similarity = pair_edit["similarity_score"]
                    best_match_idx_a = idx_a
                    best_sentence_a = s_a
                    best_edit_ops = pair_edit["operations"]
                    best_diff_details = pair_edit["alignment"]

        if best_similarity >= 0.98:
            match_type = "EXACT_MATCH"
            exact_sentence_matches_count += 1
        elif best_similarity >= 0.60:
            match_type = "MODIFIED_TEXT"
            modified_sentence_matches_count += 1
        elif best_similarity >= 0.35:
            match_type = "PARTIAL_SIMILARITY"
            modified_sentence_matches_count += 1
        else:
            match_type = "UNIQUE_CONTENT"
            unique_sentence_count += 1

        # KMP exact search for prominent phrases
        words_sb = s_b.split()
        if len(words_sb) >= 3 and len(kmp_benchmarks) < 3:
            key_phrase = " ".join(words_sb[:min(4, len(words_sb))])
            kmp_run = kmp_search(doc_a_text, key_phrase, case_sensitive=False)
            kmp_benchmarks.append(kmp_run)

        diff_highlights = []
        if match_type in ["MODIFIED_TEXT", "PARTIAL_SIMILARITY"] and best_diff_details:
            for item in best_diff_details:
                diff_highlights.append({
                    "type": item["type"],
                    "from_doc_a": item["token1"],
                    "to_doc_b": item["token2"]
                })

        sentence_matches.append({
            "doc_b_index": idx_b,
            "doc_b_sentence": s_b,
            "matched_doc_a_index": best_match_idx_a,
            "matched_doc_a_sentence": best_sentence_a,
            "match_type": match_type,
            "similarity_score": round(best_similarity, 4),
            "similarity_percentage": round(best_similarity * 100, 1),
            "edit_operations": best_edit_ops,
            "diff_highlights": diff_highlights[:10]
        })

    # Textual Similarity -> St
    total_b_sentences = max(1, len(sentence_matches))
    sentence_coverage = (exact_sentence_matches_count * 1.0 + modified_sentence_matches_count * 0.7) / total_b_sentences
    jaccard_score = jaccard_ngram_res["similarity_score"]
    s_t = round((sentence_coverage * 0.60) + (jaccard_score * 0.40), 4)

    # 9. Multimodal Formulation: Stotal = wt*St + wi*Si + ws*Ss + wp*Sp (Equation 14)
    if custom_weights:
        wt = custom_weights.get("wt", 0.40)
        wi = custom_weights.get("wi", 0.20)
        ws = custom_weights.get("ws", 0.15)
        wp = custom_weights.get("wp", 0.25)
    else:
        if has_diagrams:
            wt, wi, ws, wp = 0.40, 0.20, 0.15, 0.25
        else:
            # Rebalance image weight across text, passage, and structure if no diagrams are present
            wt, wi, ws, wp = 0.45, 0.00, 0.20, 0.35

    # Normalize weights so wt + wi + ws + wp = 1.0 (Equation 15)
    w_sum = wt + wi + ws + wp
    if w_sum > 0:
        wt, wi, ws, wp = wt / w_sum, wi / w_sum, ws / w_sum, wp / w_sum

    if is_exact_binary_duplicate or is_exact_text_duplicate:
        s_total = 1.0
        composite_score = 100.0
        classification = "EXACT_DUPLICATE"
    else:
        s_total = (wt * s_t) + (wi * s_i) + (ws * s_s) + (wp * s_p)
        composite_score = round(min(100.0, max(0.0, s_total * 100)), 1)

        if composite_score >= 80:
            classification = "HIGH_SIMILARITY_COPIED"
        elif composite_score >= 45:
            classification = "MODERATE_SIMILARITY_PARAPHRASED"
        elif composite_score >= 20:
            classification = "LOW_SIMILARITY_SLIGHT_OVERLAP"
        else:
            classification = "DISTINCT_ORIGINAL"

    total_time_ms = round((time.perf_counter() - start_total_time) * 1000, 3)

    return {
        "doc_a_name": doc_a_name,
        "doc_b_name": doc_b_name,
        "is_exact_duplicate": is_exact_binary_duplicate or is_exact_text_duplicate,
        "duplicate_type": "Binary Identical" if is_exact_binary_duplicate else ("Text Identical" if is_exact_text_duplicate else "Not an Exact Duplicate"),
        "composite_similarity_percentage": composite_score,
        "classification": classification,
        "multimodal_framework": {
            "formula": "Stotal = wt*St + wi*Si + ws*Ss + wp*Sp",
            "weights": {
                "wt_text": round(wt, 3),
                "wi_image": round(wi, 3),
                "ws_structure": round(ws, 3),
                "wp_passage": round(wp, 3)
            },
            "components": {
                "St_textual": {
                    "score": s_t,
                    "percentage": round(s_t * 100, 1),
                    "description": "Jaccard vocabulary overlap & sentence Levenshtein alignment"
                },
                "Si_image": {
                    "score": s_i,
                    "percentage": round(s_i * 100, 1),
                    "doc_a_images": len(images_a),
                    "doc_b_images": len(images_b),
                    "matched_diagrams": image_comparison_res.get("matched_pairs", []),
                    "description": "Perceptual hashing (pHash), SSIM, and ORB feature diagram matching"
                },
                "Ss_structural": {
                    "score": s_s,
                    "percentage": round(s_s * 100, 1),
                    "lcs_length": structural_res.get("lcs_length", 0),
                    "lcs_sequence": structural_res.get("lcs_sequence", []),
                    "headings_a": structural_res.get("headings_a", []),
                    "headings_b": structural_res.get("headings_b", []),
                    "description": "Longest Common Subsequence (LCS) on heading sequences"
                },
                "Sp_passage": {
                    "score": s_p,
                    "percentage": round(s_p * 100, 1),
                    "matched_windows": len(rabin_karp_res.get("passage_matches", [])),
                    "description": "Rabin-Karp rolling hash multi-word copied passage matcher"
                }
            },
            "Stotal_score": round(s_total, 4)
        },
        "stats": {
            "doc_a_char_count": len(doc_a_text),
            "doc_b_char_count": len(doc_b_text),
            "doc_a_word_count": len(words_a),
            "doc_b_word_count": len(words_b),
            "doc_a_sentence_count": len(sentences_a),
            "doc_b_sentence_count": len(sentences_b),
            "exact_matching_sentences": exact_sentence_matches_count,
            "modified_sentences": modified_sentence_matches_count,
            "unique_sentences": unique_sentence_count
        },
        "algorithm_metrics": {
            "jaccard_1gram": jaccard_1gram,
            "jaccard_ngram": jaccard_ngram_res,
            "rabin_karp": rabin_karp_res,
            "edit_distance_dp": dp_result,
            "structural_lcs": structural_res,
            "image_similarity": image_comparison_res,
            "kmp_sample_searches": kmp_benchmarks
        },
        "sentence_matches": sentence_matches,
        "hashes": {
            "doc_a": hash_a,
            "doc_b": hash_b
        },
        "execution_time_ms": total_time_ms
    }
