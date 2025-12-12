"""
MoyuPie - Cloud Sync Settings Dialog

v1.8.0: Multi-cloud sync provider management
Supports iCloud, OneDrive, Google Drive, and S3/MinIO
"""

import logging
from pathlib import Path
from typing import Optional, Dict, Any

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout,
    QLabel, QLineEdit, QPushButton, QComboBox,
    QMessageBox, QGroupBox, QCheckBox, QTabWidget,
    QWidget, QApplication
)
from PySide6.QtCore import Qt, QThread, Signal

logger = logging.getLogger(__name__)


# ============================================================
# Async Connection Test Thread
# ============================================================

class ConnectionTestThread(QThread):
    """Background thread for testing cloud provider connections.

    Prevents UI blocking during connection tests.
    """

    # Signal: (success, message)
    finished = Signal(bool, str)

    def __init__(self, provider_id: str, config: Dict[str, Any], parent=None):
        super().__init__(parent)
        self.provider_id = provider_id
        self.config = config
        self._cancelled = False

    def run(self):
        """Execute connection test in background."""
        try:
            if self._cancelled:
                return

            if self.provider_id == "s3":
                success, message = self._test_s3_connection()
            else:
                success, message = self._test_filesystem_provider()

            if not self._cancelled:
                self.finished.emit(success, message)

        except Exception as e:
            if not self._cancelled:
                logger.error(f"Connection test error: {e}")
                self.finished.emit(False, str(e))

    def _test_s3_connection(self) -> tuple:
        """Test S3/MinIO connection."""
        try:
            from cloud_sync.providers.s3_provider import S3Provider, S3Config

            s3_config = S3Config(
                endpoint_url=self.config.get('endpoint_url', ''),
                bucket_name=self.config.get('bucket_name', ''),
                access_key=self.config.get('access_key', ''),
                secret_key=self.config.get('secret_key', ''),
                region=self.config.get('region', 'us-east-1'),
                prefix=self.config.get('prefix', 'moyupie/')
            )

            # Create temp provider for testing
            test_dir = Path.home() / '.moyupie'
            provider = S3Provider(test_dir, s3_config)

            if provider.connect():
                provider.disconnect()
                return True, "Connection successful!"
            else:
                status = provider.get_status_info()
                return False, status.get('error_message', 'Connection failed')

        except ImportError:
            return False, "boto3 library not installed. Run: pip install boto3"
        except Exception as e:
            return False, str(e)

    def _test_filesystem_provider(self) -> tuple:
        """Test filesystem-based provider (iCloud, OneDrive, Google Drive)."""
        try:
            if self.provider_id == "icloud":
                from cloud_sync.providers.icloud_provider import iCloudProvider
                test_dir = Path.home() / '.moyupie'
                provider = iCloudProvider(test_dir)
            elif self.provider_id == "onedrive":
                from cloud_sync.providers.onedrive_provider import OneDriveProvider
                test_dir = Path.home() / '.moyupie'
                custom_path = self.config.get('custom_path')
                provider = OneDriveProvider(
                    test_dir,
                    Path(custom_path) if custom_path else None
                )
            elif self.provider_id == "gdrive":
                from cloud_sync.providers.googledrive_provider import GoogleDriveProvider
                test_dir = Path.home() / '.moyupie'
                custom_path = self.config.get('custom_path')
                provider = GoogleDriveProvider(
                    test_dir,
                    Path(custom_path) if custom_path else None
                )
            else:
                return False, f"Unknown provider: {self.provider_id}"

            if provider.is_available():
                if provider.connect():
                    sync_dir = provider.get_sync_dir()
                    provider.disconnect()
                    return True, f"Connected! Sync directory: {sync_dir}"
                else:
                    status = provider.get_status_info()
                    return False, status.get('error_message', 'Connection failed')
            else:
                return False, f"{provider.provider_name} not available on this system"

        except ImportError as e:
            return False, f"Required library not installed: {e}"
        except Exception as e:
            return False, str(e)

    def cancel(self):
        """Request cancellation."""
        self._cancelled = True


