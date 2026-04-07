"""
Fed Communications Provider - Scrapes FOMC statements, minutes, and speeches.

Data Sources:
- FOMC Statements: Post-meeting policy announcements (8x/year)
- FOMC Minutes: Detailed meeting discussions (released 3 weeks after)
- Fed Speeches: Board member speeches and testimonies

This data is critical for regime classification because:
- Forward guidance signals policy direction
- Tone shifts precede rate changes by 1-2 meetings
- "Hawkish" vs "Dovish" language predicts TIGHTENING vs EASING regimes
"""

import re
import requests
from bs4 import BeautifulSoup
from datetime import datetime, date, timedelta
from dataclasses import dataclass
from typing import List, Optional, Dict, Any, Tuple
from enum import Enum
import time
from loguru import logger
import pandas as pd

from sqlalchemy import Column, String, DateTime, Text, Enum as SQLEnum, Integer, text
from sqlalchemy.orm import declarative_base

# Import database models
from macro_mechanics.database.session import marketdata_session_scope
from macro_mechanics.config import Config


class FedCommType(str, Enum):
    """Types of Federal Reserve communications."""
    FOMC_STATEMENT = "fomc_statement"
    FOMC_MINUTES = "fomc_minutes"
    FOMC_SEP = "fomc_sep"  # Summary of Economic Projections (dot plot)
    FOMC_PRESS_CONF = "fomc_press_conf"
    FED_SPEECH = "fed_speech"
    FED_TESTIMONY = "fed_testimony"
    BEIGE_BOOK = "beige_book"


@dataclass
class FedCommunication:
    """A single Fed communication document."""
    date: date
    comm_type: FedCommType
    title: str
    text: str
    url: str
    speaker: Optional[str] = None  # For speeches
    meeting_date: Optional[date] = None  # For minutes (linked to meeting)
    

