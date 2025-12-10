"""
MoyuPie - Sync Manager Module
Manages bidirectional file synchronization between local and iCloud

v1.7.0: F107 - iCloud Drive synchronization
"""

import logging
import shutil
import json
import os
from pathlib import Path
from typing import Optional, Dict
from datetime import datetime

logger = logging.getLogger(__name__)


class SyncManager:
    """
    Manages file synchronization between local ~/.moyupie and iCloud Drive.

    Synchronizes:
    - sources.json: Content source metadata
    - progress.dat: Reading progress
    - config.txt: Configuration (optional)
    """

    def __init__(self, local_config_dir: Path, icloud_sync_dir: Path):
        self.local_dir = local_config_dir
        self.icloud_dir = icloud_sync_dir

        self.sources_file = "sources.json"
        self.progress_file = "progress.dat"
        self.config_file = "config.txt"

        # Sync statistics
        self.last_sync_time: Optional[datetime] = None
        self.sync_count = 0
        self.conflict_count = 0

    def get_local_path(self, filename: str) -> Path:
        """Get local file path"""
        return self.local_dir / filename

    def get_icloud_path(self, filename: str) -> Path:
        """Get iCloud file path"""
        return self.icloud_dir / filename

    def sync_to_cloud(self, filename: str) -> bool:
        """Sync local file to iCloud"""
        local_file = self.get_local_path(filename)
        icloud_file = self.get_icloud_path(filename)

        if not local_file.exists():
            logger.warning(f"Local file not found: {local_file}")
            return False

        try:
            # Ensure iCloud directory exists
            self.icloud_dir.mkdir(parents=True, exist_ok=True)

            # Atomic write
            tmp_file = icloud_file.with_suffix('.tmp')
            shutil.copy2(local_file, tmp_file)
            tmp_file.replace(icloud_file)

            logger.info(f"Synced to iCloud: {filename}")
            self.last_sync_time = datetime.now()
            self.sync_count += 1
            return True

        except Exception as e:
            logger.error(f"Failed to sync to iCloud: {e}")
            return False

    def sync_from_cloud(self, filename: str, resolve_conflicts: bool = True) -> bool:
        """Sync iCloud file to local with conflict resolution"""
        local_file = self.get_local_path(filename)
        icloud_file = self.get_icloud_path(filename)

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

            # Conflict resolution
            if filename == self.sources_file:
                return self._merge_sources_json(local_file, icloud_file)
            elif filename == self.progress_file:
                return self._merge_progress_dat(local_file, icloud_file)
            else:
                # LWW for other files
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
        """Merge sources.json using conflict resolution"""
        try:
            with open(local_file, 'r', encoding='utf-8') as f:
                local_data = json.load(f)

            with open(icloud_file, 'r', encoding='utf-8') as f:
                icloud_data = json.load(f)

            # CRIT-2 FIX: Use relative import
            from .conflict_resolver import resolve_sources_conflict

            merged_data, had_conflicts = resolve_sources_conflict(local_data, icloud_data)

            if had_conflicts > 0:
                self.conflict_count += 1
                logger.warning(f"Resolved {had_conflicts} source conflicts")

            # Atomic write
            tmp_file = local_file.with_suffix('.tmp')
            with open(tmp_file, 'w', encoding='utf-8') as f:
                json.dump(merged_data, f, indent=2, ensure_ascii=False)
                f.flush()
                os.fsync(f.fileno())

            tmp_file.replace(local_file)

            logger.info(f"Merged sources.json from iCloud ({had_conflicts} conflicts)")
            self.last_sync_time = datetime.now()
            return True

        except Exception as e:
            logger.error(f"Failed to merge sources.json: {e}")
            return False

    def _merge_progress_dat(self, local_file: Path, icloud_file: Path) -> bool:
        """
        Merge progress.dat using Max Progress strategy.

        CRIT-3 FIX: All numeric fields use max(), not just offsets.
        """
        try:
            local_progress = self._read_progress_file(local_file)
            icloud_progress = self._read_progress_file(icloud_file)

            # Merge: use max for all numeric fields
            merged = {}
            all_keys = set(local_progress.keys()) | set(icloud_progress.keys())

            # CRIT-3 FIX: Comprehensive numeric field list
            numeric_keys = {
                'offset', 'utf8_offset',
                'output_offset', 'output_utf8_offset',
                'last_read_bytes', 'last_read_chars'
            }

            for key in all_keys:
                local_val = local_progress.get(key)
                icloud_val = icloud_progress.get(key)

                if local_val is None:
                    merged[key] = icloud_val
                elif icloud_val is None:
                    merged[key] = local_val
                else:
                    # Try max for numeric keys
                    if key in numeric_keys:
                        try:
                            merged[key] = str(max(int(local_val), int(icloud_val)))
                            logger.debug(f"Max progress for {key}: {merged[key]}")
                        except ValueError:
                            merged[key] = local_val  # Fallback
                    else:
                        # LWW for non-numeric (last_update, etc.)
                        merged[key] = local_val

            # Atomic write
            self._write_progress_file(local_file, merged)

            logger.info("Merged progress.dat from iCloud")
            return True

        except Exception as e:
            logger.error(f"Failed to merge progress.dat: {e}")
            return False

    def _read_progress_file(self, file_path: Path) -> Dict[str, str]:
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

    def _write_progress_file(self, file_path: Path, progress: Dict[str, str]):
        """Write progress.dat file with atomic write"""
        tmp_file = file_path.with_suffix('.tmp')

        with open(tmp_file, 'w', encoding='utf-8') as f:
            for key, value in progress.items():
                f.write(f"{key}={value}\n")
            f.flush()
            os.fsync(f.fileno())

        tmp_file.replace(file_path)

    def get_sync_status(self) -> Dict:
        """Get current sync status"""
        return {
            'last_sync': self.last_sync_time.isoformat() if self.last_sync_time else None,
            'sync_count': self.sync_count,
            'conflict_count': self.conflict_count,
            'icloud_available': self.icloud_dir.exists() if self.icloud_dir else False
        }


