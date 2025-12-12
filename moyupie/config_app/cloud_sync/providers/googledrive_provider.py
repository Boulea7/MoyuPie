"""
MoyuPie - Google Drive Sync Provider

v1.8.0: Google Drive filesystem sync support
Supports Windows and macOS Google Drive clients
"""

import logging
import shutil
import json
import os
import sys
from pathlib import Path
from typing import Optional, List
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


def _detect_gdrive_paths() -> List[Path]:
    """
    Detect possible Google Drive sync directory locations.

    Returns:
        List of potential Google Drive paths (may be empty)
    """
    paths = []

    if sys.platform == 'win32':
        # Windows: Google Drive typically uses a drive letter or user folder
        user_profile = os.environ.get('USERPROFILE', '')
        if user_profile:
            paths.append(Path(user_profile) / 'Google Drive')
            paths.append(Path(user_profile) / 'My Drive')

        # Check for Google Drive Stream (G: drive) - common mapping
        for drive_letter in ['G', 'H', 'I', 'J']:
            drive_path = Path(f'{drive_letter}:/My Drive')
            if drive_path.exists():
                paths.append(drive_path)
    else:
        # macOS / Linux
        home = Path.home()
        # macOS Google Drive locations
        paths.append(home / 'Google Drive')
        paths.append(home / 'Google Drive/My Drive')

        # macOS CloudStorage (newer Google Drive app)
        cloud_storage = home / 'Library/CloudStorage'
        if cloud_storage.exists():
            for item in cloud_storage.iterdir():
                if item.is_dir() and 'GoogleDrive' in item.name:
                    paths.append(item)
                    # Check for My Drive subfolder
                    my_drive = item / 'My Drive'
                    if my_drive.exists():
                        paths.append(my_drive)

    return paths


def _find_gdrive_dir() -> Optional[Path]:
    """
    Find the active Google Drive directory.

    Returns:
        Path to Google Drive directory, or None if not found
    """
    candidates = _detect_gdrive_paths()

    for path in candidates:
        if path.exists() and path.is_dir():
            logger.info(f"Found Google Drive directory: {path}")
            return path

    return None


MOYUPIE_GDRIVE_DIR = "MoyuPie"


class _GDriveEventHandler(FileSystemEventHandler):
    """Internal file system event handler for Google Drive"""

    def __init__(self, provider: 'GoogleDriveProvider'):
        super().__init__()
        self._provider = provider
        self._last_event_time = {}
        self._debounce_delay = 1.0

    def _handle_event(self, event, event_type: str):
        """Common handler for file events"""
        if event.is_directory:
            return

        file_path = Path(event.src_path)
        filename = file_path.name

        if not self._provider._validate_filename(filename):
            return

        import time
        current_time = time.time()
        last_time = self._last_event_time.get(str(file_path), 0)

        if current_time - last_time < self._debounce_delay:
            logger.debug(f"Debounced {event_type} event for {filename}")
            return

        self._last_event_time[str(file_path)] = current_time
        logger.info(f"Google Drive file {event_type}: {filename}")

        if self._provider._on_change_callback:
            try:
                self._provider._on_change_callback(filename)
            except Exception as e:
                logger.error(f"Error in remote change callback: {e}")

    def on_modified(self, event):
        self._handle_event(event, "modified")

    def on_created(self, event):
        self._handle_event(event, "created")


