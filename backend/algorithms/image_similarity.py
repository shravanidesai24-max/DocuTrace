"""
Image Similarity and Visual Content Detection Engine
DocuTrace - Multimodal Assignment Similarity Framework
Paper Reference: Section III-F, Section IV-F, Section V (Equation 1)
Implements:
  1. Perceptual Hashing (DCT-based 64-bit pHash + Hamming Distance)
     Sp(A, B) = 1 - H(pA, pB) / L
  2. Structural Similarity Index (SSIM) on luminance, contrast, structure
  3. ORB (Oriented FAST and Rotated BRIEF) Feature Keypoint & Descriptor Matching
  4. Combined Multi-Vector Image Pair Similarity:
     Si_pair = 0.45 * Sp + 0.35 * SSIM + 0.20 * ORB_score
"""

import time
import base64
import io
import numpy as np
from typing import Dict, Any, List, Tuple, Optional

try:
    import cv2
    OPENCV_AVAILABLE = True
except ImportError:
    cv2 = None
    OPENCV_AVAILABLE = False

try:
    from PIL import Image
    PIL_AVAILABLE = True
except ImportError:
    Image = None
    PIL_AVAILABLE = False


def compute_phash(image_bytes_or_mat, hash_size: int = 8) -> str:
    """
    Computes a 64-bit DCT-based Perceptual Hash (pHash) representation.
    1. Grayscale & resize to 32x32.
    2. Compute Discrete Cosine Transform (DCT).
    3. Take top-left 8x8 low frequency coefficients (excluding DC term).
    4. Calculate median value and generate 64-bit binary fingerprint.
    """
    if not OPENCV_AVAILABLE:
        return "0" * (hash_size * hash_size)

    # Convert bytes to cv2 matrix if needed
    if isinstance(image_bytes_or_mat, (bytes, bytearray)):
        nparr = np.frombuffer(image_bytes_or_mat, np.uint8)
        img = cv2.imdecode(nparr, cv2.IMREAD_GRAYSCALE)
    elif isinstance(image_bytes_or_mat, np.ndarray):
        if len(image_bytes_or_mat.shape) == 3:
            img = cv2.cvtColor(image_bytes_or_mat, cv2.COLOR_BGR2GRAY)
        else:
            img = image_bytes_or_mat
    else:
        return "0" * (hash_size * hash_size)

    if img is None or img.size == 0:
        return "0" * (hash_size * hash_size)

    # 1. Resize to 32x32
    resized = cv2.resize(img, (32, 32), interpolation=cv2.INTER_AREA)

    # 2. Compute 2D DCT (requires float32)
    dct = cv2.dct(np.float32(resized))

    # 3. Extract top-left 8x8 low frequencies
    dct_low_freq = dct[0:hash_size, 0:hash_size]

    # Exclude DC coefficient (top-leftmost at 0, 0) from median calculation
    coeffs_flat = dct_low_freq.flatten()[1:]
    median = float(np.median(coeffs_flat)) if len(coeffs_flat) > 0 else 0.0

    # 4. Generate 64-bit binary string
    bits = ["1" if val > median else "0" for val in dct_low_freq.flatten()]
    return "".join(bits)


def hamming_distance(hash1: str, hash2: str) -> int:
    """Computes the bitwise Hamming distance between two binary hashes."""
    if len(hash1) != len(hash2):
        return max(len(hash1), len(hash2))
    return sum(c1 != c2 for c1, c2 in zip(hash1, hash2))


def compute_ssim_score(img1: np.ndarray, img2: np.ndarray) -> float:
    """
    Computes Structural Similarity Index (SSIM) between two images.
    Aligns/resizes them to 128x128 grayscale and evaluates luminance, contrast, structure.
    """
    if img1 is None or img2 is None or img1.size == 0 or img2.size == 0:
        return 0.0

    g1 = cv2.cvtColor(img1, cv2.COLOR_BGR2GRAY) if len(img1.shape) == 3 else img1
    g2 = cv2.cvtColor(img2, cv2.COLOR_BGR2GRAY) if len(img2.shape) == 3 else img2

    # Standardize dimensions for comparison
    target_dim = (128, 128)
    r1 = cv2.resize(g1, target_dim, interpolation=cv2.INTER_AREA).astype(np.float64)
    r2 = cv2.resize(g2, target_dim, interpolation=cv2.INTER_AREA).astype(np.float64)

    # SSIM constants to avoid division by zero
    c1 = (0.01 * 255) ** 2
    c2 = (0.03 * 255) ** 2

    # Means
    mu1 = cv2.GaussianBlur(r1, (11, 11), 1.5)
    mu2 = cv2.GaussianBlur(r2, (11, 11), 1.5)

    mu1_sq = mu1 * mu1
    mu2_sq = mu2 * mu2
    mu1_mu2 = mu1 * mu2

    # Variances and Covariance
    sigma1_sq = cv2.GaussianBlur(r1 * r1, (11, 11), 1.5) - mu1_sq
    sigma2_sq = cv2.GaussianBlur(r2 * r2, (11, 11), 1.5) - mu2_sq
    sigma12 = cv2.GaussianBlur(r1 * r2, (11, 11), 1.5) - mu1_mu2

    # SSIM formula
    numerator = (2 * mu1_mu2 + c1) * (2 * sigma12 + c2)
    denominator = (mu1_sq + mu2_sq + c1) * (sigma1_sq + sigma2_sq + c2)
    ssim_map = numerator / denominator

    score = float(np.mean(ssim_map))
    return max(0.0, min(1.0, score))


