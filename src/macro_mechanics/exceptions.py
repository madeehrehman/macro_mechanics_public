"""Custom exception classes for better error handling and debugging."""


class ScreenerError(Exception):
    """Base exception for all screener-related errors."""
    pass


class IBKRConnectionError(ScreenerError):
    """Raised when IBKR connection fails."""
    pass


class IBKRDataError(ScreenerError):
    """Raised when IBKR data fetching fails."""
    pass


class IBKRContractError(ScreenerError):
    """Raised when contract qualification fails."""
    pass


class SECAPIError(ScreenerError):
    """Raised when SEC API requests fail."""
    pass


class ScreeningError(ScreenerError):
    """Raised when screening logic encounters an error."""
    pass


class DatabaseError(ScreenerError):
    """Raised when database operations fail."""
    pass

