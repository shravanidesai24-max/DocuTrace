"""
DocuTrace Database Viewer Utility
Quickly inspect tables, schema, and records inside docutrace.db
"""

import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "docutrace.db")

def print_table(title, rows, headers):
    print("\n" + "=" * 80)
    print(f"  {title.upper()} ({len(rows)} records)")
    print("=" * 80)
    if not rows:
        print("  (No records found)")
        return
    
    # Calculate column widths
    col_widths = [len(h) for h in headers]
    for row in rows:
        for idx, val in enumerate(row):
            val_str = str(val if val is not None else "")
            if len(val_str) > 40:
                val_str = val_str[:37] + "..."
            col_widths[idx] = max(col_widths[idx], len(val_str))
    
    # Format header
    hdr_line = " | ".join(h.ljust(col_widths[i]) for i, h in enumerate(headers))
    sep_line = "-+-".join("-" * col_widths[i] for i in range(len(headers)))
    print(hdr_line)
    print(sep_line)
    
    # Format rows
    for row in rows:
        row_str = []
        for i, val in enumerate(row):
            val_str = str(val if val is not None else "")
            if len(val_str) > 40:
                val_str = val_str[:37] + "..."
            row_str.append(val_str.ljust(col_widths[i]))
        print(" | ".join(row_str))

def main():
    if not os.path.exists(DB_PATH):
        print(f"Database not found at {DB_PATH}")
        return

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    # 1. Documents Table
    cur.execute("SELECT id, title, filename, category, word_count, uploaded_at FROM documents")
    docs = cur.fetchall()
    print_table("Documents Table", docs, ["ID", "Title", "Filename", "Category", "Words", "Uploaded At"])

    # 2. Recent Comparisons Table
    cur.execute("SELECT id, doc_a_name, doc_b_name, similarity_percentage, classification, compared_at FROM comparisons ORDER BY compared_at DESC LIMIT 5")
    comps = cur.fetchall()
    print_table("Recent Comparisons (Last 5)", comps, ["ID", "Doc A", "Doc B", "Similarity %", "Classification", "Compared At"])

    # 3. Recent Audit Logs
    cur.execute("SELECT id, event_type, entity_id, timestamp FROM audit_logs ORDER BY timestamp DESC LIMIT 5")
    audits = cur.fetchall()
    print_table("Recent Audit Logs (Last 5)", audits, ["Log ID", "Event Type", "Entity ID", "Timestamp"])

    conn.close()
    print("\n" + "=" * 80)
    print(f"Database File: {DB_PATH}")
    print("=" * 80 + "\n")

if __name__ == "__main__":
    main()
