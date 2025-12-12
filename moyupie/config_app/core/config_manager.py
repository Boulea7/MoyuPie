"""
MoyuPie - Configuration Manager Module
Manages reading and writing configuration files compatible with Lua side

Configuration Architecture:
- config.txt: Current active source config (19-line format, read by Lua)
- sources.json: All content sources metadata (managed by Python, v1.4.0+)

v1.5.0: Extended to 14-line format for F109 (source switching hotkey)
v1.7.0: Extended to 17-line format for jump navigation
v1.9.0: Extended to 19-line format for rhythm simulation (F207)
"""

import os
import sys
import json
import logging
import uuid
from pathlib import Path
from typing import Optional, List, Dict
from dataclasses import dataclass, asdict
from datetime import datetime

from .dropbox_handler import get_rime_user_dir

# Platform detection
IS_WINDOWS = sys.platform == 'win32'

logger = logging.getLogger(__name__)

# Configuration directory and file names
CONFIG_DIR_NAME = ".moyupie"
CONFIG_FILE_NAME = "config.txt"
PROGRESS_FILE_NAME = "progress.dat"
SOURCES_FILE_NAME = "sources.json"  # v1.4.0+

# Default hotkey for source switching (F109, v1.5.0+)
DEFAULT_SWITCH_SOURCE_KEY = "Control+n"

# Default hotkeys for jump navigation (v1.7.0+)
DEFAULT_JUMP_FORWARD_KEY = "Control+Shift+j"
DEFAULT_JUMP_BACKWARD_KEY = "Control+Shift+k"
DEFAULT_JUMP_DISTANCE = 1000

# Default rhythm simulation settings (v1.9.0+)
DEFAULT_RHYTHM_ENABLED = False
DEFAULT_RHYTHM_SKIP_COUNT = 2

# Config file line count (v1.9.0: extended from 17 to 19 for rhythm feature)
CONFIG_LINE_COUNT = 19


def _atomic_replace(src_path: Path, dst_path: Path) -> bool:
    """
    Atomically replace dst_path with src_path content.

    On Unix: Uses os.replace() which is atomic.
    On Windows: Uses backup + rename pattern since os.replace() may fail
    when target exists in some scenarios.

    Args:
        src_path: Source (temp) file path
        dst_path: Destination (target) file path

    Returns:
        True if successful, False on error
    """
    if IS_WINDOWS:
        # Windows: use backup mechanism for safety
        backup_path = dst_path.with_suffix(dst_path.suffix + '.bak')

        try:
            # Remove old backup if exists
            if backup_path.exists():
                backup_path.unlink()

            # Backup original file (if exists)
            if dst_path.exists():
                dst_path.rename(backup_path)

            # Rename temp to target
            src_path.rename(dst_path)

            # Clean up backup on success
            if backup_path.exists():
                backup_path.unlink()

            return True

        except Exception as e:
            logger.error(f"Windows atomic replace failed: {e}")
            # Restore backup on failure
            try:
                if backup_path.exists() and not dst_path.exists():
                    backup_path.rename(dst_path)
            except Exception:
                pass
            # Clean up temp file
            try:
                if src_path.exists():
                    src_path.unlink()
            except Exception:
                pass
            return False
    else:
        # Unix: atomic rename (os.replace is atomic on POSIX)
        try:
            src_path.replace(dst_path)

            # TECH-DEBT-001 FIX: Fsync directory for durability
            _fsync_directory(dst_path)

            return True
        except Exception as e:
            logger.error(f"Atomic replace failed: {e}")
            try:
                if src_path.exists():
                    src_path.unlink()
            except Exception:
                pass
            return False


def _fsync_directory(file_path) -> None:
    """
    Fsync parent directory for durability (POSIX only).

    TECH-DEBT-001 FIX: Ensures file metadata (filename) is persisted to disk.

    Args:
        file_path: Path object or string path to file whose parent directory should be synced
    """
    if IS_WINDOWS:
        return  # Windows does not support directory fsync

    # FSYNC-STR-PATH FIX: Ensure Path object
    if not isinstance(file_path, Path):
        file_path = Path(file_path)

    dir_fd = None
    try:
        parent_dir = file_path.parent
        dir_fd = os.open(parent_dir, os.O_RDONLY)
        os.fsync(dir_fd)
        logger.debug(f"Directory fsync completed: {parent_dir}")
    except Exception as e:
        logger.warning(f"Directory fsync failed (non-critical): {e}")
    finally:
        # FSYNC-FD-LEAK FIX: Always close file descriptor
        if dir_fd is not None:
            try:
                os.close(dir_fd)
            except Exception:
                pass


