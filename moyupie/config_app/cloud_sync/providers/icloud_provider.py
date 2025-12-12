"""
MoyuPie - iCloud Drive Sync Provider

v1.8.0: Refactored as SyncProvider implementation
Supports macOS iCloud Drive filesystem sync
"""

import logging
import shutil
import json
import os
from pathlib import Path
from typing import Optional
from datetime import datetime

try:
    from watchdog.observers import Observer
    from watchdog.events import FileSystemEventHandler, FileSystemEvent
    HAS_WATCHDOG = True
except ImportError:
    HAS_WATCHDOG = False
    Observer = None
    FileSystemEventHandler = object
    FileSystemEvent = None

from ..base.sync_provider import SyncProvider, SyncStatus
from ..conflict_resolver import resolve_sources_conflict

logger = logging.getLogger(__name__)


# iCloud Drive directory path (macOS)
ICLOUD_DRIVE_BASE = Path.home() / "Library/Mobile Documents/com~apple~CloudDocs"
MOYUPIE_ICLOUD_DIR = "MoyuPie"


class _iCloudEventHandler(FileSystemEventHandler):
    """
    Internal file system event handler for iCloud Drive.

    Implements debouncing and whitelist filtering.
    """

    def __init__(self, provider: 'iCloudProvider'):
        super().__init__()
        self._provider = provider
        self._last_event_time = {}
        self._debounce_delay = 1.0  # 1 second debounce

    def _handle_event(self, event, event_type: str):
        """Common handler for file events"""
        if event.is_directory:
            return

        file_path = Path(event.src_path)
        filename = file_path.name

        # Whitelist check
        if not self._provider._validate_filename(filename):
            return

        # Debounce rapid events
        import time
        current_time = time.time()
        last_time = self._last_event_time.get(str(file_path), 0)

        if current_time - last_time < self._debounce_delay:
            logger.debug(f"Debounced {event_type} event for {filename}")
            return

        self._last_event_time[str(file_path)] = current_time
        logger.info(f"iCloud file {event_type}: {filename}")

        # Trigger callback
        if self._provider._on_change_callback:
            try:
                self._provider._on_change_callback(filename)
            except Exception as e:
                logger.error(f"Error in remote change callback: {e}")

    def on_modified(self, event):
        """Handle file modification events"""
        self._handle_event(event, "modified")

    def on_created(self, event):
        """Handle file creation events"""
        self._handle_event(event, "created")


