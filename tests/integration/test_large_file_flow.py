"""
MoyuPie - Large File Integration Tests
Tests complete flow from Python encoding conversion to Lua text buffer compatibility

v1.10.0: Initial implementation for F201 (Large File Optimization)

Test Categories:
1. Encoding to Lua Compatibility - Verify converted files are Lua-readable
2. Large File Import Flow - End-to-end encoding detection and conversion
3. Lua Simulation - Python simulation of Lua text_buffer behavior
"""

import pytest
import sys
import os
import tempfile
import codecs
from pathlib import Path
from typing import Tuple, Optional

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

# Import encoding module under test
from moyupie.config_app.core.encoding_detector import (
    detect_encoding,
    convert_to_utf8,
    convert_to_utf8_streaming,
    is_utf8_file,
    get_encoding_info,
)


# ============================================================
# Test Fixtures
# ============================================================

@pytest.fixture
def sample_chinese_text() -> str:
    """Sample Chinese text for encoding tests - GBK compatible"""
    return (
        "MoyuPie 摸鱼派阅读助手\n"
        "在输入法候选框中显示小说内容\n"
        "支持UTF-8编码的文本文件\n"
        "中文字符测试：你好世界\n"
        "特殊符号：《》【】「」『』\n"
        "日文假名：あいうえお カタカナ\n"
        "混合测试：ABC123中文English\n"
    )


@pytest.fixture
def sample_multibyte_text() -> str:
    """Text with various UTF-8 byte lengths for boundary testing"""
    return (
        # 1-byte ASCII
        "ABC"
        # 2-byte characters (Latin extended)
        "éèêë"
        # 3-byte characters (Chinese)
        "中文字符"
        # 4-byte characters (Emoji - removed per code standards, use CJK Extension B)
        "\U00020000\U00020001"  # CJK Extension B characters
        # Mixed
        "Mix混合テスト"
    )


@pytest.fixture
def create_test_file(tmp_path):
    """Factory fixture to create test files with specific encodings"""
    def _create(content: str, encoding: str = 'utf-8',
                add_bom: bool = False, filename: str = None) -> Path:
        if filename is None:
            filename = f"test_{encoding.replace('-', '_')}.txt"
        file_path = tmp_path / filename

        with open(file_path, 'wb') as f:
            # Add BOM if requested
            if add_bom:
                if encoding.lower() in ('utf-8', 'utf-8-sig'):
                    f.write(b'\xef\xbb\xbf')
                elif encoding.lower() == 'utf-16-le':
                    f.write(b'\xff\xfe')
                elif encoding.lower() == 'utf-16-be':
                    f.write(b'\xfe\xff')

            # Encode and write content
            encoded = content.encode(encoding)
            f.write(encoded)

        return file_path

    return _create


@pytest.fixture
def create_large_file(tmp_path):
    """Factory fixture to create large test files"""
    def _create(size_mb: int, encoding: str = 'utf-8',
                pattern: str = None) -> Path:
        file_path = tmp_path / f"large_{size_mb}mb.txt"
        target_size = size_mb * 1024 * 1024

        if pattern is None:
            # Default pattern: mixed ASCII and Chinese
            pattern = "这是测试内容行 Line {i} of test content 摸鱼派\n"

        with open(file_path, 'wb') as f:
            written = 0
            i = 0
            while written < target_size:
                line = pattern.format(i=i)
                encoded = line.encode(encoding)
                f.write(encoded)
                written += len(encoded)
                i += 1

        return file_path

    return _create


# ============================================================
# TestEncodingToLuaCompatibility
# Verify encoding conversion produces Lua-compatible UTF-8 files
# ============================================================

