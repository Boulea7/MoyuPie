"""
MoyuPie - Encoding Detection Module
Detects file encoding and converts to UTF-8
"""

from pathlib import Path
from typing import Optional
import logging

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


def convert_to_utf8(file_path: str, output_path: Optional[str] = None) -> tuple[bool, str]:
    """
    Convert a file to UTF-8 encoding.

    Args:
        file_path: Path to the source file
        output_path: Path to save the converted file (default: overwrite source)

    Returns:
        Tuple of (success: bool, content_or_error: str)
        On success, returns (True, utf8_content)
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

    try:
        # Read file with detected encoding
        with open(path, 'rb') as f:
            raw_data = f.read()

        # Handle BOM if present
        if detected_encoding == 'utf-8-sig' and raw_data.startswith(b'\xef\xbb\xbf'):
            raw_data = raw_data[3:]
            detected_encoding = 'utf-8'

        # Decode content
        try:
            content = raw_data.decode(detected_encoding)
        except UnicodeDecodeError:
            # Try with error replacement
            content = raw_data.decode(detected_encoding, errors='replace')
            logger.warning("Some characters were replaced during decoding")

        # Re-encode as UTF-8
        utf8_content = content

        # Save if output path specified
        if output_path:
            output = Path(output_path)
            output.parent.mkdir(parents=True, exist_ok=True)
            with open(output, 'w', encoding='utf-8') as f:
                f.write(utf8_content)
            logger.info(f"Converted file saved to: {output_path}")

        return True, utf8_content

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
