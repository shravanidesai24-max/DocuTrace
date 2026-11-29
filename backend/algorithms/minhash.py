"""
MinHash and Locality Sensitive Hashing (LSH) Algorithm
DocuTrace - Candidate Pair Retrieval for Batch Assignment Comparison
Paper Reference: Section IV-G and Section II-D (Equations 11-13)
Reduces O(K^2) exhaustive pairwise comparisons to sub-quadratic candidate retrieval.
"""

import hashlib
import time
import re
from typing import List, Set, Dict, Any, Tuple, Optional


# A large prime number > 2^32 for universal hash family (ax + b) mod p
PRIME = 4294967311


class MinHashLSH:
    """
    MinHash generator and Locality Sensitive Hashing index.
    Generates num_perm permutation hash signatures and indexes them into
    num_bands bands with rows_per_band rows.
    """

    def __init__(self, num_perm: int = 100, num_bands: int = 25, seed: int = 42):
        self.num_perm = num_perm
        self.num_bands = num_bands
        self.rows_per_band = max(1, num_perm // num_bands)
        self.num_perm = self.num_bands * self.rows_per_band

        # Generate pseudorandom coefficients (a_i, b_i) for hash family
        # h_i(x) = (a * x + b) % PRIME
        import random
        rnd = random.Random(seed)
        self.a_coeffs = [rnd.randint(1, PRIME - 1) for _ in range(self.num_perm)]
        self.b_coeffs = [rnd.randint(0, PRIME - 1) for _ in range(self.num_perm)]

        # Hash buckets for each band: band_idx -> { bucket_hash -> list of doc_ids }
        self.buckets: List[Dict[int, List[str]]] = [{} for _ in range(self.num_bands)]
        self.signatures: Dict[str, List[int]] = {}

    def _shingle(self, text: str, k: int = 2) -> Set[str]:
        """Converts text into lowercase k-shingles (word n-grams)."""
        words = re.findall(r"\b[a-zA-Z0-9_-]+\b", text.lower())
        if len(words) < k:
            return set(words)
        return {" ".join(words[i:i + k]) for i in range(len(words) - k + 1)}

    def compute_minhash_signature(self, text: str, k: int = 2) -> List[int]:
        """
        Computes the MinHash signature of length num_perm for given document text.
        """
        shingles = self._shingle(text, k=k)
        if not shingles:
            return [0] * self.num_perm

        # Hash each shingle to a 32-bit integer
        hashed_shingles = [int(hashlib.md5(s.encode("utf-8")).hexdigest(), 16) & 0xFFFFFFFF for s in shingles]

        signature = []
        for i in range(self.num_perm):
            a = self.a_coeffs[i]
            b = self.b_coeffs[i]
            # Find min over all shingles: min_x (a*x + b) % PRIME
            min_val = min((a * h + b) % PRIME for h in hashed_shingles)
            signature.append(min_val)

        return signature

    def insert(self, doc_id: str, text: str, k: int = 2) -> List[int]:
        """
        Computes signature and indexes doc_id into LSH band buckets.
        """
        sig = self.compute_minhash_signature(text, k=k)
        self.signatures[doc_id] = sig

        for band_idx in range(self.num_bands):
            start = band_idx * self.rows_per_band
            end = start + self.rows_per_band
            band_tuple = tuple(sig[start:end])
            bucket_hash = hash(band_tuple)

            if bucket_hash not in self.buckets[band_idx]:
                self.buckets[band_idx][bucket_hash] = []
            if doc_id not in self.buckets[band_idx][bucket_hash]:
                self.buckets[band_idx][bucket_hash].append(doc_id)

        return sig

    def query_candidates(self, doc_id: str) -> Set[str]:
        """
        Finds all candidate document IDs that share at least one LSH bucket with doc_id.
        """
        candidates: Set[str] = set()
        sig = self.signatures.get(doc_id)
        if not sig:
            return candidates

        for band_idx in range(self.num_bands):
            start = band_idx * self.rows_per_band
            end = start + self.rows_per_band
            band_tuple = tuple(sig[start:end])
            bucket_hash = hash(band_tuple)

            if bucket_hash in self.buckets[band_idx]:
                for candidate in self.buckets[band_idx][bucket_hash]:
                    if candidate != doc_id:
                        candidates.add(candidate)

        return candidates

    def estimate_jaccard(self, sig_a: List[int], sig_b: List[int]) -> float:
        """
        Estimates Jaccard similarity from two MinHash signatures:
        J_approx = (matches in signature) / num_perm
        """
        if not sig_a or not sig_b or len(sig_a) != len(sig_b):
            return 0.0
        matches = sum(1 for a, b in zip(sig_a, sig_b) if a == b)
        return round(matches / len(sig_a), 4)

    def find_all_candidate_pairs(self) -> List[Tuple[str, str, float]]:
        """
        Finds all candidate pairs across the indexed documents.
        Returns list of (doc_a, doc_b, estimated_jaccard).
        """
        candidate_pairs: Set[Tuple[str, str]] = set()

        for band_idx in range(self.num_bands):
            for bucket in self.buckets[band_idx].values():
                if len(bucket) > 1:
                    for i in range(len(bucket)):
                        for j in range(i + 1, len(bucket)):
                            pair = (min(bucket[i], bucket[j]), max(bucket[i], bucket[j]))
                            candidate_pairs.add(pair)

        results = []
        for doc_a, doc_b in candidate_pairs:
            est_j = self.estimate_jaccard(self.signatures[doc_a], self.signatures[doc_b])
            results.append((doc_a, doc_b, est_j))

        # Sort highest estimated similarity first
        results.sort(key=lambda x: x[2], reverse=True)
        return results


def run_batch_minhash_lsh(
    documents: List[Dict[str, str]],
    threshold: float = 0.20,
    num_perm: int = 100,
    num_bands: int = 25,
    k_shingle: int = 2
) -> Dict[str, Any]:
    """
    Executes batch candidate screening on a collection of documents using MinHash + LSH.
    Fulfills Section IV-G: reduces K*(K-1)/2 exhaustive comparisons.
    """
    start_time = time.perf_counter()
    k_docs = len(documents)
    total_exhaustive_pairs = (k_docs * (k_docs - 1)) // 2

    lsh = MinHashLSH(num_perm=num_perm, num_bands=num_bands)

    # 1. Index all documents
    for doc in documents:
        lsh.insert(doc["id"], doc.get("text", ""), k=k_shingle)

    # 2. Retrieve candidate pairs via LSH buckets
    candidates = lsh.find_all_candidate_pairs()

    # 3. Filter candidates by threshold
    filtered_candidates = [
        {
            "doc_a_id": doc_a,
            "doc_b_id": doc_b,
            "estimated_jaccard": est_j,
            "similarity_percentage": round(est_j * 100.0, 1),
            "status": "CANDIDATE_FOR_FULL_AUDIT" if est_j >= threshold else "LOW_SIMILARITY"
        }
        for doc_a, doc_b, est_j in candidates
        if est_j >= threshold
    ]

    elapsed_ms = round((time.perf_counter() - start_time) * 1000, 3)
    pairs_avoided = max(0, total_exhaustive_pairs - len(filtered_candidates))
    speedup_ratio = round(total_exhaustive_pairs / max(1, len(filtered_candidates)), 1) if total_exhaustive_pairs > 0 else 1.0

    return {
        "total_documents": k_docs,
        "exhaustive_pairs_count": total_exhaustive_pairs,
        "lsh_candidate_pairs_count": len(filtered_candidates),
        "comparisons_avoided": pairs_avoided,
        "efficiency_gain": f"{round((pairs_avoided / max(1, total_exhaustive_pairs)) * 100, 1)}%",
        "speedup_ratio": f"{speedup_ratio}x",
        "parameters": {
            "num_permutations": lsh.num_perm,
            "num_bands": lsh.num_bands,
            "rows_per_band": lsh.rows_per_band,
            "threshold": threshold
        },
        "candidate_pairs": filtered_candidates,
        "execution_time_ms": elapsed_ms
    }
