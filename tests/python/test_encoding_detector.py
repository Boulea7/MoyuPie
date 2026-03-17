"""
MoyuPie - Encoding Detector Tests
Tests for encoding detection and conversion functionality

v1.9.0: Initial test suite for encoding_detector module
"""

import pytest
import os
import sys
from pathlib import Path
from unittest.mock import patch, MagicMock

# Add moyupie to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "moyupie" / "config_app"))

from core.encoding_detector import (
    detect_encoding,
    convert_to_utf8_streaming,
    convert_to_utf8,
    is_utf8_file,
    get_encoding_info,
    _fsync_directory,
    COMMON_ENCODINGS,
    HAS_CHARDET,
)


# =============================================================================
# Test Data Helpers
# =============================================================================

def create_utf8_file(path: Path, content: str = "Hello World") -> Path:
    """Create a UTF-8 encoded file"""
    path.write_text(content, encoding="utf-8")
    return path


def create_utf8_bom_file(path: Path, content: str = "Hello World") -> Path:
    """Create a UTF-8 with BOM encoded file"""
    path.write_bytes(b'\xef\xbb\xbf' + content.encode('utf-8'))
    return path


def create_gbk_file(path: Path, content: str = "Hello World") -> Path:
    """Create a GBK encoded file with Chinese characters"""
    path.write_bytes(content.encode('gbk'))
    return path


def create_big5_file(path: Path, content: str = "Hello World") -> Path:
    """Create a Big5 encoded file"""
    path.write_bytes(content.encode('big5'))
    return path


def create_empty_file(path: Path) -> Path:
    """Create an empty file"""
    path.write_bytes(b'')
    return path


# Chinese test strings for encoding tests
# Use actual Chinese characters that have distinct encodings
CHINESE_UTF8 = "\u4e2d\u6587\u6d4b\u8bd5"  # Chinese characters: zhongwen ceshi
CHINESE_COMPLEX = "\u8fd9\u662f\u4e00\u4e2a\u6d4b\u8bd5\u6587\u4ef6\uff0c\u5305\u542b\u4e2d\u6587\u5b57\u7b26"  # "This is a test file, contains Chinese characters"


# =============================================================================
# TestDetectEncoding
# =============================================================================

class TestDetectEncoding:
    """Tests for detect_encoding function"""

    def test_detect_utf8_file(self, temp_dir):
        """Test detection of UTF-8 encoded file"""
        file_path = temp_dir / "utf8_test.txt"
        create_utf8_file(file_path, CHINESE_UTF8)

        encoding = detect_encoding(str(file_path))

        # UTF-8 or ascii (pure ASCII is subset of UTF-8)
        assert encoding in ('utf-8', 'utf_8', 'ascii')

    def test_detect_utf8_bom_file(self, temp_dir):
        """Test detection of UTF-8 with BOM file"""
        file_path = temp_dir / "utf8_bom_test.txt"
        create_utf8_bom_file(file_path, CHINESE_UTF8)

        encoding = detect_encoding(str(file_path))

        assert encoding == 'utf-8-sig'

    def test_detect_gbk_file(self, temp_dir):
        """Test detection of GBK encoded file"""
        file_path = temp_dir / "gbk_test.txt"
        # Use bytes that are valid GBK but not valid UTF-8
        gbk_content = CHINESE_COMPLEX
        create_gbk_file(file_path, gbk_content)

        encoding = detect_encoding(str(file_path))

        # Should detect as GBK or GB2312 (mapped to GBK)
        assert encoding in ('gbk', 'gb2312', 'gb18030')

    def test_detect_empty_file(self, temp_dir):
        """Test detection of empty file returns utf-8 default"""
        file_path = temp_dir / "empty.txt"
        create_empty_file(file_path)

        encoding = detect_encoding(str(file_path))

        assert encoding == 'utf-8'

    def test_detect_nonexistent_file(self, temp_dir):
        """Test detection of nonexistent file returns None"""
        file_path = temp_dir / "nonexistent.txt"

        encoding = detect_encoding(str(file_path))

        assert encoding is None

    def test_detect_with_small_sample_size(self, temp_dir):
        """Test detection with small sample size"""
        file_path = temp_dir / "sample_test.txt"
        # Create file with repetitive content
        content = "A" * 1000 + CHINESE_UTF8
        create_utf8_file(file_path, content)

        # Use small sample size
        encoding = detect_encoding(str(file_path), sample_size=100)

        # Should still work (may detect as ASCII for small sample)
        assert encoding is not None

    def test_detect_pure_ascii_file(self, temp_dir):
        """Test detection of pure ASCII file"""
        file_path = temp_dir / "ascii_test.txt"
        file_path.write_text("Hello World 123", encoding="ascii")

        encoding = detect_encoding(str(file_path))

        # ASCII should be mapped to UTF-8 or detected as ascii
        assert encoding in ('utf-8', 'utf_8', 'ascii')


