#!/usr/bin/env python
"""Summary of ALL historical Fed data for RL training."""

import sys
sys.path.insert(0, "src")

from macro_mechanics.config import Config
from macro_mechanics.database.session import marketdata_session_scope
from sqlalchemy import text

config = Config()
schema = config.database.marketdata_schema

print("=" * 70)
print("COMPLETE HISTORICAL FED DATA FOR RL AGENT TRAINING")
print("=" * 70)

with marketdata_session_scope(config.database) as session:
    session.execute(text(f"SET search_path TO {schema}"))
    
    # Key document types for RL training
    key_types = ['statement', 'minutes', 'sep']
    
    print("\nFULL HISTORICAL COVERAGE (1936-2025):")
    print("-" * 70)
    
    for doc_type in key_types:
        # Total count
        result = session.execute(text("""
            SELECT COUNT(*) 
            FROM fed_documents
            WHERE doc_type = :type
        """), {"type": doc_type})
        total = result.scalar()
        
        # With text
        result = session.execute(text("""
            SELECT COUNT(*) 
            FROM fed_documents
            WHERE doc_type = :type
              AND text IS NOT NULL
              AND LENGTH(text) > 100
        """), {"type": doc_type})
        with_text = result.scalar()
        
        # Date range
        result = session.execute(text("""
            SELECT MIN(doc_date), MAX(doc_date)
            FROM fed_documents
            WHERE doc_type = :type
        """), {"type": doc_type})
        date_range = result.fetchone()
        
        print(f"\n{doc_type.upper()}:")
        print(f"  Total documents: {total}")
        print(f"  With text: {with_text} ({with_text/total*100:.1f}%)")
        print(f"  Date range: {date_range[0]} to {date_range[1]}")
    
    # Overall summary
    print("\n" + "-" * 70)
    print("\nOVERALL SUMMARY:")
    
    result = session.execute(text("""
        SELECT 
            COUNT(*) as total,
            COUNT(CASE WHEN text IS NOT NULL AND LENGTH(text) > 100 THEN 1 END) as with_text
        FROM fed_documents
        WHERE doc_type IN ('statement', 'minutes', 'sep')
    """))
    row = result.fetchone()
    
    print(f"  Total key documents: {row[0]}")
    print(f"  With usable text: {row[1]} ({row[1]/row[0]*100:.1f}%)")
    
    # Breakdown by decade
    print("\n" + "-" * 70)
    print("\nBREAKDOWN BY DECADE (with text):")
    
    result = session.execute(text("""
        SELECT 
            EXTRACT(DECADE FROM doc_date)::int * 10 as decade,
            COUNT(*) as count
        FROM fed_documents
        WHERE doc_type IN ('statement', 'minutes', 'sep')
          AND text IS NOT NULL
          AND LENGTH(text) > 100
        GROUP BY EXTRACT(DECADE FROM doc_date)::int * 10
        ORDER BY decade
    """))
    
    for row in result:
        print(f"  {int(row[0])}s: {row[1]:4d} documents")
    
    # Sample documents from different eras
    print("\n" + "-" * 70)
    print("\nSAMPLE DOCUMENTS BY ERA:")
    
    # Early era (1936-1960)
    result = session.execute(text("""
        SELECT doc_date, doc_type, 
               SUBSTRING(title, 1, 50) as title_short,
               LENGTH(text) as text_length
        FROM fed_documents
        WHERE doc_type IN ('statement', 'minutes', 'sep')
          AND doc_date >= '1936-01-01'
          AND doc_date < '1960-01-01'
          AND text IS NOT NULL
          AND LENGTH(text) > 100
        ORDER BY doc_date DESC
        LIMIT 3
    """))
    
    print("\n  Early Era (1936-1960):")
    for row in result:
        print(f"    {row[0]} | {row[1]:10s} | {row[3]:5d} chars | {row[2]}...")
    
    # Modern era (2000-2025)
    result = session.execute(text("""
        SELECT doc_date, doc_type, 
               SUBSTRING(title, 1, 50) as title_short,
               LENGTH(text) as text_length
        FROM fed_documents
        WHERE doc_type IN ('statement', 'minutes', 'sep')
          AND doc_date >= '2000-01-01'
          AND text IS NOT NULL
          AND LENGTH(text) > 100
        ORDER BY doc_date DESC
        LIMIT 3
    """))
    
    print("\n  Modern Era (2000-2025):")
    for row in result:
        print(f"    {row[0]} | {row[1]:10s} | {row[3]:5d} chars | {row[2]}...")

print("\n" + "=" * 70)
print("Complete historical Fed data ready for RL agent training!")
print("=" * 70)