class FedCommsProvider:
    """
    Provider for Federal Reserve communications data.
    
    Uses the Fed's official JSON API for comprehensive access to:
    - 6,222+ FOMC documents from 1936-present
    - Statements, Minutes, Transcripts, Greenbook, Bluebook, SEP, etc.
    
    API Endpoints:
    - final-recent.json: Recent documents (~1,000)
    - final-hist.json: Historical documents (~5,000)
    """
    
    BASE_URL = "https://www.federalreserve.gov"
    FOMC_CALENDAR_URL = f"{BASE_URL}/monetarypolicy/fomccalendars.htm"
    FOMC_HISTORICAL_URL = f"{BASE_URL}/monetarypolicy/fomc_historical_year.htm"
    SPEECHES_URL = f"{BASE_URL}/newsevents/speeches.htm"
    
    # JSON API endpoints (comprehensive FOMC data)
    JSON_API_BASE = f"{BASE_URL}/monetarypolicy/materials/assets/"
    JSON_RECENT = f"{JSON_API_BASE}final-recent.json"
    JSON_HIST = f"{JSON_API_BASE}final-hist.json"
    JSON_MEMOS = f"{JSON_API_BASE}final-memos.json"
    
    # Document type mapping (API code -> readable name)
    DOC_TYPE_MAP = {
        "St": FedCommType.FOMC_STATEMENT,
        "Mn": FedCommType.FOMC_MINUTES,
        "MoA": FedCommType.FOMC_MINUTES,  # Minutes of Actions
        "HMin": FedCommType.FOMC_MINUTES,  # Historical Minutes
        "SEP": FedCommType.FOMC_SEP,
        "PrC": FedCommType.FOMC_PRESS_CONF,
        "Trns": "transcript",
        "Grbk": "greenbook",
        "Blbk": "bluebook", 
        "Tl": "tealbook",
        "Bgbk": FedCommType.BEIGE_BOOK,
        "Rdbk": FedCommType.BEIGE_BOOK,  # Redbook (old name)
        "ROPA": "records_of_policy",
        "MemD": "memoranda",
        "Ag": "agenda",
        "PrMat": "presentation",
    }
    
    # Rate limiting
    REQUEST_DELAY = 0.5  # seconds between requests
    
    def __init__(self, db_config=None):
        """Initialize the Fed comms provider."""
        self.db_config = db_config
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        })
        self._last_request_time = 0
        
    def _rate_limit(self):
        """Enforce rate limiting between requests."""
        elapsed = time.time() - self._last_request_time
        if elapsed < self.REQUEST_DELAY:
            time.sleep(self.REQUEST_DELAY - elapsed)
        self._last_request_time = time.time()
    
    def _fetch_page(self, url: str) -> Optional[BeautifulSoup]:
        """Fetch and parse a web page."""
        self._rate_limit()
        try:
            response = self.session.get(url, timeout=30)
            response.raise_for_status()
            return BeautifulSoup(response.text, "html.parser")
        except Exception as e:
            logger.error(f"Failed to fetch {url}: {e}")
            return None
    
    def _extract_text_from_html(self, soup: BeautifulSoup) -> str:
        """Extract clean text from HTML content."""
        # Remove script and style elements
        for element in soup(["script", "style", "nav", "footer", "header"]):
            element.decompose()
        
        # Find main content area
        content = soup.find("div", {"class": "col-xs-12 col-sm-8 col-md-8"})
        if not content:
            content = soup.find("div", {"id": "article"})
        if not content:
            content = soup.find("main")
        if not content:
            content = soup
        
        text = content.get_text(separator=" ", strip=True)
        # Clean up whitespace
        text = re.sub(r"\s+", " ", text)
        return text.strip()
    
    # =========================================================================
    # JSON API Methods (Comprehensive FOMC Data)
    # =========================================================================
    
    def fetch_all_fomc_json(self) -> List[Dict[str, Any]]:
        """
        Fetch ALL FOMC documents from Fed JSON API.
        
        Returns 6,000+ documents from 1936-present including:
        - Statements, Minutes, Transcripts
        - Greenbook, Bluebook, Tealbook
        - SEP, Press Conferences, Beige Books
        
        Returns:
            List of document metadata dicts
        """
        import json
        
        all_items = []
        
        for url in [self.JSON_RECENT, self.JSON_HIST]:
            try:
                response = self.session.get(url, timeout=60)
                response.raise_for_status()
                # Handle UTF-8 BOM
                text = response.content.decode('utf-8-sig')
                data = json.loads(text)
                items = data.get('mtgitems', [])
                all_items.extend(items)
            except Exception as e:
                logger.error(f"Failed to fetch {url}: {e}")
        
        logger.info(f"Fetched {len(all_items)} FOMC documents from JSON API")
        return all_items
    
    def get_fomc_documents_by_type(
        self,
        doc_types: List[str] = None,
        start_date: date = None,
        end_date: date = None
    ) -> List[Dict[str, Any]]:
        """
        Get FOMC documents filtered by type and date.
        
        Args:
            doc_types: List of type codes (St, Mn, SEP, Trns, Grbk, etc.)
                      None = all types
            start_date: Filter from this date
            end_date: Filter to this date
            
        Returns:
            List of document metadata
        """
        all_docs = self.fetch_all_fomc_json()
        
        filtered = []
        for doc in all_docs:
            # Get date
            doc_date_str = doc.get('d') or doc.get('mtg')
            if not doc_date_str:
                continue
            try:
                doc_date = datetime.strptime(doc_date_str[:10], "%Y-%m-%d").date()
            except ValueError:
                continue
            
            # Filter by date
            if start_date and doc_date < start_date:
                continue
            if end_date and doc_date > end_date:
                continue
            
            # Filter by type
            doc_type = doc.get('type')
            if doc_types and doc_type not in doc_types:
                continue
            
            doc['parsed_date'] = doc_date
            filtered.append(doc)
        
        return sorted(filtered, key=lambda x: x['parsed_date'])
    
    def get_document_url(self, doc: Dict[str, Any]) -> Optional[str]:
        """Extract the best URL for a document (prefer HTML over PDF)."""
        # Check 'files' array (recent format)
        files = doc.get('files', [])
        html_url = None
        pdf_url = None
        
        for f in files:
            url = f.get('url', '')
            if url.endswith('.htm') or url.endswith('.html'):
                html_url = url
            elif url.endswith('.pdf'):
                pdf_url = url
        
        # Check direct 'url' field (historical format)
        if not html_url and not pdf_url:
            url = doc.get('url', '')
            if url:
                if url.endswith('.htm') or url.endswith('.html'):
                    html_url = url
                else:
                    pdf_url = url
        
        # Prefer HTML
        best_url = html_url or pdf_url
        if best_url and not best_url.startswith('http'):
            best_url = f"{self.BASE_URL}{best_url}"
        
        return best_url
    
    def fetch_document_text(self, doc: Dict[str, Any]) -> Optional[str]:
        """Fetch the text content of a document."""
        url = self.get_document_url(doc)
        if not url:
            return None
        
        # Skip PDFs for now (would need PDF parsing)
        if url.endswith('.pdf'):
            return None
        
        soup = self._fetch_page(url)
        if not soup:
            return None
        
        return self._extract_text_from_html(soup)
    
    def get_fomc_summary(self) -> Dict[str, Any]:
        """Get a summary of available FOMC data."""
        from collections import Counter
        
        all_docs = self.fetch_all_fomc_json()
        
        # Count by type
        types = Counter(d.get('type') for d in all_docs)
        
        # Date range
        dates = [d.get('d') or d.get('mtg') for d in all_docs]
        dates = [d for d in dates if d]
        
        return {
            "total_documents": len(all_docs),
            "date_range": (min(dates), max(dates)) if dates else None,
            "by_type": dict(types.most_common()),
        }
    
    # =========================================================================
    # FOMC Statements
    # =========================================================================
    
    def get_fomc_statement_urls(
        self, 
        start_year: int = 2016, 
        end_year: Optional[int] = None
    ) -> List[Tuple[date, str]]:
        """
        Get URLs for FOMC statements.
        
        FOMC statements are located at:
        - /newsevents/pressreleases/monetary{YYYYMMDD}a.htm (current structure)
        
        Returns:
            List of (date, url) tuples
        """
        if end_year is None:
            end_year = datetime.now().year
        
        statements = []
        
        # The main calendar page has all recent FOMC documents
        soup = self._fetch_page(self.FOMC_CALENDAR_URL)
        if soup:
            for link in soup.find_all("a", href=True):
                href = link.get("href", "")
                
                # Statement pattern: /newsevents/pressreleases/monetary{date}a.htm
                match = re.search(r"monetary(\d{8})a\.htm", href)
                if match:
                    date_str = match.group(1)
                    try:
                        stmt_date = datetime.strptime(date_str, "%Y%m%d").date()
                        if start_year <= stmt_date.year <= end_year:
                            full_url = href if href.startswith("http") else f"{self.BASE_URL}{href}"
                            statements.append((stmt_date, full_url))
                    except ValueError:
                        pass
        
        # Historical pages for years before 2020 (calendar page only has 2020+)
        for year in range(start_year, min(end_year + 1, 2020)):
            logger.debug(f"Checking historical archive for {year}...")
            page_url = f"{self.BASE_URL}/monetarypolicy/fomchistorical{year}.htm"
            soup = self._fetch_page(page_url)
            if not soup:
                continue
            
            for link in soup.find_all("a", href=True):
                href = link.get("href", "")
                # Historical pattern: /newsevents/pressreleases/monetary{date}a.htm
                match = re.search(r"monetary(\d{8})a?\.htm", href)
                if match:
                    date_str = match.group(1)
                    try:
                        stmt_date = datetime.strptime(date_str, "%Y%m%d").date()
                        if stmt_date.year == year:
                            full_url = href if href.startswith("http") else f"{self.BASE_URL}{href}"
                            statements.append((stmt_date, full_url))
                    except ValueError:
                        pass
        
        # Remove duplicates and sort
        statements = list(set(statements))
        statements.sort(key=lambda x: x[0])
        
        logger.info(f"Found {len(statements)} FOMC statements from {start_year} to {end_year}")
        return statements
    
    def get_fomc_sep_urls(
        self, 
        start_year: int = 2016, 
        end_year: Optional[int] = None
    ) -> List[Tuple[date, str]]:
        """
        Get URLs for Summary of Economic Projections (SEP).
        
        The SEP includes the famous "dot plot" showing FOMC members' rate projections.
        Released 4 times per year (Mar, Jun, Sep, Dec meetings).
        
        Returns:
            List of (date, url) tuples
        """
        if end_year is None:
            end_year = datetime.now().year
        
        projections = []
        
        # SEPs from main calendar page (2020+)
        soup = self._fetch_page(self.FOMC_CALENDAR_URL)
        if soup:
            for link in soup.find_all("a", href=True):
                href = link.get("href", "")
                
                # SEP pattern: /monetarypolicy/fomcprojtabl{date}.htm
                match = re.search(r"fomcprojtabl(\d{8})\.htm", href)
                if match:
                    date_str = match.group(1)
                    try:
                        sep_date = datetime.strptime(date_str, "%Y%m%d").date()
                        if start_year <= sep_date.year <= end_year:
                            full_url = href if href.startswith("http") else f"{self.BASE_URL}{href}"
                            projections.append((sep_date, full_url))
                    except ValueError:
                        pass
        
        # Historical pages for years before 2020
        # Note: Historical SEP uses different pattern: FOMC{date}SEPcompilation.pdf
        for year in range(start_year, min(end_year + 1, 2020)):
            logger.debug(f"Checking historical archive for {year} SEP...")
            page_url = f"{self.BASE_URL}/monetarypolicy/fomchistorical{year}.htm"
            soup = self._fetch_page(page_url)
            if not soup:
                continue
            
            for link in soup.find_all("a", href=True):
                href = link.get("href", "")
                
                # New pattern (rare in historical)
                match = re.search(r"fomcprojtabl(\d{8})\.htm", href)
                if match:
                    date_str = match.group(1)
                    try:
                        sep_date = datetime.strptime(date_str, "%Y%m%d").date()
                        if sep_date.year == year:
                            full_url = href if href.startswith("http") else f"{self.BASE_URL}{href}"
                            projections.append((sep_date, full_url))
                    except ValueError:
                        pass
                
                # Historical pattern: FOMC{date}SEPcompilation.pdf
                match = re.search(r"FOMC(\d{8})SEPcompilation\.pdf", href)
                if match:
                    date_str = match.group(1)
                    try:
                        sep_date = datetime.strptime(date_str, "%Y%m%d").date()
                        if sep_date.year == year:
                            full_url = href if href.startswith("http") else f"{self.BASE_URL}{href}"
                            projections.append((sep_date, full_url))
                    except ValueError:
                        pass
        
        projections = list(set(projections))
        projections.sort(key=lambda x: x[0])
        
        logger.info(f"Found {len(projections)} SEP documents from {start_year} to {end_year}")
        return projections
    
    def fetch_fomc_sep(self, date_url: Tuple[date, str]) -> Optional[FedCommunication]:
        """Fetch Summary of Economic Projections."""
        sep_date, url = date_url
        
        soup = self._fetch_page(url)
        if not soup:
            return None
        
        text = self._extract_text_from_html(soup)
        if len(text) < 100:
            logger.warning(f"Short/empty SEP at {url}")
            return None
        
        return FedCommunication(
            date=sep_date,
            comm_type=FedCommType.FOMC_SEP,
            title=f"Summary of Economic Projections - {sep_date.strftime('%B %d, %Y')}",
            text=text,
            url=url,
            meeting_date=sep_date
        )
    
    def get_all_fomc_sep(
        self, 
        start_year: int = 2016, 
        end_year: Optional[int] = None
    ) -> List[FedCommunication]:
        """Fetch all SEP documents for the given date range."""
        urls = self.get_fomc_sep_urls(start_year, end_year)
        seps = []
        
        for i, date_url in enumerate(urls):
            logger.info(f"Fetching SEP {i+1}/{len(urls)}: {date_url[0]}")
            sep = self.fetch_fomc_sep(date_url)
            if sep:
                seps.append(sep)
        
        return seps
    
    def fetch_fomc_statement(self, date_url: Tuple[date, str]) -> Optional[FedCommunication]:
        """Fetch a single FOMC statement."""
        stmt_date, url = date_url
        
        soup = self._fetch_page(url)
        if not soup:
            return None
        
        text = self._extract_text_from_html(soup)
        if len(text) < 100:
            logger.warning(f"Short/empty statement at {url}")
            return None
        
        return FedCommunication(
            date=stmt_date,
            comm_type=FedCommType.FOMC_STATEMENT,
            title=f"FOMC Statement - {stmt_date.strftime('%B %d, %Y')}",
            text=text,
            url=url
        )
    
    def get_all_fomc_statements(
        self, 
        start_year: int = 2016, 
        end_year: Optional[int] = None
    ) -> List[FedCommunication]:
        """Fetch all FOMC statements for the given date range."""
        urls = self.get_fomc_statement_urls(start_year, end_year)
        statements = []
        
        for i, date_url in enumerate(urls):
            logger.info(f"Fetching statement {i+1}/{len(urls)}: {date_url[0]}")
            stmt = self.fetch_fomc_statement(date_url)
            if stmt:
                statements.append(stmt)
        
        return statements
    
    # =========================================================================
    # FOMC Minutes
    # =========================================================================
    
    def get_fomc_minutes_urls(
        self, 
        start_year: int = 2016, 
        end_year: Optional[int] = None
    ) -> List[Tuple[date, str]]:
        """
        Get URLs for FOMC meeting minutes.
        
        Minutes are located at: /monetarypolicy/fomcminutes{YYYYMMDD}.htm
        Released 3 weeks after each FOMC meeting.
        """
        if end_year is None:
            end_year = datetime.now().year
        
        minutes = []
        
        # Main calendar page has all recent minutes
        soup = self._fetch_page(self.FOMC_CALENDAR_URL)
        if soup:
            for link in soup.find_all("a", href=True):
                href = link.get("href", "")
                
                # Minutes pattern: /monetarypolicy/fomcminutes{date}.htm
                match = re.search(r"fomcminutes(\d{8})\.htm", href)
                if match:
                    date_str = match.group(1)
                    try:
                        min_date = datetime.strptime(date_str, "%Y%m%d").date()
                        if start_year <= min_date.year <= end_year:
                            full_url = href if href.startswith("http") else f"{self.BASE_URL}{href}"
                            minutes.append((min_date, full_url))
                    except ValueError:
                        pass
        
        # Historical pages for years before 2020
        for year in range(start_year, min(end_year + 1, 2020)):
            logger.debug(f"Checking historical archive for {year} minutes...")
            page_url = f"{self.BASE_URL}/monetarypolicy/fomchistorical{year}.htm"
            soup = self._fetch_page(page_url)
            if not soup:
                continue
            
            for link in soup.find_all("a", href=True):
                href = link.get("href", "")
                match = re.search(r"fomcminutes(\d{8})\.htm", href)
                if match:
                    date_str = match.group(1)
                    try:
                        min_date = datetime.strptime(date_str, "%Y%m%d").date()
                        if min_date.year == year:
                            full_url = href if href.startswith("http") else f"{self.BASE_URL}{href}"
                            minutes.append((min_date, full_url))
                    except ValueError:
                        pass
        
        minutes = list(set(minutes))
        minutes.sort(key=lambda x: x[0])
        
        logger.info(f"Found {len(minutes)} FOMC minutes from {start_year} to {end_year}")
        return minutes
    
    def fetch_fomc_minutes(self, date_url: Tuple[date, str]) -> Optional[FedCommunication]:
        """Fetch FOMC meeting minutes."""
        min_date, url = date_url
        
        soup = self._fetch_page(url)
        if not soup:
            return None
        
        text = self._extract_text_from_html(soup)
        if len(text) < 500:
            logger.warning(f"Short/empty minutes at {url}")
            return None
        
        return FedCommunication(
            date=min_date,
            comm_type=FedCommType.FOMC_MINUTES,
            title=f"FOMC Minutes - {min_date.strftime('%B %d, %Y')}",
            text=text,
            url=url,
            meeting_date=min_date
        )
    
    def get_all_fomc_minutes(
        self, 
        start_year: int = 2016, 
        end_year: Optional[int] = None
    ) -> List[FedCommunication]:
        """Fetch all FOMC minutes for the given date range."""
        urls = self.get_fomc_minutes_urls(start_year, end_year)
        minutes = []
        
        for i, date_url in enumerate(urls):
            logger.info(f"Fetching minutes {i+1}/{len(urls)}: {date_url[0]}")
            mins = self.fetch_fomc_minutes(date_url)
            if mins:
                minutes.append(mins)
        
        return minutes
    
    # =========================================================================
    # Fed Speeches
    # =========================================================================
    
    def get_fed_speech_urls(
        self, 
        start_date: date = date(2016, 1, 1),
        end_date: Optional[date] = None
    ) -> List[Tuple[date, str, str]]:
        """
        Get URLs for Fed speeches.
        
        Returns:
            List of (date, url, speaker) tuples
        """
        if end_date is None:
            end_date = date.today()
        
        speeches = []
        
        # Fetch speeches year by year
        for year in range(start_date.year, end_date.year + 1):
            logger.debug(f"Fetching Fed speeches for {year}...")
            
            page_url = f"{self.BASE_URL}/newsevents/speech/{year}-speeches.htm"
            soup = self._fetch_page(page_url)
            if not soup:
                continue
            
            # Find speech entries in the list
            for item in soup.find_all("div", class_="row"):
                date_elem = item.find("time")
                link_elem = item.find("a", href=True)
                
                if not date_elem or not link_elem:
                    continue
                
                # Parse date
                date_str = date_elem.get("datetime") or date_elem.get_text(strip=True)
                try:
                    # Try ISO format first
                    if "T" in date_str:
                        speech_date = datetime.fromisoformat(date_str.replace("Z", "")).date()
                    else:
                        speech_date = datetime.strptime(date_str, "%m/%d/%Y").date()
                except ValueError:
                    continue
                
                if speech_date < start_date or speech_date > end_date:
                    continue
                
                href = link_elem.get("href", "")
                if not href or "speech" not in href:
                    continue
                
                full_url = href if href.startswith("http") else f"{self.BASE_URL}{href}"
                
                # Extract speaker from title or surrounding text
                title_text = link_elem.get_text(strip=True)
                speaker = self._extract_speaker(title_text)
                
                speeches.append((speech_date, full_url, speaker))
        
        speeches = list(set(speeches))
        speeches.sort(key=lambda x: x[0])
        
        logger.info(f"Found {len(speeches)} Fed speeches from {start_date} to {end_date}")
        return speeches
    
    def _extract_speaker(self, title: str) -> str:
        """Extract speaker name from speech title."""
        # Common patterns: "Chairman Powell", "Vice Chair Clarida", "Governor Waller"
        patterns = [
            r"(Chair(?:man|woman)?|Vice Chair|Governor|President)\s+([A-Z][a-z]+)",
            r"([A-Z][a-z]+)\s+(Chair(?:man|woman)?|Vice Chair|Governor)",
        ]
        
        for pattern in patterns:
            match = re.search(pattern, title)
            if match:
                return " ".join(match.groups())
        
        return "Unknown"
    
    def fetch_fed_speech(
        self, 
        speech_info: Tuple[date, str, str]
    ) -> Optional[FedCommunication]:
        """Fetch a single Fed speech."""
        speech_date, url, speaker = speech_info
        
        soup = self._fetch_page(url)
        if not soup:
            return None
        
        # Get title
        title_elem = soup.find("h1") or soup.find("title")
        title = title_elem.get_text(strip=True) if title_elem else f"Fed Speech - {speech_date}"
        
        text = self._extract_text_from_html(soup)
        if len(text) < 200:
            logger.warning(f"Short/empty speech at {url}")
            return None
        
        return FedCommunication(
            date=speech_date,
            comm_type=FedCommType.FED_SPEECH,
            title=title,
            text=text,
            url=url,
            speaker=speaker
        )
    
    def get_all_fed_speeches(
        self, 
        start_date: date = date(2016, 1, 1),
        end_date: Optional[date] = None,
        max_speeches: int = 100  # Limit to avoid too many requests
    ) -> List[FedCommunication]:
        """Fetch all Fed speeches for the given date range."""
        urls = self.get_fed_speech_urls(start_date, end_date)
        
        if len(urls) > max_speeches:
            logger.warning(f"Limiting to {max_speeches} speeches (found {len(urls)})")
            urls = urls[:max_speeches]
        
        speeches = []
        
        for i, speech_info in enumerate(urls):
            logger.info(f"Fetching speech {i+1}/{len(urls)}: {speech_info[0]} - {speech_info[2]}")
            speech = self.fetch_fed_speech(speech_info)
            if speech:
                speeches.append(speech)
        
        return speeches
    
    # =========================================================================
    # Database Operations
    # =========================================================================
    
    def save_communications(self, comms: List[FedCommunication]) -> int:
        """
        Save communications to database.
        
        Returns:
            Number of new communications saved
        """
        if not self.db_config:
            logger.warning("No database config - cannot save")
            return 0
        
        saved = 0
        with marketdata_session_scope(self.db_config) as session:
            for comm in comms:
                # Check if already exists
                existing = session.execute(
                    text("""
                    SELECT id FROM fed_communications 
                    WHERE comm_date = :date AND comm_type = :type
                    """),
                    {"date": comm.date, "type": comm.comm_type.value}
                ).fetchone()
                
                if existing:
                    continue
                
                session.execute(
                    text("""
                    INSERT INTO fed_communications 
                    (comm_date, comm_type, title, text, url, speaker, meeting_date)
                    VALUES (:date, :type, :title, :text, :url, :speaker, :meeting_date)
                    """),
                    {
                        "date": comm.date,
                        "type": comm.comm_type.value,
                        "title": comm.title,
                        "text": comm.text[:50000],  # Limit text size
                        "url": comm.url,
                        "speaker": comm.speaker,
                        "meeting_date": comm.meeting_date
                    }
                )
                saved += 1
            
            session.commit()
        
        logger.info(f"Saved {saved} new communications to database")
        return saved
    
    def get_communications_df(
        self,
        start_date: date = date(2016, 1, 1),
        end_date: Optional[date] = None,
        comm_types: Optional[List[FedCommType]] = None
    ) -> pd.DataFrame:
        """
        Get communications as a DataFrame.
        
        Args:
            start_date: Start date for filtering
            end_date: End date (defaults to today)
            comm_types: Filter by communication types
            
        Returns:
            DataFrame with columns: date, comm_type, title, text, speaker
        """
        if end_date is None:
            end_date = date.today()
        
        if not self.db_config:
            return pd.DataFrame()
        
        with marketdata_session_scope(self.db_config) as session:
            query_str = """
                SELECT comm_date, comm_type, title, text, speaker, url
                FROM fed_communications
                WHERE comm_date >= :start_date AND comm_date <= :end_date
            """
            
            params = {"start_date": start_date, "end_date": end_date}
            
            if comm_types:
                query_str += " AND comm_type IN :types"
                params["types"] = tuple(t.value for t in comm_types)
            
            query_str += " ORDER BY comm_date"
            
            result = session.execute(text(query_str), params)
            rows = result.fetchall()
        
        if not rows:
            return pd.DataFrame()
        
        df = pd.DataFrame(
            rows, 
            columns=["date", "comm_type", "title", "text", "speaker", "url"]
        )
        df["date"] = pd.to_datetime(df["date"])
        
        return df


