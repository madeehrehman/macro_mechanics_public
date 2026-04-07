#!/usr/bin/env python
"""Verify Fed documents in database."""

import sys
sys.path.insert(0, "src")

from macro_mechanics.config import Config
from macro_mechanics.database.session import marketdata_session_scope
from sqlalchemy import text
from datetime import date

config = Config()
schema = config.database.marketdata_schema

print("=" * 60)
print("FED DOCUMENTS DATABASE VERIFICATION")
print("=" * 60)

with marketdata_session_scope(config.database) as session:
    session.execute(text(f"SET search_path TO {schema}"))
    
    # Total count
    result = session.execute(text("SELECT COUNT(*) FROM fed_documents"))
    total = result.scalar()
    print(f"\nTotal documents: {total}")
    
    # Count by type
    result = session.execute(text("""
        SELECT doc_type, COUNT(*) 
        FROM fed_documents 
        GROUP BY doc_type 
        ORDER BY COUNT(*) DESC
    """))
    print("\nDocuments by type:")
    for row in result:
        print(f"  {row[0]:20s}: {row[1]:4d}")
    
    # Count with text
    result = session.execute(text("""
        SELECT 
            COUNT(*) as total,
            COUNT(text) as with_text,
            COUNT(*) - COUNT(text) as without_text
        FROM fed_documents
    """))
    row = result.fetchone()
    print(f"\nText content:")
    print(f"  Total documents: {row[0]}")
    print(f"  With text: {row[1]}")
    print(f"  Without text: {row[2]}")
    
    # Date range
    result = session.execute(text("""
        SELECT MIN(doc_date), MAX(doc_date) 
        FROM fed_documents
    """))
    row = result.fetchone()
    print(f"\nDate range: {row[0]} to {row[1]}")
    
    # Recent documents sample
    result = session.execute(text("""
        SELECT doc_date, doc_type, title, 
               CASE WHEN text IS NOT NULL THEN 'YES' ELSE 'NO' END as has_text
        FROM fed_documents 
        WHERE doc_date >= '2024-01-01'
        ORDER BY doc_date DESC
        LIMIT 10
    """))
    print("\nRecent documents (2024+):")
    for row in result:
        print(f"  {row[0]} | {row[1]:15s} | {row[3]:3s} | {row[2][:50]}...")

print("\n" + "=" * 60)