# =============================================================================
# TestConvertToUtf8Streaming
# =============================================================================

class TestConvertToUtf8Streaming:
    """Tests for convert_to_utf8_streaming function"""

    def test_streaming_gbk_to_utf8(self, temp_dir):
        """Test streaming conversion from GBK to UTF-8"""
        input_path = temp_dir / "input_gbk.txt"
        output_path = temp_dir / "output_utf8.txt"

        # Create GBK file
        gbk_content = CHINESE_COMPLEX
        create_gbk_file(input_path, gbk_content)

        # Convert
        success, error = convert_to_utf8_streaming(
            str(input_path), str(output_path), 'gbk'
        )

        assert success is True
        assert error == ""
        assert output_path.exists()

        # Verify content
        result = output_path.read_text(encoding='utf-8')
        assert result == gbk_content

    def test_streaming_preserves_content(self, temp_dir):
        """Test that streaming conversion preserves all content"""
        input_path = temp_dir / "input.txt"
        output_path = temp_dir / "output.txt"

        # Create file with mixed content
        original_content = "Line 1\nLine 2\n" + CHINESE_COMPLEX + "\nLine 4"
        create_gbk_file(input_path, original_content)

        success, error = convert_to_utf8_streaming(
            str(input_path), str(output_path), 'gbk'
        )

        assert success is True
        result = output_path.read_text(encoding='utf-8')
        assert result == original_content

    def test_streaming_with_small_chunk_size(self, temp_dir):
        """Test streaming with very small chunk size"""
        input_path = temp_dir / "input.txt"
        output_path = temp_dir / "output.txt"

        content = CHINESE_COMPLEX * 10
        create_gbk_file(input_path, content)

        # Use very small chunk size to test boundary handling
        success, error = convert_to_utf8_streaming(
            str(input_path), str(output_path), 'gbk', chunk_size=16
        )

        assert success is True
        result = output_path.read_text(encoding='utf-8')
        assert result == content

    def test_streaming_invalid_encoding(self, temp_dir):
        """Test streaming with invalid encoding name"""
        input_path = temp_dir / "input.txt"
        output_path = temp_dir / "output.txt"

        create_utf8_file(input_path, "test content")

        success, error = convert_to_utf8_streaming(
            str(input_path), str(output_path), 'invalid_encoding_xyz'
        )

        assert success is False
        assert "Unknown encoding" in error

    def test_streaming_nonexistent_input(self, temp_dir):
        """Test streaming with nonexistent input file"""
        input_path = temp_dir / "nonexistent.txt"
        output_path = temp_dir / "output.txt"

        success, error = convert_to_utf8_streaming(
            str(input_path), str(output_path), 'utf-8'
        )

        assert success is False

    def test_streaming_cleans_up_temp_on_error(self, temp_dir):
        """Test that temp file is cleaned up on error"""
        input_path = temp_dir / "input.txt"
        output_path = temp_dir / "output.txt"
        temp_path = str(output_path) + ".tmp"

        create_utf8_file(input_path, "test")

        # Use invalid encoding to trigger error
        convert_to_utf8_streaming(
            str(input_path), str(output_path), 'invalid_encoding_xyz'
        )

        # Temp file should be cleaned up
        assert not os.path.exists(temp_path)


# =============================================================================
# TestConvertToUtf8
# =============================================================================

