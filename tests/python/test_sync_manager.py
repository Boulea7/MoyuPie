"""
MoyuPie - Sync Manager Tests
Tests for cloud sync manager functionality

v1.7.0: Initial test suite
"""

import pytest
import json
import os
from pathlib import Path
from unittest.mock import MagicMock, patch

# Import module under test
import sys
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "moyupie" / "config_app"))

from cloud_sync.sync_manager import SyncManager


class TestSyncManager:
    """Tests for SyncManager class"""

    @pytest.fixture
    def sync_manager(self, temp_dir):
        """Create a SyncManager instance with temp directories"""
        local_dir = temp_dir / "local"
        icloud_dir = temp_dir / "icloud"
        local_dir.mkdir(parents=True)
        icloud_dir.mkdir(parents=True)

        return SyncManager(local_dir, icloud_dir)

    def test_init(self, sync_manager, temp_dir):
        """Test SyncManager initialization"""
        assert sync_manager.local_dir == temp_dir / "local"
        assert sync_manager.icloud_dir == temp_dir / "icloud"
        assert sync_manager.sync_count == 0
        assert sync_manager.conflict_count == 0

    def test_get_local_path(self, sync_manager, temp_dir):
        """Test getting local file path"""
        path = sync_manager.get_local_path("sources.json")
        assert path == temp_dir / "local" / "sources.json"

    def test_get_icloud_path(self, sync_manager, temp_dir):
        """Test getting iCloud file path"""
        path = sync_manager.get_icloud_path("sources.json")
        assert path == temp_dir / "icloud" / "sources.json"

    def test_sync_to_cloud_success(self, sync_manager, sample_sources_data):
        """Test successful sync to cloud"""
        # Create local file
        local_file = sync_manager.get_local_path("sources.json")
        with open(local_file, 'w', encoding='utf-8') as f:
            json.dump(sample_sources_data, f)

        # Sync to cloud
        result = sync_manager.sync_to_cloud("sources.json")

        assert result is True
        assert sync_manager.sync_count == 1

        # Verify iCloud file exists and has same content
        icloud_file = sync_manager.get_icloud_path("sources.json")
        assert icloud_file.exists()

        with open(icloud_file, 'r', encoding='utf-8') as f:
            icloud_data = json.load(f)

        assert icloud_data == sample_sources_data

    def test_sync_to_cloud_missing_local(self, sync_manager):
        """Test sync to cloud when local file doesn't exist"""
        result = sync_manager.sync_to_cloud("nonexistent.json")
        assert result is False
        assert sync_manager.sync_count == 0

    def test_sync_from_cloud_new_file(self, sync_manager, sample_sources_data):
        """Test syncing new file from cloud (no local file)"""
        # Create iCloud file
        icloud_file = sync_manager.get_icloud_path("sources.json")
        with open(icloud_file, 'w', encoding='utf-8') as f:
            json.dump(sample_sources_data, f)

        # Sync from cloud
        result = sync_manager.sync_from_cloud("sources.json")

        assert result is True

        # Verify local file exists
        local_file = sync_manager.get_local_path("sources.json")
        assert local_file.exists()

    def test_sync_from_cloud_missing_icloud(self, sync_manager):
        """Test sync from cloud when iCloud file doesn't exist"""
        result = sync_manager.sync_from_cloud("nonexistent.json")
        assert result is False

    def test_sync_from_cloud_with_conflict_resolution(
        self, sync_manager, sample_local_sources, sample_icloud_sources
    ):
        """Test sync from cloud with conflict resolution enabled"""
        # Create local file
        local_file = sync_manager.get_local_path("sources.json")
        with open(local_file, 'w', encoding='utf-8') as f:
            json.dump(sample_local_sources, f)

        # Create iCloud file
        icloud_file = sync_manager.get_icloud_path("sources.json")
        with open(icloud_file, 'w', encoding='utf-8') as f:
            json.dump(sample_icloud_sources, f)

        # Sync from cloud with conflict resolution
        result = sync_manager.sync_from_cloud("sources.json", resolve_conflicts=True)

        assert result is True
        assert sync_manager.conflict_count >= 0  # May have conflicts

        # Verify merged result
        with open(local_file, 'r', encoding='utf-8') as f:
            merged_data = json.load(f)

        # Should have sources from both
        source_ids = {s['id'] for s in merged_data['sources']}
        assert 'source-001' in source_ids  # In both
        assert 'source-002' in source_ids  # Only in iCloud
        assert 'source-003' in source_ids  # Only in local

    def test_sync_from_cloud_without_conflict_resolution(
        self, sync_manager, sample_local_sources, sample_icloud_sources
    ):
        """Test sync from cloud with conflict resolution disabled (overwrite)"""
        # Create local file
        local_file = sync_manager.get_local_path("sources.json")
        with open(local_file, 'w', encoding='utf-8') as f:
            json.dump(sample_local_sources, f)

        # Create iCloud file
        icloud_file = sync_manager.get_icloud_path("sources.json")
        with open(icloud_file, 'w', encoding='utf-8') as f:
            json.dump(sample_icloud_sources, f)

        # Sync from cloud without conflict resolution
        result = sync_manager.sync_from_cloud("sources.json", resolve_conflicts=False)

        assert result is True

        # Local should be exact copy of iCloud
        with open(local_file, 'r', encoding='utf-8') as f:
            local_data = json.load(f)

        assert local_data == sample_icloud_sources

    def test_get_sync_status(self, sync_manager):
        """Test getting sync status"""
        status = sync_manager.get_sync_status()

        assert 'last_sync' in status
        assert 'sync_count' in status
        assert 'conflict_count' in status
        assert 'icloud_available' in status

        assert status['sync_count'] == 0
        assert status['conflict_count'] == 0
        assert status['icloud_available'] is True


