"""
MoyuPie - Config Manager Tests
Tests for configuration management functionality

v1.7.0: Initial test suite
"""

import pytest
import json
import os
from pathlib import Path
from datetime import datetime

# Import module under test
import sys
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "moyupie" / "config_app"))

from core.config_manager import (
    MoyuPieConfig,
    MoyuPieProgress,
    ContentSource,
    get_config_dir,
    ensure_config_dir,
    read_config,
    write_config,
    read_progress,
    calculate_percentage,
    calculate_offset,
    read_sources,
    write_sources,
    add_source,
    remove_source,
    update_source,
    get_source,
    list_sources,
    get_active_source,
    switch_source,
    cleanup_temp_files,
    _atomic_replace
)


class TestMoyuPieConfig:
    """Tests for MoyuPieConfig dataclass"""

    def test_default_values(self):
        """Test default values"""
        config = MoyuPieConfig()
        assert config.offset == 0
        assert config.content_file == ""
        assert config.speed == 1.0

    def test_custom_values(self):
        """Test custom values"""
        config = MoyuPieConfig(
            offset=1000,
            content_file="test.txt",
            speed=2.0
        )
        assert config.offset == 1000
        assert config.content_file == "test.txt"
        assert config.speed == 2.0


class TestContentSource:
    """Tests for ContentSource dataclass"""

    def test_to_dict(self):
        """Test converting to dictionary"""
        source = ContentSource(
            id="test-001",
            type="txt",
            name="Test Source",
            path="test.txt",
            progress=1000,
            utf8_offset=500
        )

        d = source.to_dict()
        assert d['id'] == "test-001"
        assert d['type'] == "txt"
        assert d['name'] == "Test Source"
        assert d['progress'] == 1000

    def test_from_dict(self):
        """Test creating from dictionary"""
        data = {
            "id": "test-001",
            "type": "txt",
            "name": "Test Source",
            "path": "test.txt",
            "progress": 1000,
            "utf8_offset": 500,
            "created_at": "2025-12-01T00:00:00",
            "last_read_at": "2025-12-10T00:00:00"
        }

        source = ContentSource.from_dict(data)
        assert source.id == "test-001"
        assert source.progress == 1000


class TestConfigFileOperations:
    """Tests for config file read/write operations"""

    def test_write_and_read_config(self, mock_config_dir):
        """Test writing and reading config"""
        config = MoyuPieConfig(
            offset=500,
            content_file="moyupie_books/test.txt",
            speed=1.5
        )

        # Write
        result = write_config(config)
        assert result is True

        # Read
        loaded = read_config()
        assert loaded is not None
        assert loaded.offset == 500
        assert loaded.content_file == "moyupie_books/test.txt"
        assert loaded.speed == 1.5

    def test_read_nonexistent_config(self, mock_config_dir):
        """Test reading nonexistent config returns None"""
        result = read_config()
        assert result is None


class TestSourcesManagement:
    """Tests for multi-source management"""

    def test_add_source(self, mock_config_dir):
        """Test adding a new source"""
        source_id = add_source(
            name="Test Novel",
            source_type="txt",
            path="moyupie_books/test.txt"
        )

        assert source_id is not None
        assert len(source_id) == 36  # UUID length

        # Verify source was added
        sources = list_sources()
        assert len(sources) == 1
        assert sources[0].name == "Test Novel"

    def test_add_multiple_sources(self, mock_config_dir):
        """Test adding multiple sources"""
        add_source("Novel A", "txt", "a.txt")
        add_source("Novel B", "txt", "b.txt")
        add_source("RSS Feed", "rss", "https://example.com/feed")

        sources = list_sources()
        assert len(sources) == 3

    def test_remove_source(self, mock_config_dir):
        """Test removing a source"""
        source_id = add_source("Test", "txt", "test.txt")
        assert list_sources()  # Not empty

        result = remove_source(source_id)
        assert result is True
        assert len(list_sources()) == 0

    def test_remove_nonexistent_source(self, mock_config_dir):
        """Test removing nonexistent source"""
        result = remove_source("nonexistent-id")
        assert result is False

    def test_update_source(self, mock_config_dir):
        """Test updating source metadata"""
        source_id = add_source("Original Name", "txt", "test.txt")

        result = update_source(source_id, name="Updated Name", progress=1000)
        assert result is True

        source = get_source(source_id)
        assert source.name == "Updated Name"
        assert source.progress == 1000

    def test_update_source_blocks_path_change(self, mock_config_dir):
        """Test that path updates are blocked for security"""
        source_id = add_source("Test", "txt", "original.txt")

        # Attempt to change path
        result = update_source(source_id, path="malicious.txt")
        assert result is True  # Returns true but path shouldn't change

        source = get_source(source_id)
        assert source.path == "original.txt"  # Path unchanged

    def test_get_active_source(self, mock_config_dir):
        """Test getting active source"""
        source_id = add_source("Active Source", "txt", "test.txt")

        active = get_active_source()
        assert active is not None
        assert active.id == source_id

    def test_first_source_becomes_active(self, mock_config_dir):
        """Test that first added source becomes active"""
        first_id = add_source("First", "txt", "first.txt")
        add_source("Second", "txt", "second.txt")

        active = get_active_source()
        assert active.id == first_id


