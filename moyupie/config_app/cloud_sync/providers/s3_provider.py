"""
MoyuPie - S3/MinIO Sync Provider

v1.8.0: S3-compatible object storage sync support
Supports AWS S3, MinIO, and other S3-compatible services

Thread Safety: Uses internal lock for sync operations.
"""

import logging
import json
import os
import hashlib
import tempfile
from pathlib import Path
from threading import Lock
from typing import Optional, Dict, Any
from datetime import datetime
from urllib.parse import urlparse

try:
    import boto3
    from botocore.exceptions import ClientError, NoCredentialsError
    HAS_BOTO3 = True
except ImportError:
    HAS_BOTO3 = False
    boto3 = None
    ClientError = Exception
    NoCredentialsError = Exception

from ..base.sync_provider import SyncProvider, SyncStatus
from ..conflict_resolver import resolve_sources_conflict

logger = logging.getLogger(__name__)


class S3Config:
    """S3 connection configuration"""

    def __init__(
        self,
        endpoint_url: str,
        bucket_name: str,
        access_key: str,
        secret_key: str,
        region: str = 'us-east-1',
        prefix: str = 'moyupie/'
    ):
        self.endpoint_url = endpoint_url
        self.bucket_name = bucket_name
        self.access_key = access_key
        self.secret_key = secret_key
        self.region = region
        self.prefix = prefix.rstrip('/') + '/'

    def to_dict(self) -> Dict[str, str]:
        """Convert config to dictionary (excludes secrets)"""
        return {
            'endpoint_url': self.endpoint_url,
            'bucket_name': self.bucket_name,
            'region': self.region,
            'prefix': self.prefix
        }

    @classmethod
    def from_dict(cls, data: Dict[str, str]) -> 'S3Config':
        """Create config from dictionary"""
        return cls(
            endpoint_url=data.get('endpoint_url', ''),
            bucket_name=data.get('bucket_name', ''),
            access_key=data.get('access_key', ''),
            secret_key=data.get('secret_key', ''),
            region=data.get('region', 'us-east-1'),
            prefix=data.get('prefix', 'moyupie/')
        )