class iCloudProvider(SyncProvider):
    """
    iCloud Drive sync provider for macOS.

    Uses filesystem sync via ~/Library/Mobile Documents/com~apple~CloudDocs/MoyuPie/
    Requires watchdog library for file monitoring.
    """

    SOURCES_FILE = "sources.json"
    PROGRESS_FILE = "progress.dat"
    CONFIG_FILE = "config.txt"

    # Progress merge: numeric fields that use max() strategy
    NUMERIC_PROGRESS_KEYS = frozenset({
        'offset', 'utf8_offset',
        'output_offset', 'output_utf8_offset',
        'last_read_bytes', 'last_read_chars'
    })

    def __init__(self, local_config_dir: Path):
        super().__init__(local_config_dir)
        self._icloud_dir: Optional[Path] = None
        self._observer: Optional[Observer] = None
        self._sync_count = 0
        self._conflict_count = 0
        self._last_sync_time: Optional[datetime] = None

    @property
    def provider_name(self) -> str:
        return "iCloud"

    @property
    def provider_id(self) -> str:
        return "icloud"

    def get_sync_dir(self) -> Optional[Path]:
        """Get the iCloud sync directory path"""
        if not ICLOUD_DRIVE_BASE.exists():
            return None
        return ICLOUD_DRIVE_BASE / MOYUPIE_ICLOUD_DIR

    def is_available(self) -> bool:
        """Check if iCloud Drive is available"""
        return ICLOUD_DRIVE_BASE.exists()

    def connect(self) -> bool:
        """Establish connection to iCloud Drive"""
        if not self.is_available():
            self._set_status(SyncStatus.UNAVAILABLE, "iCloud Drive not available")
            return False

        self._set_status(SyncStatus.CONNECTING)

        # Create sync directory if needed
        self._icloud_dir = self.get_sync_dir()
        if not self._icloud_dir:
            self._set_status(SyncStatus.ERROR, "Cannot determine iCloud sync path")
            return False

        try:
            self._icloud_dir.mkdir(parents=True, exist_ok=True)
            logger.info(f"iCloud sync directory: {self._icloud_dir}")
            self._set_status(SyncStatus.CONNECTED)
            return True
        except Exception as e:
            self._set_status(SyncStatus.ERROR, f"Failed to create iCloud directory: {e}")
            return False

    def disconnect(self) -> None:
        """Disconnect from iCloud Drive"""
        self.stop_watching()
        self._set_status(SyncStatus.DISCONNECTED)
        self._icloud_dir = None

    def start_watching(self) -> bool:
        """Start watching for iCloud file changes"""
        if not HAS_WATCHDOG:
            self._set_status(SyncStatus.ERROR, "watchdog library not installed")
            return False

        if self._status != SyncStatus.CONNECTED:
            if not self.connect():
                return False

        if self._observer is not None:
            logger.warning("iCloud watcher already running")
            return True

        try:
            handler = _iCloudEventHandler(self)
            self._observer = Observer()
            self._observer.schedule(handler, str(self._icloud_dir), recursive=False)
            self._observer.start()
            logger.info(f"iCloud watcher started: {self._icloud_dir}")
            return True
        except Exception as e:
            self._set_status(SyncStatus.ERROR, f"Failed to start watcher: {e}")
            self._observer = None
            return False

    def stop_watching(self) -> None:
        """Stop watching for changes"""
        if self._observer is None:
            return

        try:
            self._observer.stop()
            self._observer.join(timeout=5)
            self._observer = None
            logger.info("iCloud watcher stopped")
        except Exception as e:
            logger.error(f"Error stopping iCloud watcher: {e}")

    def sync_to_cloud(self, filename: str) -> bool:
        """Sync local file to iCloud"""
        if not self._validate_filename(filename):
            return False

        local_file = self.get_local_path(filename)
        icloud_file = self._icloud_dir / filename

        if not local_file.exists():
            logger.warning(f"Local file not found: {local_file}")
            return False

        try:
            # Ensure iCloud directory exists
            self._icloud_dir.mkdir(parents=True, exist_ok=True)

            # Atomic write
            tmp_file = icloud_file.with_suffix('.tmp')
            shutil.copy2(local_file, tmp_file)
            tmp_file.replace(icloud_file)

            logger.info(f"Synced to iCloud: {filename}")
            self._last_sync_time = datetime.now()
            self._sync_count += 1
            return True

        except Exception as e:
            logger.error(f"Failed to sync to iCloud: {e}")
            return False

    def sync_from_cloud(self, filename: str, resolve_conflicts: bool = True) -> bool:
        """Sync iCloud file to local with conflict resolution"""
        if not self._validate_filename(filename):
            return False

        local_file = self.get_local_path(filename)
        icloud_file = self._icloud_dir / filename

        if not icloud_file.exists():
            logger.warning(f"iCloud file not found: {icloud_file}")
            return False

        try:
            if not local_file.exists():
                # No local file, direct copy
                shutil.copy2(icloud_file, local_file)
                logger.info(f"Synced from iCloud (new file): {filename}")
                return True

            if not resolve_conflicts:
                # Direct overwrite
                shutil.copy2(icloud_file, local_file)
                logger.info(f"Synced from iCloud (overwrite): {filename}")
                return True

            # Conflict resolution by file type
            if filename == self.SOURCES_FILE:
                return self._merge_sources_json(local_file, icloud_file)
            elif filename == self.PROGRESS_FILE:
                return self._merge_progress_dat(local_file, icloud_file)
            else:
                # Last-Writer-Wins for other files
                local_mtime = local_file.stat().st_mtime
                icloud_mtime = icloud_file.stat().st_mtime

                if icloud_mtime > local_mtime:
                    shutil.copy2(icloud_file, local_file)
                    logger.info(f"Synced from iCloud (newer): {filename}")
                else:
                    logger.debug(f"Local file is newer: {filename}")

                return True

        except Exception as e:
            logger.error(f"Failed to sync from iCloud: {e}")
            return False

    def _merge_sources_json(self, local_file: Path, icloud_file: Path) -> bool:
        """Merge sources.json using conflict resolver"""
        try:
            with open(local_file, 'r', encoding='utf-8') as f:
                local_data = json.load(f)

            with open(icloud_file, 'r', encoding='utf-8') as f:
                icloud_data = json.load(f)

            merged_data, had_conflicts = resolve_sources_conflict(local_data, icloud_data)

            if had_conflicts > 0:
                self._conflict_count += 1
                logger.warning(f"Resolved {had_conflicts} source conflicts")

            # Atomic write
            tmp_file = local_file.with_suffix('.tmp')
            with open(tmp_file, 'w', encoding='utf-8') as f:
                json.dump(merged_data, f, indent=2, ensure_ascii=False)
                f.flush()
                os.fsync(f.fileno())

            tmp_file.replace(local_file)

            logger.info(f"Merged sources.json from iCloud ({had_conflicts} conflicts)")
            self._last_sync_time = datetime.now()
            return True

        except Exception as e:
            logger.error(f"Failed to merge sources.json: {e}")
            return False

    def _merge_progress_dat(self, local_file: Path, icloud_file: Path) -> bool:
        """Merge progress.dat using Max Progress strategy"""
        try:
            local_progress = self._read_progress_file(local_file)
            icloud_progress = self._read_progress_file(icloud_file)

            # Merge: use max for numeric fields
            merged = {}
            all_keys = set(local_progress.keys()) | set(icloud_progress.keys())

            for key in all_keys:
                local_val = local_progress.get(key)
                icloud_val = icloud_progress.get(key)

                if local_val is None:
                    merged[key] = icloud_val
                elif icloud_val is None:
                    merged[key] = local_val
                else:
                    # Try max for numeric keys
                    if key in self.NUMERIC_PROGRESS_KEYS:
                        try:
                            merged[key] = str(max(int(local_val), int(icloud_val)))
                            logger.debug(f"Max progress for {key}: {merged[key]}")
                        except ValueError:
                            merged[key] = local_val  # Fallback
                    else:
                        # LWW for non-numeric
                        merged[key] = local_val

            # Atomic write
            self._write_progress_file(local_file, merged)

            logger.info("Merged progress.dat from iCloud")
            return True

        except Exception as e:
            logger.error(f"Failed to merge progress.dat: {e}")
            return False

    def _read_progress_file(self, file_path: Path) -> dict:
        """Read progress.dat file"""
        progress = {}
        if not file_path.exists():
            return progress

        with open(file_path, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if '=' in line:
                    key, value = line.split('=', 1)
                    progress[key] = value
        return progress

    def _write_progress_file(self, file_path: Path, progress: dict):
        """Write progress.dat file with atomic write"""
        tmp_file = file_path.with_suffix('.tmp')

        with open(tmp_file, 'w', encoding='utf-8') as f:
            for key, value in progress.items():
                f.write(f"{key}={value}\n")
            f.flush()
            os.fsync(f.fileno())

        tmp_file.replace(file_path)

    def get_status_info(self) -> dict:
        """Get detailed iCloud status information"""
        info = super().get_status_info()
        info.update({
            'sync_count': self._sync_count,
            'conflict_count': self._conflict_count,
            'last_sync': self._last_sync_time.isoformat() if self._last_sync_time else None,
            'watching': self._observer is not None,
            'watchdog_available': HAS_WATCHDOG
        })
        return info


# Factory function for backward compatibility
def create_icloud_provider(local_config_dir: Path) -> Optional[iCloudProvider]:
    """
    Create iCloud provider if available.

    Returns:
        iCloudProvider instance or None if iCloud not available
    """
    provider = iCloudProvider(local_config_dir)
    if provider.is_available():
        return provider
    return None