def compute_orb_feature_match(img1: np.ndarray, img2: np.ndarray) -> Dict[str, Any]:
    """
    Detects and matches scale-invariant and rotation-invariant ORB keypoints.
    Useful for identifying resized, rotated, or cropped diagrams/screenshots.
    """
    if img1 is None or img2 is None or img1.size == 0 or img2.size == 0:
        return {"match_score": 0.0, "total_keypoints_1": 0, "total_keypoints_2": 0, "good_matches": 0}

    g1 = cv2.cvtColor(img1, cv2.COLOR_BGR2GRAY) if len(img1.shape) == 3 else img1
    g2 = cv2.cvtColor(img2, cv2.COLOR_BGR2GRAY) if len(img2.shape) == 3 else img2

    orb = cv2.ORB_create(nfeatures=500)
    kp1, des1 = orb.detectAndCompute(g1, None)
    kp2, des2 = orb.detectAndCompute(g2, None)

    if des1 is None or des2 is None or len(kp1) == 0 or len(kp2) == 0:
        return {
            "match_score": 0.0,
            "total_keypoints_1": len(kp1),
            "total_keypoints_2": len(kp2),
            "good_matches": 0
        }

    # Match descriptors using Hamming distance with cross-checking
    bf = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
    matches = bf.match(des1, des2)
    matches = sorted(matches, key=lambda x: x.distance)

    # Count good matches (distance < 50)
    good_matches = [m for m in matches if m.distance < 50.0]
    min_kp = min(len(kp1), len(kp2))
    match_ratio = len(good_matches) / min_kp if min_kp > 0 else 0.0

    score = round(min(1.0, match_ratio * 1.5), 4)

    return {
        "match_score": score,
        "total_keypoints_1": len(kp1),
        "total_keypoints_2": len(kp2),
        "good_matches": len(good_matches),
        "inlier_ratio": round(len(good_matches) / max(1, len(matches)), 3)
    }


def compare_image_pair(img_bytes_1: bytes, img_bytes_2: bytes) -> Dict[str, Any]:
    """
    Performs multi-vector visual comparison on a single image pair.
    Implements Equation 1 (Perceptual Hash) + SSIM + ORB.
    """
    start = time.perf_counter()

    # 1. Perceptual Hash comparison (Equation 1 in Research Paper)
    phash1 = compute_phash(img_bytes_1)
    phash2 = compute_phash(img_bytes_2)
    h_dist = hamming_distance(phash1, phash2)
    hash_length = len(phash1) if phash1 else 64
    phash_similarity = round(max(0.0, 1.0 - (h_dist / hash_length)), 4)

    # Decode cv2 images for SSIM and ORB
    arr1 = np.frombuffer(img_bytes_1, np.uint8)
    arr2 = np.frombuffer(img_bytes_2, np.uint8)
    mat1 = cv2.imdecode(arr1, cv2.IMREAD_COLOR)
    mat2 = cv2.imdecode(arr2, cv2.IMREAD_COLOR)

    if mat1 is None or mat2 is None:
        return {
            "phash_similarity": phash_similarity,
            "ssim_score": 0.0,
            "orb_score": 0.0,
            "composite_image_score": phash_similarity,
            "hamming_distance": h_dist,
            "time_ms": round((time.perf_counter() - start) * 1000, 2)
        }

    # 2. SSIM Score
    ssim_val = round(compute_ssim_score(mat1, mat2), 4)

    # 3. ORB Feature Matching
    orb_res = compute_orb_feature_match(mat1, mat2)
    orb_val = orb_res["match_score"]

    # 4. Multi-Vector Composite Score for this pair
    # Weighted combination: 45% pHash, 35% SSIM, 20% ORB
    composite = round((phash_similarity * 0.45) + (ssim_val * 0.35) + (orb_val * 0.20), 4)

    return {
        "phash_similarity": phash_similarity,
        "phash1": phash1,
        "phash2": phash2,
        "hamming_distance": h_dist,
        "ssim_score": ssim_val,
        "orb_score": orb_val,
        "orb_details": orb_res,
        "composite_image_score": composite,
        "similarity_percentage": round(composite * 100.0, 1),
        "time_ms": round((time.perf_counter() - start) * 1000, 2)
    }