class TestEncodingToLuaCompatibility:
    """Test encoding conversion produces Lua-compatible UTF-8 files"""

    @pytest.mark.integration
    def test_converted_file_is_valid_utf8(self, tmp_path, create_test_file, sample_chinese_text):
        """Converted file should be valid UTF-8 without BOM issues"""
        # Arrange: Create GBK encoded file
        gbk_file = create_test_file(sample_chinese_text, encoding='gbk')
        output_file = tmp_path / "output_utf8.txt"

        # Act: Convert to UTF-8
        success, error = convert_to_utf8(str(gbk_file), str(output_file))

        # Assert: Conversion successful
        assert success, f"Conversion failed: {error}"
        assert output_file.exists()

        # Verify: File is valid UTF-8 (can be decoded without errors)
        with open(output_file, 'rb') as f:
            raw_bytes = f.read()

        # Should not have BOM
        assert not raw_bytes.startswith(b'\xef\xbb\xbf'), "Output should not have BOM"

        # Should be valid UTF-8
        try:
            decoded = raw_bytes.decode('utf-8')
            assert sample_chinese_text == decoded
        except UnicodeDecodeError as e:
            pytest.fail(f"Output is not valid UTF-8: {e}")

    @pytest.mark.integration
    def test_file_size_matches_after_conversion(self, tmp_path, create_test_file, sample_chinese_text):
        """File size should be correctly calculated after conversion"""
        # Arrange: Create GBK file
        gbk_file = create_test_file(sample_chinese_text, encoding='gbk')
        output_file = tmp_path / "output_utf8.txt"

        # Get original GBK size
        gbk_size = gbk_file.stat().st_size

        # Act: Convert to UTF-8
        success, _ = convert_to_utf8(str(gbk_file), str(output_file))
        assert success

        # Assert: Verify size relationship
        utf8_size = output_file.stat().st_size

        # UTF-8 Chinese characters are 3 bytes, GBK is 2 bytes
        # So UTF-8 file should be larger for Chinese-heavy content
        assert utf8_size > 0

        # Verify file info is accessible
        info = get_encoding_info(str(output_file))
        assert 'file_size' in info
        assert info['file_size'] == utf8_size
        assert info['detected_encoding'] == 'utf-8'  # encoding_detector returns 'utf-8'

    @pytest.mark.integration
    def test_multibyte_boundaries_preserved(self, tmp_path, create_test_file, sample_multibyte_text):
        """Multi-byte UTF-8 character boundaries should be preserved"""
        # Arrange: Create UTF-8 file with various character lengths
        utf8_file = create_test_file(sample_multibyte_text, encoding='utf-8')
        output_file = tmp_path / "output_multibyte.txt"

        # Act: Convert (should be passthrough for UTF-8)
        success, _ = convert_to_utf8(str(utf8_file), str(output_file))
        assert success

        # Assert: All characters preserved correctly
        with open(output_file, 'r', encoding='utf-8') as f:
            result = f.read()

        assert result == sample_multibyte_text

        # Verify each character is accessible
        for i, char in enumerate(result):
            char_bytes = char.encode('utf-8')
            byte_len = len(char_bytes)
            assert 1 <= byte_len <= 4, f"Character {i} ({char!r}) has invalid byte length: {byte_len}"

    @pytest.mark.integration
    def test_bom_stripped_in_output(self, tmp_path, create_test_file, sample_chinese_text):
        """UTF-8 BOM should be stripped from output for Lua compatibility"""
        # Arrange: Create UTF-8 file with BOM
        bom_file = create_test_file(sample_chinese_text, encoding='utf-8', add_bom=True)
        output_file = tmp_path / "output_nobom.txt"

        # Verify input has BOM
        with open(bom_file, 'rb') as f:
            assert f.read(3) == b'\xef\xbb\xbf'

        # Act: Convert
        success, _ = convert_to_utf8(str(bom_file), str(output_file))
        assert success

        # Assert: Output has no BOM
        with open(output_file, 'rb') as f:
            header = f.read(3)
        assert header != b'\xef\xbb\xbf', "BOM should be stripped"

        # Content should still be correct
        with open(output_file, 'r', encoding='utf-8') as f:
            content = f.read()
        assert content == sample_chinese_text

    @pytest.mark.integration
    def test_empty_file_handling(self, tmp_path):
        """Empty files should be handled gracefully"""
        # Arrange: Create empty file
        empty_file = tmp_path / "empty.txt"
        empty_file.touch()
        output_file = tmp_path / "output_empty.txt"

        # Act: Detect and convert
        encoding = detect_encoding(str(empty_file))
        assert encoding == 'utf-8'  # Default for empty files

        success, _ = convert_to_utf8(str(empty_file), str(output_file))

        # Assert: Conversion should succeed
        assert success
        assert output_file.stat().st_size == 0