class CloudSyncDialog(QDialog):
    """Dialog for configuring cloud sync providers.

    v1.8.0: Supports multiple cloud sync providers:
    - iCloud (macOS)
    - OneDrive (Windows/macOS)
    - Google Drive (Windows/macOS)
    - S3/MinIO (cross-platform)
    """

    PROVIDER_NAMES = {
        "none": "Disabled",
        "icloud": "iCloud Drive",
        "onedrive": "OneDrive",
        "gdrive": "Google Drive",
        "s3": "S3 / MinIO"
    }

    def __init__(self, parent=None):
        super().__init__(parent)
        self._test_thread: Optional[ConnectionTestThread] = None
        self._settings: Dict[str, Any] = {}
        self._init_ui()
        self._connect_signals()
        self._load_settings()

    def _init_ui(self):
        """Initialize dialog UI."""
        self.setWindowTitle("Cloud Sync Settings")
        self.setMinimumWidth(500)
        self.setMinimumHeight(400)
        self.setModal(True)

        layout = QVBoxLayout(self)
        layout.setSpacing(15)
        layout.setContentsMargins(20, 20, 20, 20)

        # Provider selection
        provider_group = QGroupBox("Sync Provider")
        provider_layout = QFormLayout(provider_group)

        self.provider_combo = QComboBox()
        for provider_id, name in self.PROVIDER_NAMES.items():
            self.provider_combo.addItem(name, provider_id)
        provider_layout.addRow("Provider:", self.provider_combo)

        # Auto-sync checkbox
        self.auto_sync_check = QCheckBox("Enable automatic sync")
        self.auto_sync_check.setToolTip(
            "Automatically sync changes when files are modified"
        )
        provider_layout.addRow("", self.auto_sync_check)

        layout.addWidget(provider_group)

        # Provider-specific settings (tabbed)
        self.settings_tabs = QTabWidget()
        self.settings_tabs.setVisible(False)  # Hidden until provider selected

        # iCloud settings tab
        self.icloud_tab = self._create_icloud_tab()
        self.settings_tabs.addTab(self.icloud_tab, "iCloud")

        # OneDrive settings tab
        self.onedrive_tab = self._create_onedrive_tab()
        self.settings_tabs.addTab(self.onedrive_tab, "OneDrive")

        # Google Drive settings tab
        self.gdrive_tab = self._create_gdrive_tab()
        self.settings_tabs.addTab(self.gdrive_tab, "Google Drive")

        # S3 settings tab
        self.s3_tab = self._create_s3_tab()
        self.settings_tabs.addTab(self.s3_tab, "S3 / MinIO")

        layout.addWidget(self.settings_tabs)

        # Status section
        status_group = QGroupBox("Status")
        status_layout = QVBoxLayout(status_group)

        self.status_label = QLabel("Not configured")
        self.status_label.setWordWrap(True)
        status_layout.addWidget(self.status_label)

        # Test connection button
        test_layout = QHBoxLayout()
        self.test_btn = QPushButton("Test Connection")
        self.test_btn.setEnabled(False)
        test_layout.addWidget(self.test_btn)
        test_layout.addStretch()
        status_layout.addLayout(test_layout)

        layout.addWidget(status_group)

        # Spacer
        layout.addStretch()

        # Buttons
        button_layout = QHBoxLayout()
        button_layout.addStretch()

        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.setMinimumWidth(80)
        button_layout.addWidget(self.cancel_btn)

        self.save_btn = QPushButton("Save")
        self.save_btn.setMinimumWidth(80)
        self.save_btn.setDefault(True)
        button_layout.addWidget(self.save_btn)

        layout.addLayout(button_layout)

    def _create_icloud_tab(self) -> QWidget:
        """Create iCloud settings tab."""
        tab = QWidget()
        layout = QVBoxLayout(tab)

        info_label = QLabel(
            "iCloud Drive automatically syncs files in:\n"
            "~/Library/Mobile Documents/com~apple~CloudDocs/MoyuPie/\n\n"
            "No additional configuration required."
        )
        info_label.setWordWrap(True)
        info_label.setStyleSheet("color: gray;")
        layout.addWidget(info_label)

        # Availability check
        self.icloud_status_label = QLabel("Checking availability...")
        layout.addWidget(self.icloud_status_label)

        layout.addStretch()
        return tab

    def _create_onedrive_tab(self) -> QWidget:
        """Create OneDrive settings tab."""
        tab = QWidget()
        layout = QFormLayout(tab)

        info_label = QLabel(
            "OneDrive sync directory is auto-detected.\n"
            "Files sync to: OneDrive/MoyuPie/"
        )
        info_label.setWordWrap(True)
        info_label.setStyleSheet("color: gray;")
        layout.addRow(info_label)

        # Custom path option
        self.onedrive_custom_check = QCheckBox("Use custom path")
        layout.addRow("", self.onedrive_custom_check)

        self.onedrive_path_edit = QLineEdit()
        self.onedrive_path_edit.setPlaceholderText("Auto-detected")
        self.onedrive_path_edit.setEnabled(False)
        layout.addRow("Path:", self.onedrive_path_edit)

        # Connect checkbox to enable/disable path edit
        self.onedrive_custom_check.toggled.connect(
            self.onedrive_path_edit.setEnabled
        )

        return tab

    def _create_gdrive_tab(self) -> QWidget:
        """Create Google Drive settings tab."""
        tab = QWidget()
        layout = QFormLayout(tab)

        info_label = QLabel(
            "Google Drive sync directory is auto-detected.\n"
            "Files sync to: Google Drive/MoyuPie/"
        )
        info_label.setWordWrap(True)
        info_label.setStyleSheet("color: gray;")
        layout.addRow(info_label)

        # Custom path option
        self.gdrive_custom_check = QCheckBox("Use custom path")
        layout.addRow("", self.gdrive_custom_check)

        self.gdrive_path_edit = QLineEdit()
        self.gdrive_path_edit.setPlaceholderText("Auto-detected")
        self.gdrive_path_edit.setEnabled(False)
        layout.addRow("Path:", self.gdrive_path_edit)

        # Connect checkbox to enable/disable path edit
        self.gdrive_custom_check.toggled.connect(
            self.gdrive_path_edit.setEnabled
        )

        return tab

    def _create_s3_tab(self) -> QWidget:
        """Create S3/MinIO settings tab."""
        tab = QWidget()
        layout = QFormLayout(tab)

        info_label = QLabel(
            "Configure S3-compatible object storage.\n"
            "Supports AWS S3, MinIO, DigitalOcean Spaces, Backblaze B2, etc."
        )
        info_label.setWordWrap(True)
        info_label.setStyleSheet("color: gray;")
        layout.addRow(info_label)

        # Endpoint URL
        self.s3_endpoint_edit = QLineEdit()
        self.s3_endpoint_edit.setPlaceholderText("https://s3.amazonaws.com")
        layout.addRow("Endpoint:", self.s3_endpoint_edit)

        # Bucket name
        self.s3_bucket_edit = QLineEdit()
        self.s3_bucket_edit.setPlaceholderText("my-bucket")
        layout.addRow("Bucket:", self.s3_bucket_edit)

        # Region
        self.s3_region_edit = QLineEdit()
        self.s3_region_edit.setPlaceholderText("us-east-1")
        self.s3_region_edit.setText("us-east-1")
        layout.addRow("Region:", self.s3_region_edit)

        # Prefix
        self.s3_prefix_edit = QLineEdit()
        self.s3_prefix_edit.setPlaceholderText("moyupie/")
        self.s3_prefix_edit.setText("moyupie/")
        layout.addRow("Prefix:", self.s3_prefix_edit)

        # Access key
        self.s3_access_key_edit = QLineEdit()
        self.s3_access_key_edit.setPlaceholderText("AKIAIOSFODNN7EXAMPLE")
        layout.addRow("Access Key:", self.s3_access_key_edit)

        # Secret key
        self.s3_secret_key_edit = QLineEdit()
        self.s3_secret_key_edit.setPlaceholderText("••••••••")
        self.s3_secret_key_edit.setEchoMode(QLineEdit.Password)
        layout.addRow("Secret Key:", self.s3_secret_key_edit)

        # boto3 availability check
        self.s3_boto3_label = QLabel("Checking boto3...")
        self.s3_boto3_label.setStyleSheet("font-size: 11px;")
        layout.addRow("", self.s3_boto3_label)

        return tab

    def _connect_signals(self):
        """Connect dialog signals."""
        self.provider_combo.currentIndexChanged.connect(self._on_provider_changed)
        self.test_btn.clicked.connect(self._on_test_clicked)
        self.cancel_btn.clicked.connect(self._on_cancel_clicked)
        self.save_btn.clicked.connect(self._on_save_clicked)

    def _on_provider_changed(self, index: int):
        """Handle provider selection change."""
        provider_id = self.provider_combo.currentData()

        # Show/hide settings tabs
        if provider_id == "none":
            self.settings_tabs.setVisible(False)
            self.test_btn.setEnabled(False)
            self.status_label.setText("Cloud sync disabled")
            self.status_label.setStyleSheet("color: gray;")
        else:
            self.settings_tabs.setVisible(True)
            self.test_btn.setEnabled(True)

            # Switch to appropriate tab
            tab_map = {
                "icloud": 0,
                "onedrive": 1,
                "gdrive": 2,
                "s3": 3
            }
            self.settings_tabs.setCurrentIndex(tab_map.get(provider_id, 0))

            self.status_label.setText(f"{self.PROVIDER_NAMES[provider_id]} selected")
            self.status_label.setStyleSheet("color: blue;")

            # Check provider availability
            self._check_provider_availability(provider_id)

    def _check_provider_availability(self, provider_id: str):
        """Check if selected provider is available."""
        if provider_id == "icloud":
            try:
                from cloud_sync.providers.icloud_provider import iCloudProvider
                test_dir = Path.home() / '.moyupie'
                provider = iCloudProvider(test_dir)
                if provider.is_available():
                    self.icloud_status_label.setText(
                        "✓ iCloud Drive is available"
                    )
                    self.icloud_status_label.setStyleSheet("color: green;")
                else:
                    self.icloud_status_label.setText(
                        "✗ iCloud Drive not found"
                    )
                    self.icloud_status_label.setStyleSheet("color: red;")
            except ImportError:
                self.icloud_status_label.setText("✗ watchdog library not installed")
                self.icloud_status_label.setStyleSheet("color: red;")

        elif provider_id == "s3":
            try:
                import boto3
                self.s3_boto3_label.setText("✓ boto3 is installed")
                self.s3_boto3_label.setStyleSheet("color: green; font-size: 11px;")
            except ImportError:
                self.s3_boto3_label.setText(
                    "✗ boto3 not installed. Run: pip install boto3"
                )
                self.s3_boto3_label.setStyleSheet("color: red; font-size: 11px;")

    def _on_test_clicked(self):
        """Handle test connection button click."""
        provider_id = self.provider_combo.currentData()
        if provider_id == "none":
            return

        # Cancel existing test if running
        if self._test_thread and self._test_thread.isRunning():
            self._test_thread.cancel()
            self._test_thread.wait(2000)

        # Gather config based on provider
        config = self._gather_provider_config(provider_id)

        # Update UI
        self.test_btn.setEnabled(False)
        self.test_btn.setText("Testing...")
        self.status_label.setText("Testing connection...")
        self.status_label.setStyleSheet("color: blue;")

        # Start test thread
        self._test_thread = ConnectionTestThread(provider_id, config, self)
        self._test_thread.finished.connect(self._on_test_finished)
        self._test_thread.start()

    def _on_test_finished(self, success: bool, message: str):
        """Handle test completion."""
        self.test_btn.setEnabled(True)
        self.test_btn.setText("Test Connection")

        if self._test_thread:
            self._test_thread.deleteLater()
            self._test_thread = None

        if success:
            self.status_label.setText(f"✓ {message}")
            self.status_label.setStyleSheet("color: green;")
        else:
            self.status_label.setText(f"✗ {message}")
            self.status_label.setStyleSheet("color: red;")

    def _gather_provider_config(self, provider_id: str) -> Dict[str, Any]:
        """Gather configuration for the selected provider."""
        config = {}

        if provider_id == "onedrive":
            if self.onedrive_custom_check.isChecked():
                config['custom_path'] = self.onedrive_path_edit.text().strip()

        elif provider_id == "gdrive":
            if self.gdrive_custom_check.isChecked():
                config['custom_path'] = self.gdrive_path_edit.text().strip()

        elif provider_id == "s3":
            config['endpoint_url'] = self.s3_endpoint_edit.text().strip()
            config['bucket_name'] = self.s3_bucket_edit.text().strip()
            config['region'] = self.s3_region_edit.text().strip() or 'us-east-1'
            config['prefix'] = self.s3_prefix_edit.text().strip() or 'moyupie/'
            config['access_key'] = self.s3_access_key_edit.text().strip()
            config['secret_key'] = self.s3_secret_key_edit.text()

        return config

    def _on_cancel_clicked(self):
        """Handle cancel button click."""
        if self._test_thread and self._test_thread.isRunning():
            self._test_thread.cancel()
            self._test_thread.wait(2000)

        self.reject()

    def _on_save_clicked(self):
        """Handle save button click."""
        provider_id = self.provider_combo.currentData()

        # Validate S3 config if selected
        if provider_id == "s3":
            if not self.s3_endpoint_edit.text().strip():
                QMessageBox.warning(self, "Validation Error", "S3 endpoint is required")
                return
            if not self.s3_bucket_edit.text().strip():
                QMessageBox.warning(self, "Validation Error", "S3 bucket name is required")
                return
            if not self.s3_access_key_edit.text().strip():
                QMessageBox.warning(self, "Validation Error", "S3 access key is required")
                return
            if not self.s3_secret_key_edit.text():
                QMessageBox.warning(self, "Validation Error", "S3 secret key is required")
                return

        # Save settings
        self._settings = {
            'provider': provider_id,
            'auto_sync': self.auto_sync_check.isChecked(),
            'config': self._gather_provider_config(provider_id)
        }

        self._save_settings()
        self.accept()

    def _load_settings(self):
        """Load saved cloud sync settings."""
        settings_file = Path.home() / '.moyupie' / 'cloud_sync_settings.json'

        if settings_file.exists():
            try:
                import json
                with open(settings_file, 'r', encoding='utf-8') as f:
                    self._settings = json.load(f)

                # Apply loaded settings to UI
                provider = self._settings.get('provider', 'none')
                index = self.provider_combo.findData(provider)
                if index >= 0:
                    self.provider_combo.setCurrentIndex(index)

                self.auto_sync_check.setChecked(
                    self._settings.get('auto_sync', False)
                )

                config = self._settings.get('config', {})

                # OneDrive
                if config.get('custom_path') and provider == 'onedrive':
                    self.onedrive_custom_check.setChecked(True)
                    self.onedrive_path_edit.setText(config['custom_path'])

                # Google Drive
                if config.get('custom_path') and provider == 'gdrive':
                    self.gdrive_custom_check.setChecked(True)
                    self.gdrive_path_edit.setText(config['custom_path'])

                # S3
                if provider == 's3':
                    self.s3_endpoint_edit.setText(config.get('endpoint_url', ''))
                    self.s3_bucket_edit.setText(config.get('bucket_name', ''))
                    self.s3_region_edit.setText(config.get('region', 'us-east-1'))
                    self.s3_prefix_edit.setText(config.get('prefix', 'moyupie/'))
                    self.s3_access_key_edit.setText(config.get('access_key', ''))
                    # Note: We don't load secret key for security

                logger.info(f"Loaded cloud sync settings: provider={provider}")

            except Exception as e:
                logger.error(f"Failed to load cloud sync settings: {e}")

    def _save_settings(self):
        """Save cloud sync settings."""
        settings_dir = Path.home() / '.moyupie'
        settings_dir.mkdir(parents=True, exist_ok=True)

        settings_file = settings_dir / 'cloud_sync_settings.json'

        try:
            import json

            # SEC-01 FIX: Create a copy excluding sensitive data
            save_data = {
                'provider': self._settings.get('provider', 'none'),
                'auto_sync': self._settings.get('auto_sync', False),
                'config': {}
            }

            # Copy config but exclude secrets for S3
            config = self._settings.get('config', {})
            if self._settings.get('provider') == 's3':
                # Only save non-sensitive S3 config
                save_data['config'] = {
                    k: v for k, v in config.items()
                    if k not in ['secret_key', 'access_key']
                }
                # Note: Credentials should be stored securely (keyring) in future versions
            else:
                save_data['config'] = config

            with open(settings_file, 'w', encoding='utf-8') as f:
                json.dump(save_data, f, indent=2)

            logger.info(f"Saved cloud sync settings: provider={self._settings.get('provider')}")

        except Exception as e:
            logger.error(f"Failed to save cloud sync settings: {e}")
            QMessageBox.warning(
                self,
                "Save Failed",
                f"Failed to save settings: {e}"
            )

    def get_settings(self) -> Dict[str, Any]:
        """Get the current settings."""
        return self._settings
