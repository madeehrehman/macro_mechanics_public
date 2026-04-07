#!/usr/bin/env python
"""Summary of Fed data available for RL training."""

import sys
sys.path.insert(0, "src")

from macro_mechanics.config import Config
from macro_mechanics.database.session import marketdata_session_scope
from sqlalchemy import text

config = Config()
schema = config.database.marketdata_schema

print("=" * 70)
print("FED DATA FOR RL AGENT TRAINING - SUMMARY")
print("=" * 70)

with marketdata_session_scope(config.database) as session:
    session.execute(text(f"SET search_path TO {schema}"))
    
    # RL training period: 2016-2025
    start_date = '2016-01-01'
    end_date = '2025-12-31'
    
    print(f"\nTraining Period: {start_date} to {end_date}")
    print("\n" + "-" * 70)
    
    # Key document types for RL training
    key_types = ['statement', 'minutes', 'sep']
    
    for doc_type in key_types:
        # Total count
        result = session.execute(text("""
            SELECT COUNT(*) 
            FROM fed_documents
            WHERE doc_type = :type
              AND doc_date >= :start_date
              AND doc_date <= :end_date
        """), {"type": doc_type, "start_date": start_date, "end_date": end_date})
        total = result.scalar()
        
        # With text
        result = session.execute(text("""
            SELECT COUNT(*) 
            FROM fed_documents
            WHERE doc_type = :type
              AND doc_date >= :start_date
              AND doc_date <= :end_date
              AND text IS NOT NULL
              AND LENGTH(text) > 100
        """), {"type": doc_type, "start_date": start_date, "end_date": end_date})
        with_text = result.scalar()
        
        # Date range
        result = session.execute(text("""
            SELECT MIN(doc_date), MAX(doc_date)
            FROM fed_documents
            WHERE doc_type = :type
              AND doc_date >= :start_date
              AND doc_date <= :end_date
        """), {"type": doc_type, "start_date": start_date, "end_date": end_date})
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
          AND doc_date >= :start_date
          AND doc_date <= :end_date
    """), {"start_date": start_date, "end_date": end_date})
    row = result.fetchone()
    
    print(f"  Total key documents: {row[0]}")
    print(f"  With usable text: {row[1]} ({row[1]/row[0]*100:.1f}%)")
    
    # Sample documents
    print("\n" + "-" * 70)
    print("\nSAMPLE DOCUMENTS (with text):")
    
    result = session.execute(text("""
        SELECT doc_date, doc_type, 
               SUBSTRING(title, 1, 50) as title_short,
               LENGTH(text) as text_length
        FROM fed_documents
        WHERE doc_type IN ('statement', 'minutes', 'sep')
          AND doc_date >= :start_date
          AND doc_date <= :end_date
          AND text IS NOT NULL
          AND LENGTH(text) > 100
        ORDER BY doc_date DESC
        LIMIT 10
    """), {"start_date": start_date, "end_date": end_date})
    
    for row in result:
        print(f"  {row[0]} | {row[1]:10s} | {row[3]:5d} chars | {row[2]}...")

print("\n" + "=" * 70)
print("Fed data ready for RL agent training!")
print("=" * 70)

