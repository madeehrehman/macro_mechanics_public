#!/usr/bin/env python
"""Check document formats for transcripts and historical minutes."""

import sys
sys.path.insert(0, "src")

from macro_mechanics.config import Config
from macro_mechanics.database.session import marketdata_session_scope
from sqlalchemy import text

config = Config()
schema = config.database.marketdata_schema

print("=" * 70)
print("DOCUMENT FORMAT ANALYSIS")
print("=" * 70)

with marketdata_session_scope(config.database) as session:
    session.execute(text(f"SET search_path TO {schema}"))
    
    # Check formats for transcripts
    result = session.execute(text("""
        SELECT 
            CASE 
                WHEN url LIKE '%.pdf' THEN 'PDF'
                WHEN url LIKE '%.htm%' THEN 'HTML'
                WHEN url LIKE '%.txt' THEN 'TXT'
                ELSE 'OTHER'
            END as format,
            COUNT(*) as count
        FROM fed_documents
        WHERE doc_type = 'transcript'
          AND url IS NOT NULL
        GROUP BY format
        ORDER BY count DESC
    """))
    
    print("\nTRANSCRIPT FORMATS:")
    for row in result:
        print(f"  {row[0]:10s}: {row[1]:,} documents")
    
    # Check formats for historical minutes
    result = session.execute(text("""
        SELECT 
            CASE 
                WHEN url LIKE '%.pdf' THEN 'PDF'
                WHEN url LIKE '%.htm%' THEN 'HTML'
                WHEN url LIKE '%.txt' THEN 'TXT'
                ELSE 'OTHER'
            END as format,
            COUNT(*) as count
        FROM fed_documents
        WHERE doc_type = 'historical_minutes'
          AND url IS NOT NULL
        GROUP BY format
        ORDER BY count DESC
    """))
    
    print("\nHISTORICAL MINUTES FORMATS:")
    for row in result:
        print(f"  {row[0]:10s}: {row[1]:,} documents")
    
    # Sample URLs
    print("\n" + "-" * 70)
    print("SAMPLE URLS:")
    print("-" * 70)
    
    result = session.execute(text("""
        SELECT doc_date, doc_type, url
        FROM fed_documents
        WHERE doc_type IN ('transcript', 'historical_minutes')
          AND url IS NOT NULL
        ORDER BY doc_date DESC
        LIMIT 5
    """))
    
    for row in result:
        print(f"\n  {row[0]} | {row[1]:20s}")
        print(f"    {row[2][:80]}...")

print("\n" + "=" * 70)

