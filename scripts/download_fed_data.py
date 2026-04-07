#!/usr/bin/env python
"""
Fed Data Downloader - Run manually to fetch all FOMC documents.

Usage:
    python download_fed_data.py [--start-year 2016] [--fetch-text]

This will:
1. Fetch 6,222 FOMC documents from Fed JSON API (1936-2025)
2. Store metadata in PostgreSQL database
3. Optionally fetch full text for HTML documents
"""

import sys
import json
import argparse
from datetime import date, datetime
from typing import Dict, List, Any, Optional

import requests
from sqlalchemy import text

# Setup path
sys.path.insert(0, "src")

from macro_mechanics.config import Config
from macro_mechanics.database.session import marketdata_session_scope


# Fed JSON API endpoints
FED_BASE = "https://www.federalreserve.gov"
JSON_RECENT = f"{FED_BASE}/monetarypolicy/materials/assets/final-recent.json"
JSON_HIST = f"{FED_BASE}/monetarypolicy/materials/assets/final-hist.json"

# Document type mapping
DOC_TYPES = {
    "St": "statement", "Mn": "minutes", "MoA": "minutes_actions",
    "HMin": "historical_minutes", "SEP": "sep", "PrC": "press_conf",
    "Trns": "transcript", "Grbk": "greenbook", "Blbk": "bluebook",
    "Tl": "tealbook", "Bgbk": "beige_book", "Rdbk": "redbook",
    "ROPA": "records_policy", "MemD": "memoranda", "Ag": "agenda",
    "PrMat": "presentation", "ExCommMin": "exec_comm_min",
}


def fetch_json(url: str) -> List[Dict]:
    """Fetch JSON from Fed API."""
    print(f"  Fetching {url.split('/')[-1]}...")
    r = requests.get(url, timeout=60)
    r.raise_for_status()
    data = json.loads(r.content.decode('utf-8-sig'))
    return data.get('mtgitems', [])


def get_document_url(doc: Dict) -> Optional[str]:
    """Extract best URL (prefer HTML over PDF)."""
    # Check 'files' array
    for f in doc.get('files', []):
        url = f.get('url', '')
        if url.endswith('.htm') or url.endswith('.html'):
            return url if url.startswith('http') else f"{FED_BASE}{url}"
    
    # Check 'url' field
    url = doc.get('url', '')
    if url:
        return url if url.startswith('http') else f"{FED_BASE}{url}"
    
    return None


def create_table(db_config):
    """Create fed_documents table if not exists."""
    schema = getattr(db_config, 'marketdata_schema', 'capital_mechanics')
    
    with marketdata_session_scope(db_config) as session:
        session.execute(text(f"SET search_path TO {schema}"))
        session.execute(text("""
            CREATE TABLE IF NOT EXISTS fed_documents (
                id SERIAL PRIMARY KEY,
                doc_date DATE NOT NULL,
                meeting_date DATE,
                doc_type VARCHAR(50) NOT NULL,
                doc_type_raw VARCHAR(20),
                title VARCHAR(500),
                url VARCHAR(500),
                text TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(doc_date, doc_type_raw, url)
            )
        """))
        session.execute(text("""
            CREATE INDEX IF NOT EXISTS idx_fed_docs_date ON fed_documents(doc_date)
        """))
        session.execute(text("""
            CREATE INDEX IF NOT EXISTS idx_fed_docs_type ON fed_documents(doc_type)
        """))
        session.commit()
    print("  Table fed_documents ready")


def save_documents(db_config, docs: List[Dict], fetch_text: bool = False):
    """Save documents to database."""
    schema = getattr(db_config, 'marketdata_schema', 'capital_mechanics')
    saved = 0
    skipped = 0
    
    with marketdata_session_scope(db_config) as session:
        session.execute(text(f"SET search_path TO {schema}"))
        
        for doc in docs:
            # Parse date
            date_str = doc.get('d') or doc.get('mtg')
            if not date_str:
                continue
            try:
                doc_date = datetime.strptime(date_str[:10], "%Y-%m-%d").date()
            except ValueError:
                continue
            
            # Get type and URL
            doc_type_raw = doc.get('type', 'unknown')
            doc_type = DOC_TYPES.get(doc_type_raw, doc_type_raw)
            url = get_document_url(doc)
            
            if not url:
                continue
            
            # Check if exists
            exists = session.execute(text("""
                SELECT 1 FROM fed_documents 
                WHERE doc_date = :date AND doc_type_raw = :type AND url = :url
            """), {"date": doc_date, "type": doc_type_raw, "url": url}).fetchone()
            
            if exists:
                skipped += 1
                continue
            
            # Optionally fetch text
            doc_text = None
            if fetch_text and url.endswith('.htm'):
                try:
                    r = requests.get(url, timeout=30)
                    if r.status_code == 200:
                        # Simple text extraction
                        from bs4 import BeautifulSoup
                        soup = BeautifulSoup(r.text, 'html.parser')
                        for tag in soup(['script', 'style', 'nav']):
                            tag.decompose()
                        doc_text = soup.get_text(separator=' ', strip=True)[:50000]
                except Exception:
                    pass
            
            # Insert
            title = doc.get('name', f"{doc_type} - {doc_date}")
            session.execute(text("""
                INSERT INTO fed_documents 
                (doc_date, meeting_date, doc_type, doc_type_raw, title, url, text)
                VALUES (:date, :mtg_date, :type, :type_raw, :title, :url, :text)
            """), {
                "date": doc_date,
                "mtg_date": doc_date,
                "type": doc_type,
                "type_raw": doc_type_raw,
                "title": title[:500],
                "url": url[:500],
                "text": doc_text
            })
            saved += 1
            
            if saved % 100 == 0:
                session.commit()
                print(f"    Saved {saved} documents...")
        
        session.commit()
    
    return saved, skipped


def main():
    parser = argparse.ArgumentParser(description="Download Fed FOMC documents")
    parser.add_argument("--start-year", type=int, default=1936, help="Start year (default: 1936)")
    parser.add_argument("--end-year", type=int, default=2025, help="End year (default: 2025)")
    parser.add_argument("--fetch-text", action="store_true", help="Fetch full text (slow)")
    parser.add_argument("--types", nargs="+", help="Doc types to fetch (St, Mn, SEP, etc.)")
    args = parser.parse_args()
    
    print("=" * 60)
    print("FED DATA DOWNLOADER")
    print("=" * 60)
    
    # Initialize
    config = Config()
    
    print("\n1. Creating database table...")
    create_table(config.database)
    
    print("\n2. Fetching FOMC documents from Fed API...")
    all_docs = []
    all_docs.extend(fetch_json(JSON_RECENT))
    all_docs.extend(fetch_json(JSON_HIST))
    print(f"  Total documents: {len(all_docs)}")
    
    # Filter by date
    filtered = []
    for doc in all_docs:
        date_str = doc.get('d') or doc.get('mtg')
        if not date_str:
            continue
        try:
            year = int(date_str[:4])
            if args.start_year <= year <= args.end_year:
                if args.types is None or doc.get('type') in args.types:
                    filtered.append(doc)
        except ValueError:
            continue
    
    print(f"  Filtered to {len(filtered)} documents ({args.start_year}-{args.end_year})")
    
    if args.types:
        print(f"  Types: {args.types}")
    
    print("\n3. Saving to database...")
    saved, skipped = save_documents(config.database, filtered, args.fetch_text)
    
    print(f"\n" + "=" * 60)
    print(f"COMPLETE!")
    print(f"  New documents saved: {saved}")
    print(f"  Already existed: {skipped}")
    print("=" * 60)


if __name__ == "__main__":
    main()

