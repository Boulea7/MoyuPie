"""
MoyuPie - Dropbox Handler Module
Manages file copying to RIME accessible directories (macOS sandbox workaround)

v1.7.0: RES-01 FIX - Use streaming conversion for large files
"""

import os
import platform
import shutil
import logging
from pathlib import Path
from typing import Optional
from datetime import datetime

from .encoding_detector import convert_to_utf8_streaming, is_utf8_file, detect_encoding

logger = logging.getLogger(__name__)

# Dropbox directory name within RIME user directory
DROPBOX_DIR_NAME = "moyupie_books"

# Maximum file size for dropbox copy (200MB)
MAX_DROPBOX_FILE_SIZE = 200 * 1024 * 1024

# Chunk size for file copy (1MB)
COPY_CHUNK_SIZE = 1024 * 1024


def _sanitize_filename(name: str) -> Optional[str]:
    """
    Normalize and validate a filename to prevent path traversal.
    Returns sanitized filename or None if invalid.
    """
    if not name:
        return None

    # Extract just the filename, removing any directory components
    cleaned = Path(name).name.strip()

    # Reject empty, dot, or double-dot
    if not cleaned or cleaned in {'.', '..'}:
        return None

    # Reject path separators and null bytes
    if '/' in cleaned or '\\' in cleaned or '\x00' in cleaned:
        return None

    # Reject path traversal patterns
    if '..' in cleaned:
        return None

    return cleaned


def get_system_type() -> str:
    """
    Get the current operating system type.

    Returns:
        'windows', 'darwin' (macOS), or 'linux'
    """
    return platform.system().lower()


def get_rime_user_dir() -> Optional[Path]:
    """
    Get the RIME user data directory based on platform.

    Returns:
        Path to RIME user directory, or None if not found
    """
    # Check environment variable first
    rime_dir = os.environ.get('RIME_USER_DATA_DIR')
    if rime_dir:
        path = Path(rime_dir)
        if path.exists():
            return path

    home = Path.home()
    system = get_system_type()

    if system == 'windows':
        # Windows: %APPDATA%\Rime
        appdata = os.environ.get('APPDATA')
        if appdata:
            path = Path(appdata) / 'Rime'
            if path.exists():
                return path

    elif system == 'darwin':
        # macOS: ~/Library/Rime
        path = home / 'Library' / 'Rime'
        if path.exists():
            return path

    else:
        # Linux: try fcitx5 and ibus paths
        fcitx5_path = home / '.local' / 'share' / 'fcitx5' / 'rime'
        if fcitx5_path.exists():
            return fcitx5_path

        ibus_path = home / '.config' / 'ibus' / 'rime'
        if ibus_path.exists():
            return ibus_path

    logger.warning("RIME user directory not found")
    return None


def get_dropbox_dir() -> Optional[Path]:
    """
    Get the dropbox directory path.

    Returns:
        Path to dropbox directory (~/Library/Rime/moyupie_books/ on macOS)
    """
    rime_dir = get_rime_user_dir()
    if not rime_dir:
        return None

    return rime_dir / DROPBOX_DIR_NAME


def ensure_dropbox_dir() -> Optional[Path]:
    """
    Ensure the dropbox directory exists.

    Returns:
        Path to dropbox directory, or None on failure
    """
    dropbox_dir = get_dropbox_dir()
    if not dropbox_dir:
        return None

    try:
        dropbox_dir.mkdir(parents=True, exist_ok=True)
        return dropbox_dir
    except Exception as e:
        logger.error(f"Failed to create dropbox directory: {e}")
        return None


def get_relative_path(filename: str) -> str:
    """
    Get the relative path for a file in the dropbox.
    This path is relative to the RIME user directory.

    Args:
        filename: Name of the file in the dropbox

    Returns:
        Relative path string (e.g., "moyupie_books/novel.txt")
    """
    safe = _sanitize_filename(filename) or "unknown.txt"
    return f"{DROPBOX_DIR_NAME}/{safe}"


def generate_unique_filename(original_name: str, target_dir: Path) -> str:
    """
    Generate a unique filename if the original already exists.

    Args:
        original_name: Original filename
        target_dir: Target directory path

    Returns:
        Unique filename (possibly with timestamp suffix)
    """
    sanitized = _sanitize_filename(original_name)
    if not sanitized:
        sanitized = "moyupie.txt"

    base_path = target_dir / sanitized
    if not base_path.exists():
        return sanitized

    # Add timestamp suffix
    name_parts = sanitized.rsplit('.', 1)
    if len(name_parts) == 2:
        base_name, ext = name_parts
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        return f"{base_name}_{timestamp}.{ext}"
    else:
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        return f"{sanitized}_{timestamp}"


