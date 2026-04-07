"""Treasury.gov auction data provider.

Fetches Treasury auction results including bid-to-cover ratios,
which indicate demand for Treasury securities and serve as a
liquidity/market health indicator.

Data Source: Treasury.gov (free, public domain)
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Dict, List, Optional

import requests
from loguru import logger


@dataclass
class TreasuryAuction:
    """Single Treasury auction result."""
    
    auction_date: datetime
    security_type: str  # "Bill", "Note", "Bond", "TIPS", "FRN"
    security_term: str  # "4-Week", "13-Week", "2-Year", "10-Year", etc.
    cusip: Optional[str] = None
    
    # Auction metrics
    bid_to_cover_ratio: Optional[float] = None  # Higher = more demand
    high_yield: Optional[float] = None  # Highest accepted yield
    low_yield: Optional[float] = None  # Lowest bid yield
    median_yield: Optional[float] = None
    
    # Size metrics
    offering_amount: Optional[float] = None  # In millions
    total_tendered: Optional[float] = None  # In millions
    total_accepted: Optional[float] = None  # In millions
    
    # Investor breakdown (if available)
    direct_bidder_pct: Optional[float] = None
    indirect_bidder_pct: Optional[float] = None
    dealer_pct: Optional[float] = None


@dataclass 
class AuctionDemandSummary:
    """Summary of recent auction demand."""
    
    avg_bill_bid_to_cover: Optional[float] = None
    avg_note_bid_to_cover: Optional[float] = None
    avg_bond_bid_to_cover: Optional[float] = None
    overall_avg_bid_to_cover: Optional[float] = None
    
    # Trend indicators
    bid_to_cover_trend: str = "stable"  # improving, stable, declining
    demand_status: str = "normal"  # strong, normal, weak
    
    # Recent auction count
    auctions_analyzed: int = 0
    date_range_start: Optional[str] = None
    date_range_end: Optional[str] = None


class TreasuryAuctionProvider:
    """Fetches Treasury auction data from Treasury.gov."""
    
    # Treasury.gov XML feed for auction results
    AUCTION_FEED_URL = "https://www.treasurydirect.gov/TA_WS/securities/auctioned"
    
    # Thresholds for demand classification
    STRONG_DEMAND_BTC = 2.5  # Bid-to-cover above this = strong
    WEAK_DEMAND_BTC = 2.0    # Bid-to-cover below this = weak
    
    def __init__(self, timeout: int = 15):
        self.timeout = timeout
        self._cache: Dict = {}
        self._cache_time: Optional[datetime] = None
        self._cache_ttl = timedelta(hours=1)
    
    def get_recent_auctions(self, days: int = 30) -> List[TreasuryAuction]:
        """
        Get recent Treasury auction results.
        
        Args:
            days: Number of days to look back
            
        Returns:
            List of TreasuryAuction objects
        """
        auctions = []
        
        try:
            # Check cache
            now = datetime.now()
            if (self._cache_time and 
                now - self._cache_time < self._cache_ttl and 
                "auctions" in self._cache):
                return self._cache["auctions"]
            
            # Fetch from Treasury.gov
            params = {
                "format": "json",
                "type": "Bill,Note,Bond",
                "days": days,
            }
            
            response = requests.get(
                self.AUCTION_FEED_URL,
                params=params,
                timeout=self.timeout,
                headers={"Accept": "application/json"}
            )
            
            if response.status_code != 200:
                logger.warning(f"Treasury.gov API returned {response.status_code}")
                return auctions
            
            data = response.json()
            
            for item in data:
                try:
                    auction = self._parse_auction(item)
                    if auction:
                        auctions.append(auction)
                except Exception as e:
                    logger.debug(f"Failed to parse auction item: {e}")
            
            # Cache results
            self._cache["auctions"] = auctions
            self._cache_time = now
            
            logger.info(f"Fetched {len(auctions)} Treasury auctions from last {days} days")
            
        except requests.exceptions.RequestException as e:
            logger.error(f"Failed to fetch Treasury auction data: {e}")
        except Exception as e:
            logger.error(f"Error processing Treasury auction data: {e}")
        
        return auctions
    
    def get_demand_summary(self, days: int = 30) -> AuctionDemandSummary:
        """
        Get summary of Treasury auction demand.
        
        Args:
            days: Number of days to analyze
            
        Returns:
            AuctionDemandSummary with aggregated metrics
        """
        auctions = self.get_recent_auctions(days)
        
        if not auctions:
            return AuctionDemandSummary()
        
        # Separate by security type
        bills = [a for a in auctions if a.security_type == "Bill"]
        notes = [a for a in auctions if a.security_type == "Note"]
        bonds = [a for a in auctions if a.security_type == "Bond"]
        
        # Calculate averages
        def avg_btc(auction_list: List[TreasuryAuction]) -> Optional[float]:
            btcs = [a.bid_to_cover_ratio for a in auction_list if a.bid_to_cover_ratio]
            return round(sum(btcs) / len(btcs), 2) if btcs else None
        
        all_btcs = [a.bid_to_cover_ratio for a in auctions if a.bid_to_cover_ratio]
        
        summary = AuctionDemandSummary(
            avg_bill_bid_to_cover=avg_btc(bills),
            avg_note_bid_to_cover=avg_btc(notes),
            avg_bond_bid_to_cover=avg_btc(bonds),
            overall_avg_bid_to_cover=round(sum(all_btcs) / len(all_btcs), 2) if all_btcs else None,
            auctions_analyzed=len(auctions),
        )
        
        # Determine demand status
        if summary.overall_avg_bid_to_cover:
            if summary.overall_avg_bid_to_cover >= self.STRONG_DEMAND_BTC:
                summary.demand_status = "strong"
            elif summary.overall_avg_bid_to_cover < self.WEAK_DEMAND_BTC:
                summary.demand_status = "weak"
            else:
                summary.demand_status = "normal"
        
        # Calculate trend (compare recent vs older)
        if len(auctions) >= 10:
            recent_btcs = [a.bid_to_cover_ratio for a in auctions[:len(auctions)//2] if a.bid_to_cover_ratio]
            older_btcs = [a.bid_to_cover_ratio for a in auctions[len(auctions)//2:] if a.bid_to_cover_ratio]
            
            if recent_btcs and older_btcs:
                recent_avg = sum(recent_btcs) / len(recent_btcs)
                older_avg = sum(older_btcs) / len(older_btcs)
                
                if recent_avg > older_avg * 1.05:
                    summary.bid_to_cover_trend = "improving"
                elif recent_avg < older_avg * 0.95:
                    summary.bid_to_cover_trend = "declining"
                else:
                    summary.bid_to_cover_trend = "stable"
        
        # Date range
        if auctions:
            dates = [a.auction_date for a in auctions if a.auction_date]
            if dates:
                summary.date_range_start = min(dates).strftime("%Y-%m-%d")
                summary.date_range_end = max(dates).strftime("%Y-%m-%d")
        
        return summary
    
    def _parse_auction(self, item: Dict) -> Optional[TreasuryAuction]:
        """Parse a single auction from Treasury.gov JSON."""
        try:
            # Parse auction date
            auction_date_str = item.get("auctionDate") or item.get("issueDate")
            if not auction_date_str:
                return None
            
            auction_date = datetime.strptime(auction_date_str.split("T")[0], "%Y-%m-%d")
            
            # Get security type and term
            security_type = item.get("securityType", "Unknown")
            security_term = item.get("securityTerm", item.get("term", "Unknown"))
            
            # Parse bid-to-cover ratio
            bid_to_cover = None
            btc_str = item.get("bidToCoverRatio")
            if btc_str:
                try:
                    bid_to_cover = float(btc_str)
                except (ValueError, TypeError):
                    pass
            
            # Parse yields
            def parse_float(val) -> Optional[float]:
                if val is None:
                    return None
                try:
                    return float(val)
                except (ValueError, TypeError):
                    return None
            
            return TreasuryAuction(
                auction_date=auction_date,
                security_type=security_type,
                security_term=security_term,
                cusip=item.get("cusip"),
                bid_to_cover_ratio=bid_to_cover,
                high_yield=parse_float(item.get("highYield") or item.get("highDiscountRate")),
                low_yield=parse_float(item.get("lowYield") or item.get("lowDiscountRate")),
                median_yield=parse_float(item.get("medianYield")),
                offering_amount=parse_float(item.get("offeringAmount")),
                total_tendered=parse_float(item.get("totalTendered")),
                total_accepted=parse_float(item.get("totalAccepted")),
            )
        except Exception as e:
            logger.debug(f"Error parsing auction: {e}")
            return None


# Standalone test
if __name__ == "__main__":
    provider = TreasuryAuctionProvider()
    
    print("Fetching Treasury auction data...")
    summary = provider.get_demand_summary(days=30)
    
    print(f"\n=== TREASURY AUCTION DEMAND ({summary.auctions_analyzed} auctions) ===")
    print(f"  Date Range: {summary.date_range_start} to {summary.date_range_end}")
    print(f"\n  Bid-to-Cover Ratios:")
    print(f"    Bills: {summary.avg_bill_bid_to_cover}")
    print(f"    Notes: {summary.avg_note_bid_to_cover}")
    print(f"    Bonds: {summary.avg_bond_bid_to_cover}")
    print(f"    Overall: {summary.overall_avg_bid_to_cover}")
    print(f"\n  Demand Status: {summary.demand_status.upper()}")
    print(f"  Trend: {summary.bid_to_cover_trend}")

