"""
MoyuPie - Encoding Detection Module
Detects file encoding and converts to UTF-8

v1.7.0: Added directory fsync for durability
"""

from pathlib import Path
from typing import Optional, Tuple
import logging
import codecs
import os
import sys

try:
    import chardet
    HAS_CHARDET = True
except ImportError:
    HAS_CHARDET = False

logger = logging.getLogger(__name__)


# Common encodings for Chinese text files
COMMON_ENCODINGS = [
    'utf-8',
    'utf-8-sig',  # UTF-8 with BOM
    'gbk',
    'gb2312',
    'gb18030',
    'big5',
    'big5hkscs',
]


def _fsync_directory(file_path) -> None:
    """
    Fsync parent directory for durability (POSIX only).

    TECH-DEBT-001 FIX: Ensures file metadata (filename) is persisted to disk.
    On crash after os.replace() but before directory sync, file may be lost.

    Args:
        file_path: Path object or string path to file whose parent directory should be synced
    """
    if sys.platform == "win32":
        # Windows does not support directory fsync
        return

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
        # Non-critical failure (very rare scenario)
        logger.warning(f"Directory fsync failed (non-critical): {e}")
    finally:
        # FSYNC-FD-LEAK FIX: Always close file descriptor
        if dir_fd is not None:
            try:
                os.close(dir_fd)
            except Exception:
                pass


def detect_encoding(file_path: str, sample_size: int = 65536) -> Optional[str]:
    """
    Detect the encoding of a file using chardet.

    Args:
        file_path: Path to the file
        sample_size: Number of bytes to read for detection (default 64KB)

    Returns:
        Detected encoding name, or None if detection failed
    """
    path = Path(file_path)
    if not path.exists():
        logger.error(f"File not found: {file_path}")
        return None

    try:
        with open(path, 'rb') as f:
            raw_data = f.read(sample_size)

        if not raw_data:
            logger.warning(f"Empty file: {file_path}")
            return 'utf-8'  # Default for empty files

        # Check for UTF-8 BOM
        if raw_data.startswith(b'\xef\xbb\xbf'):
            return 'utf-8-sig'

        # Use chardet if available
        if HAS_CHARDET:
            result = chardet.detect(raw_data)
            encoding = result.get('encoding')
            confidence = result.get('confidence', 0)

            logger.debug(f"chardet detected: {encoding} (confidence: {confidence:.2%})")

            if encoding and confidence > 0.5:
                # Normalize encoding name
                encoding = encoding.lower().replace('-', '_')

                # Map common aliases
                encoding_map = {
                    'utf_8': 'utf-8',
                    'utf8': 'utf-8',
                    'gb2312': 'gbk',  # GBK is superset of GB2312
                    'ascii': 'utf-8',  # ASCII is subset of UTF-8
                }
                return encoding_map.get(encoding, encoding)

        # Fallback: try common encodings
        for enc in COMMON_ENCODINGS:
            try:
                raw_data.decode(enc)
                logger.debug(f"Fallback detection succeeded: {enc}")
                return enc
            except (UnicodeDecodeError, LookupError):
                continue

        # Last resort: UTF-8 with replacement
        logger.warning(f"Could not detect encoding, defaulting to utf-8")
        return 'utf-8'

    except Exception as e:
        logger.error(f"Encoding detection failed: {e}")
        return None


def convert_to_utf8_streaming(
    input_path: str,
    output_path: str,
    source_encoding: str,
    chunk_size: int = 1024 * 1024  # 1MB chunks
) -> Tuple[bool, str]:
    """
    Stream-based encoding conversion to prevent OOM on large files.

    Uses incremental codecs to handle multi-byte character boundaries correctly.
    Memory usage: O(chunk_size) instead of O(file_size).
    Atomic write ensures crash safety.

    Args:
        input_path: Source file path
        output_path: Target file path
        source_encoding: Source file encoding (e.g., 'gbk', 'utf-8')
        chunk_size: Read chunk size in bytes (default: 1MB)

    Returns:
        Tuple of (success: bool, error_message: str)
        On success: (True, "")
        On failure: (False, error_description)
    """
    temp_path = output_path + ".tmp"

    try:
        # Incremental decoder/encoder for multi-byte character handling
        decoder = codecs.getincrementaldecoder(source_encoding)(errors='replace')
        encoder = codecs.getincrementalencoder('utf-8')()

        with open(input_path, "rb") as infile, \
             open(temp_path, "wb") as outfile:

            while True:
                raw_chunk = infile.read(chunk_size)
                if not raw_chunk:
                    # Flush decoder final state (handles incomplete multi-byte chars)
                    final_text = decoder.decode(b"", final=True)
                    if final_text:
                        final_bytes = encoder.encode(final_text, final=True)
                        outfile.write(final_bytes)
                    break

                # Incremental decode → encode
                # Decoder handles multi-byte character boundaries automatically
                decoded_text = decoder.decode(raw_chunk, final=False)
                encoded_bytes = encoder.encode(decoded_text, final=False)
                outfile.write(encoded_bytes)

            # Flush OS buffer to disk (fsync via file descriptor)
            outfile.flush()
            os.fsync(outfile.fileno())

        # Atomic replace (POSIX rename, overwrites target on Unix)
        os.replace(temp_path, output_path)

        # TECH-DEBT-001 FIX: Fsync directory for durability (POSIX only)
        _fsync_directory(output_path)

        logger.info(f"Streaming conversion completed: {input_path} -> {output_path}")
        return True, ""

    except LookupError as e:
        # Invalid encoding name
        error_msg = f"Unknown encoding '{source_encoding}': {e}"
        logger.error(error_msg)
        if os.path.exists(temp_path):
            os.remove(temp_path)
        return False, error_msg

    except Exception as e:
        # I/O errors, permission errors, disk full, etc.
        error_msg = f"Streaming conversion failed: {e}"
        logger.error(error_msg)
        if os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except Exception:
                pass
        return False, error_msg