@dataclass
class MoyuPieConfig:
    """Configuration data structure (Legacy 3-line format)"""
    offset: int = 0
    content_file: str = ""
    speed: float = 1.0


@dataclass
class MoyuPieProgress:
    """Progress data structure"""
    offset: int = 0
    utf8_offset: int = 0
    last_update: str = ""


@dataclass
class ContentSource:
    """Content source metadata (v1.4.0+)

    Represents a single reading source (txt file or RSS feed).
    Each source maintains independent progress tracking.
    """
    id: str  # UUID, unique identifier
    type: str  # "txt" or "rss"
    name: str  # Display name (user-defined)
    path: str  # File path (relative to RIME dir) or RSS URL
    progress: int = 0  # Byte offset in source
    utf8_offset: int = 0  # UTF-8 character offset
    created_at: str = ""  # ISO format timestamp
    last_read_at: str = ""  # ISO format timestamp

    def to_dict(self) -> Dict:
        """Convert to dictionary for JSON serialization"""
        return asdict(self)

    @staticmethod
    def from_dict(data: Dict) -> 'ContentSource':
        """Create from dictionary"""
        return ContentSource(**data)


def get_config_dir() -> Path:
    """
    Get the MoyuPie configuration directory.

    Returns:
        Path to ~/.moyupie/
    """
    return Path.home() / CONFIG_DIR_NAME


def cleanup_temp_files() -> None:
    """
    Clean up leftover temporary files from previous sessions.

    TECH-DEBT-002 FIX: Removes .tmp and .nobom.tmp files older than 1 hour.
    This handles cases where the process was killed before cleanup.

    Called during application startup in main.py.
    """
    import time

    config_dir = get_config_dir()
    if not config_dir or not config_dir.exists():
        return

    cleaned_count = 0
    temp_patterns = ['*.tmp', '*.nobom.tmp', '*.bak']

    for pattern in temp_patterns:
        for temp_file in config_dir.glob(pattern):
            try:
                # Check age > 1 hour to avoid cleaning active writes
                file_age = time.time() - temp_file.stat().st_mtime
                if file_age > 3600:  # 1 hour in seconds
                    temp_file.unlink()
                    cleaned_count += 1
                    logger.info(f"Cleaned up old temp file: {temp_file.name}")
            except Exception as e:
                logger.warning(f"Failed to cleanup {temp_file.name}: {e}")

    if cleaned_count > 0:
        logger.info(f"Temp file cleanup completed: {cleaned_count} files removed")
    else:
        logger.debug("No temp files to clean up")


def get_config_path() -> Path:
    """
    Get the configuration file path.

    Returns:
        Path to ~/.moyupie/config.txt
    """
    return get_config_dir() / CONFIG_FILE_NAME


def get_progress_path() -> Path:
    """
    Get the progress file path.

    Returns:
        Path to ~/.moyupie/progress.dat
    """
    return get_config_dir() / PROGRESS_FILE_NAME


def get_sources_path() -> Path:
    """
    Get the sources metadata file path (v1.4.0+).

    Returns:
        Path to ~/.moyupie/sources.json
    """
    return get_config_dir() / SOURCES_FILE_NAME


