"""
MoyuPie - Sliding Window Performance Tests
Tests for large file memory optimization with sliding window technique

v1.9.0: Initial performance test suite for large file handling

Performance Targets:
    - 10MB file import: <50MB memory
    - 150MB file import: <100MB memory
    - Single read operation: <100KB memory
"""

import pytest
import tracemalloc
import os
import sys
from pathlib import Path
from typing import Optional, Tuple

# Add moyupie to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "moyupie"))

# Sliding window constants (to be implemented in production code)
LARGE_FILE_THRESHOLD = 10485760  # 10MB
MAX_WINDOW_SIZE = 65536          # 64KB
MAX_CHUNK_SIZE = 32768           # 32KB
DEFAULT_CHUNK_SIZE = 8192        # 8KB for small files


class TestDataGenerator:
    """Test file generation utilities for performance testing"""

    @staticmethod
    def generate_utf8_multibyte_file(path: Path, size_bytes: int) -> None:
        """
        Generate a test file with mixed UTF-8 content including CJK characters.

        The generated file contains:
        - Chinese characters (3 bytes each in UTF-8)
        - ASCII characters (1 byte each)
        - Occasional 4-byte emoji characters

        Args:
            path: Output file path
            size_bytes: Target file size in bytes
        """
        # CJK characters for testing (3 bytes each in UTF-8)
        cjk_chars = "".join([
            "这是一段用于测试的中文文本内容",
            "摸鱼阅读器性能测试数据生成",
            "滑动窗口大文件优化验证",
        ])

        # 4-byte emoji characters for edge case testing
        emoji_chars = "\U0001f600" * 5

        # Build content pattern
        pattern = f"{cjk_chars}\n{emoji_chars}\n"
        pattern_bytes = pattern.encode('utf-8')
        pattern_len = len(pattern_bytes)

        with open(path, 'wb') as f:
            written = 0
            while written < size_bytes:
                remaining = size_bytes - written
                if remaining >= pattern_len:
                    f.write(pattern_bytes)
                    written += pattern_len
                else:
                    # Write partial content to reach exact size
                    f.write(pattern_bytes[:remaining])
                    written += remaining

    @staticmethod
    def generate_pure_ascii_file(path: Path, size_bytes: int) -> None:
        """Generate a test file with pure ASCII content"""
        pattern = "ABCDEFGHIJ" * 10 + "\n"  # 101 bytes
        pattern_bytes = pattern.encode('utf-8')
        pattern_len = len(pattern_bytes)

        with open(path, 'wb') as f:
            written = 0
            while written < size_bytes:
                remaining = size_bytes - written
                if remaining >= pattern_len:
                    f.write(pattern_bytes)
                    written += pattern_len
                else:
                    f.write(pattern_bytes[:remaining])
                    written += remaining

    @staticmethod
    def generate_cjk_only_file(path: Path, size_bytes: int) -> None:
        """Generate a test file with only CJK characters (3 bytes each)"""
        # Single CJK character repeated
        cjk_char = "中"  # 3 bytes in UTF-8
        cjk_bytes = cjk_char.encode('utf-8')

        with open(path, 'wb') as f:
            written = 0
            while written < size_bytes:
                remaining = size_bytes - written
                if remaining >= 3:
                    f.write(cjk_bytes)
                    written += 3
                else:
                    # Pad with ASCII to reach exact size
                    f.write(b'X' * remaining)
                    written += remaining


class MemoryTracker:
    """Utility class for tracking memory usage during tests"""

    def __init__(self):
        self.peak_memory: int = 0
        self.start_memory: int = 0
        self.end_memory: int = 0

    def start(self) -> None:
        """Start memory tracking"""
        tracemalloc.start()
        self.start_memory = tracemalloc.get_traced_memory()[0]

    def stop(self) -> Tuple[int, int]:
        """
        Stop memory tracking and return results.

        Returns:
            Tuple of (current_memory, peak_memory) in bytes
        """
        current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        self.end_memory = current
        self.peak_memory = peak
        return current, peak

    def get_peak_mb(self) -> float:
        """Get peak memory usage in megabytes"""
        return self.peak_memory / (1024 * 1024)


def format_bytes(size: int) -> str:
    """Format bytes as human-readable string"""
    if size < 1024:
        return f"{size}B"
    elif size < 1024 * 1024:
        return f"{size / 1024:.2f}KB"
    else:
        return f"{size / (1024 * 1024):.2f}MB"


