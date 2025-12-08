"""
MoyuPie - Configuration Manager Module
Manages reading and writing configuration files compatible with Lua side
"""

import os
import logging
from pathlib import Path
from typing import Optional
from dataclasses import dataclass

from .dropbox_handler import get_rime_user_dir

logger = logging.getLogger(__name__)

# Configuration directory and file names
CONFIG_DIR_NAME = ".moyupie"
CONFIG_FILE_NAME = "config.txt"
PROGRESS_FILE_NAME = "progress.dat"


@dataclass
class MoyuPieConfig:
    """Configuration data structure"""
    offset: int = 0
    content_file: str = ""
    speed: float = 1.0


@dataclass
class MoyuPieProgress:
    """Progress data structure"""
    offset: int = 0
    utf8_offset: int = 0
    last_update: str = ""


def get_config_dir() -> Path:
    """
    Get the MoyuPie configuration directory.

    Returns:
        Path to ~/.moyupie/
    """
    return Path.home() / CONFIG_DIR_NAME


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

        # Atomic rename
        tmp_path.replace(config_path)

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
