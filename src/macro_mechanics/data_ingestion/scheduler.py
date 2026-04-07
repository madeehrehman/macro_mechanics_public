"""Background scheduler for periodic data refresh.

This module provides a non-blocking scheduler that periodically refreshes
data from external sources without blocking API requests.
"""

from __future__ import annotations

import asyncio
import logging
import threading
from datetime import datetime, timezone
from typing import Optional

from loguru import logger

from macro_mechanics.config import Config
from macro_mechanics.data_ingestion import UnifiedDataFetcher, DataIngestionResult

# Use APScheduler for robust periodic task scheduling
try:
    from apscheduler.schedulers.background import BackgroundScheduler
    from apscheduler.triggers.interval import IntervalTrigger
    from apscheduler.executors.pool import ThreadPoolExecutor
    APSCHEDULER_AVAILABLE = True
except ImportError:
    APSCHEDULER_AVAILABLE = False
    logger.warning("APScheduler not available. Install with: pip install apscheduler")


class DataRefreshScheduler:
    """
    Scheduler for periodic data refresh that runs in background without blocking API requests.
    
    Uses APScheduler with a thread pool executor to run blocking data fetch operations
    in separate threads, ensuring API requests remain responsive.
    """
    
    def __init__(
        self,
        config: Config,
        interval_minutes: int = 15,
        days_back: int = 30,
        enabled: bool = True,
    ):
        """
        Initialize the data refresh scheduler.
        
        Args:
            config: Application configuration
            interval_minutes: Refresh interval in minutes (default: 15)
            days_back: Number of days of data to fetch on each refresh (default: 30)
            enabled: Whether the scheduler is enabled (default: True)
        """
        if not APSCHEDULER_AVAILABLE:
            raise RuntimeError(
                "APScheduler is required for background data refresh. "
                "Install with: pip install apscheduler"
            )
        
        self.config = config
        self.interval_minutes = interval_minutes
        self.days_back = days_back
        self.enabled = enabled
        
        # Thread-safe status tracking
        self._lock = threading.Lock()
        self._is_running = False
        self._last_result: Optional[dict] = None
        self._last_run_at: Optional[datetime] = None
        self._last_error: Optional[str] = None
        self._total_runs = 0
        self._successful_runs = 0
        self._failed_runs = 0
        
        # APScheduler instance
        # Use ThreadPoolExecutor to run blocking operations in separate threads
        self.scheduler = BackgroundScheduler(
            executors={
                'default': ThreadPoolExecutor(max_workers=1),  # Single worker to prevent concurrent refreshes
            },
            timezone='UTC',
        )
        
        self._scheduler_started = False
    
    def _run_refresh(self) -> None:
        """
        Run the data refresh operation (blocking).
        
        This method runs in a separate thread and does not block the API event loop.
        """
        with self._lock:
            if self._is_running:
                logger.warning("Data refresh already running, skipping scheduled run")
                return
            
            self._is_running = True
        
        started_at = datetime.now(timezone.utc)
        logger.info(f"🔄 Starting scheduled data refresh (interval: {self.interval_minutes} min, days_back: {self.days_back})")
        
        try:
            # Create fetcher and run (this is blocking but runs in thread pool)
            fetcher = UnifiedDataFetcher(self.config)
            # Use force_refresh=True to enable incremental refresh mode
            # This checks latest timestamp in DB and fetches from next day onwards
            result: DataIngestionResult = fetcher.fetch_all(
                days_back=self.days_back,
                force_refresh=True
            )
            
            completed_at = datetime.now(timezone.utc)
            duration = (completed_at - started_at).total_seconds()
            
            # Update status
            with self._lock:
                self._last_result = result.to_dict()
                self._last_run_at = completed_at
                self._last_error = None
                self._total_runs += 1
                
                if result.success:
                    self._successful_runs += 1
                    logger.info(
                        f"✅ Scheduled data refresh completed successfully in {duration:.1f}s - "
                        f"{result.total_rows:,} rows fetched"
                    )
                else:
                    self._failed_runs += 1
                    logger.warning(
                        f"⚠️ Scheduled data refresh completed with errors in {duration:.1f}s - "
                        f"{result.total_rows:,} rows fetched, {len(result.fred_errors)} FRED errors, "
                        f"{len(result.yfinance_errors)} yfinance errors"
                    )
                    
        except Exception as e:
            completed_at = datetime.now(timezone.utc)
            duration = (completed_at - started_at).total_seconds()
            error_msg = str(e)
            
            # Update status with error
            with self._lock:
                self._last_run_at = completed_at
                self._last_error = error_msg
                self._total_runs += 1
                self._failed_runs += 1
            
            logger.error(
                f"❌ Scheduled data refresh failed after {duration:.1f}s: {error_msg}",
                exc_info=True
            )
            
        finally:
            with self._lock:
                self._is_running = False
    
    def start(self) -> None:
        """Start the scheduler."""
        if not self.enabled:
            logger.info("Data refresh scheduler is disabled (set ENABLE_BACKGROUND_REFRESH=true to enable)")
            return
        
        if self._scheduler_started:
            logger.warning("Scheduler already started")
            return
        
        # Add the periodic job
        self.scheduler.add_job(
            func=self._run_refresh,
            trigger=IntervalTrigger(minutes=self.interval_minutes),
            id='data_refresh',
            name='Unified Data Refresh',
            replace_existing=True,
            max_instances=1,  # Prevent concurrent runs
            coalesce=True,    # Combine multiple pending runs into one
        )
        
        # Start the scheduler
        self.scheduler.start()
        self._scheduler_started = True
        
        logger.info(
            f"🚀 Data refresh scheduler started - refreshing every {self.interval_minutes} minutes "
            f"(fetching last {self.days_back} days of data)"
        )
        
        # Run first refresh immediately (in background)
        # This ensures data is fresh on startup without blocking
        self.scheduler.add_job(
            func=self._run_refresh,
            trigger='date',  # Run once immediately
            id='data_refresh_initial',
            name='Initial Data Refresh',
            replace_existing=True,
        )
    
    def stop(self, wait: bool = True) -> None:
        """
        Stop the scheduler.
        
        Args:
            wait: If True, wait for running jobs to complete (default: True)
        """
        if not self._scheduler_started:
            return
        
        logger.info("Stopping data refresh scheduler...")
        self.scheduler.shutdown(wait=wait)
        self._scheduler_started = False
        logger.info("Data refresh scheduler stopped")
    
    def trigger_now(self) -> bool:
        """
        Manually trigger a refresh now (non-blocking).
        
        Returns:
            True if refresh was triggered, False if one is already running
        """
        with self._lock:
            if self._is_running:
                return False
        
        # Run in thread pool (non-blocking)
        self.scheduler.add_job(
            func=self._run_refresh,
            trigger='date',  # Run immediately
            id='data_refresh_manual',
            name='Manual Data Refresh',
            replace_existing=True,
        )
        
        logger.info("Manual data refresh triggered")
        return True
    
    def get_status(self) -> dict:
        """
        Get current scheduler status.
        
        Returns:
            Dictionary with scheduler status information
        """
        with self._lock:
            return {
                'enabled': self.enabled,
                'interval_minutes': self.interval_minutes,
                'days_back': self.days_back,
                'is_running': self._is_running,
                'last_run_at': self._last_run_at.isoformat() if self._last_run_at else None,
                'last_result': self._last_result,
                'last_error': self._last_error,
                'total_runs': self._total_runs,
                'successful_runs': self._successful_runs,
                'failed_runs': self._failed_runs,
                'scheduler_started': self._scheduler_started,
                'next_run_time': (
                    self.scheduler.get_job('data_refresh').next_run_time.isoformat()
                    if self._scheduler_started and self.scheduler.get_job('data_refresh') and self.scheduler.get_job('data_refresh').next_run_time
                    else None
                ),
            }