# =============================================================================
# CLI / Main
# =============================================================================

def create_fed_communications_table(db_config):
    """Create the fed_communications table if it doesn't exist."""
    schema = getattr(db_config, 'marketdata_schema', None) or "capital_mechanics"
    with marketdata_session_scope(db_config) as session:
        # First set the schema search path
        session.execute(text(f"SET search_path TO {schema}"))
        session.execute(text("""
            CREATE TABLE IF NOT EXISTS fed_communications (
                id SERIAL PRIMARY KEY,
                comm_date DATE NOT NULL,
                comm_type VARCHAR(50) NOT NULL,
                title VARCHAR(500),
                text TEXT,
                url VARCHAR(500),
                speaker VARCHAR(100),
                meeting_date DATE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(comm_date, comm_type)
            )
        """))
        session.commit()
    logger.info("Created fed_communications table")


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding='utf-8')
    
    from macro_mechanics.config import Config
    
    config = Config()
    provider = FedCommsProvider(config.database)
    
    print("=" * 60)
    print("FED SUPREMO AGENT - FOMC DATA SUMMARY")
    print("=" * 60)
    
    # Get comprehensive summary from JSON API
    summary = provider.get_fomc_summary()
    
    print(f"\nTotal FOMC Documents: {summary['total_documents']}")
    print(f"Date Range: {summary['date_range'][0]} to {summary['date_range'][1]}")
    
    print("\nDocuments by Type:")
    print("-" * 40)
    type_names = {
        "Grbk": "Greenbook", "Blbk": "Bluebook", "Tl": "Tealbook",
        "St": "Statement", "Mn": "Minutes", "MoA": "Min of Actions",
        "HMin": "Hist Minutes", "SEP": "SEP (Dot Plot)", "PrC": "Press Conf",
        "Trns": "Transcript", "Bgbk": "Beige Book", "ROPA": "Records of Policy",
        "Ag": "Agenda", "PrMat": "Presentation", "MemD": "Memoranda",
        "Rdbk": "Redbook", "ExCommMin": "Exec Comm Min", "Pl": "Policy",
    }
    for code, count in summary['by_type'].items():
        name = type_names.get(code, code)
        print(f"  {name:20s}: {count:5d}")
    
    # Test filtered query (statements 2020-2024)
    print("\n" + "=" * 60)
    print("SAMPLE: Statements 2020-2024")
    print("=" * 60)
    
    statements = provider.get_fomc_documents_by_type(
        doc_types=["St"],
        start_date=date(2020, 1, 1),
        end_date=date(2024, 12, 31)
    )
    print(f"Found {len(statements)} statements")
    for doc in statements[:3]:
        url = provider.get_document_url(doc)
        print(f"  {doc['parsed_date']}: {url}")
    
    # Test SEP
    print("\n" + "=" * 60)
    print("SAMPLE: SEP (Dot Plots) 2016-2024")
    print("=" * 60)
    
    seps = provider.get_fomc_documents_by_type(
        doc_types=["SEP"],
        start_date=date(2016, 1, 1)
    )
    print(f"Found {len(seps)} SEP documents")
    
    print("FED SUPREMO AGENT READY!")
    print("=" * 60)