class TestCalculations:
    """Tests for percentage and offset calculations"""

    def test_calculate_percentage(self, mock_config_dir, mock_rime_dir):
        """Test percentage calculation"""
        # Create a test file
        test_file = mock_rime_dir / "test.txt"
        test_file.write_text("A" * 1000)  # 1000 bytes

        percentage = calculate_percentage(500, "test.txt")
        assert percentage == 50.0

    def test_calculate_percentage_empty_file(self, mock_config_dir, mock_rime_dir):
        """Test percentage calculation for empty file"""
        test_file = mock_rime_dir / "empty.txt"
        test_file.write_text("")

        percentage = calculate_percentage(0, "empty.txt")
        assert percentage == 100.0

    def test_calculate_percentage_clamps_values(self, mock_config_dir, mock_rime_dir):
        """Test that percentage is clamped to valid range"""
        test_file = mock_rime_dir / "test.txt"
        test_file.write_text("A" * 100)

        # Negative offset should clamp to 0
        percentage = calculate_percentage(-100, "test.txt")
        assert percentage >= 0

    def test_calculate_offset(self, mock_config_dir, mock_rime_dir):
        """Test offset calculation from percentage"""
        test_file = mock_rime_dir / "test.txt"
        test_file.write_text("A" * 1000)

        offset = calculate_offset(50.0, "test.txt")
        assert offset == 500


class TestAtomicReplace:
    """Tests for atomic file replacement"""

    def test_atomic_replace_creates_file(self, temp_dir):
        """Test atomic replace creates new file"""
        src = temp_dir / "source.txt"
        dst = temp_dir / "dest.txt"

        src.write_text("test content")

        result = _atomic_replace(src, dst)
        assert result is True
        assert dst.exists()
        assert dst.read_text() == "test content"
        assert not src.exists()  # Source should be removed

    def test_atomic_replace_overwrites_existing(self, temp_dir):
        """Test atomic replace overwrites existing file"""
        src = temp_dir / "source.txt"
        dst = temp_dir / "dest.txt"

        dst.write_text("old content")
        src.write_text("new content")

        result = _atomic_replace(src, dst)
        assert result is True
        assert dst.read_text() == "new content"


class TestCleanupTempFiles:
    """Tests for temp file cleanup"""

    def test_cleanup_old_temp_files(self, mock_config_dir):
        """Test that old temp files are cleaned up"""
        import time

        # Create old temp file (mock age by setting mtime)
        old_tmp = mock_config_dir / "test.tmp"
        old_tmp.write_text("temp content")

        # Set mtime to 2 hours ago
        old_mtime = time.time() - 7200
        os.utime(old_tmp, (old_mtime, old_mtime))

        cleanup_temp_files()

        assert not old_tmp.exists()

    def test_cleanup_preserves_recent_temp_files(self, mock_config_dir):
        """Test that recent temp files are preserved"""
        # Create recent temp file
        recent_tmp = mock_config_dir / "recent.tmp"
        recent_tmp.write_text("temp content")
        # mtime is now, so it won't be cleaned

        cleanup_temp_files()

        assert recent_tmp.exists()
