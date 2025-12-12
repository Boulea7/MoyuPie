"""
MoyuPie - Test Configuration and Fixtures
Pytest configuration for MoyuPie test suite

v1.7.0: Initial test infrastructure
"""

import pytest
import tempfile
import shutil
import json
from pathlib import Path
from datetime import datetime
from typing import Dict, List
import sys

# Add moyupie to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "moyupie"))


@pytest.fixture
def temp_dir():
    """Create a temporary directory for tests"""
    tmp = tempfile.mkdtemp(prefix="moyupie_test_")
    yield Path(tmp)
    # Cleanup
    shutil.rmtree(tmp, ignore_errors=True)


@pytest.fixture
def mock_config_dir(temp_dir, monkeypatch):
    """Mock the config directory to use temp directory"""
    config_dir = temp_dir / ".moyupie"
    config_dir.mkdir(parents=True, exist_ok=True)

    # Monkeypatch the get_config_dir function
    def mock_get_config_dir():
        return config_dir

    monkeypatch.setattr(
        "moyupie.config_app.core.config_manager.get_config_dir",
        mock_get_config_dir
    )

    return config_dir


@pytest.fixture
def mock_rime_dir(temp_dir, monkeypatch):
    """Mock the RIME user directory"""
    rime_dir = temp_dir / "Rime"
    rime_dir.mkdir(parents=True, exist_ok=True)

    def mock_get_rime_user_dir():
        return rime_dir

    monkeypatch.setattr(
        "moyupie.config_app.core.dropbox_handler.get_rime_user_dir",
        mock_get_rime_user_dir
    )

    return rime_dir


@pytest.fixture
def sample_sources_data() -> Dict:
    """Sample sources.json data for testing"""
    return {
        "version": "1.4.0",
        "sources": [
            {
                "id": "source-001",
                "type": "txt",
                "name": "Novel A",
                "path": "moyupie_books/novel_a.txt",
                "progress": 1000,
                "utf8_offset": 500,
                "created_at": "2025-12-01T10:00:00",
                "last_read_at": "2025-12-10T15:30:00"
            },
            {
                "id": "source-002",
                "type": "rss",
                "name": "Tech News",
                "path": "https://example.com/feed.xml",
                "progress": 2000,
                "utf8_offset": 1000,
                "created_at": "2025-12-02T10:00:00",
                "last_read_at": "2025-12-09T12:00:00"
            }
        ],
        "active_source_id": "source-001"
    }


@pytest.fixture
def sample_local_sources() -> Dict:
    """Local sources.json for conflict testing"""
    return {
        "version": "1.4.0",
        "sources": [
            {
                "id": "source-001",
                "type": "txt",
                "name": "Novel A",
                "path": "moyupie_books/novel_a.txt",
                "progress": 1500,  # Higher progress
                "utf8_offset": 700,
                "created_at": "2025-12-01T10:00:00",
                "last_read_at": "2025-12-10T15:30:00"  # Newer timestamp
            },
            {
                "id": "source-003",
                "type": "txt",
                "name": "Novel C",
                "path": "moyupie_books/novel_c.txt",
                "progress": 500,
                "utf8_offset": 250,
                "created_at": "2025-12-05T10:00:00",
                "last_read_at": "2025-12-05T10:00:00"
            }
        ],
        "active_source_id": "source-001"
    }


@pytest.fixture
def sample_icloud_sources() -> Dict:
    """iCloud sources.json for conflict testing"""
    return {
        "version": "1.4.0",
        "sources": [
            {
                "id": "source-001",
                "type": "txt",
                "name": "Novel A Updated",  # Different name
                "path": "moyupie_books/novel_a.txt",
                "progress": 1200,  # Lower progress
                "utf8_offset": 600,
                "created_at": "2025-12-01T10:00:00",
                "last_read_at": "2025-12-09T10:00:00"  # Older timestamp
            },
            {
                "id": "source-002",
                "type": "rss",
                "name": "Tech News",
                "path": "https://example.com/feed.xml",
                "progress": 2500,  # Higher progress on iCloud
                "utf8_offset": 1200,
                "created_at": "2025-12-02T10:00:00",
                "last_read_at": "2025-12-11T08:00:00"  # Newer timestamp
            }
        ],
        "active_source_id": "source-002"
    }


@pytest.fixture
def sample_progress_data() -> Dict[str, str]:
    """Sample progress.dat data"""
    return {
        "offset": "5000",
        "utf8_offset": "2500",
        "output_offset": "3000",
        "output_utf8_offset": "1500",
        "last_read_bytes": "100",
        "last_read_chars": "50",
        "last_update": "2025-12-10T15:30:00"
    }


@pytest.fixture
def create_sources_json(temp_dir):
    """Factory fixture to create sources.json file"""
    def _create(data: Dict, filename: str = "sources.json") -> Path:
        file_path = temp_dir / filename
        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        return file_path
    return _create


@pytest.fixture
def create_progress_dat(temp_dir):
    """Factory fixture to create progress.dat file"""
    def _create(data: Dict[str, str], filename: str = "progress.dat") -> Path:
        file_path = temp_dir / filename
        with open(file_path, 'w', encoding='utf-8') as f:
            for key, value in data.items():
                f.write(f"{key}={value}\n")
        return file_path
    return _create


@pytest.fixture
def create_config_txt(temp_dir):
    """Factory fixture to create config.txt file"""
    def _create(lines: List[str], filename: str = "config.txt") -> Path:
        file_path = temp_dir / filename
        with open(file_path, 'w', encoding='utf-8') as f:
            for line in lines:
                f.write(line if line.endswith('\n') else line + '\n')
        return file_path
    return _create


# Marker for integration tests
def pytest_configure(config):
    config.addinivalue_line(
        "markers", "integration: mark test as integration test"
    )
    config.addinivalue_line(
        "markers", "slow: mark test as slow running"
    )