class GoogleDriveProvider(SyncProvider):
    """
    Google Drive sync provider for Windows and macOS.

    Uses filesystem sync via Google Drive client folder.
    Supports both personal and Workspace accounts.
    """

    SOURCES_FILE = "sources.json"
    PROGRESS_FILE = "progress.dat"
    CONFIG_FILE = "config.txt"

    NUMERIC_PROGRESS_KEYS = frozenset({
        'offset', 'utf8_offset',
        'output_offset', 'output_utf8_offset',
        'last_read_bytes', 'last_read_chars'
    })

    def __init__(self, local_config_dir: Path, custom_path: Optional[Path] = None):
        """
        Initialize Google Drive provider.

        Args:
            local_config_dir: Local ~/.moyupie directory
            custom_path: Optional custom Google Drive path
        """
        super().__init__(local_config_dir)
        self._custom_path = custom_path
        self._gdrive_base: Optional[Path] = None
        self._sync_dir: Optional[Path] = None
        self._observer: Optional[Observer] = None
        self._sync_count = 0
        self._conflict_count = 0
        self._last_sync_time: Optional[datetime] = None

    @property
    def provider_name(self) -> str:
        return "Google Drive"

    @property
    def provider_id(self) -> str:
        return "gdrive"

    def get_sync_dir(self) -> Optional[Path]:
        """Get the Google Drive sync directory path"""
        if self._sync_dir and self._sync_dir.exists():
            return self._sync_dir

        if self._custom_path and self._custom_path.exists():
            self._gdrive_base = self._custom_path
            return self._custom_path / MOYUPIE_GDRIVE_DIR

        self._gdrive_base = _find_gdrive_dir()
        if not self._gdrive_base:
            return None

        return self._gdrive_base / MOYUPIE_GDRIVE_DIR

    def is_available(self) -> bool:
        """Check if Google Drive is available"""
        if self._custom_path:
            return self._custom_path.exists()
        return _find_gdrive_dir() is not None

    def connect(self) -> bool:
        """Establish connection to Google Drive"""
        if not self.is_available():
            self._set_status(SyncStatus.UNAVAILABLE, "Google Drive not available")
            return False

        self._set_status(SyncStatus.CONNECTING)

        self._sync_dir = self.get_sync_dir()
        if not self._sync_dir:
            self._set_status(SyncStatus.ERROR, "Cannot determine Google Drive sync path")
            return False

        try:
            self._sync_dir.mkdir(parents=True, exist_ok=True)
            logger.info(f"Google Drive sync directory: {self._sync_dir}")
            self._set_status(SyncStatus.CONNECTED)
            return True
        except Exception as e:
            self._set_status(SyncStatus.ERROR, f"Failed to create Google Drive directory: {e}")
            return False

    def disconnect(self) -> None:
        """Disconnect from Google Drive"""
        self.stop_watching()
        self._set_status(SyncStatus.DISCONNECTED)
        self._sync_dir = None

    def start_watching(self) -> bool:
        """Start watching for Google Drive file changes"""
        if not HAS_WATCHDOG:
            self._set_status(SyncStatus.ERROR, "watchdog library not installed")
            return False

        if self._status != SyncStatus.CONNECTED:
            if not self.connect():
                return False

        if self._observer is not None:
            logger.warning("Google Drive watcher already running")
            return True

        try:
            handler = _GDriveEventHandler(self)
            self._observer = Observer()
            self._observer.schedule(handler, str(self._sync_dir), recursive=False)
            self._observer.start()
            logger.info(f"Google Drive watcher started: {self._sync_dir}")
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
            logger.info("Google Drive watcher stopped")
        except Exception as e:
            logger.error(f"Error stopping Google Drive watcher: {e}")

    def sync_to_cloud(self, filename: str) -> bool:
        """Sync local file to Google Drive"""
        if not self._validate_filename(filename):
            return False

        # SEC-02 FIX: Ensure sync_dir is valid
        if not self._sync_dir:
            logger.error("Google Drive sync directory not initialized")
            return False

        local_file = self.get_local_path(filename)
        gdrive_file = self._sync_dir / filename

        # SEC-02 FIX: Validate resolved path is within sync directory
        try:
            resolved = gdrive_file.resolve()
            sync_dir_resolved = self._sync_dir.resolve()
            if not str(resolved).startswith(str(sync_dir_resolved)):
                logger.error(f"Path traversal attempt blocked: {resolved}")
                return False
        except (OSError, ValueError) as e:
            logger.error(f"Path resolution failed: {e}")
            return False

        if not local_file.exists():
            logger.warning(f"Local file not found: {local_file}")
            return False

        try:
            self._sync_dir.mkdir(parents=True, exist_ok=True)

            tmp_file = gdrive_file.with_suffix('.tmp')
            shutil.copy2(local_file, tmp_file)
            tmp_file.replace(gdrive_file)

            logger.info(f"Synced to Google Drive: {filename}")
            self._last_sync_time = datetime.now()
            self._sync_count += 1
            return True

        except Exception as e:
            logger.error(f"Failed to sync to Google Drive: {e}")
            return False

    def sync_from_cloud(self, filename: str, resolve_conflicts: bool = True) -> bool:
        """Sync Google Drive file to local with conflict resolution"""
        if not self._validate_filename(filename):
            return False

        # SEC-02 FIX: Ensure sync_dir is valid
        if not self._sync_dir:
            logger.error("Google Drive sync directory not initialized")
            return False

        local_file = self.get_local_path(filename)
        gdrive_file = self._sync_dir / filename

        # SEC-02 FIX: Validate resolved path is within sync directory
        try:
            resolved = gdrive_file.resolve()
            sync_dir_resolved = self._sync_dir.resolve()
            if not str(resolved).startswith(str(sync_dir_resolved)):
                logger.error(f"Path traversal attempt blocked: {resolved}")
                return False
        except (OSError, ValueError) as e:
            logger.error(f"Path resolution failed: {e}")
            return False

        if not gdrive_file.exists():
            logger.warning(f"Google Drive file not found: {gdrive_file}")
            return False

        try:
            if not local_file.exists():
                shutil.copy2(gdrive_file, local_file)
                logger.info(f"Synced from Google Drive (new file): {filename}")
                return True

            if not resolve_conflicts:
                shutil.copy2(gdrive_file, local_file)
                logger.info(f"Synced from Google Drive (overwrite): {filename}")
                return True

            if filename == self.SOURCES_FILE:
                return self._merge_sources_json(local_file, gdrive_file)
            elif filename == self.PROGRESS_FILE:
                return self._merge_progress_dat(local_file, gdrive_file)
            else:
                local_mtime = local_file.stat().st_mtime
                gdrive_mtime = gdrive_file.stat().st_mtime

                if gdrive_mtime > local_mtime:
                    shutil.copy2(gdrive_file, local_file)
                    logger.info(f"Synced from Google Drive (newer): {filename}")
                else:
                    logger.debug(f"Local file is newer: {filename}")

                return True

        except Exception as e:
            logger.error(f"Failed to sync from Google Drive: {e}")
            return False

    def _merge_sources_json(self, local_file: Path, cloud_file: Path) -> bool:
        """Merge sources.json using conflict resolver"""
        try:
            with open(local_file, 'r', encoding='utf-8') as f:
                local_data = json.load(f)

            with open(cloud_file, 'r', encoding='utf-8') as f:
                cloud_data = json.load(f)

            merged_data, had_conflicts = resolve_sources_conflict(local_data, cloud_data)

            if had_conflicts > 0:
                self._conflict_count += 1
                logger.warning(f"Resolved {had_conflicts} source conflicts")

            tmp_file = local_file.with_suffix('.tmp')
            with open(tmp_file, 'w', encoding='utf-8') as f:
                json.dump(merged_data, f, indent=2, ensure_ascii=False)
                f.flush()
                os.fsync(f.fileno())

            tmp_file.replace(local_file)

            logger.info(f"Merged sources.json from Google Drive ({had_conflicts} conflicts)")
            self._last_sync_time = datetime.now()
            return True

        except Exception as e:
            logger.error(f"Failed to merge sources.json: {e}")
            return False

    def _merge_progress_dat(self, local_file: Path, cloud_file: Path) -> bool:
        """Merge progress.dat using Max Progress strategy"""
        try:
            local_progress = self._read_progress_file(local_file)
            cloud_progress = self._read_progress_file(cloud_file)

            merged = {}
            all_keys = set(local_progress.keys()) | set(cloud_progress.keys())

            for key in all_keys:
                local_val = local_progress.get(key)
                cloud_val = cloud_progress.get(key)

                if local_val is None:
                    merged[key] = cloud_val
                elif cloud_val is None:
                    merged[key] = local_val
                else:
                    if key in self.NUMERIC_PROGRESS_KEYS:
                        try:
                            merged[key] = str(max(int(local_val), int(cloud_val)))
                        except ValueError:
                            merged[key] = local_val
                    else:
                        merged[key] = local_val

            self._write_progress_file(local_file, merged)

            logger.info("Merged progress.dat from Google Drive")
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
        """Get detailed Google Drive status information"""
        info = super().get_status_info()
        info.update({
            'sync_count': self._sync_count,
            'conflict_count': self._conflict_count,
            'last_sync': self._last_sync_time.isoformat() if self._last_sync_time else None,
            'watching': self._observer is not None,
            'watchdog_available': HAS_WATCHDOG,
            'gdrive_base': str(self._gdrive_base) if self._gdrive_base else None
        })
        return info


def create_googledrive_provider(
    local_config_dir: Path,
    custom_path: Optional[Path] = None
) -> Optional[GoogleDriveProvider]:
    """
    Create Google Drive provider if available.

    Args:
        local_config_dir: Local ~/.moyupie directory
        custom_path: Optional custom Google Drive path

    Returns:
        GoogleDriveProvider instance or None if not available
    """
    provider = GoogleDriveProvider(local_config_dir, custom_path)
    if provider.is_available():
        return provider
    return None