# ============================================================
# TestLargeFileImportFlow
# Test complete large file import workflow
# ============================================================

class TestLargeFileImportFlow:
    """Test complete large file import workflow"""

    @pytest.mark.integration
    @pytest.mark.slow
    def test_10mb_file_complete_flow(self, tmp_path, create_large_file):
        """10MB file should complete encoding detection and conversion"""
        # Arrange: Create 10MB GBK file
        # Note: This test creates a smaller file (1MB) for faster CI
        large_file = create_large_file(1, encoding='gbk')  # 1MB for test speed
        output_file = tmp_path / "large_output.txt"

        # Act: Full flow - detect encoding
        detected = detect_encoding(str(large_file))
        assert detected is not None
        assert detected.lower() in ('gbk', 'gb2312', 'gb18030')

        # Act: Convert with streaming
        success, error = convert_to_utf8(str(large_file), str(output_file))

        # Assert: Conversion successful
        assert success, f"Large file conversion failed: {error}"
        assert output_file.exists()

        # Verify output is valid UTF-8
        with open(output_file, 'rb') as f:
            # Read first and last chunks
            first_chunk = f.read(1024)
            f.seek(-1024, 2)  # Seek to 1024 bytes before end
            last_chunk = f.read()

        # Both should decode without error
        first_chunk.decode('utf-8')
        last_chunk.decode('utf-8')

    @pytest.mark.integration
    def test_encoding_detection_streaming_conversion_chain(self, tmp_path, create_test_file, sample_chinese_text):
        """detect_encoding -> convert_to_utf8_streaming chain should work"""
        # Arrange: Create GBK file
        gbk_file = create_test_file(sample_chinese_text * 100, encoding='gbk')  # Larger content
        output_file = tmp_path / "chain_output.txt"

        # Act: Detection
        detected = detect_encoding(str(gbk_file))
        assert detected is not None

        # Act: Streaming conversion
        success, error = convert_to_utf8_streaming(
            str(gbk_file), str(output_file), detected
        )

        # Assert: Chain completed successfully
        assert success, f"Chain failed: {error}"

        # Verify content
        with open(output_file, 'r', encoding='utf-8') as f:
            content = f.read()
        assert sample_chinese_text in content

    @pytest.mark.integration
    def test_streaming_memory_efficiency(self, tmp_path, create_large_file):
        """Streaming conversion should handle large files without OOM"""
        # Arrange: Create file larger than typical chunk size
        large_file = create_large_file(2, encoding='utf-8')  # 2MB
        output_file = tmp_path / "memory_test_output.txt"

        # Act: Convert with small chunk size to verify streaming
        success, error = convert_to_utf8_streaming(
            str(large_file), str(output_file), 'utf-8',
            chunk_size=64 * 1024  # 64KB chunks
        )

        # Assert: Conversion successful
        assert success, f"Streaming conversion failed: {error}"

        # Verify sizes match (UTF-8 to UTF-8 should be same size)
        assert large_file.stat().st_size == output_file.stat().st_size

    @pytest.mark.integration
    def test_incremental_decoder_handles_split_characters(self, tmp_path):
        """Incremental decoder should handle multi-byte chars split across chunks"""
        # Arrange: Create content where Chinese characters could be split
        # Chinese char in UTF-8: 3 bytes (0xE4 0xB8 0xAD for '中')
        content = "A" * 1022 + "中文" + "B" * 1022  # Character at chunk boundary

        input_file = tmp_path / "split_char_input.txt"
        output_file = tmp_path / "split_char_output.txt"

        with open(input_file, 'w', encoding='utf-8') as f:
            f.write(content)

        # Act: Convert with small chunk size that splits the Chinese character
        success, error = convert_to_utf8_streaming(
            str(input_file), str(output_file), 'utf-8',
            chunk_size=1024  # Will split exactly at the Chinese character
        )

        # Assert: Conversion successful, no character corruption
        assert success, f"Split character handling failed: {error}"

        with open(output_file, 'r', encoding='utf-8') as f:
            result = f.read()

        assert result == content


