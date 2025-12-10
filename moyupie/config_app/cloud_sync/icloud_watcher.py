"""
MoyuPie - iCloud Drive Watcher Module
Monitors iCloud Drive directory for file changes and triggers sync

v1.7.0: Initial implementation for F107
"""

import logging
import time
from pathlib import Path
from typing import Optional, Callable

try:
    from watchdog.observers import Observer
    from watchdog.events import FileSystemEventHandler, FileSystemEvent
    HAS_WATCHDOG = True
except ImportError:
    HAS_WATCHDOG = False

logger = logging.getLogger(__name__)

# iCloud Drive directory path (macOS)
ICLOUD_DRIVE_BASE = Path.home() / "Library/Mobile Documents/com~apple~CloudDocs"
MOYUPIE_ICLOUD_DIR = "MoyuPie"

# File whitelist for security (HIGH-1 FIX)
ALLOWED_SYNC_FILES = {'sources.json', 'progress.dat', 'config.txt'}


def check_watchdog_available() -> bool:
    """Check if watchdog library is available"""
    return HAS_WATCHDOG


def get_icloud_sync_dir() -> Optional[Path]:
    """Get the MoyuPie iCloud sync directory"""
    if not ICLOUD_DRIVE_BASE.exists():
        logger.warning("iCloud Drive not available on this system")
        return None

    sync_dir = ICLOUD_DRIVE_BASE / MOYUPIE_ICLOUD_DIR

    if not sync_dir.exists():
        try:
            sync_dir.mkdir(parents=True, exist_ok=True)
            logger.info(f"Created iCloud sync directory: {sync_dir}")
        except Exception as e:
            logger.error(f"Failed to create iCloud sync directory: {e}")
            return None

    return sync_dir


class iCloudSyncHandler(FileSystemEventHandler):
    """
    File system event handler for iCloud Drive synchronization.

    MED-1 FIX: Includes 1-second debounce mechanism.
    HIGH-1 FIX: Whitelist-based file filtering.
    """

    def __init__(self, on_remote_change: Optional[Callable[[str], None]] = None):
        super().__init__()
        self.on_remote_change = on_remote_change
        self._last_event_time = {}  # MED-1 FIX: Debounce rapid events
        self._debounce_delay = 1.0  # 1 second debounce

    def on_modified(self, event: FileSystemEvent):
        """Handle file modification events"""
        if event.is_directory:
            return

        file_path = Path(event.src_path)
        filename = file_path.name

        # HIGH-1 FIX: Whitelist check
        if filename not in ALLOWED_SYNC_FILES:
            return

        # MED-1 FIX: Debounce
        current_time = time.time()
        last_time = self._last_event_time.get(str(file_path), 0)

        if current_time - last_time < self._debounce_delay:
            logger.debug(f"Debounced event for {filename}")
            return

        self._last_event_time[str(file_path)] = current_time

        logger.info(f"iCloud file modified: {filename}")

        if self.on_remote_change:
            try:
                self.on_remote_change(str(file_path))
            except Exception as e:
                logger.error(f"Error in remote change callback: {e}")

    def on_created(self, event: FileSystemEvent):
        """Handle file creation events"""
        if event.is_directory:
            return

        file_path = Path(event.src_path)
        filename = file_path.name

        # HIGH-1 FIX: Whitelist check
        if filename not in ALLOWED_SYNC_FILES:
            return

        logger.info(f"iCloud file created: {filename}")

        if self.on_remote_change:
            try:
                self.on_remote_change(str(file_path))
            except Exception as e:
                logger.error(f"Error in remote change callback: {e}")


class iCloudWatcher:
    """
    iCloud Drive file watcher with automatic sync.

    Monitors iCloud directory for changes and triggers sync callbacks.
    """

    def __init__(self, on_remote_change: Optional[Callable[[str], None]] = None):
        # CRIT-1 FIX: Check watchdog availability
        if not HAS_WATCHDOG:
            raise ImportError("watchdog library not installed. Run: pip install watchdog>=3.0.0")

        self.icloud_dir = get_icloud_sync_dir()
        if not self.icloud_dir:
            raise ValueError("iCloud Drive not available on this system")

        self.on_remote_change = on_remote_change
        self.observer: Optional[Observer] = None
        self.running = False

    def start(self):
        """Start watching the iCloud directory"""
        if self.running:
            logger.warning("iCloud watcher already running")
            return

        if not self.icloud_dir or not self.icloud_dir.exists():
            logger.error("iCloud directory not available, cannot start watcher")
            return

        try:
            handler = iCloudSyncHandler(self.on_remote_change)
            self.observer = Observer()
            self.observer.schedule(handler, str(self.icloud_dir), recursive=False)
            self.observer.start()
            self.running = True

            logger.info(f"iCloud watcher started: {self.icloud_dir}")
        except Exception as e:
            logger.error(f"Failed to start iCloud watcher: {e}")
            self.observer = None

    def stop(self):
        """Stop watching the iCloud directory"""
        if not self.running or not self.observer:
            return

        try:
            self.observer.stop()
            self.observer.join(timeout=5)
            self.running = False
            logger.info("iCloud watcher stopped")
        except Exception as e:
            logger.error(f"Error stopping iCloud watcher: {e}")

    def is_running(self) -> bool:
        """Check if watcher is currently running"""
        return self.running and self.observer is not None
