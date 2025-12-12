"""
MoyuPie - Cloud Sync Provider Abstract Base Class

v1.8.0: Multi-cloud synchronization architecture
Supports: iCloud, OneDrive, Google Drive, S3/MinIO
"""

import logging
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Optional, Dict, Callable, Any
from enum import Enum

logger = logging.getLogger(__name__)


class SyncDirection(Enum):
    """Synchronization direction"""
    TO_CLOUD = "to_cloud"
    FROM_CLOUD = "from_cloud"
    BIDIRECTIONAL = "bidirectional"


class SyncStatus(Enum):
    """Provider status"""
    UNAVAILABLE = "unavailable"
    DISCONNECTED = "disconnected"
    CONNECTING = "connecting"
    CONNECTED = "connected"
    SYNCING = "syncing"
    ERROR = "error"


class SyncProvider(ABC):
    """
    Abstract base class for cloud sync providers.

    All cloud storage providers (iCloud, OneDrive, Google Drive, S3)
    must implement this interface for consistent sync behavior.
    """

    # Whitelist of allowed sync files (security)
    ALLOWED_SYNC_FILES = frozenset({'sources.json', 'progress.dat', 'config.txt'})

    def __init__(self, local_config_dir: Path):
        """
        Initialize sync provider.

        Args:
            local_config_dir: Local ~/.moyupie directory path
        """
        self.local_dir = local_config_dir
        self._status = SyncStatus.UNAVAILABLE
        self._on_change_callback: Optional[Callable[[str], None]] = None
        self._last_error: Optional[str] = None

    @property
    @abstractmethod
    def provider_name(self) -> str:
        """
        Human-readable provider name.

        Returns:
            str: Provider name (e.g., "iCloud", "OneDrive", "Google Drive")
        """
        pass

    @property
    @abstractmethod
    def provider_id(self) -> str:
        """
        Unique provider identifier.

        Returns:
            str: Provider ID (e.g., "icloud", "onedrive", "gdrive", "s3")
        """
        pass

    @property
    def status(self) -> SyncStatus:
        """Get current provider status."""
        return self._status

    @property
    def last_error(self) -> Optional[str]:
        """Get last error message."""
        return self._last_error

    @abstractmethod
    def get_sync_dir(self) -> Optional[Path]:
        """
        Get the cloud sync directory path.

        Returns:
            Path: Cloud sync directory, or None if not available
        """
        pass

    @abstractmethod
    def is_available(self) -> bool:
        """
        Check if the cloud service is available and configured.

        Returns:
            bool: True if cloud sync is available
        """
        pass

    @abstractmethod
    def connect(self) -> bool:
        """
        Establish connection to cloud service.

        For filesystem-based providers (iCloud, OneDrive, Google Drive),
        this verifies the sync directory exists and is writable.

        For API-based providers (S3), this authenticates with the service.

        Returns:
            bool: True if connection successful
        """
        pass

    @abstractmethod
    def disconnect(self) -> None:
        """
        Disconnect from cloud service.

        Stops any file watching and cleans up resources.
        """
        pass

    @abstractmethod
    def start_watching(self) -> bool:
        """
        Start watching for remote changes.

        Monitors the cloud sync directory for file changes.
        When changes detected, calls the on_change callback.

        Returns:
            bool: True if watching started successfully
        """
        pass

    @abstractmethod
    def stop_watching(self) -> None:
        """
        Stop watching for changes.
        """
        pass

    @abstractmethod
    def sync_to_cloud(self, filename: str) -> bool:
        """
        Sync local file to cloud.

        Args:
            filename: Name of file to sync (must be in ALLOWED_SYNC_FILES)

        Returns:
            bool: True if sync successful
        """
        pass

    @abstractmethod
    def sync_from_cloud(self, filename: str, resolve_conflicts: bool = True) -> bool:
        """
        Sync cloud file to local.

        Args:
            filename: Name of file to sync (must be in ALLOWED_SYNC_FILES)
            resolve_conflicts: Whether to resolve conflicts (default True)

        Returns:
            bool: True if sync successful
        """
        pass

    def set_on_change_callback(self, callback: Callable[[str], None]) -> None:
        """
        Set callback for file change events.

        Args:
            callback: Function called with filename when remote file changes
        """
        self._on_change_callback = callback

    def _validate_filename(self, filename: str) -> bool:
        """
        Validate filename against whitelist.

        Args:
            filename: File name to validate

        Returns:
            bool: True if filename is allowed
        """
        if filename not in self.ALLOWED_SYNC_FILES:
            logger.warning(
                f"[{self.provider_id}] Sync blocked: '{filename}' not in allowed files"
            )
            return False
        return True

    def _set_status(self, status: SyncStatus, error: Optional[str] = None) -> None:
        """
        Update provider status.

        Args:
            status: New status
            error: Error message (optional)
        """
        self._status = status
        if error:
            self._last_error = error
            logger.error(f"[{self.provider_id}] {error}")
        elif status == SyncStatus.CONNECTED:
            self._last_error = None

    def get_local_path(self, filename: str) -> Path:
        """Get local file path."""
        return self.local_dir / filename

    def get_status_info(self) -> Dict[str, Any]:
        """
        Get detailed status information.

        Returns:
            dict: Status info including provider name, status, sync dir, errors
        """
        sync_dir = self.get_sync_dir()
        return {
            'provider': self.provider_name,
            'provider_id': self.provider_id,
            'status': self._status.value,
            'available': self.is_available(),
            'sync_dir': str(sync_dir) if sync_dir else None,
            'last_error': self._last_error
        }
