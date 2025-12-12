"""
MoyuPie - Conflict Resolver Tests
Tests for cloud sync conflict resolution logic

v1.7.0: Initial test suite
"""

import pytest
from datetime import datetime

# Import module under test
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "moyupie" / "config_app"))

from cloud_sync.conflict_resolver import (
    resolve_sources_conflict,
    _merge_single_source,
    _parse_timestamp
)


class TestResolveSourcesConflict:
    """Tests for resolve_sources_conflict function"""

    def test_merge_unique_sources(self, sample_local_sources, sample_icloud_sources):
        """Test that unique sources from both sides are preserved"""
        merged, conflicts = resolve_sources_conflict(
            sample_local_sources,
            sample_icloud_sources
        )

        # Should have 3 unique sources: source-001 (both), source-002 (icloud only), source-003 (local only)
        assert len(merged['sources']) == 3

        source_ids = {s['id'] for s in merged['sources']}
        assert 'source-001' in source_ids
        assert 'source-002' in source_ids
        assert 'source-003' in source_ids

    def test_conflict_count(self, sample_local_sources, sample_icloud_sources):
        """Test that conflicts are counted correctly"""
        merged, conflicts = resolve_sources_conflict(
            sample_local_sources,
            sample_icloud_sources
        )

        # Only source-001 exists in both
        assert conflicts == 1

    def test_max_progress_preserved(self, sample_local_sources, sample_icloud_sources):
        """Test that maximum progress is always preserved"""
        merged, _ = resolve_sources_conflict(
            sample_local_sources,
            sample_icloud_sources
        )

        # Find source-001 in merged
        source_001 = next(s for s in merged['sources'] if s['id'] == 'source-001')

        # Local has progress=1500, iCloud has progress=1200
        # Should use max(1500, 1200) = 1500
        assert source_001['progress'] == 1500

    def test_active_source_prefers_local(self, sample_local_sources, sample_icloud_sources):
        """Test that active_source_id prefers local"""
        merged, _ = resolve_sources_conflict(
            sample_local_sources,
            sample_icloud_sources
        )

        # Local has active_source_id = source-001
        assert merged['active_source_id'] == 'source-001'

    def test_active_source_fallback_to_icloud(self, sample_icloud_sources):
        """Test fallback to iCloud active source when local has none"""
        local_data = {
            "version": "1.4.0",
            "sources": [],
            "active_source_id": None
        }

        merged, _ = resolve_sources_conflict(local_data, sample_icloud_sources)

        # Should fallback to iCloud's active_source_id
        assert merged['active_source_id'] == 'source-002'

    def test_empty_local_sources(self, sample_icloud_sources):
        """Test handling of empty local sources"""
        local_data = {
            "version": "1.4.0",
            "sources": [],
            "active_source_id": None
        }

        merged, conflicts = resolve_sources_conflict(local_data, sample_icloud_sources)

        # All iCloud sources should be in merged
        assert len(merged['sources']) == len(sample_icloud_sources['sources'])
        assert conflicts == 0

    def test_empty_icloud_sources(self, sample_local_sources):
        """Test handling of empty iCloud sources"""
        icloud_data = {
            "version": "1.4.0",
            "sources": [],
            "active_source_id": None
        }

        merged, conflicts = resolve_sources_conflict(sample_local_sources, icloud_data)

        # All local sources should be in merged
        assert len(merged['sources']) == len(sample_local_sources['sources'])
        assert conflicts == 0

    def test_both_empty(self):
        """Test handling when both sides are empty"""
        empty_data = {
            "version": "1.4.0",
            "sources": [],
            "active_source_id": None
        }

        merged, conflicts = resolve_sources_conflict(empty_data, empty_data)

        assert len(merged['sources']) == 0
        assert conflicts == 0
        assert merged['active_source_id'] is None


class TestMergeSingleSource:
    """Tests for _merge_single_source function"""

    def test_newer_local_wins(self):
        """Test that newer local version is used as base"""
        local = {
            "id": "test-001",
            "name": "Local Name",
            "progress": 100,
            "utf8_offset": 50,
            "last_read_at": "2025-12-10T15:00:00"  # Newer
        }
        icloud = {
            "id": "test-001",
            "name": "iCloud Name",
            "progress": 200,
            "utf8_offset": 100,
            "last_read_at": "2025-12-09T15:00:00"  # Older
        }

        merged = _merge_single_source(local, icloud)

        # Should use local name (newer timestamp)
        assert merged['name'] == "Local Name"
        # But max progress
        assert merged['progress'] == 200
        assert merged['utf8_offset'] == 100

    def test_newer_icloud_wins(self):
        """Test that newer iCloud version is used as base"""
        local = {
            "id": "test-001",
            "name": "Local Name",
            "progress": 200,
            "utf8_offset": 100,
            "last_read_at": "2025-12-08T15:00:00"  # Older
        }
        icloud = {
            "id": "test-001",
            "name": "iCloud Name",
            "progress": 100,
            "utf8_offset": 50,
            "last_read_at": "2025-12-10T15:00:00"  # Newer
        }

        merged = _merge_single_source(local, icloud)

        # Should use iCloud name (newer timestamp)
        assert merged['name'] == "iCloud Name"
        # But max progress from local
        assert merged['progress'] == 200
        assert merged['utf8_offset'] == 100

    def test_max_progress_always_used(self):
        """Test that max progress is always used regardless of timestamp"""
        local = {
            "id": "test-001",
            "progress": 1000,
            "utf8_offset": 500,
            "last_read_at": "2025-12-01T00:00:00"  # Very old
        }
        icloud = {
            "id": "test-001",
            "progress": 50,
            "utf8_offset": 25,
            "last_read_at": "2025-12-10T00:00:00"  # Very new
        }

        merged = _merge_single_source(local, icloud)

        # Should use max progress from local even though iCloud is newer
        assert merged['progress'] == 1000
        assert merged['utf8_offset'] == 500

    def test_missing_timestamp_handled(self):
        """Test handling of missing timestamps"""
        local = {
            "id": "test-001",
            "progress": 100,
            "utf8_offset": 50,
            "last_read_at": ""  # Missing
        }
        icloud = {
            "id": "test-001",
            "progress": 200,
            "utf8_offset": 100,
            "last_read_at": "2025-12-10T15:00:00"
        }

        merged = _merge_single_source(local, icloud)

        # iCloud should be used as base (has valid timestamp)
        assert merged['progress'] == 200  # max(100, 200)


class TestParseTimestamp:
    """Tests for _parse_timestamp function"""

    def test_valid_iso_timestamp(self):
        """Test parsing valid ISO timestamp"""
        result = _parse_timestamp("2025-12-10T15:30:00")
        assert result == datetime(2025, 12, 10, 15, 30, 0)

    def test_empty_string_returns_epoch(self):
        """Test that empty string returns epoch"""
        result = _parse_timestamp("")
        assert result == datetime(1970, 1, 1)

    def test_none_returns_epoch(self):
        """Test that None returns epoch"""
        result = _parse_timestamp(None)
        assert result == datetime(1970, 1, 1)

    def test_invalid_format_returns_epoch(self):
        """Test that invalid format returns epoch"""
        result = _parse_timestamp("not-a-date")
        assert result == datetime(1970, 1, 1)

    def test_timestamp_with_microseconds(self):
        """Test parsing timestamp with microseconds"""
        result = _parse_timestamp("2025-12-10T15:30:00.123456")
        assert result.year == 2025
        assert result.month == 12
        assert result.microsecond == 123456
