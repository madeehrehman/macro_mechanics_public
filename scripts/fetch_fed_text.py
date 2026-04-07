#!/usr/bin/env python
"""Fetch text content for Fed documents that don't have it yet."""

import sys
sys.path.insert(0, "src")

import requests
from bs4 import BeautifulSoup
from macro_mechanics.config import Config
from macro_mechanics.database.session import marketdata_session_scope
from sqlalchemy import text
from datetime import date

config = Config()
schema = config.database.marketdata_schema

# Document types we care about for RL training
IMPORTANT_TYPES = ['statement', 'minutes', 'sep']
FED_BASE = "https://www.federalreserve.gov"

print("=" * 60)
print("FETCHING FED DOCUMENT TEXT")
print("=" * 60)

with marketdata_session_scope(config.database) as session:
    session.execute(text(f"SET search_path TO {schema}"))
    
    # Get documents without text - prioritize key types, then historical
    query = text("""
        SELECT id, doc_date, doc_type, url, title
        FROM fed_documents
        WHERE text IS NULL
          AND doc_type IN ('statement', 'minutes', 'sep', 'transcript', 'historical_minutes')
          AND url IS NOT NULL
          AND (url LIKE '%.htm' OR url LIKE '%.html')
        ORDER BY 
          CASE doc_type 
            WHEN 'statement' THEN 1
            WHEN 'minutes' THEN 2
            WHEN 'sep' THEN 3
            WHEN 'transcript' THEN 4
            WHEN 'historical_minutes' THEN 5
          END,
          doc_date DESC
        LIMIT 500
    """)
    
    result = session.execute(query)
    docs = result.fetchall()
    
    print(f"\nFound {len(docs)} documents without text (prioritizing key types)")
    
    fetched = 0
    failed = 0
    
    for doc_id, doc_date, doc_type, url, title in docs:
        try:
            # Ensure full URL
            if not url.startswith('http'):
                url = f"{FED_BASE}{url}"
            
            # Fetch page
            response = requests.get(url, timeout=30)
            if response.status_code != 200:
                failed += 1
                continue
            
            # Extract text
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # Remove script, style, nav elements
            for tag in soup(['script', 'style', 'nav', 'footer', 'header']):
                tag.decompose()
            
            # Find main content
            content = soup.find("div", {"class": "col-xs-12 col-sm-8 col-md-8"})
            if not content:
                content = soup.find("div", {"id": "article"})
            if not content:
                content = soup.find("main")
            if not content:
                content = soup
            
            doc_text = content.get_text(separator=" ", strip=True)
            doc_text = doc_text[:50000]  # Limit size
            
            if len(doc_text) < 100:  # Too short, probably not real content
                failed += 1
                continue
            
            # Update database
            update = text("""
                UPDATE fed_documents
                SET text = :text
                WHERE id = :id
            """)
            session.execute(update, {"text": doc_text, "id": doc_id})
            
            fetched += 1
            
            if fetched % 10 == 0:
                session.commit()
                print(f"  Fetched {fetched} documents...")
        
        except Exception as e:
            failed += 1
            if failed % 10 == 0:
                print(f"  Failed {failed} documents...")
            continue
    
    session.commit()
    
    print(f"\n" + "=" * 60)
    print(f"COMPLETE!")
    print(f"  Fetched text for: {fetched} documents")
    print(f"  Failed: {failed} documents")
    print("=" * 60)