class TestProgressMerge:
    """Tests for progress.dat merge functionality"""

    @pytest.fixture
    def sync_manager(self, temp_dir):
        """Create a SyncManager instance"""
        local_dir = temp_dir / "local"
        icloud_dir = temp_dir / "icloud"
        local_dir.mkdir(parents=True)
        icloud_dir.mkdir(parents=True)
        return SyncManager(local_dir, icloud_dir)

    def test_merge_progress_max_values(
        self, sync_manager, create_progress_dat, temp_dir
    ):
        """Test that progress merge uses max values"""
        # Create local progress with lower values
        local_progress = {
            "offset": "1000",
            "utf8_offset": "500",
            "output_offset": "800",
            "output_utf8_offset": "400"
        }

        # Create iCloud progress with higher values
        icloud_progress = {
            "offset": "2000",
            "utf8_offset": "1000",
            "output_offset": "1500",
            "output_utf8_offset": "750"
        }

        # Write files
        local_file = sync_manager.get_local_path("progress.dat")
        icloud_file = sync_manager.get_icloud_path("progress.dat")

        with open(local_file, 'w') as f:
            for k, v in local_progress.items():
                f.write(f"{k}={v}\n")

        with open(icloud_file, 'w') as f:
            for k, v in icloud_progress.items():
                f.write(f"{k}={v}\n")

        # Sync from cloud
        result = sync_manager.sync_from_cloud("progress.dat", resolve_conflicts=True)
        assert result is True

        # Read merged result
        merged = {}
        with open(local_file, 'r') as f:
            for line in f:
                if '=' in line:
                    k, v = line.strip().split('=', 1)
                    merged[k] = v

        # Should have max values
        assert merged['offset'] == "2000"
        assert merged['utf8_offset'] == "1000"
        assert merged['output_offset'] == "1500"
        assert merged['output_utf8_offset'] == "750"


class TestAtomicOperations:
    """Tests for atomic file operations"""

    @pytest.fixture
    def sync_manager(self, temp_dir):
        """Create a SyncManager instance"""
        local_dir = temp_dir / "local"
        icloud_dir = temp_dir / "icloud"
        local_dir.mkdir(parents=True)
        icloud_dir.mkdir(parents=True)
        return SyncManager(local_dir, icloud_dir)

    def test_sync_creates_icloud_dir(self, sync_manager, sample_sources_data):
        """Test that sync creates iCloud directory if needed"""
        # Remove iCloud directory
        import shutil
        shutil.rmtree(sync_manager.icloud_dir)

        # Create local file
        local_file = sync_manager.get_local_path("sources.json")
        with open(local_file, 'w', encoding='utf-8') as f:
            json.dump(sample_sources_data, f)

        # Sync should recreate directory
        result = sync_manager.sync_to_cloud("sources.json")

        assert result is True
        assert sync_manager.icloud_dir.exists()

    def test_atomic_write_no_partial_files(self, sync_manager, sample_sources_data):
        """Test that no .tmp files are left after sync"""
        # Create local file
        local_file = sync_manager.get_local_path("sources.json")
        with open(local_file, 'w', encoding='utf-8') as f:
            json.dump(sample_sources_data, f)

        # Sync to cloud
        sync_manager.sync_to_cloud("sources.json")

        # Check no .tmp files in iCloud dir
        tmp_files = list(sync_manager.icloud_dir.glob("*.tmp"))
        assert len(tmp_files) == 0