class iCloudWatcher:
    """iCloud Drive file watcher with automatic sync"""

    def __init__(self, sync_manager: SyncManager):
        # CRIT-1 FIX: Check HAS_WATCHDOG before using
        if not HAS_WATCHDOG:
            raise ImportError("watchdog not installed. Run: pip install watchdog>=3.0.0")

        self.sync_manager = sync_manager
        self.observer: Optional[Observer] = None
        self.running = False

    def _on_remote_change(self, file_path: str):
        """Callback for file changes in iCloud"""
        filename = Path(file_path).name

        logger.info(f"Detected iCloud change: {filename}, syncing...")

        # Sync from cloud to local with conflict resolution
        self.sync_manager.sync_from_cloud(filename, resolve_conflicts=True)

    def start(self):
        """Start the iCloud watcher"""
        if self.running:
            logger.warning("iCloud watcher already running")
            return

        icloud_dir = self.sync_manager.icloud_dir
        if not icloud_dir or not icloud_dir.exists():
            logger.error("iCloud directory not available")
            return

        try:
            handler = iCloudSyncHandler(self._on_remote_change)
            self.observer = Observer()
            self.observer.schedule(handler, str(icloud_dir), recursive=False)
            self.observer.start()
            self.running = True

            logger.info(f"iCloud watcher started: {icloud_dir}")
        except Exception as e:
            logger.error(f"Failed to start iCloud watcher: {e}")
            self.observer = None

    def stop(self):
        """Stop the iCloud watcher"""
        if not self.running or not self.observer:
            return

        try:
            self.observer.stop()
            self.observer.join(timeout=5)
            self.running = False
            logger.info("iCloud watcher stopped")
        except Exception as e:
            logger.error(f"Error stopping watcher: {e}")

    def is_running(self) -> bool:
        """Check if watcher is running"""
        return self.running and self.observer is not None
