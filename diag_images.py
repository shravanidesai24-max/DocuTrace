import sys; sys.path.insert(0, '.')
from backend.core.image_extractor import extract_images_from_document, detect_file_type_from_bytes
from backend.algorithms.image_similarity import compare_document_image_collections

with open('uploads/cbd36cc5_WT_IEEE_Paper.docx', 'rb') as f:
    ba = f.read()
with open('uploads/08968379_WT_Paper02.docx', 'rb') as f:
    bb = f.read()

print("Magic type a:", detect_file_type_from_bytes(ba))
print("Magic type b:", detect_file_type_from_bytes(bb))

# Simulate what the engine now does (title without extension)
ia = extract_images_from_document("WT_IEEE_Paper", ba)   # title, no .docx ext
ib = extract_images_from_document("WT_Paper02", bb)       # title, no .docx ext
print("Images extracted with title-only names:", len(ia), "and", len(ib))

res = compare_document_image_collections(ia, ib)
print("image_similarity_score:", res['image_similarity_score'])
print("image_similarity_percentage:", res['image_similarity_percentage'])
print("matched_pairs_count:", res['matched_pairs_count'])
print("status:", res['status'])
for p in res['matched_pairs']:
    print(f"  {p['doc_a_image_id']} vs {p['doc_b_image_id']} -> {p['similarity_percentage']}%  thumb_a={len(p['thumb_a'])} thumb_b={len(p['thumb_b'])}")