class TestConvertToUtf8:
    """Tests for convert_to_utf8 function"""

    def test_convert_in_place_returns_content(self, temp_dir):
        """Test conversion without output_path returns content"""
        file_path = temp_dir / "test.txt"
        content = "Hello " + CHINESE_UTF8
        create_utf8_file(file_path, content)

        success, result = convert_to_utf8(str(file_path))

        assert success is True
        assert result == content

    def test_convert_to_new_file(self, temp_dir):
        """Test conversion to new file"""
        input_path = temp_dir / "input.txt"
        output_path = temp_dir / "output.txt"

        content = CHINESE_COMPLEX
        create_gbk_file(input_path, content)

        success, error = convert_to_utf8(str(input_path), str(output_path))

        assert success is True
        assert error == ""
        assert output_path.exists()

        result = output_path.read_text(encoding='utf-8')
        assert result == content

    def test_convert_creates_parent_dirs(self, temp_dir):
        """Test conversion creates parent directories"""
        input_path = temp_dir / "input.txt"
        output_path = temp_dir / "subdir" / "nested" / "output.txt"

        create_utf8_file(input_path, "test content")

        success, _ = convert_to_utf8(str(input_path), str(output_path))

        assert success is True
        assert output_path.exists()

    def test_convert_utf8_bom_strips_bom(self, temp_dir):
        """Test conversion strips BOM from UTF-8-sig files"""
        file_path = temp_dir / "bom_test.txt"
        content = "Content after BOM"
        create_utf8_bom_file(file_path, content)

        success, result = convert_to_utf8(str(file_path))

        assert success is True
        # BOM should be stripped
        assert not result.startswith('\ufeff')
        assert result == content

    def test_convert_utf8_bom_to_file(self, temp_dir):
        """Test BOM file conversion to output file"""
        input_path = temp_dir / "bom_input.txt"
        output_path = temp_dir / "output.txt"

        content = CHINESE_UTF8
        create_utf8_bom_file(input_path, content)

        success, error = convert_to_utf8(str(input_path), str(output_path))

        assert success is True
        result = output_path.read_bytes()
        # Output should not have BOM
        assert not result.startswith(b'\xef\xbb\xbf')

    def test_convert_nonexistent_file(self, temp_dir):
        """Test conversion of nonexistent file"""
        file_path = temp_dir / "nonexistent.txt"

        success, error = convert_to_utf8(str(file_path))

        assert success is False
        assert "not found" in error.lower()

    def test_convert_gbk_returns_content(self, temp_dir):
        """Test GBK conversion returns correct content"""
        file_path = temp_dir / "gbk.txt"
        content = CHINESE_COMPLEX
        create_gbk_file(file_path, content)

        success, result = convert_to_utf8(str(file_path))

        assert success is True
        assert result == content


# =============================================================================
# TestIsUtf8File
# =============================================================================

class TestIsUtf8File:
    """Tests for is_utf8_file function"""

    def test_utf8_file_returns_true(self, temp_dir):
        """Test UTF-8 file returns True"""
        file_path = temp_dir / "utf8.txt"
        create_utf8_file(file_path, CHINESE_UTF8)

        result = is_utf8_file(str(file_path))

        assert result is True

    def test_utf8_bom_file_returns_true(self, temp_dir):
        """Test UTF-8 with BOM file returns True"""
        file_path = temp_dir / "utf8_bom.txt"
        create_utf8_bom_file(file_path, "test")

        result = is_utf8_file(str(file_path))

        assert result is True

    def test_ascii_file_returns_true(self, temp_dir):
        """Test ASCII file returns True (ASCII is subset of UTF-8)"""
        file_path = temp_dir / "ascii.txt"
        file_path.write_text("Hello World 123", encoding="ascii")

        result = is_utf8_file(str(file_path))

        assert result is True

    def test_gbk_file_returns_false(self, temp_dir):
        """Test GBK file returns False"""
        file_path = temp_dir / "gbk.txt"
        create_gbk_file(file_path, CHINESE_COMPLEX)

        result = is_utf8_file(str(file_path))

        assert result is False

    def test_nonexistent_file_returns_false(self, temp_dir):
        """Test nonexistent file returns False"""
        file_path = temp_dir / "nonexistent.txt"

        result = is_utf8_file(str(file_path))

        # detect_encoding returns None for nonexistent, so is_utf8_file returns False
        assert result is False


# =============================================================================
# TestGetEncodingInfo
# =============================================================================

class TestGetEncodingInfo:
    """Tests for get_encoding_info function"""

    def test_returns_complete_info_for_utf8(self, temp_dir):
        """Test returns complete encoding info for UTF-8 file"""
        file_path = temp_dir / "test.txt"
        content = "A" * 100
        create_utf8_file(file_path, content)

        info = get_encoding_info(str(file_path))

        assert 'file_size' in info
        assert 'has_bom' in info
        assert 'detected_encoding' in info
        assert info['file_size'] == 100
        assert info['has_bom'] is False

    def test_returns_bom_info(self, temp_dir):
        """Test correctly identifies BOM"""
        file_path = temp_dir / "bom.txt"
        create_utf8_bom_file(file_path, "test")

        info = get_encoding_info(str(file_path))

        assert info['has_bom'] is True

    def test_returns_chardet_info_when_available(self, temp_dir):
        """Test returns chardet info when chardet is available"""
        file_path = temp_dir / "test.txt"
        create_utf8_file(file_path, "test content")

        info = get_encoding_info(str(file_path))

        if HAS_CHARDET:
            assert 'chardet' in info
            assert 'encoding' in info['chardet']
            assert 'confidence' in info['chardet']

    def test_returns_error_for_nonexistent_file(self, temp_dir):
        """Test returns error dict for nonexistent file"""
        file_path = temp_dir / "nonexistent.txt"

        info = get_encoding_info(str(file_path))

        assert 'error' in info
        assert "not found" in info['error'].lower()

    def test_returns_file_size_correctly(self, temp_dir):
        """Test file size is correctly reported"""
        file_path = temp_dir / "sized.txt"
        content = "X" * 500
        create_utf8_file(file_path, content)

        info = get_encoding_info(str(file_path))

        assert info['file_size'] == 500