def compare_document_image_collections(
    images_doc_a: List[Dict[str, Any]],
    images_doc_b: List[Dict[str, Any]]
) -> Dict[str, Any]:
    """
    Compares two lists of images extracted from Document A and Document B.
    Finds best matching image pairs and computes the document-level Image Similarity Si.
    """
    start_time = time.perf_counter()

    if not images_doc_a or not images_doc_b:
        # One or both documents have no embedded diagrams
        has_a = len(images_doc_a) > 0
        has_b = len(images_doc_b) > 0
        return {
            "image_similarity_score": 0.0,
            "image_similarity_percentage": 0.0,
            "doc_a_image_count": len(images_doc_a),
            "doc_b_image_count": len(images_doc_b),
            "matched_pairs": [],
            "status": "NO_EMBEDDED_DIAGRAMS" if (not has_a and not has_b) else "ASYMMETRIC_DIAGRAM_COUNTS",
            "time_ms": round((time.perf_counter() - start_time) * 1000, 2)
        }

    matched_pairs = []
    used_b_indices = set()
    pair_scores = []

    # For each image in Doc A, find highest matching image in Doc B
    for idx_a, img_a in enumerate(images_doc_a):
        best_score = 0.0
        best_b_idx = -1
        best_pair_metrics = None

        for idx_b, img_b in enumerate(images_doc_b):
            pair_result = compare_image_pair(img_a["bytes"], img_b["bytes"])
            score = pair_result["composite_image_score"]

            if score > best_score:
                best_score = score
                best_b_idx = idx_b
                best_pair_metrics = pair_result

        if best_b_idx >= 0 and best_score >= 0.30:  # Noticeable visual overlap threshold
            def make_thumb(img_dict: Dict[str, Any]) -> str:
                """Generates a JPEG thumbnail (max 480px) as a base64 data URI."""
                raw = img_dict.get("bytes", b"")
                if not raw:
                    return ""
                try:
                    # If the raw bytes are small enough, serve directly
                    ext = img_dict.get("extension", "png").lower()
                    if len(raw) < 150000:
                        return f"data:image/{ext};base64," + base64.b64encode(raw).decode("utf-8")
                    # Otherwise resize to max 480px and re-encode as JPEG for compact base64
                    if not OPENCV_AVAILABLE:
                        return ""
                    arr = np.frombuffer(raw, np.uint8)
                    mat = cv2.imdecode(arr, cv2.IMREAD_UNCHANGED)
                    if mat is None:
                        return ""
                    # Flatten alpha channel onto white background if RGBA
                    if len(mat.shape) == 3 and mat.shape[2] == 4:
                        alpha = mat[:, :, 3:4].astype(np.float32) / 255.0
                        bgr = mat[:, :, :3].astype(np.float32)
                        white = np.ones_like(bgr) * 255.0
                        mat = np.uint8(bgr * alpha + white * (1.0 - alpha))
                    # Resize to max 480 on the longest side
                    h, w = mat.shape[:2]
                    max_side = 480
                    if max(h, w) > max_side:
                        scale = max_side / float(max(h, w))
                        mat = cv2.resize(mat, (max(1, int(w * scale)), max(1, int(h * scale))), interpolation=cv2.INTER_AREA)
                    ok, buf = cv2.imencode(".jpg", mat, [cv2.IMWRITE_JPEG_QUALITY, 82])
                    if not ok:
                        return ""
                    return "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode("utf-8")
                except Exception:
                    return ""

            thumb_a = make_thumb(img_a)
            img_b_match = images_doc_b[best_b_idx]
            thumb_b = make_thumb(img_b_match)

            matched_pairs.append({
                "doc_a_image_id": img_a.get("id", f"img_a_{idx_a}"),
                "doc_a_page": img_a.get("page", 1),
                "doc_b_image_id": img_b_match.get("id", f"img_b_{best_b_idx}"),
                "doc_b_page": img_b_match.get("page", 1),
                "similarity_score": best_score,
                "similarity_percentage": round(best_score * 100.0, 1),
                "metrics": best_pair_metrics,
                "thumb_a": thumb_a,
                "thumb_b": thumb_b
            })
            used_b_indices.add(best_b_idx)
            pair_scores.append(best_score)


    # Compute overall document image similarity Si
    max_images = max(len(images_doc_a), len(images_doc_b))
    total_matched_sum = sum(pair_scores)
    si_score = round(total_matched_sum / max_images, 4) if max_images > 0 else 0.0

    return {
        "image_similarity_score": si_score,
        "image_similarity_percentage": round(si_score * 100.0, 1),
        "doc_a_image_count": len(images_doc_a),
        "doc_b_image_count": len(images_doc_b),
        "matched_pairs_count": len(matched_pairs),
        "matched_pairs": matched_pairs,
        "status": "DIAGRAMS_REUSED" if si_score >= 0.50 else ("PARTIAL_DIAGRAM_SIMILARITY" if si_score >= 0.20 else "DISTINCT_DIAGRAMS"),
        "time_ms": round((time.perf_counter() - start_time) * 1000, 2)
    }