def _resolve_content_path(file_path: str) -> Optional[Path]:
    """
    Resolve content path to an absolute location under the RIME user dir,
    rejecting traversal attempts and paths outside RIME directory.

    Args:
        file_path: Path to content file (may be relative)

    Returns:
        Resolved absolute Path within RIME dir, or None if path is unsafe
    """
    if not file_path:
        return None

    rime_dir = get_rime_user_dir()
    if not rime_dir:
        return None

    path = Path(file_path)

    # Reject path traversal attempts in string form
    if ".." in path.parts:
        logger.warning(f"Blocked unsafe relative path: {file_path}")
        return None

    # Resolve to absolute path
    if path.is_absolute():
        resolved = path.resolve()
    else:
        resolved = (rime_dir / path).resolve()

    # Security: verify resolved path is within RIME directory
    try:
        rime_resolved = rime_dir.resolve()
        if not resolved.is_relative_to(rime_resolved):
            logger.warning(f"Blocked path outside RIME directory: {file_path}")
            return None
    except (ValueError, RuntimeError):
        return None

    # Security: reject symlinks pointing outside RIME directory
    if resolved.is_symlink():
        try:
            real_path = resolved.resolve(strict=True)
            if not real_path.is_relative_to(rime_resolved):
                logger.warning(f"Blocked symlink escape: {file_path}")
                return None
        except (OSError, ValueError, RuntimeError):
            return None

    return resolved


def ensure_config_dir() -> bool:
    """
    Ensure the configuration directory exists.

    Returns:
        True if directory exists or was created successfully
    """
    try:
        config_dir = get_config_dir()
        config_dir.mkdir(parents=True, exist_ok=True)
        return True
    except Exception as e:
        logger.error(f"Failed to create config directory: {e}")
        return False


def read_config() -> Optional[MoyuPieConfig]:
    """
    Read configuration from file.

    Config file format (3 lines):
        Line 1: byte offset (integer)
        Line 2: content file path (string, relative to RIME dir)
        Line 3: speed multiplier (float)

    Returns:
        MoyuPieConfig object, or None if file doesn't exist
    """
    config_path = get_config_path()
    if not config_path.exists():
        logger.debug("Config file not found")
        return None

    try:
        with open(config_path, 'r', encoding='utf-8') as f:
            lines = f.readlines()

        config = MoyuPieConfig()

        # Line 1: offset
        if len(lines) > 0:
            try:
                config.offset = int(lines[0].strip())
            except ValueError:
                config.offset = 0

        # Line 2: content file path
        if len(lines) > 1:
            config.content_file = lines[1].strip()

        # Line 3: speed
        if len(lines) > 2:
            try:
                config.speed = float(lines[2].strip())
            except ValueError:
                config.speed = 1.0

        logger.debug(f"Config loaded: offset={config.offset}, file={config.content_file}, speed={config.speed}")
        return config

    except Exception as e:
        logger.error(f"Failed to read config: {e}")
        return None


def write_config(config: MoyuPieConfig) -> bool:
    """
    Write configuration to file using atomic write pattern.

    Args:
        config: MoyuPieConfig object to save

    Returns:
        True if successful
    """
    if not ensure_config_dir():
        return False

    config_path = get_config_path()
    tmp_path = config_path.with_suffix('.tmp')

    try:
        # Write to temp file
        content = f"{config.offset}\n{config.content_file}\n{config.speed}\n"
        with open(tmp_path, 'w', encoding='utf-8') as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())

        # Atomic rename (Windows-compatible)
        if not _atomic_replace(tmp_path, config_path):
            return False

        logger.info(f"Config saved: offset={config.offset}, file={config.content_file}, speed={config.speed}")
        return True

    except Exception as e:
        logger.error(f"Failed to write config: {e}")
        # Clean up temp file
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except Exception:
                pass
        return False


def save_config(content_file: str, speed: float = 1.0, offset: int = 0) -> bool:
    """
    Convenience function to save configuration.

    Args:
        content_file: Relative path to content file (e.g., "moyupie_books/novel.txt")
        speed: Speed multiplier
        offset: Starting byte offset

    Returns:
        True if successful
    """
    config = MoyuPieConfig(
        offset=offset,
        content_file=content_file,
        speed=speed
    )
    return write_config(config)


