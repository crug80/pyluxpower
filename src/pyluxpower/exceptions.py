"""Exceptions for pyluxpower."""


class LuxPowerError(Exception):
    """Base exception for all pyluxpower errors."""


class LuxPowerConnectionError(LuxPowerError):
    """Raised when TCP connection fails or closes unexpectedly."""


class LuxPowerTimeoutError(LuxPowerError):
    """Raised when a command or socket read times out."""


class LuxPowerProtocolError(LuxPowerError):
    """Raised when a received packet is malformed or fails CRC validation."""


class LuxPowerCommandError(LuxPowerError):
    """Raised when the inverter rejects or fails to confirm a command."""