class S3Provider(SyncProvider):
    """
    S3-compatible object storage sync provider.

    Supports AWS S3, MinIO, DigitalOcean Spaces, Backblaze B2, etc.
    Uses polling-based sync (no real-time watching).
    """

    SOURCES_FILE = "sources.json"
    PROGRESS_FILE = "progress.dat"
    CONFIG_FILE = "config.txt"

    NUMERIC_PROGRESS_KEYS = frozenset({
        'offset', 'utf8_offset',
        'output_offset', 'output_utf8_offset',
        'last_read_bytes', 'last_read_chars'
    })

    # Version tracking file for incremental sync
    VERSION_FILE = ".sync_version.json"

    def __init__(self, local_config_dir: Path, config: Optional[S3Config] = None):
        """
        Initialize S3 provider.

        Args:
            local_config_dir: Local ~/.moyupie directory
            config: S3 connection configuration
        """
        super().__init__(local_config_dir)
        self._config = config
        self._client = None
        self._sync_count = 0
        self._conflict_count = 0
        self._last_sync_time: Optional[datetime] = None
        self._local_versions: Dict[str, str] = {}
        # BUG-01 FIX: Thread lock for sync operations
        self._sync_lock = Lock()

    @property
    def provider_name(self) -> str:
        return "S3/MinIO"

    @property
    def provider_id(self) -> str:
        return "s3"

    def configure(self, config: S3Config) -> None:
        """
        Configure S3 connection.

        Args:
            config: S3 connection configuration
        """
        self._config = config
        self._client = None
        self._set_status(SyncStatus.DISCONNECTED)

    def get_sync_dir(self) -> Optional[Path]:
        """
        S3 doesn't use local sync directory.
        Returns None as this is an API-based provider.
        """
        return None

    def is_available(self) -> bool:
        """Check if S3 is available"""
        if not HAS_BOTO3:
            return False
        return self._config is not None and self._config.endpoint_url != ''

    def connect(self) -> bool:
        """Establish connection to S3"""
        if not HAS_BOTO3:
            self._set_status(SyncStatus.ERROR, "boto3 library not installed")
            return False

        if not self._config:
            self._set_status(SyncStatus.UNAVAILABLE, "S3 not configured")
            return False

        # SEC-03 FIX: Validate endpoint URL
        parsed = urlparse(self._config.endpoint_url)
        if parsed.scheme not in ('https', 'http'):
            self._set_status(SyncStatus.ERROR, f"Invalid endpoint scheme: {parsed.scheme}")
            return False

        if parsed.scheme == 'http':
            logger.warning(f"Insecure HTTP endpoint: {parsed.netloc}")

        self._set_status(SyncStatus.CONNECTING)

        try:
            self._client = boto3.client(
                's3',
                endpoint_url=self._config.endpoint_url,
                aws_access_key_id=self._config.access_key,
                aws_secret_access_key=self._config.secret_key,
                region_name=self._config.region
            )

            # Verify connection by checking bucket existence
            self._client.head_bucket(Bucket=self._config.bucket_name)

            # SEC-03 FIX: Log only host, not full URL
            logger.info(f"Connected to S3: {parsed.netloc}")
            self._set_status(SyncStatus.CONNECTED)

            # Load local version tracking
            self._load_local_versions()

            return True

        except NoCredentialsError:
            self._set_status(SyncStatus.ERROR, "Invalid S3 credentials")
            return False
        except ClientError as e:
            error_code = e.response.get('Error', {}).get('Code', 'Unknown')
            self._set_status(SyncStatus.ERROR, f"S3 error: {error_code}")
            return False
        except Exception as e:
            self._set_status(SyncStatus.ERROR, f"S3 connection failed: {e}")
            return False

    def disconnect(self) -> None:
        """Disconnect from S3"""
        self._client = None
        self._set_status(SyncStatus.DISCONNECTED)

    def start_watching(self) -> bool:
        """
        S3 doesn't support real-time watching.
        Use poll_for_changes() instead.
        """
        logger.warning("S3 doesn't support real-time watching. Use poll_for_changes()")
        return True

    def stop_watching(self) -> None:
        """No-op for S3"""
        pass

    def poll_for_changes(self) -> bool:
        """
        Poll S3 for remote changes.

        Returns:
            bool: True if changes were detected and synced
        """
        if not self._client or self._status != SyncStatus.CONNECTED:
            return False

        changes_detected = False

        for filename in self.ALLOWED_SYNC_FILES:
            try:
                remote_version = self._get_remote_version(filename)
                local_version = self._local_versions.get(filename)

                if remote_version and remote_version != local_version:
                    logger.info(f"Remote change detected: {filename}")
                    if self.sync_from_cloud(filename):
                        changes_detected = True
                        if self._on_change_callback:
                            self._on_change_callback(filename)

            except Exception as e:
                logger.error(f"Error polling {filename}: {e}")

        return changes_detected

    def sync_to_cloud(self, filename: str) -> bool:
        """Sync local file to S3"""
        if not self._validate_filename(filename):
            return False

        if not self._client or self._status != SyncStatus.CONNECTED:
            logger.warning("S3 not connected")
            return False

        local_file = self.get_local_path(filename)

        if not local_file.exists():
            logger.warning(f"Local file not found: {local_file}")
            return False

        try:
            s3_key = self._config.prefix + filename

            # Calculate content hash for versioning
            content_hash = self._calculate_file_hash(local_file)

            # Upload file
            with open(local_file, 'rb') as f:
                self._client.put_object(
                    Bucket=self._config.bucket_name,
                    Key=s3_key,
                    Body=f,
                    Metadata={'content_hash': content_hash}
                )

            # Update local version tracking
            self._local_versions[filename] = content_hash
            self._save_local_versions()

            logger.info(f"Synced to S3: {filename}")
            self._last_sync_time = datetime.now()
            self._sync_count += 1
            return True

        except Exception as e:
            logger.error(f"Failed to sync to S3: {e}")
            return False

    def sync_from_cloud(self, filename: str, resolve_conflicts: bool = True) -> bool:
        """Sync S3 file to local with conflict resolution"""
        if not self._validate_filename(filename):
            return False

        if not self._client or self._status != SyncStatus.CONNECTED:
            logger.warning("S3 not connected")
            return False

        # BUG-01 FIX: Use lock for thread safety
        with self._sync_lock:
            local_file = self.get_local_path(filename)
            s3_key = self._config.prefix + filename

            try:
                # Check if remote file exists
                try:
                    response = self._client.get_object(
                        Bucket=self._config.bucket_name,
                        Key=s3_key
                    )
                except ClientError as e:
                    if e.response['Error']['Code'] == 'NoSuchKey':
                        logger.warning(f"S3 file not found: {s3_key}")
                        return False
                    raise

                remote_content = response['Body'].read()
                remote_hash = response.get('Metadata', {}).get('content_hash', '')

                if not local_file.exists():
                    # No local file, direct write
                    with open(local_file, 'wb') as f:
                        f.write(remote_content)
                        f.flush()
                        os.fsync(f.fileno())

                    self._local_versions[filename] = remote_hash
                    self._save_local_versions()

                    logger.info(f"Synced from S3 (new file): {filename}")
                    return True

                if not resolve_conflicts:
                    # Direct overwrite
                    with open(local_file, 'wb') as f:
                        f.write(remote_content)
                        f.flush()
                        os.fsync(f.fileno())

                    self._local_versions[filename] = remote_hash
                    self._save_local_versions()

                    logger.info(f"Synced from S3 (overwrite): {filename}")
                    return True

                # Conflict resolution
                if filename == self.SOURCES_FILE:
                    return self._merge_sources_json(local_file, remote_content)
                elif filename == self.PROGRESS_FILE:
                    return self._merge_progress_dat(local_file, remote_content)
                else:
                    # For other files, use remote version
                    with open(local_file, 'wb') as f:
                        f.write(remote_content)
                        f.flush()
                        os.fsync(f.fileno())

                    self._local_versions[filename] = remote_hash
                    self._save_local_versions()

                logger.info(f"Synced from S3: {filename}")
                return True

            except Exception as e:
                logger.error(f"Failed to sync from S3: {e}")
                return False

    def _merge_sources_json(self, local_file: Path, remote_content: bytes) -> bool:
        """Merge sources.json with remote content"""
        try:
            with open(local_file, 'r', encoding='utf-8') as f:
                local_data = json.load(f)

            remote_data = json.loads(remote_content.decode('utf-8'))

            merged_data, had_conflicts = resolve_sources_conflict(local_data, remote_data)

            if had_conflicts > 0:
                self._conflict_count += 1
                logger.warning(f"Resolved {had_conflicts} source conflicts")

            tmp_file = local_file.with_suffix('.tmp')
            with open(tmp_file, 'w', encoding='utf-8') as f:
                json.dump(merged_data, f, indent=2, ensure_ascii=False)
                f.flush()
                os.fsync(f.fileno())

            tmp_file.replace(local_file)

            # Update version tracking
            new_hash = self._calculate_file_hash(local_file)
            self._local_versions[self.SOURCES_FILE] = new_hash
            self._save_local_versions()

            logger.info(f"Merged sources.json from S3 ({had_conflicts} conflicts)")
            self._last_sync_time = datetime.now()
            return True

        except Exception as e:
            logger.error(f"Failed to merge sources.json: {e}")
            return False

    def _merge_progress_dat(self, local_file: Path, remote_content: bytes) -> bool:
        """Merge progress.dat with remote content"""
        try:
            local_progress = self._read_progress_file(local_file)
            remote_progress = self._parse_progress_content(remote_content.decode('utf-8'))

            merged = {}
            all_keys = set(local_progress.keys()) | set(remote_progress.keys())

            for key in all_keys:
                local_val = local_progress.get(key)
                remote_val = remote_progress.get(key)

                if local_val is None:
                    merged[key] = remote_val
                elif remote_val is None:
                    merged[key] = local_val
                else:
                    if key in self.NUMERIC_PROGRESS_KEYS:
                        try:
                            merged[key] = str(max(int(local_val), int(remote_val)))
                        except ValueError:
                            merged[key] = local_val
                    else:
                        merged[key] = local_val

            self._write_progress_file(local_file, merged)

            # Update version tracking
            new_hash = self._calculate_file_hash(local_file)
            self._local_versions[self.PROGRESS_FILE] = new_hash
            self._save_local_versions()

            logger.info("Merged progress.dat from S3")
            return True

        except Exception as e:
            logger.error(f"Failed to merge progress.dat: {e}")
            return False

    def _parse_progress_content(self, content: str) -> dict:
        """Parse progress.dat content string"""
        progress = {}
        for line in content.split('\n'):
            line = line.strip()
            if '=' in line:
                key, value = line.split('=', 1)
                progress[key] = value
        return progress

    def _read_progress_file(self, file_path: Path) -> dict:
        """Read progress.dat file"""
        progress = {}
        if not file_path.exists():
            return progress

        with open(file_path, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if '=' in line:
                    key, value = line.split('=', 1)
                    progress[key] = value
        return progress

    def _write_progress_file(self, file_path: Path, progress: dict):
        """Write progress.dat file with atomic write"""
        tmp_file = file_path.with_suffix('.tmp')

        with open(tmp_file, 'w', encoding='utf-8') as f:
            for key, value in progress.items():
                f.write(f"{key}={value}\n")
            f.flush()
            os.fsync(f.fileno())

        tmp_file.replace(file_path)

    def _get_remote_version(self, filename: str) -> Optional[str]:
        """Get remote file version (content hash)"""
        try:
            s3_key = self._config.prefix + filename
            response = self._client.head_object(
                Bucket=self._config.bucket_name,
                Key=s3_key
            )
            return response.get('Metadata', {}).get('content_hash', response.get('ETag', ''))
        except ClientError:
            return None

    def _calculate_file_hash(self, file_path: Path) -> str:
        """Calculate SHA-256 hash of file content"""
        sha256 = hashlib.sha256()
        with open(file_path, 'rb') as f:
            for chunk in iter(lambda: f.read(8192), b''):
                sha256.update(chunk)
        return sha256.hexdigest()

    def _load_local_versions(self):
        """Load local version tracking file"""
        version_file = self.local_dir / self.VERSION_FILE
        if version_file.exists():
            try:
                with open(version_file, 'r', encoding='utf-8') as f:
                    self._local_versions = json.load(f)
            except Exception:
                self._local_versions = {}
        else:
            self._local_versions = {}

    def _save_local_versions(self):
        """Save local version tracking file"""
        version_file = self.local_dir / self.VERSION_FILE
        try:
            with open(version_file, 'w', encoding='utf-8') as f:
                json.dump(self._local_versions, f, indent=2)
        except Exception as e:
            logger.error(f"Failed to save version file: {e}")

    def get_status_info(self) -> dict:
        """Get detailed S3 status information"""
        info = super().get_status_info()
        info.update({
            'sync_count': self._sync_count,
            'conflict_count': self._conflict_count,
            'last_sync': self._last_sync_time.isoformat() if self._last_sync_time else None,
            'watching': False,  # S3 doesn't support watching
            'boto3_available': HAS_BOTO3,
            'polling_required': True
        })

        if self._config:
            info.update(self._config.to_dict())

        return info


def create_s3_provider(
    local_config_dir: Path,
    config: Optional[S3Config] = None
) -> Optional[S3Provider]:
    """
    Create S3 provider.

    Args:
        local_config_dir: Local ~/.moyupie directory
        config: S3 connection configuration

    Returns:
        S3Provider instance (may not be connected if config missing)
    """
    if not HAS_BOTO3:
        logger.warning("boto3 not installed, S3 provider unavailable")
        return None

    return S3Provider(local_config_dir, config)
