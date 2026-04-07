#!/usr/bin/env python
"""Complete summary of ALL Fed documents from 1936-2025."""

import sys
sys.path.insert(0, "src")

from macro_mechanics.config import Config
from macro_mechanics.database.session import marketdata_session_scope
from sqlalchemy import text

config = Config()
schema = config.database.marketdata_schema

print("=" * 70)
print("COMPLETE FED DOCUMENTS DATABASE (1936-2025)")
print("=" * 70)

with marketdata_session_scope(config.database) as session:
    session.execute(text(f"SET search_path TO {schema}"))
    
    # Total count
    result = session.execute(text("SELECT COUNT(*) FROM fed_documents"))
    total = result.scalar()
    print(f"\nTotal documents: {total:,}")
    
    # Date range
    result = session.execute(text("SELECT MIN(doc_date), MAX(doc_date) FROM fed_documents"))
    date_range = result.fetchone()
    print(f"Date range: {date_range[0]} to {date_range[1]}")
    
    # Documents with text
    result = session.execute(text("""
        SELECT 
            COUNT(*) as total,
            COUNT(CASE WHEN text IS NOT NULL AND LENGTH(text) > 100 THEN 1 END) as with_text
        FROM fed_documents
    """))
    row = result.fetchone()
    print(f"Documents with text: {row[1]:,} / {row[0]:,} ({row[1]/row[0]*100:.1f}%)")
    
    # Key document types for RL training
    print("\n" + "-" * 70)
    print("KEY DOCUMENT TYPES FOR RL TRAINING:")
    print("-" * 70)
    
    key_types = ['statement', 'minutes', 'sep', 'transcript', 'historical_minutes']
    
    for doc_type in key_types:
        result = session.execute(text("""
            SELECT 
                COUNT(*) as total,
                COUNT(CASE WHEN text IS NOT NULL AND LENGTH(text) > 100 THEN 1 END) as with_text,
                MIN(doc_date) as min_date,
                MAX(doc_date) as max_date
            FROM fed_documents
            WHERE doc_type = :type
        """), {"type": doc_type})
        row = result.fetchone()
        
        if row[0] > 0:
            print(f"\n{doc_type.upper()}:")
            print(f"  Total: {row[0]:,}")
            print(f"  With text: {row[1]:,} ({row[1]/row[0]*100:.1f}%)")
            print(f"  Date range: {row[2]} to {row[3]}")
    
    # Breakdown by era
    print("\n" + "-" * 70)
    print("DOCUMENTS BY ERA:")
    print("-" * 70)
    
    eras = [
        ("1936-1950", "1936-01-01", "1950-12-31"),
        ("1951-1970", "1951-01-01", "1970-12-31"),
        ("1971-1990", "1971-01-01", "1990-12-31"),
        ("1991-2010", "1991-01-01", "2010-12-31"),
        ("2011-2025", "2011-01-01", "2025-12-31"),
    ]
    
    for era_name, start, end in eras:
        result = session.execute(text("""
            SELECT COUNT(*)
            FROM fed_documents
            WHERE doc_date >= :start AND doc_date <= :end
        """), {"start": start, "end": end})
        count = result.scalar()
        print(f"  {era_name}: {count:,} documents")
    
    # RL training ready documents (Statements, Minutes, SEP with text)
    print("\n" + "-" * 70)
    print("RL TRAINING READY DOCUMENTS:")
    print("-" * 70)
    
    result = session.execute(text("""
        SELECT 
            COUNT(*) as total,
            COUNT(CASE WHEN text IS NOT NULL AND LENGTH(text) > 100 THEN 1 END) as with_text
        FROM fed_documents
        WHERE doc_type IN ('statement', 'minutes', 'sep')
    """))
    row = result.fetchone()
    
    print(f"  Statements + Minutes + SEP: {row[0]:,} total")
    print(f"  With usable text: {row[1]:,} ({row[1]/row[0]*100:.1f}%)")
    
    # Additional useful documents (transcripts, historical minutes)
    result = session.execute(text("""
        SELECT 
            COUNT(*) as total,
            COUNT(CASE WHEN text IS NOT NULL AND LENGTH(text) > 100 THEN 1 END) as with_text
        FROM fed_documents
        WHERE doc_type IN ('transcript', 'historical_minutes')
    """))
    row = result.fetchone()
    
    print(f"\n  Transcripts + Historical Minutes: {row[0]:,} total")
    print(f"  With usable text: {row[1]:,} ({row[1]/row[0]*100:.1f}%)")

print("\n" + "=" * 70)
print("Complete Fed data ready for RL agent training!")
print("=" * 70)

