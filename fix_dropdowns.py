lines = open('frontend/js/app.js', 'r', encoding='utf-8').readlines()

new_lines = []
i = 0
while i < len(lines):
    # Replace lines 195-229 (0-indexed: 194-228)
    if i == 194:  # line 195 (1-indexed)
        new_lines.append('      if (selectA && selectB) {\r\n')
        new_lines.append('        // Document A: ONLY Original Reference documents\r\n')
        new_lines.append('        const origDocs = docs.filter(d => this.isOriginalDoc(d));\r\n')
        new_lines.append('        selectA.innerHTML = origDocs.length === 0\r\n')
        new_lines.append('          ? `<option value="">-- Upload an Original Reference document first --</option>`\r\n')
        new_lines.append('          : origDocs.map(d => `<option value="${d.id}">\\u{1F4D7} ${d.title} (${d.filename})</option>`).join("");\r\n')
        new_lines.append('\r\n')
        new_lines.append('        // Document B: ONLY Suspicious / Submitted documents\r\n')
        new_lines.append('        const suspDocs = docs.filter(d => this.isSuspiciousDoc(d));\r\n')
        new_lines.append('        selectB.innerHTML = suspDocs.length === 0\r\n')
        new_lines.append('          ? `<option value="">-- Upload a Suspicious Submission document first --</option>`\r\n')
        new_lines.append('          : suspDocs.map(d => `<option value="${d.id}">\\u{1F4D5} ${d.title} (${d.filename})</option>`).join("");\r\n')
        new_lines.append('      }\r\n')
        # skip old lines 195-229 (indices 194-228 inclusive = 35 lines)
        i += 35  # skip to line 230 (index 229)
        continue
    new_lines.append(lines[i])
    i += 1

with open('frontend/js/app.js', 'w', encoding='utf-8') as f:
    f.writelines(new_lines)

print(f"Done. Original lines: {len(lines)}, New lines: {len(new_lines)}")

# Verify
content = open('frontend/js/app.js', encoding='utf-8').read()
if "Other Repository Documents" in content:
    print("WARNING: still found 'Other Repository Documents'")
else:
    print("OK: 'Other Repository Documents' removed from comparison dropdowns")
if "otherDocsForA" in content or "otherDocsForB" in content:
    print("WARNING: old otherDocs variables still present")
else:
    print("OK: old otherDocs variables gone")