# =============================================================================
# TestFsyncDirectory
# =============================================================================

class TestFsyncDirectory:
    """Tests for _fsync_directory internal function"""

    def test_fsync_handles_string_path(self, temp_dir):
        """Test fsync handles string path"""
        file_path = temp_dir / "test.txt"
        create_utf8_file(file_path, "test")

        # Should not raise exception
        _fsync_directory(str(file_path))

    def test_fsync_handles_path_object(self, temp_dir):
        """Test fsync handles Path object"""
        file_path = temp_dir / "test.txt"
        create_utf8_file(file_path, "test")

        # Should not raise exception
        _fsync_directory(file_path)

    @pytest.mark.skipif(sys.platform == "win32", reason="POSIX only test")
    def test_fsync_works_on_posix(self, temp_dir):
        """Test fsync works on POSIX systems"""
        file_path = temp_dir / "test.txt"
        create_utf8_file(file_path, "test")

        # Should complete without error
        _fsync_directory(file_path)

    @pytest.mark.skipif(sys.platform != "win32", reason="Windows only test")
    def test_fsync_noop_on_windows(self, temp_dir):
        """Test fsync is no-op on Windows"""
        file_path = temp_dir / "test.txt"
        create_utf8_file(file_path, "test")

        # Should return early without error
        _fsync_directory(file_path)


# =============================================================================
# TestCommonEncodings
# =============================================================================

class TestCommonEncodings:
    """Tests for COMMON_ENCODINGS constant"""

    def test_common_encodings_contains_utf8(self):
        """Test COMMON_ENCODINGS contains UTF-8"""
        assert 'utf-8' in COMMON_ENCODINGS

    def test_common_encodings_contains_gbk(self):
        """Test COMMON_ENCODINGS contains GBK"""
        assert 'gbk' in COMMON_ENCODINGS

    def test_common_encodings_contains_big5(self):
        """Test COMMON_ENCODINGS contains Big5"""
        assert 'big5' in COMMON_ENCODINGS

    def test_common_encodings_is_list(self):
        """Test COMMON_ENCODINGS is a list"""
        assert isinstance(COMMON_ENCODINGS, list)


# =============================================================================
# Integration Tests
# =============================================================================

@pytest.mark.integration
class TestEncodingDetectorIntegration:
    """Integration tests for encoding detector"""

    def test_full_workflow_gbk_to_utf8(self, temp_dir):
        """Test complete workflow: detect -> convert -> verify"""
        input_path = temp_dir / "novel.txt"
        output_path = temp_dir / "novel_utf8.txt"

        # Step 1: Create GBK file
        content = "Chapter 1\n\n" + CHINESE_COMPLEX + "\n\nThe End."
        create_gbk_file(input_path, content)

        # Step 2: Detect encoding
        detected = detect_encoding(str(input_path))
        assert detected in ('gbk', 'gb2312', 'gb18030')

        # Step 3: Verify not UTF-8
        assert is_utf8_file(str(input_path)) is False

        # Step 4: Convert to UTF-8
        success, error = convert_to_utf8(str(input_path), str(output_path))
        assert success is True

        # Step 5: Verify output is UTF-8
        assert is_utf8_file(str(output_path)) is True

        # Step 6: Verify content
        result = output_path.read_text(encoding='utf-8')
        assert result == content

    def test_full_workflow_utf8_passthrough(self, temp_dir):
        """Test workflow with already UTF-8 file"""
        file_path = temp_dir / "already_utf8.txt"
        content = CHINESE_UTF8 + " - more content"
        create_utf8_file(file_path, content)

        # Detect
        detected = detect_encoding(str(file_path))
        assert detected in ('utf-8', 'utf_8', 'ascii')

        # Already UTF-8
        assert is_utf8_file(str(file_path)) is True

        # Convert should work (passthrough)
        success, result = convert_to_utf8(str(file_path))
        assert success is True
        assert result == content

    def test_encoding_info_workflow(self, temp_dir):
        """Test get_encoding_info provides actionable information"""
        file_path = temp_dir / "info_test.txt"
        content = CHINESE_COMPLEX
        create_gbk_file(file_path, content)

        # Get info
        info = get_encoding_info(str(file_path))

        # Use info to convert
        assert 'detected_encoding' in info
        assert info['detected_encoding'] in ('gbk', 'gb2312', 'gb18030')
        assert info['has_bom'] is False
        assert info['file_size'] > 0