def convert_to_utf8(file_path: str, output_path: Optional[str] = None) -> tuple[bool, str]:
    """
    Convert a file to UTF-8 encoding.

    Uses streaming conversion when output_path is specified to prevent OOM on large files.
    Returns content in memory only when output_path is None (for backward compatibility).

    Args:
        file_path: Path to the source file
        output_path: Path to save the converted file (default: None, returns content)

    Returns:
        Tuple of (success: bool, content_or_error: str)
        When output_path is None:
            On success, returns (True, utf8_content)
            On failure, returns (False, error_message)
        When output_path is specified:
            On success, returns (True, "")
            On failure, returns (False, error_message)
    """
    path = Path(file_path)
    if not path.exists():
        return False, f"File not found: {file_path}"

    # Detect encoding
    detected_encoding = detect_encoding(file_path)
    if not detected_encoding:
        return False, "Failed to detect encoding"

    logger.info(f"Detected encoding: {detected_encoding}")

    # Handle BOM for UTF-8-sig
    needs_bom_strip = False
    if detected_encoding == 'utf-8-sig':
        needs_bom_strip = True
        detected_encoding = 'utf-8'

    try:
        # Use streaming conversion when output path is specified
        if output_path:
            output = Path(output_path)
            output.parent.mkdir(parents=True, exist_ok=True)

            # For UTF-8 with BOM, need to strip BOM first
            if needs_bom_strip:
                # Read first 3 bytes to check for BOM
                with open(path, 'rb') as f:
                    header = f.read(3)
                    if header == b'\xef\xbb\xbf':
                        # Create temp file without BOM for streaming conversion
                        temp_input = str(path) + ".nobom.tmp"
                        try:
                            with open(path, 'rb') as fin, open(temp_input, 'wb') as fout:
                                fin.seek(3)  # Skip BOM
                                # Copy rest of file in chunks
                                while True:
                                    chunk = fin.read(1024 * 1024)
                                    if not chunk:
                                        break
                                    fout.write(chunk)

                            success, error = convert_to_utf8_streaming(
                                temp_input, str(output), 'utf-8'
                            )

                            if not success:
                                return False, error
                            return True, ""

                        finally:
                            # Always clean up temp input file, even on error
                            if os.path.exists(temp_input):
                                try:
                                    os.remove(temp_input)
                                except Exception:
                                    pass

            # Normal streaming conversion
            return convert_to_utf8_streaming(
                str(path), str(output), detected_encoding
            )

        # No output path: read into memory (original behavior for backward compatibility)
        # This path is only used when callers need the content string
        # WARNING: May cause OOM on large files
        with open(path, 'rb') as f:
            raw_data = f.read()

        # Handle BOM if present
        if needs_bom_strip and raw_data.startswith(b'\xef\xbb\xbf'):
            raw_data = raw_data[3:]

        # Decode content
        try:
            content = raw_data.decode(detected_encoding)
        except UnicodeDecodeError:
            # Try with error replacement
            content = raw_data.decode(detected_encoding, errors='replace')
            logger.warning("Some characters were replaced during decoding")

        return True, content

    except Exception as e:
        error_msg = f"Conversion failed: {e}"
        logger.error(error_msg)
        return False, error_msg


def is_utf8_file(file_path: str) -> bool:
    """
    Check if a file is already UTF-8 encoded.

    Args:
        file_path: Path to the file

    Returns:
        True if the file is UTF-8 encoded
    """
    encoding = detect_encoding(file_path)
    return encoding in ('utf-8', 'utf-8-sig', 'ascii')


def get_encoding_info(file_path: str) -> dict:
    """
    Get detailed encoding information for a file.

    Args:
        file_path: Path to the file

    Returns:
        Dictionary with encoding details
    """
    path = Path(file_path)
    if not path.exists():
        return {'error': 'File not found'}

    try:
        with open(path, 'rb') as f:
            raw_data = f.read(65536)

        result = {
            'file_size': path.stat().st_size,
            'has_bom': raw_data.startswith(b'\xef\xbb\xbf'),
            'detected_encoding': detect_encoding(file_path),
        }

        if HAS_CHARDET:
            chardet_result = chardet.detect(raw_data)
            result['chardet'] = {
                'encoding': chardet_result.get('encoding'),
                'confidence': chardet_result.get('confidence', 0),
                'language': chardet_result.get('language'),
            }

        return result

    except Exception as e:
        return {'error': str(e)}