def read_progress() -> Optional[MoyuPieProgress]:
    """
    Read progress from file.

    Progress file format (key=value):
        offset=12345
        utf8_offset=6789
        last_update=2025-12-03T10:30:00

    Returns:
        MoyuPieProgress object, or None if file doesn't exist
    """
    progress_path = get_progress_path()
    if not progress_path.exists():
        return None

    try:
        progress = MoyuPieProgress()
        with open(progress_path, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if not line or '=' not in line:
                    continue

                key, value = line.split('=', 1)
                key = key.strip()
                value = value.strip()

                if key == 'offset':
                    try:
                        progress.offset = int(value)
                    except ValueError:
                        pass
                elif key == 'utf8_offset':
                    try:
                        progress.utf8_offset = int(value)
                    except ValueError:
                        pass
                elif key == 'last_update':
                    progress.last_update = value

        return progress

    except Exception as e:
        logger.error(f"Failed to read progress: {e}")
        return None


def clear_progress() -> bool:
    """
    Clear the progress file (reset reading progress).

    Returns:
        True if successful
    """
    progress_path = get_progress_path()
    if not progress_path.exists():
        return True

    try:
        progress_path.unlink()
        logger.info("Progress cleared")
        return True
    except Exception as e:
        logger.error(f"Failed to clear progress: {e}")
        return False


def get_effective_offset() -> tuple[int, int]:
    """
    Get the effective offset (progress takes precedence over config).

    Returns:
        Tuple of (byte_offset, utf8_offset)
    """
    # Try progress file first
    progress = read_progress()
    if progress and progress.offset > 0:
        return progress.offset, progress.utf8_offset

    # Fall back to config file
    config = read_config()
    if config and config.offset > 0:
        return config.offset, 0

    return 0, 0


def calculate_percentage(offset: int, file_path: str) -> float:
    """
    Calculate reading progress as percentage.

    Args:
        offset: Current byte offset (must be non-negative)
        file_path: Path to the content file

    Returns:
        Percentage (0.0 - 100.0), clamped to valid range
    """
    # Boundary check: ensure offset is non-negative
    if offset < 0:
        offset = 0

    path = _resolve_content_path(file_path)
    if not path or not path.exists():
        return 0.0

    try:
        file_size = path.stat().st_size
        if file_size == 0:
            return 100.0
        percentage = (offset / file_size) * 100
        # Clamp to valid range
        return max(0.0, min(100.0, percentage))
    except Exception as e:
        logger.error(f"Failed to calculate percentage: {e}")
        return 0.0


def calculate_offset(percentage: float, file_path: str) -> int:
    """
    Calculate byte offset from percentage.

    Args:
        percentage: Percentage (0.0 - 100.0), clamped if out of range
        file_path: Path to the content file

    Returns:
        Byte offset (clamped to valid range 0 to file_size)
    """
    # Boundary check: clamp percentage to valid range
    percentage = max(0.0, min(100.0, percentage))

    path = _resolve_content_path(file_path)
    if not path or not path.exists():
        return 0

    try:
        file_size = path.stat().st_size
        offset = int((percentage / 100) * file_size)
        # Clamp to valid range
        return max(0, min(file_size, offset))
    except Exception as e:
        logger.error(f"Failed to calculate offset: {e}")
        return 0


def get_config_info() -> dict:
    """
    Get comprehensive configuration information.

    Returns:
        Dictionary with config status and values
    """
    config = read_config()
    progress = read_progress()
    byte_offset, utf8_offset = get_effective_offset()

    info = {
        'config_dir': str(get_config_dir()),
        'config_path': str(get_config_path()),
        'progress_path': str(get_progress_path()),
        'config_exists': get_config_path().exists(),
        'progress_exists': get_progress_path().exists(),
        'effective_offset': byte_offset,
        'effective_utf8_offset': utf8_offset,
    }

    if config:
        info['config'] = {
            'offset': config.offset,
            'content_file': config.content_file,
            'speed': config.speed,
        }

    if progress:
        info['progress'] = {
            'offset': progress.offset,
            'utf8_offset': progress.utf8_offset,
            'last_update': progress.last_update,
        }

    return info


# ============================================================
# Multi-Source Management (v1.4.0+)
# ============================================================

def read_full_config_lines() -> Optional[List[str]]:
    """
    Read config.txt as raw lines (19-line format used by Lua side, v1.9.0).

    Config.txt format (19 lines, v1.9.0):
        Line 1:  offset (reading source byte offset)
        Line 2:  content_file (current reading source path)
        Line 3:  speed
        Line 4:  mode (normal/disguise)
        Line 5:  output_file
        Line 6:  output_offset
        Line 7:  mode_switch_key
        Line 8:  reread_key
        Line 9:  log_enabled (0/1)
        Line 10: log_file
        Line 11: content_source_type (txt/rss/webpage)
        Line 12: rss_url
        Line 13: switch_source_key (v1.5.0, e.g., "Control+n")
        Line 14: source_order (v1.5.0, comma-separated source IDs)
        Line 15: jump_forward_key (v1.7.0)
        Line 16: jump_backward_key (v1.7.0)
        Line 17: jump_distance (v1.7.0)
        Line 18: rhythm_enabled (v1.9.0, 0/1)
        Line 19: rhythm_skip_count (v1.9.0, 1-5)

    Returns:
        List of config lines, or None if file doesn't exist
    """
    config_path = get_config_path()
    if not config_path.exists():
        return None

    try:
        with open(config_path, 'r', encoding='utf-8') as f:
            lines = f.readlines()
        # Ensure exactly CONFIG_LINE_COUNT lines
        while len(lines) < CONFIG_LINE_COUNT:
            lines.append("\n")
        return lines[:CONFIG_LINE_COUNT]  # Trim to CONFIG_LINE_COUNT lines
    except Exception as e:
        logger.error(f"Failed to read full config: {e}")
        return None


def write_full_config_lines(lines: List[str]) -> bool:
    """
    Write config.txt as raw lines (19-line format, v1.9.0) using atomic write.

    Args:
        lines: List of CONFIG_LINE_COUNT config lines

    Returns:
        True if successful
    """
    if len(lines) != CONFIG_LINE_COUNT:
        logger.error(f"Invalid config lines count: {len(lines)}, expected {CONFIG_LINE_COUNT}")
        return False

    config_path = get_config_path()
    tmp_path = config_path.with_suffix('.tmp')

    try:
        ensure_config_dir()

        # Write to temp file with fsync for durability
        with open(tmp_path, 'w', encoding='utf-8') as f:
            for line in lines:
                f.write(line if line.endswith('\n') else line + '\n')
            f.flush()
            os.fsync(f.fileno())

        # Atomic rename (Windows-compatible)
        if not _atomic_replace(tmp_path, config_path):
            return False

        return True

    except Exception as e:
        logger.error(f"Failed to write full config: {e}")
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except Exception:
                pass
        return False


def read_sources() -> tuple[List[ContentSource], Optional[str]]:
    """
    Read all content sources from sources.json.

    Returns:
        Tuple of (source_list, active_source_id)
        Returns ([], None) if file doesn't exist
    """
    sources_path = get_sources_path()
    if not sources_path.exists():
        logger.debug("sources.json not found")
        return [], None

    try:
        with open(sources_path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        sources = [ContentSource.from_dict(s) for s in data.get('sources', [])]
        active_id = data.get('active_source_id')

        logger.debug(f"Loaded {len(sources)} sources, active: {active_id}")
        return sources, active_id

    except Exception as e:
        logger.error(f"Failed to read sources: {e}")
        return [], None


def write_sources(sources: List[ContentSource], active_source_id: Optional[str] = None) -> bool:
    """
    Write all content sources to sources.json using atomic write.

    Args:
        sources: List of ContentSource objects
        active_source_id: ID of the active source (optional)

    Returns:
        True if successful
    """
    if not ensure_config_dir():
        return False

    sources_path = get_sources_path()
    tmp_path = sources_path.with_suffix('.tmp')

    try:
        data = {
            'version': '1.4.0',
            'sources': [s.to_dict() for s in sources],
            'active_source_id': active_source_id
        }

        with open(tmp_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())

        # Atomic rename (Windows-compatible)
        if not _atomic_replace(tmp_path, sources_path):
            return False

        logger.info(f"Sources saved: {len(sources)} total, active: {active_source_id}")
        return True

    except Exception as e:
        logger.error(f"Failed to write sources: {e}")
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except Exception:
                pass
        return False


def add_source(name: str, source_type: str, path: str) -> Optional[str]:
    """
    Add a new content source.

    Args:
        name: Display name for the source
        source_type: "txt", "rss", or "webpage" (v1.6.0)
        path: File path (relative to RIME dir) or RSS/Webpage URL

    Returns:
        Source ID (UUID) if successful, None on error
    """
    if source_type not in ('txt', 'rss', 'webpage'):
        logger.error(f"Invalid source type: {source_type}")
        return None

    sources, active_id = read_sources()

    # Generate unique UUID (handle manual edits with duplicate IDs)
    existing_ids = {s.id for s in sources}
    source_id = str(uuid.uuid4())

    # Retry if collision detected (extremely rare, but defensive)
    retries = 0
    while source_id in existing_ids and retries < 10:
        source_id = str(uuid.uuid4())
        retries += 1

    if source_id in existing_ids:
        logger.error("Failed to generate unique UUID after 10 retries")
        return None

    now = datetime.now().isoformat()

    new_source = ContentSource(
        id=source_id,
        type=source_type,
        name=name,
        path=path,
        progress=0,
        utf8_offset=0,
        created_at=now,
        last_read_at=now
    )

    sources.append(new_source)

    # If this is the first source, make it active
    if not active_id:
        active_id = source_id

    if write_sources(sources, active_id):
        logger.info(f"Added source: {name} ({source_type}) -> {source_id}")
        return source_id
    return None


def remove_source(source_id: str) -> bool:
    """
    Remove a content source.

    Args:
        source_id: ID of the source to remove

    Returns:
        True if successful
    """
    sources, active_id = read_sources()

    # Find and remove the source
    original_count = len(sources)
    sources = [s for s in sources if s.id != source_id]

    if len(sources) == original_count:
        logger.warning(f"Source not found: {source_id}")
        return False

    # If removed source was active, clear active_id or set to first available
    if active_id == source_id:
        active_id = sources[0].id if sources else None
        logger.info(f"Removed active source, new active: {active_id}")

    success = write_sources(sources, active_id)
    if success:
        logger.info(f"Removed source: {source_id}")
    return success


def update_source(source_id: str, **kwargs) -> bool:
    """
    Update a content source's metadata.

    Security: 'path' field is NOT updatable through this interface
    to prevent path traversal attacks. To change source path,
    delete and re-add the source.

    Args:
        source_id: ID of the source to update
        **kwargs: Fields to update (name, progress, utf8_offset, last_read_at)

    Returns:
        True if successful
    """
    sources, active_id = read_sources()

    # Find the source
    source = next((s for s in sources if s.id == source_id), None)
    if not source:
        logger.warning(f"Source not found: {source_id}")
        return False

    # Security: path is NOT allowed to be updated to prevent traversal attacks
    # Only allow safe metadata fields
    allowed_fields = {'name', 'progress', 'utf8_offset', 'last_read_at'}
    if 'path' in kwargs:
        logger.warning("SECURITY: Attempt to update 'path' blocked. Delete and re-add source instead.")

    for key, value in kwargs.items():
        if key in allowed_fields:
            setattr(source, key, value)

    success = write_sources(sources, active_id)
    if success:
        logger.info(f"Updated source: {source_id}")
    return success


def get_source(source_id: str) -> Optional[ContentSource]:
    """
    Get a specific content source by ID.

    Args:
        source_id: Source ID

    Returns:
        ContentSource object, or None if not found
    """
    sources, _ = read_sources()
    return next((s for s in sources if s.id == source_id), None)


def list_sources() -> List[ContentSource]:
    """
    List all content sources.

    Returns:
        List of ContentSource objects
    """
    sources, _ = read_sources()
    return sources


def get_active_source() -> Optional[ContentSource]:
    """
    Get the currently active content source.

    Returns:
        ContentSource object, or None if no active source
    """
    sources, active_id = read_sources()
    if not active_id:
        return None
    return next((s for s in sources if s.id == active_id), None)


def switch_source(source_id: str) -> bool:
    """
    Switch to a different content source.

    This updates both sources.json (active_source_id) and config.txt (for Lua side).
    Preserves all other config.txt fields (speed, mode, hotkeys, etc.).
    v1.5.0: Extended to 14-line format with source_order for F109.

    Write order: config.txt first, then sources.json to ensure consistency.
    If config.txt fails, sources.json remains unchanged.

    Args:
        source_id: ID of the source to switch to

    Returns:
        True if successful
    """
    sources, old_active_id = read_sources()

    # Find the target source
    source = next((s for s in sources if s.id == source_id), None)
    if not source:
        logger.error(f"Source not found: {source_id}")
        return False

    # Generate source order string for Lua side (F109)
    source_order = ",".join(s.id for s in sources)

    # Update config.txt FIRST (Lua side reads this)
    config_lines = read_full_config_lines()
    if config_lines is None:
        # No existing config, create default 19-line config (v1.9.0)
        config_lines = [
            f"{source.progress}\n",      # Line 1: offset
            f"{source.path}\n",          # Line 2: content_file
            "1.0\n",                      # Line 3: speed
            "normal\n",                   # Line 4: mode
            "\n",                         # Line 5: output_file
            "0\n",                        # Line 6: output_offset
            "Control+Shift+d\n",          # Line 7: mode_switch_key
            "BackSpace\n",                # Line 8: reread_key
            "0\n",                        # Line 9: log_enabled
            "\n",                         # Line 10: log_file
            f"{source.type}\n",           # Line 11: content_source_type
            f"{source.path if source.type in ('rss', 'webpage') else ''}\n",  # Line 12: rss_url (or webpage URL)
            f"{DEFAULT_SWITCH_SOURCE_KEY}\n",  # Line 13: switch_source_key (v1.5.0)
            f"{source_order}\n",          # Line 14: source_order (v1.5.0)
            f"{DEFAULT_JUMP_FORWARD_KEY}\n",   # Line 15: jump_forward_key (v1.7.0)
            f"{DEFAULT_JUMP_BACKWARD_KEY}\n",  # Line 16: jump_backward_key (v1.7.0)
            f"{DEFAULT_JUMP_DISTANCE}\n",      # Line 17: jump_distance (v1.7.0)
            f"{'1' if DEFAULT_RHYTHM_ENABLED else '0'}\n",  # Line 18: rhythm_enabled (v1.9.0)
            f"{DEFAULT_RHYTHM_SKIP_COUNT}\n"   # Line 19: rhythm_skip_count (v1.9.0)
        ]
    else:
        # Update only the source-specific fields, preserve others
        config_lines[0] = f"{source.progress}\n"  # Line 1: offset
        config_lines[1] = f"{source.path}\n"      # Line 2: content_file
        config_lines[10] = f"{source.type}\n"     # Line 11: content_source_type
        config_lines[11] = f"{source.path if source.type in ('rss', 'webpage') else ''}\n"  # Line 12: rss_url
        # Ensure Line 13 has default if empty
        if len(config_lines) > 12 and not config_lines[12].strip():
            config_lines[12] = f"{DEFAULT_SWITCH_SOURCE_KEY}\n"
        # Update Line 14: source_order
        if len(config_lines) > 13:
            config_lines[13] = f"{source_order}\n"
        # Ensure Lines 15-19 exist (v1.9.0 backward compatibility)
        while len(config_lines) < 19:
            if len(config_lines) == 14:
                config_lines.append(f"{DEFAULT_JUMP_FORWARD_KEY}\n")
            elif len(config_lines) == 15:
                config_lines.append(f"{DEFAULT_JUMP_BACKWARD_KEY}\n")
            elif len(config_lines) == 16:
                config_lines.append(f"{DEFAULT_JUMP_DISTANCE}\n")
            elif len(config_lines) == 17:
                config_lines.append(f"{'1' if DEFAULT_RHYTHM_ENABLED else '0'}\n")
            elif len(config_lines) == 18:
                config_lines.append(f"{DEFAULT_RHYTHM_SKIP_COUNT}\n")


    # Write config.txt first - if this fails, don't update sources.json
    if not write_full_config_lines(config_lines):
        logger.error("Failed to write config.txt, aborting source switch")
        return False

    # Now update sources.json with new active_source_id
    if not write_sources(sources, source_id):
        # Config.txt already updated but sources.json failed
        # Try to rollback config.txt to old state
        logger.error("Failed to update sources.json after config.txt write")
        # Best effort: don't rollback as config.txt change is less critical
        return False

    # Update last_read_at
    source.last_read_at = datetime.now().isoformat()
    if not write_sources(sources, source_id):
        # Non-critical failure, just log
        logger.warning("Failed to update last_read_at timestamp")

    logger.info(f"Switched to source: {source.name} ({source_id})")
    return True


def migrate_legacy_config() -> bool:
    """
    Migrate legacy config.txt to new multi-source format.

    Reads existing config.txt (3-line or 12-line format) and creates
    a default source in sources.json if it doesn't exist.
    Preserves reading progress to avoid data loss.

    Returns:
        True if migration performed or not needed
    """
    sources_path = get_sources_path()
    if sources_path.exists():
        logger.debug("sources.json already exists, no migration needed")
        return True

    # Read legacy config (basic 3-line format)
    config = read_config()
    if not config or not config.content_file:
        logger.debug("No legacy config to migrate")
        return True

    # Try to read full 12-line format to get accurate progress
    config_lines = read_full_config_lines()
    legacy_progress = config.offset  # Default from 3-line format

    if config_lines and len(config_lines) >= 1:
        # Line 1 contains the most recent offset (may differ from line 3 in 12-line format)
        try:
            legacy_progress = int(config_lines[0].strip())
        except (ValueError, IndexError):
            pass

    # Read progress.dat if exists (takes precedence)
    progress = read_progress()
    if progress and progress.offset > 0:
        legacy_progress = progress.offset

    # Create default source from legacy config
    source_id = str(uuid.uuid4())
    now = datetime.now().isoformat()

    # Extract filename as default name
    name = Path(config.content_file).stem or "Default Source"

    default_source = ContentSource(
        id=source_id,
        type="txt",  # Assume txt for legacy config
        name=name,
        path=config.content_file,
        progress=legacy_progress,  # Preserve reading progress
        utf8_offset=0,
        created_at=now,
        last_read_at=now
    )

    success = write_sources([default_source], source_id)
    if success:
        logger.info(f"Migrated legacy config to source: {name} (progress={legacy_progress})")
    return success


# ============================================================
# Rhythm Simulation Configuration (v1.9.0, F207)
# ============================================================

def read_rhythm_config() -> dict:
    """
    Read rhythm simulation configuration.

    Returns:
        Dictionary with:
        - enabled: bool (default: False)
        - skip_count: int (default: 2)
    """
    config_lines = read_full_config_lines()
    if config_lines is None or len(config_lines) < 19:
        return {
            'enabled': DEFAULT_RHYTHM_ENABLED,
            'skip_count': DEFAULT_RHYTHM_SKIP_COUNT
        }

    try:
        enabled = config_lines[17].strip() == '1'
        skip_count = int(config_lines[18].strip()) if config_lines[18].strip() else DEFAULT_RHYTHM_SKIP_COUNT
        return {
            'enabled': enabled,
            'skip_count': skip_count
        }
    except (ValueError, IndexError):
        return {
            'enabled': DEFAULT_RHYTHM_ENABLED,
            'skip_count': DEFAULT_RHYTHM_SKIP_COUNT
        }


def write_rhythm_config(enabled: bool, skip_count: int) -> bool:
    """
    Write rhythm simulation configuration.

    Args:
        enabled: Whether rhythm simulation is enabled
        skip_count: Number of inputs to skip (1-5)

    Returns:
        True if successful
    """
    config_lines = read_full_config_lines()
    if config_lines is None:
        logger.error("Cannot write rhythm config: no config file")
        return False

    # Ensure we have at least 19 lines
    while len(config_lines) < 19:
        if len(config_lines) == 17:
            config_lines.append(f"{'1' if DEFAULT_RHYTHM_ENABLED else '0'}\n")
        elif len(config_lines) == 18:
            config_lines.append(f"{DEFAULT_RHYTHM_SKIP_COUNT}\n")
        else:
            config_lines.append("\n")

    # Update rhythm settings
    config_lines[17] = f"{'1' if enabled else '0'}\n"
    config_lines[18] = f"{skip_count}\n"

    return write_full_config_lines(config_lines)