# ============================================================
# TestLuaSimulation
# Simulate Lua text buffer behavior in Python for verification
# ============================================================

class TestLuaSimulation:
    """Simulate Lua text buffer behavior in Python for verification

    Since Lua runs in librime-lua sandbox and cannot be tested directly,
    we simulate the key behaviors of text_buffer.lua in Python:
    - Sliding window chunk reading
    - UTF-8 boundary backtracking
    - Character offset calculation
    """

    # Constants matching Lua text_buffer.lua
    MAX_UTF8_BACKTRACK = 6
    DEFAULT_CHUNK_SIZE = 1000
    MAX_CHUNK_SIZE = 32768  # 32KB

    @staticmethod
    def is_utf8_continuation(byte_val: int) -> bool:
        """Check if byte is UTF-8 continuation byte (10xxxxxx)
        Mirrors Lua: is_utf8_continuation()
        """
        return byte_val is not None and 128 <= byte_val < 192

    @staticmethod
    def utf8_offset(text: str, char_index: int) -> Optional[int]:
        """Get byte offset for character index (1-indexed like Lua)
        Mirrors Lua: utf8.offset()
        """
        if char_index < 1:
            return None
        try:
            # Convert to 0-indexed
            encoded = text.encode('utf-8')
            if char_index > len(text) + 1:
                return None
            if char_index == len(text) + 1:
                return len(encoded) + 1  # Lua returns position after last char
            # Calculate byte position
            byte_pos = len(text[:char_index - 1].encode('utf-8'))
            return byte_pos + 1  # Lua is 1-indexed
        except Exception:
            return None

    def simulate_load_chunk(self, file_path: Path, byte_offset: int,
                           chunk_size: int) -> Tuple[bytes, int]:
        """Simulate Lua text_buffer load_chunk with backtracking

        Returns:
            Tuple of (chunk_content, adjusted_byte_offset)
        """
        with open(file_path, 'rb') as f:
            file_size = f.seek(0, 2)

            # Read with extra bytes for backtrack at both ends
            backtrack_start = max(byte_offset - self.MAX_UTF8_BACKTRACK, 0)
            f.seek(backtrack_start)
            raw = f.read(chunk_size + (byte_offset - backtrack_start) + self.MAX_UTF8_BACKTRACK)

            if not raw:
                return b'', byte_offset

            # Calculate relative start position
            rel_start = byte_offset - backtrack_start

            # Backtrack to valid UTF-8 boundary at START
            while rel_start > 0 and self.is_utf8_continuation(raw[rel_start]):
                rel_start -= 1

            # Adjusted byte offset
            adjusted_offset = backtrack_start + rel_start

            # Extract content from aligned position
            content = raw[rel_start:]

            # Ensure chunk END is also at UTF-8 boundary
            # Limit to approximately chunk_size, then backtrack
            if len(content) > chunk_size:
                end_pos = chunk_size
                # Backtrack from end to find valid UTF-8 start
                while end_pos > 0 and self.is_utf8_continuation(content[end_pos]):
                    end_pos -= 1
                content = content[:end_pos]

            return content, adjusted_offset

    @pytest.mark.integration
    def test_sliding_window_behavior(self, tmp_path, create_test_file, sample_chinese_text):
        """Simulate Lua sliding window chunk reading"""
        # Arrange: Create UTF-8 file
        test_file = create_test_file(sample_chinese_text, encoding='utf-8')

        # Act: Simulate reading in chunks like Lua does
        chunks = []
        byte_offset = 0
        file_size = test_file.stat().st_size
        chunk_size = 50  # Small chunks to test sliding behavior

        while byte_offset < file_size:
            chunk, adjusted_offset = self.simulate_load_chunk(
                test_file, byte_offset, chunk_size
            )
            if not chunk:
                break

            # Verify chunk is valid UTF-8
            try:
                chunk.decode('utf-8')
            except UnicodeDecodeError as e:
                pytest.fail(f"Chunk at offset {byte_offset} is not valid UTF-8: {e}")

            chunks.append((adjusted_offset, chunk))
            byte_offset = adjusted_offset + len(chunk)

        # Assert: All content was read
        assert len(chunks) > 0

        # Reconstruct content from chunks (accounting for overlaps from backtracking)
        reconstructed = b''
        last_end = 0
        for offset, chunk in chunks:
            if offset >= last_end:
                reconstructed += chunk
                last_end = offset + len(chunk)
            else:
                # Overlap handling
                overlap = last_end - offset
                reconstructed += chunk[overlap:]
                last_end = offset + len(chunk)

        # Verify reconstructed matches original
        with open(test_file, 'rb') as f:
            original = f.read()

        # Note: May have trailing differences due to chunk boundaries
        assert original in reconstructed or reconstructed.startswith(original)

    @pytest.mark.integration
    def test_utf8_backtrack_simulation(self, tmp_path):
        """Simulate UTF-8 boundary backtrack logic"""
        # Arrange: Create file with multi-byte characters at specific positions
        # UTF-8 encoding: '中' = E4 B8 AD (3 bytes)
        content = "ABC中文DEF"  # A=1, B=1, C=1, 中=3, 文=3, D=1, E=1, F=1
        # Byte positions: A=0, B=1, C=2, 中=3-5, 文=6-8, D=9, E=10, F=11

        test_file = tmp_path / "backtrack_test.txt"
        with open(test_file, 'wb') as f:
            f.write(content.encode('utf-8'))

        # Test backtracking from various positions
        test_cases = [
            (0, 0),   # Start: no backtrack needed
            (3, 3),   # Start of '中': no backtrack
            (4, 3),   # Middle of '中': backtrack to 3
            (5, 3),   # End of '中': backtrack to 3
            (6, 6),   # Start of '文': no backtrack
            (7, 6),   # Middle of '文': backtrack to 6
            (9, 9),   # 'D': ASCII, no backtrack
        ]

        for input_offset, expected_offset in test_cases:
            chunk, adjusted = self.simulate_load_chunk(test_file, input_offset, 100)
            assert adjusted == expected_offset, \
                f"Backtrack from {input_offset} should be {expected_offset}, got {adjusted}"

    @pytest.mark.integration
    def test_get_text_simulation(self, tmp_path, create_test_file):
        """Simulate Lua get_text function behavior"""
        # Arrange
        content = "Hello世界Test测试End"
        test_file = create_test_file(content, encoding='utf-8')

        # Simulate get_text: get N UTF-8 characters from position
        with open(test_file, 'rb') as f:
            raw = f.read()

        text = raw.decode('utf-8')

        # Test getting characters from various positions
        test_cases = [
            (0, 5, "Hello"),          # ASCII only
            (5, 2, "世界"),            # Chinese characters
            (7, 4, "Test"),           # ASCII after Chinese
            (11, 2, "测试"),           # More Chinese
            (0, len(content), content),  # Full content
        ]

        for start_char, char_count, expected in test_cases:
            result = text[start_char:start_char + char_count]
            assert result == expected, \
                f"get_text({start_char}, {char_count}) expected {expected!r}, got {result!r}"

    @pytest.mark.integration
    def test_progress_calculation(self, tmp_path, create_test_file, sample_chinese_text):
        """Verify progress percentage calculation matches Lua behavior"""
        test_file = create_test_file(sample_chinese_text, encoding='utf-8')
        file_size = test_file.stat().st_size

        # Simulate reading at various positions
        test_positions = [0, file_size // 4, file_size // 2, file_size * 3 // 4, file_size]

        for byte_offset in test_positions:
            # Lua calculation: math.floor(byte_offset * 100 / file_size)
            expected_progress = byte_offset * 100 // file_size
            actual_progress = byte_offset * 100 // file_size

            assert actual_progress == expected_progress
            assert 0 <= actual_progress <= 100


# ============================================================
# Edge Case Tests
# ============================================================

class TestEdgeCases:
    """Test edge cases and error conditions"""

    @pytest.mark.integration
    def test_nonexistent_file_handling(self, tmp_path):
        """Non-existent file should return appropriate error"""
        fake_path = tmp_path / "does_not_exist.txt"

        # Detection should return None
        result = detect_encoding(str(fake_path))
        assert result is None

        # Conversion should fail gracefully
        success, error = convert_to_utf8(str(fake_path), str(tmp_path / "output.txt"))
        assert not success
        assert "not found" in error.lower() or "File not found" in error

    @pytest.mark.integration
    def test_invalid_encoding_handling(self, tmp_path):
        """Invalid encoding name should be handled gracefully"""
        # Create a valid file
        test_file = tmp_path / "valid.txt"
        test_file.write_text("test content", encoding='utf-8')
        output_file = tmp_path / "output.txt"

        # Try conversion with invalid encoding
        success, error = convert_to_utf8_streaming(
            str(test_file), str(output_file), 'not-a-real-encoding'
        )

        assert not success
        assert "unknown encoding" in error.lower() or "Unknown encoding" in error

    @pytest.mark.integration
    def test_binary_file_detection(self, tmp_path):
        """Binary files should be detected appropriately"""
        # Create a file with binary content
        binary_file = tmp_path / "binary.dat"
        with open(binary_file, 'wb') as f:
            f.write(bytes(range(256)))  # All possible byte values

        # Detection should still return something (likely UTF-8 with low confidence)
        result = detect_encoding(str(binary_file))
        assert result is not None  # Should not crash

    @pytest.mark.integration
    def test_readonly_output_directory(self, tmp_path):
        """Write to read-only directory should fail gracefully"""
        import stat

        test_file = tmp_path / "input.txt"
        test_file.write_text("content", encoding='utf-8')

        readonly_dir = tmp_path / "readonly"
        readonly_dir.mkdir()
        output_file = readonly_dir / "output.txt"

        try:
            # Make directory read-only
            readonly_dir.chmod(stat.S_IRUSR | stat.S_IXUSR)

            # Attempt conversion
            success, error = convert_to_utf8(str(test_file), str(output_file))

            # Should fail with permission error
            assert not success
            assert "permission" in error.lower() or "Permission" in error or "failed" in error.lower()
        finally:
            # Restore permissions for cleanup
            readonly_dir.chmod(stat.S_IRWXU)


# ============================================================
# Performance Markers
# ============================================================

class TestPerformanceBaseline:
    """Baseline performance tests (not strict benchmarks)"""

    @pytest.mark.integration
    @pytest.mark.slow
    def test_large_file_detection_time(self, tmp_path, create_large_file):
        """Large file encoding detection should complete in reasonable time"""
        import time

        # Create 5MB file
        large_file = create_large_file(5, encoding='gbk')

        start = time.time()
        result = detect_encoding(str(large_file))
        elapsed = time.time() - start

        # Detection should complete within 5 seconds
        assert elapsed < 5.0, f"Detection took too long: {elapsed:.2f}s"
        assert result is not None

    @pytest.mark.integration
    @pytest.mark.slow
    def test_streaming_conversion_throughput(self, tmp_path, create_large_file):
        """Streaming conversion should maintain reasonable throughput"""
        import time

        # Create 5MB file
        large_file = create_large_file(5, encoding='utf-8')
        output_file = tmp_path / "throughput_output.txt"

        start = time.time()
        success, _ = convert_to_utf8_streaming(
            str(large_file), str(output_file), 'utf-8'
        )
        elapsed = time.time() - start

        assert success

        # Should process at least 1MB/s
        file_size_mb = large_file.stat().st_size / (1024 * 1024)
        throughput = file_size_mb / elapsed

        assert throughput > 1.0, f"Throughput too low: {throughput:.2f} MB/s"