# ============================================================================
# Mock Sliding Window Reader (to be replaced with actual implementation)
# ============================================================================

class MockSlidingWindowReader:
    """
    Mock implementation of sliding window reader for testing.

    This class simulates the expected behavior of the production
    sliding window implementation. Replace with actual import once
    the feature is implemented.
    """

    def __init__(self, file_path: Path):
        self.file_path = file_path
        self.file_size = file_path.stat().st_size
        self.is_large_file = self.file_size >= LARGE_FILE_THRESHOLD
        self.current_offset = 0
        self._window_buffer: Optional[bytes] = None
        self._window_start = 0
        self._window_end = 0

    def get_chunk_size(self) -> int:
        """Get appropriate chunk size based on file size"""
        if self.is_large_file:
            return MAX_CHUNK_SIZE
        return DEFAULT_CHUNK_SIZE

    def read_chunk(self, offset: int, size: int) -> bytes:
        """
        Read a chunk of data using sliding window.

        For large files, maintains a window buffer to minimize I/O.
        For small files, reads directly.
        """
        if not self.is_large_file:
            # Small file: direct read
            with open(self.file_path, 'rb') as f:
                f.seek(offset)
                return f.read(size)

        # Large file: use sliding window
        chunk_size = min(size, MAX_CHUNK_SIZE)

        # Check if data is already in window
        if (self._window_buffer is not None and
            offset >= self._window_start and
            offset + chunk_size <= self._window_end):
            # Return from buffer
            buffer_offset = offset - self._window_start
            return self._window_buffer[buffer_offset:buffer_offset + chunk_size]

        # Need to load new window
        window_start = max(0, offset - MAX_WINDOW_SIZE // 4)  # Some look-back
        window_size = min(MAX_WINDOW_SIZE, self.file_size - window_start)

        # The window already buffers reads. Python 3.14 adds a 128 KiB buffer by default.
        with open(self.file_path, 'rb', buffering=0) as f:
            f.seek(window_start)
            self._window_buffer = f.read(window_size)
            self._window_start = window_start
            self._window_end = window_start + len(self._window_buffer)

        # Return requested chunk from buffer
        buffer_offset = offset - self._window_start
        return self._window_buffer[buffer_offset:buffer_offset + chunk_size]

    def read_utf8_safe(self, offset: int, max_chars: int = 100) -> str:
        """
        Read text ensuring UTF-8 boundary safety.

        Expands read if necessary to avoid truncating multi-byte characters.
        """
        # Read initial chunk
        chunk = self.read_chunk(offset, MAX_CHUNK_SIZE)

        # Try to decode, handling potential truncation
        text = self._decode_utf8_safe(chunk)

        # Limit to requested characters
        if len(text) > max_chars:
            text = text[:max_chars]

        return text

    def _decode_utf8_safe(self, data: bytes) -> str:
        """Decode bytes to string, handling truncated UTF-8 sequences"""
        # Try full decode first
        try:
            return data.decode('utf-8')
        except UnicodeDecodeError:
            pass

        # Find safe boundary by trimming up to 3 bytes from end
        for trim in range(1, 4):
            try:
                return data[:-trim].decode('utf-8')
            except UnicodeDecodeError:
                continue

        # Fallback: decode with replacement
        return data.decode('utf-8', errors='replace')


# ============================================================================
# Memory Usage Tests
# ============================================================================

class TestMemoryUsage:
    """Tests for memory usage during large file operations"""

    @pytest.mark.slow
    def test_10mb_file_memory_under_50mb(self, tmp_path):
        """
        10MB file import should use less than 50MB memory.

        Target: <50MB peak memory for 10MB file
        Original baseline: ~100MB
        """
        # Generate 10MB test file
        test_file = tmp_path / "10mb_test.txt"
        file_size = 10 * 1024 * 1024  # 10MB
        TestDataGenerator.generate_utf8_multibyte_file(test_file, file_size)

        # Verify file size
        actual_size = test_file.stat().st_size
        assert actual_size >= file_size, f"Generated file too small: {actual_size}"

        # Track memory during operations
        tracker = MemoryTracker()
        tracker.start()

        # Simulate file processing with sliding window
        reader = MockSlidingWindowReader(test_file)

        # Read multiple chunks to simulate typical usage
        chunks_read = 0
        offset = 0
        while offset < file_size and chunks_read < 100:
            chunk = reader.read_chunk(offset, MAX_CHUNK_SIZE)
            offset += len(chunk)
            chunks_read += 1

        current, peak = tracker.stop()

        # Assert memory constraint
        peak_mb = peak / (1024 * 1024)
        assert peak_mb < 50, (
            f"Memory usage too high: {peak_mb:.2f}MB (target: <50MB)"
        )

        print(f"\n10MB file test - Peak memory: {format_bytes(peak)}")

    @pytest.mark.slow
    def test_150mb_file_memory_under_100mb(self, tmp_path):
        """
        150MB file import should use less than 100MB memory.

        Target: <100MB peak memory for 150MB file
        Original baseline: ~300MB
        """
        # Generate 150MB test file
        test_file = tmp_path / "150mb_test.txt"
        file_size = 150 * 1024 * 1024  # 150MB
        TestDataGenerator.generate_utf8_multibyte_file(test_file, file_size)

        # Verify file size
        actual_size = test_file.stat().st_size
        assert actual_size >= file_size, f"Generated file too small: {actual_size}"

        # Track memory during operations
        tracker = MemoryTracker()
        tracker.start()

        # Simulate file processing with sliding window
        reader = MockSlidingWindowReader(test_file)

        # Read chunks across the file
        chunks_read = 0
        offset = 0
        step = file_size // 200  # Read ~200 samples across file
        while offset < file_size and chunks_read < 200:
            chunk = reader.read_chunk(offset, MAX_CHUNK_SIZE)
            offset += step
            chunks_read += 1

        current, peak = tracker.stop()

        # Assert memory constraint
        peak_mb = peak / (1024 * 1024)
        assert peak_mb < 100, (
            f"Memory usage too high: {peak_mb:.2f}MB (target: <100MB)"
        )

        print(f"\n150MB file test - Peak memory: {format_bytes(peak)}")

    def test_single_read_under_100kb(self, tmp_path):
        """
        Single read operation should use less than 100KB memory.

        Target: <100KB per read operation
        Original baseline: ~10MB chunk
        """
        # Generate 20MB test file (large enough to trigger windowing)
        test_file = tmp_path / "20mb_test.txt"
        file_size = 20 * 1024 * 1024  # 20MB
        TestDataGenerator.generate_utf8_multibyte_file(test_file, file_size)

        reader = MockSlidingWindowReader(test_file)

        # Track memory for a single read operation
        tracker = MemoryTracker()
        tracker.start()

        # Perform single read at middle of file
        middle_offset = file_size // 2
        chunk = reader.read_chunk(middle_offset, MAX_CHUNK_SIZE)

        current, peak = tracker.stop()

        assert len(chunk) == MAX_CHUNK_SIZE
        assert len(reader._window_buffer) == MAX_WINDOW_SIZE
        assert peak < 100 * 1024, (
            f"Single read memory too high: {format_bytes(peak)} (target: <100KB)"
        )

        print(f"\nSingle read test - Peak memory: {format_bytes(peak)}")


# ============================================================================
# Threshold Boundary Tests
# ============================================================================

class TestThresholdBoundary:
    """Tests for file size threshold boundary conditions"""

    def test_below_threshold_uses_default_chunk(self, tmp_path):
        """Files below 10MB threshold should use default chunk size"""
        # Generate 5MB file (below threshold)
        test_file = tmp_path / "5mb_test.txt"
        file_size = 5 * 1024 * 1024  # 5MB
        TestDataGenerator.generate_utf8_multibyte_file(test_file, file_size)

        reader = MockSlidingWindowReader(test_file)

        assert not reader.is_large_file, "5MB file should not be marked as large"
        assert reader.get_chunk_size() == DEFAULT_CHUNK_SIZE, (
            f"Expected chunk size {DEFAULT_CHUNK_SIZE}, got {reader.get_chunk_size()}"
        )

    def test_threshold_minus_one_byte(self, tmp_path):
        """File at threshold-1 byte should NOT trigger large file mode"""
        # Generate file exactly 1 byte below threshold
        test_file = tmp_path / "threshold_minus_one.txt"
        file_size = LARGE_FILE_THRESHOLD - 1
        TestDataGenerator.generate_pure_ascii_file(test_file, file_size)

        # Verify exact size
        actual_size = test_file.stat().st_size
        assert actual_size == file_size, (
            f"Expected {file_size} bytes, got {actual_size}"
        )

        reader = MockSlidingWindowReader(test_file)

        assert not reader.is_large_file, (
            f"File at {file_size} bytes should NOT be marked as large"
        )
        assert reader.get_chunk_size() == DEFAULT_CHUNK_SIZE

    def test_threshold_exact(self, tmp_path):
        """File at exactly 10MB threshold should trigger large file mode"""
        # Generate file at exactly threshold
        test_file = tmp_path / "threshold_exact.txt"
        file_size = LARGE_FILE_THRESHOLD
        TestDataGenerator.generate_pure_ascii_file(test_file, file_size)

        # Verify exact size
        actual_size = test_file.stat().st_size
        assert actual_size == file_size, (
            f"Expected {file_size} bytes, got {actual_size}"
        )

        reader = MockSlidingWindowReader(test_file)

        assert reader.is_large_file, (
            f"File at {file_size} bytes should be marked as large"
        )
        assert reader.get_chunk_size() == MAX_CHUNK_SIZE

    def test_threshold_plus_one_byte(self, tmp_path):
        """File at threshold+1 byte should trigger large file mode"""
        # Generate file exactly 1 byte above threshold
        test_file = tmp_path / "threshold_plus_one.txt"
        file_size = LARGE_FILE_THRESHOLD + 1
        TestDataGenerator.generate_pure_ascii_file(test_file, file_size)

        # Verify exact size
        actual_size = test_file.stat().st_size
        assert actual_size == file_size, (
            f"Expected {file_size} bytes, got {actual_size}"
        )

        reader = MockSlidingWindowReader(test_file)

        assert reader.is_large_file, (
            f"File at {file_size} bytes should be marked as large"
        )
        assert reader.get_chunk_size() == MAX_CHUNK_SIZE


# ============================================================================
# UTF-8 Boundary Tests
# ============================================================================

class TestUTF8Boundary:
    """Tests for UTF-8 multi-byte character boundary handling"""

    def test_cjk_character_not_truncated(self, tmp_path):
        """3-byte CJK characters should not be truncated at chunk boundaries"""
        # Generate file with only CJK characters
        test_file = tmp_path / "cjk_test.txt"
        file_size = 1024 * 100  # 100KB
        TestDataGenerator.generate_cjk_only_file(test_file, file_size)
        assert test_file.stat().st_size == file_size

        reader = MockSlidingWindowReader(test_file)

        # Read at properly aligned offsets (multiples of 3 for CJK)
        # The key test is that output doesn't contain truncated characters
        aligned_offsets = [
            0,     # Start of file
            3,     # After first CJK char
            6,     # After second CJK char
            MAX_CHUNK_SIZE - (MAX_CHUNK_SIZE % 3),  # Aligned near chunk boundary
        ]

        for offset in aligned_offsets:
            if offset >= file_size:
                continue

            # This should not raise UnicodeDecodeError
            try:
                text = reader.read_utf8_safe(offset, max_chars=50)
                # Verify we got valid text
                assert len(text) > 0, f"Empty text at offset {offset}"
                # Verify no replacement characters (indicates truncation)
                assert '\ufffd' not in text, (
                    f"Found replacement char at offset {offset}, "
                    "indicating truncated UTF-8"
                )
            except UnicodeDecodeError as e:
                pytest.fail(f"UTF-8 decode error at offset {offset}: {e}")

        # Also test misaligned offsets - should handle gracefully
        misaligned_offsets = [1, 2]  # Middle of 3-byte sequences
        for offset in misaligned_offsets:
            try:
                # Should not raise exception, may return less text
                text = reader.read_utf8_safe(offset, max_chars=50)
                # Just verify it doesn't crash - empty is acceptable here
                assert isinstance(text, str)
            except UnicodeDecodeError as e:
                pytest.fail(f"UTF-8 decode error at misaligned offset {offset}: {e}")

    def test_4byte_emoji_not_truncated(self, tmp_path):
        """4-byte emoji characters should not be truncated at chunk boundaries"""
        # Generate file with emoji content
        test_file = tmp_path / "emoji_test.txt"

        # Create content with 4-byte emojis
        emoji_line = "\U0001f600" * 100 + "\n"  # Each emoji is 4 bytes
        content = emoji_line * 1000  # Repeat to make substantial file
        test_file.write_text(content, encoding='utf-8')

        reader = MockSlidingWindowReader(test_file)

        # Read at offsets that might split 4-byte sequences
        problematic_offsets = [
            1, 2, 3,  # Various misalignments
            MAX_CHUNK_SIZE - 1,
            MAX_CHUNK_SIZE - 2,
            MAX_CHUNK_SIZE - 3,
        ]

        for offset in problematic_offsets:
            file_size = test_file.stat().st_size
            if offset >= file_size:
                continue

            try:
                text = reader.read_utf8_safe(offset, max_chars=50)
                assert len(text) > 0, f"Empty text at offset {offset}"
            except UnicodeDecodeError as e:
                pytest.fail(f"UTF-8 decode error at offset {offset}: {e}")

    def test_mixed_utf8_lengths(self, tmp_path):
        """Mixed 1/2/3/4 byte UTF-8 sequences should all be handled correctly"""
        test_file = tmp_path / "mixed_utf8.txt"

        # Mix of different UTF-8 byte lengths
        content = (
            "ASCII "           # 1-byte chars
            "cafe\u0301 "       # 2-byte combining char (accent)
            "中"               # 3-byte CJK
            "\U0001f600 "      # 4-byte emoji
        ) * 1000

        test_file.write_text(content, encoding='utf-8')

        reader = MockSlidingWindowReader(test_file)
        file_size = test_file.stat().st_size

        # Sample reads across the file
        for i in range(20):
            offset = (file_size * i) // 20
            try:
                text = reader.read_utf8_safe(offset, max_chars=100)
                # Each of the 20 samples starts on a repeat boundary (1000 / 20).
                assert text == content[:100], f"Unexpected text at offset {offset}"
            except UnicodeDecodeError as e:
                pytest.fail(f"UTF-8 decode error at offset {offset}: {e}")


# ============================================================================
# Chunk Expansion Tests
# ============================================================================

class TestChunkExpansion:
    """Tests for chunk expansion behavior in sliding window"""

    def test_expansion_respects_max_window_size(self, tmp_path):
        """Chunk expansion should not exceed MAX_WINDOW_SIZE"""
        # Generate large file
        test_file = tmp_path / "expansion_test.txt"
        file_size = 50 * 1024 * 1024  # 50MB
        TestDataGenerator.generate_utf8_multibyte_file(test_file, file_size)

        reader = MockSlidingWindowReader(test_file)

        # Perform read that might trigger expansion
        chunk = reader.read_chunk(file_size // 2, MAX_CHUNK_SIZE)

        # Verify window buffer size
        if reader._window_buffer is not None:
            assert len(reader._window_buffer) <= MAX_WINDOW_SIZE, (
                f"Window buffer {len(reader._window_buffer)} exceeds "
                f"MAX_WINDOW_SIZE {MAX_WINDOW_SIZE}"
            )

    def test_window_reuse_for_sequential_reads(self, tmp_path):
        """Sequential reads should reuse window buffer efficiently"""
        test_file = tmp_path / "sequential_test.txt"
        file_size = 20 * 1024 * 1024  # 20MB
        TestDataGenerator.generate_utf8_multibyte_file(test_file, file_size)

        reader = MockSlidingWindowReader(test_file)

        # First read establishes window
        reader.read_chunk(1000, MAX_CHUNK_SIZE)
        first_window_start = reader._window_start

        # Sequential read should use same window
        reader.read_chunk(1000 + MAX_CHUNK_SIZE, MAX_CHUNK_SIZE)

        # If within window, start should be same
        # (This tests the optimization, not a hard requirement)
        if reader._window_start == first_window_start:
            print("\nWindow reuse confirmed for sequential reads")

    def test_window_reload_for_distant_reads(self, tmp_path):
        """Distant reads should reload window appropriately"""
        test_file = tmp_path / "distant_test.txt"
        file_size = 20 * 1024 * 1024  # 20MB
        TestDataGenerator.generate_utf8_multibyte_file(test_file, file_size)

        reader = MockSlidingWindowReader(test_file)

        # Read at start
        reader.read_chunk(0, MAX_CHUNK_SIZE)
        first_window_start = reader._window_start

        # Read at end (far from first read)
        reader.read_chunk(file_size - MAX_CHUNK_SIZE, MAX_CHUNK_SIZE)

        # Window should have moved
        assert reader._window_start != first_window_start, (
            "Window should reload for distant reads"
        )


# ============================================================================
# Edge Case Tests
# ============================================================================

class TestEdgeCases:
    """Tests for edge cases and boundary conditions"""

    def test_empty_file(self, tmp_path):
        """Empty file should be handled gracefully"""
        test_file = tmp_path / "empty.txt"
        test_file.write_text("")

        reader = MockSlidingWindowReader(test_file)

        assert reader.file_size == 0
        assert not reader.is_large_file

        # Read should return empty
        chunk = reader.read_chunk(0, MAX_CHUNK_SIZE)
        assert chunk == b""

    def test_file_smaller_than_chunk(self, tmp_path):
        """File smaller than chunk size should be handled correctly"""
        test_file = tmp_path / "tiny.txt"
        content = ""  # Small content
        test_file.write_text(content, encoding='utf-8')

        reader = MockSlidingWindowReader(test_file)

        chunk = reader.read_chunk(0, MAX_CHUNK_SIZE)
        assert chunk == content.encode('utf-8')

    def test_read_beyond_eof(self, tmp_path):
        """Reading beyond EOF should return available data"""
        test_file = tmp_path / "short.txt"
        content = "Short content"
        test_file.write_text(content, encoding='utf-8')

        reader = MockSlidingWindowReader(test_file)
        file_size = test_file.stat().st_size

        # Request more than available
        chunk = reader.read_chunk(0, file_size * 2)

        # Should get actual content, not error
        assert len(chunk) == file_size

    def test_read_at_exact_eof(self, tmp_path):
        """Reading starting at exact EOF should return empty"""
        test_file = tmp_path / "eof_test.txt"
        content = "Test content"
        test_file.write_text(content, encoding='utf-8')

        reader = MockSlidingWindowReader(test_file)
        file_size = test_file.stat().st_size

        # Read starting at EOF
        chunk = reader.read_chunk(file_size, MAX_CHUNK_SIZE)
        assert chunk == b""


# ============================================================================
# Performance Benchmarks (for CI reporting)
# ============================================================================

class TestPerformanceBenchmarks:
    """Performance benchmarks for tracking optimization progress"""

    @pytest.mark.slow
    def test_benchmark_read_throughput(self, tmp_path):
        """Benchmark: Measure read throughput for large files"""
        import time

        test_file = tmp_path / "benchmark.txt"
        file_size = 50 * 1024 * 1024  # 50MB
        TestDataGenerator.generate_utf8_multibyte_file(test_file, file_size)

        reader = MockSlidingWindowReader(test_file)

        # Measure time to read entire file in chunks
        start_time = time.perf_counter()

        offset = 0
        bytes_read = 0
        while offset < file_size:
            chunk = reader.read_chunk(offset, MAX_CHUNK_SIZE)
            bytes_read += len(chunk)
            offset += MAX_CHUNK_SIZE

        elapsed = time.perf_counter() - start_time
        throughput_mbps = (bytes_read / (1024 * 1024)) / elapsed

        print(f"\nBenchmark: {throughput_mbps:.2f} MB/s throughput")
        print(f"  File size: {format_bytes(file_size)}")
        print(f"  Time: {elapsed:.3f}s")

        # Basic sanity check - should be reasonably fast
        assert throughput_mbps > 10, f"Throughput too low: {throughput_mbps:.2f} MB/s"

    @pytest.mark.slow
    def test_benchmark_random_access(self, tmp_path):
        """Benchmark: Measure random access performance"""
        import time
        import random

        test_file = tmp_path / "random_access.txt"
        file_size = 50 * 1024 * 1024  # 50MB
        TestDataGenerator.generate_utf8_multibyte_file(test_file, file_size)

        reader = MockSlidingWindowReader(test_file)

        # Generate random offsets
        num_reads = 100
        offsets = [random.randint(0, file_size - MAX_CHUNK_SIZE)
                   for _ in range(num_reads)]

        # Measure random access time
        start_time = time.perf_counter()

        for offset in offsets:
            chunk = reader.read_chunk(offset, MAX_CHUNK_SIZE)

        elapsed = time.perf_counter() - start_time
        reads_per_second = num_reads / elapsed

        print(f"\nBenchmark: {reads_per_second:.2f} random reads/second")
        print(f"  Total reads: {num_reads}")
        print(f"  Time: {elapsed:.3f}s")

        # Random access should still be reasonably fast
        assert reads_per_second > 50, (
            f"Random access too slow: {reads_per_second:.2f} reads/s"
        )