def copy_to_dropbox(
    source_path: str,
    filename: Optional[str] = None,
    convert_encoding: bool = True,
    overwrite: bool = False
) -> tuple[bool, str]:
    """
    Copy a file to the dropbox directory with optional encoding conversion.

    Args:
        source_path: Path to the source file
        filename: Target filename (default: use original name)
        convert_encoding: Whether to convert non-UTF-8 files to UTF-8
        overwrite: Whether to overwrite existing files

    Returns:
        Tuple of (success: bool, result_or_error: str)
        On success, returns (True, relative_path)
        On failure, returns (False, error_message)
    """
    source = Path(source_path)
    if not source.exists():
        return False, f"Source file not found: {source_path}"

    if not source.is_file():
        return False, f"Not a file: {source_path}"

    # SECURITY: Check file size to prevent disk exhaustion
    file_size = source.stat().st_size
    if file_size > MAX_DROPBOX_FILE_SIZE:
        size_mb = file_size / (1024 * 1024)
        max_mb = MAX_DROPBOX_FILE_SIZE / (1024 * 1024)
        return False, f"File too large: {size_mb:.1f}MB (max {max_mb:.0f}MB)"

    # Ensure dropbox directory exists
    dropbox_dir = ensure_dropbox_dir()
    if not dropbox_dir:
        return False, "Failed to create dropbox directory"

    # Determine and sanitize target filename
    if filename is None:
        filename = source.name
    filename = _sanitize_filename(filename)
    if not filename:
        return False, "Invalid filename"

    # Handle existing files
    if not overwrite:
        filename = generate_unique_filename(filename, dropbox_dir)

    target_path = dropbox_dir / filename
    tmp_path = target_path.with_suffix(target_path.suffix + ".tmp")

    # Security: remove existing symlinks to prevent symlink attacks
    if target_path.is_symlink():
        logger.warning(f"Removing existing symlink at target: {target_path}")
        target_path.unlink()
    if tmp_path.is_symlink():
        tmp_path.unlink()

    try:
        if convert_encoding and not is_utf8_file(source_path):
            # RES-01 FIX: Use streaming conversion to avoid loading full file into memory
            logger.info(f"Converting {source.name} to UTF-8 (streaming)...")
            from core.encoding_detector import convert_to_utf8_streaming

            # Detect encoding first
            detected = detect_encoding(source_path)
            if not detected:
                return False, "Cannot detect file encoding"

            # Stream convert directly to target (via temp file)
            success, error = convert_to_utf8_streaming(
                str(source),
                str(tmp_path),
                source_encoding=detected
            )

            if not success:
                return False, f"Encoding conversion failed: {error}"

            # Atomic rename
            tmp_path.replace(target_path)
            logger.info(f"Converted and copied to: {target_path} (streaming mode)")
        else:
            # Direct copy using atomic write pattern to avoid symlink attacks
            # PERFORMANCE FIX: Use chunked copy to avoid loading entire file into memory
            with open(source_path, 'rb') as src, open(tmp_path, 'wb') as dst:
                while True:
                    chunk = src.read(COPY_CHUNK_SIZE)
                    if not chunk:
                        break
                    dst.write(chunk)
                dst.flush()
                os.fsync(dst.fileno())
            tmp_path.replace(target_path)
            # Preserve original file metadata
            shutil.copystat(source_path, target_path)
            logger.info(f"Copied to: {target_path}")

        # Return relative path for config file
        relative_path = get_relative_path(filename)
        return True, relative_path

    except Exception as e:
        # Clean up temp file on failure
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except Exception:
                pass
        error_msg = f"Copy failed: {e}"
        logger.error(error_msg)
        return False, error_msg


def list_dropbox_files() -> list[dict]:
    """
    List all files in the dropbox directory.

    Returns:
        List of file info dictionaries
    """
    dropbox_dir = get_dropbox_dir()
    if not dropbox_dir or not dropbox_dir.exists():
        return []

    files = []
    for item in dropbox_dir.iterdir():
        if item.is_file():
            stat = item.stat()
            files.append({
                'name': item.name,
                'path': str(item),
                'relative_path': get_relative_path(item.name),
                'size': stat.st_size,
                'modified': datetime.fromtimestamp(stat.st_mtime).isoformat(),
            })

    return sorted(files, key=lambda x: x['modified'], reverse=True)


def remove_from_dropbox(filename: str) -> tuple[bool, str]:
    """
    Remove a file from the dropbox directory.

    Args:
        filename: Name of the file to remove

    Returns:
        Tuple of (success: bool, message: str)
    """
    # Security: sanitize filename to prevent path traversal
    safe_filename = _sanitize_filename(filename)
    if not safe_filename:
        return False, "Invalid filename"

    dropbox_dir = get_dropbox_dir()
    if not dropbox_dir:
        return False, "Dropbox directory not found"

    file_path = dropbox_dir / safe_filename

    # Security: verify resolved path is within dropbox directory
    try:
        resolved = file_path.resolve()
        if not resolved.is_relative_to(dropbox_dir.resolve()):
            logger.warning(f"Blocked path escape attempt: {filename}")
            return False, "Invalid filename"
    except (ValueError, RuntimeError):
        return False, "Invalid filename"

    if not file_path.exists():
        return False, f"File not found: {safe_filename}"

    # Security: refuse to delete symlinks (potential attack vector)
    if file_path.is_symlink():
        logger.warning(f"Blocked symlink deletion: {safe_filename}")
        return False, "Cannot delete symlinks"

    try:
        file_path.unlink()
        logger.info(f"Removed from dropbox: {safe_filename}")
        return True, f"Removed: {safe_filename}"
    except Exception as e:
        error_msg = f"Remove failed: {e}"
        logger.error(error_msg)
        return False, error_msg


def get_dropbox_info() -> dict:
    """
    Get information about the dropbox directory.

    Returns:
        Dictionary with dropbox status and info
    """
    rime_dir = get_rime_user_dir()
    dropbox_dir = get_dropbox_dir()

    info = {
        'system': get_system_type(),
        'rime_dir': str(rime_dir) if rime_dir else None,
        'rime_exists': rime_dir is not None and rime_dir.exists(),
        'dropbox_dir': str(dropbox_dir) if dropbox_dir else None,
        'dropbox_exists': dropbox_dir is not None and dropbox_dir.exists(),
    }

    if dropbox_dir and dropbox_dir.exists():
        files = list(dropbox_dir.iterdir())
        info['file_count'] = len([f for f in files if f.is_file()])
        info['total_size'] = sum(f.stat().st_size for f in files if f.is_file())

    return info