# Global scheduler instance (singleton pattern)
_scheduler_instance: Optional[DataRefreshScheduler] = None


def get_scheduler() -> Optional[DataRefreshScheduler]:
    """Get the global scheduler instance."""
    return _scheduler_instance


def initialize_scheduler(
    config: Config,
    interval_minutes: Optional[int] = None,
    days_back: Optional[int] = None,
    enabled: Optional[bool] = None,
) -> DataRefreshScheduler:
    """
    Initialize the global scheduler instance.
    
    Args:
        config: Application configuration
        interval_minutes: Refresh interval in minutes (default: from env or 15)
        days_back: Number of days of data to fetch (default: from env or 30)
        enabled: Whether scheduler is enabled (default: from env or True)
        
    Returns:
        Initialized scheduler instance
    """
    global _scheduler_instance
    
    if _scheduler_instance is not None:
        logger.warning("Scheduler already initialized")
        return _scheduler_instance
    
    # Get configuration from environment or use defaults
    if interval_minutes is None:
        import os
        interval_minutes = int(os.getenv('DATA_REFRESH_INTERVAL_MINUTES', '15'))
    
    if days_back is None:
        import os
        days_back = int(os.getenv('DATA_REFRESH_DAYS_BACK', '30'))
    
    if enabled is None:
        import os
        enabled = os.getenv('ENABLE_BACKGROUND_REFRESH', 'true').lower() == 'true'
    
    _scheduler_instance = DataRefreshScheduler(
        config=config,
        interval_minutes=interval_minutes,
        days_back=days_back,
        enabled=enabled,
    )
    
    return _scheduler_instance

