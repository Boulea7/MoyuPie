"""
MoyuPie - Configuration Tool
GUI application for configuring MoyuPie RIME extension

v1.5.0: Multi-source management with F105-GUI
v1.6.0: Added webpage sources (F203) and dark mode support
v1.8.0: Cloud sync settings with multi-provider support
v1.9.0: Rhythm simulation settings (F207)
"""

import sys
import logging
from pathlib import Path

from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout,
    QHBoxLayout, QLabel, QDoubleSpinBox, QPushButton,
    QFormLayout, QMessageBox, QGroupBox, QProgressBar,
    QCheckBox, QSpinBox  # v1.9.0: For rhythm settings
)
from PySide6.QtCore import Qt

from core.config_manager import (
    read_config, save_config, get_effective_offset,
    calculate_percentage, calculate_offset, get_config_path,
    clear_progress, get_active_source, migrate_legacy_config,
    cleanup_temp_files,  # v1.7.0: TECH-DEBT-002
    read_rhythm_config, write_rhythm_config  # v1.9.0: F207 rhythm simulation
)
from core.dropbox_handler import get_dropbox_info

from widgets.source_list import SourceListWidget

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='[%(levelname)s] %(message)s'
)
logger = logging.getLogger(__name__)


class MoyuPieConfigApp(QMainWindow):
    """Main configuration window for MoyuPie

    v1.5.0: Redesigned with multi-source management support (F105-GUI)
    v1.6.0: Added dark mode support with theme switcher

    Layout:
    - Menu Bar: Theme switcher (View -> Theme)
    - Content Sources: SourceListWidget for managing multiple sources
    - Settings: Speed and progress controls for active source
    - Info: Configuration paths and RIME directory
    """

    def __init__(self):
        super().__init__()
        self.setWindowTitle("MoyuPie Configuration")
        self.setMinimumWidth(550)
        self.setMinimumHeight(500)

        # Current state
        self.current_offset = 0
        self.current_file = ""

        # Migrate legacy config if needed
        migrate_legacy_config()

        # v1.6.0: Initialize menu bar (must be before init_ui for proper theme application)
        self.init_menu_bar()

        # Initialize UI
        self.init_ui()

        # Load existing configuration
        self.load_config()

    def init_ui(self):
        """Initialize the user interface"""
        central_widget = QWidget()
        self.setCentralWidget(central_widget)

        layout = QVBoxLayout(central_widget)
        layout.setSpacing(15)
        layout.setContentsMargins(20, 20, 20, 20)

        # Content Sources Widget (F105-GUI)
        self.source_widget = SourceListWidget()
        self.source_widget.source_switched.connect(self._on_source_switched)
        self.source_widget.source_added.connect(self._on_source_changed)
        self.source_widget.source_removed.connect(self._on_source_changed)
        self.source_widget.source_updated.connect(self._on_source_changed)
        layout.addWidget(self.source_widget)

        # Settings group
        settings_group = QGroupBox("Active Source Settings")
        form_layout = QFormLayout(settings_group)
        form_layout.setSpacing(10)

        # Speed setting
        self.speed_spinbox = QDoubleSpinBox()
        self.speed_spinbox.setMinimum(0.5)
        self.speed_spinbox.setMaximum(10.0)
        self.speed_spinbox.setValue(1.0)
        self.speed_spinbox.setSingleStep(0.5)
        self.speed_spinbox.setDecimals(1)
        self.speed_spinbox.setSuffix("x")
        self.speed_spinbox.setToolTip("Reading speed multiplier")
        form_layout.addRow("Speed:", self.speed_spinbox)

        # Progress percentage
        progress_layout = QHBoxLayout()
        self.percentage_spinbox = QDoubleSpinBox()
        self.percentage_spinbox.setMinimum(0.0)
        self.percentage_spinbox.setMaximum(100.0)
        self.percentage_spinbox.setValue(0.0)
        self.percentage_spinbox.setDecimals(2)
        self.percentage_spinbox.setSuffix("%")
        self.percentage_spinbox.setSingleStep(0.1)
        self.percentage_spinbox.setToolTip("Current reading progress")

        reset_button = QPushButton("Reset")
        reset_button.setMaximumWidth(60)
        reset_button.setToolTip("Reset progress to 0%")
        reset_button.clicked.connect(self.reset_progress)

        progress_layout.addWidget(self.percentage_spinbox)
        progress_layout.addWidget(reset_button)
        form_layout.addRow("Progress:", progress_layout)

        # v1.9.0: Rhythm simulation settings (F207)
        rhythm_layout = QHBoxLayout()
        self.rhythm_checkbox = QCheckBox("Enable")
        self.rhythm_checkbox.setToolTip("Simulate typing rhythm by delaying content updates")
        self.rhythm_checkbox.toggled.connect(self._on_rhythm_toggled)

        self.rhythm_spinbox = QSpinBox()
        self.rhythm_spinbox.setMinimum(1)
        self.rhythm_spinbox.setMaximum(5)
        self.rhythm_spinbox.setValue(2)
        self.rhythm_spinbox.setSuffix(" inputs")
        self.rhythm_spinbox.setToolTip("Number of inputs to skip before updating content")
        self.rhythm_spinbox.setEnabled(False)

        rhythm_layout.addWidget(self.rhythm_checkbox)
        rhythm_layout.addWidget(self.rhythm_spinbox)
        rhythm_layout.addStretch()
        form_layout.addRow("Rhythm:", rhythm_layout)

        layout.addWidget(settings_group)

        # Progress bar
        self.progress_bar = QProgressBar()
        self.progress_bar.setMinimum(0)
        self.progress_bar.setMaximum(100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(True)
        layout.addWidget(self.progress_bar)

        # Action buttons
        button_layout = QHBoxLayout()
        button_layout.addStretch()

        save_button = QPushButton("Save Configuration")
        save_button.setMinimumWidth(150)
        save_button.setToolTip("Save speed and progress settings")
        save_button.clicked.connect(self.save_config)
        button_layout.addWidget(save_button)

        layout.addLayout(button_layout)

        # Spacer
        layout.addStretch()

        # Info section
        info_layout = QVBoxLayout()

        self.config_info_label = QLabel(f"Config: {get_config_path()}")
        self.config_info_label.setStyleSheet("color: gray; font-size: 10px;")
        info_layout.addWidget(self.config_info_label)

        dropbox_info = get_dropbox_info()
        rime_dir = dropbox_info.get('rime_dir', 'Not found')
        self.rime_info_label = QLabel(f"RIME: {rime_dir}")
        self.rime_info_label.setStyleSheet("color: gray; font-size: 10px;")
        info_layout.addWidget(self.rime_info_label)

        # Version info
        version_label = QLabel("MoyuPie v1.9.0")
        version_label.setStyleSheet("color: gray; font-size: 10px;")
        info_layout.addWidget(version_label)

        layout.addLayout(info_layout)

    def init_menu_bar(self):
        """Initialize menu bar with theme switcher (v1.6.0) and cloud sync (v1.8.0)"""
        menubar = self.menuBar()

        # View menu
        view_menu = menubar.addMenu("View")

        # Theme submenu
        theme_menu = view_menu.addMenu("Theme")

        from core.theme_manager import get_effective_theme, load_theme_settings

        # Get current theme state
        settings = load_theme_settings()
        current_theme = settings.current_theme
        effective_theme = get_effective_theme()

        # Light theme action
        light_action = theme_menu.addAction("Light")
        light_action.setCheckable(True)
        light_action.setChecked(current_theme == "light")
        light_action.triggered.connect(lambda: self.switch_theme("light"))

        # Dark theme action
        dark_action = theme_menu.addAction("Dark")
        dark_action.setCheckable(True)
        dark_action.setChecked(current_theme == "dark")
        dark_action.triggered.connect(lambda: self.switch_theme("dark"))

        # Separator
        theme_menu.addSeparator()

        # System theme action
        system_action = theme_menu.addAction("Follow System")
        system_action.setCheckable(True)
        system_action.setChecked(current_theme == "system")
        system_action.triggered.connect(lambda: self.switch_theme("system"))

        # Store actions for future updates
        self.theme_actions = {
            "light": light_action,
            "dark": dark_action,
            "system": system_action
        }

        # v1.8.0: Tools menu
        tools_menu = menubar.addMenu("Tools")

        # Cloud Sync action
        cloud_sync_action = tools_menu.addAction("Cloud Sync Settings...")
        cloud_sync_action.setToolTip("Configure cloud sync providers")
        cloud_sync_action.triggered.connect(self.show_cloud_sync_dialog)

        logger.info(f"Menu bar initialized, current theme: {current_theme} (effective: {effective_theme})")

    def switch_theme(self, theme: str):
        """Switch application theme (v1.6.0)

        Args:
            theme: "light" | "dark" | "system"
        """
        from core.theme_manager import (
            ThemeSettings, save_theme_settings,
            get_effective_theme, apply_theme
        )

        # Save preference
        settings = ThemeSettings(
            current_theme=theme,
            follow_system=(theme == "system")
        )
        save_theme_settings(settings)

        # Apply theme
        effective_theme = get_effective_theme()
        apply_theme(QApplication.instance(), effective_theme)

        # Update menu checkmarks
        for key, action in self.theme_actions.items():
            action.setChecked(key == theme)

        logger.info(f"Theme switched to: {theme} (effective: {effective_theme})")

    def show_cloud_sync_dialog(self):
        """Show cloud sync settings dialog (v1.8.0)"""
        from dialogs.cloud_sync_dialog import CloudSyncDialog

        dialog = CloudSyncDialog(self)
        if dialog.exec():
            settings = dialog.get_settings()
            provider = settings.get('provider', 'none')

            if provider != 'none':
                QMessageBox.information(
                    self,
                    "Cloud Sync Configured",
                    f"Cloud sync configured with {dialog.PROVIDER_NAMES.get(provider, provider)}.\n\n"
                    "Sync will be active when the app starts."
                )
                logger.info(f"Cloud sync configured: {provider}")
            else:
                logger.info("Cloud sync disabled")

    def _on_source_switched(self, source_id: str):
        """Handle source switch event"""
        # Reload configuration for the new active source
        self.load_config()

    def _on_source_changed(self, *args):
        """Handle source added/removed/updated event"""
        # Reload configuration
        self.load_config()

    def _on_rhythm_toggled(self, checked: bool):
        """Handle rhythm checkbox toggle (v1.9.0, F207)"""
        self.rhythm_spinbox.setEnabled(checked)

    def load_config(self):
        """Load existing configuration for active source"""
        # Try to get active source first
        active_source = get_active_source()

        if active_source:
            self.current_file = active_source.path

            # M3 FIX: Always load speed from config.txt (global setting)
            config = read_config()
            if config:
                self.speed_spinbox.setValue(config.speed)

            # Calculate percentage from source progress
            percentage = calculate_percentage(active_source.progress, active_source.path)
            self.percentage_spinbox.setValue(percentage)
            self.progress_bar.setValue(int(percentage))
            self.current_offset = active_source.progress

            logger.info(f"Loaded active source: {active_source.name}, progress={percentage:.1f}%")
        else:
            # Fall back to legacy config
            config = read_config()
            if not config:
                logger.info("No existing configuration found")
                return

            # Load values
            self.current_file = config.content_file
            self.speed_spinbox.setValue(config.speed)

            # Get effective offset (progress takes precedence)
            byte_offset, _ = get_effective_offset()
            self.current_offset = byte_offset

            # Calculate percentage
            if config.content_file:
                percentage = calculate_percentage(byte_offset, config.content_file)
                self.percentage_spinbox.setValue(percentage)
                self.progress_bar.setValue(int(percentage))

            logger.info(f"Loaded legacy config: file={config.content_file}, offset={byte_offset}")

        # v1.9.0: Load rhythm simulation settings
        rhythm_config = read_rhythm_config()
        self.rhythm_checkbox.setChecked(rhythm_config.get('enabled', False))
        self.rhythm_spinbox.setValue(rhythm_config.get('skip_count', 2))
        self.rhythm_spinbox.setEnabled(rhythm_config.get('enabled', False))

    def save_config(self):
        """Save current configuration"""
        if not self.current_file:
            QMessageBox.warning(
                self,
                "No Source Selected",
                "Please add and select a content source first."
            )
            return

        # Calculate offset from percentage
        percentage = self.percentage_spinbox.value()
        offset = calculate_offset(percentage, self.current_file)
        speed = self.speed_spinbox.value()

        # Update active source progress
        active_source = get_active_source()
        if active_source:
            from core.config_manager import update_source
            update_source(active_source.id, progress=offset)

        # Save to config.txt
        success = save_config(
            content_file=self.current_file,
            speed=speed,
            offset=offset
        )

        # v1.9.0: Save rhythm simulation settings
        rhythm_enabled = self.rhythm_checkbox.isChecked()
        rhythm_skip_count = self.rhythm_spinbox.value()
        write_rhythm_config(rhythm_enabled, rhythm_skip_count)

        if success:
            self.current_offset = offset
            self.progress_bar.setValue(int(percentage))

            QMessageBox.information(
                self,
                "Save Successful",
                "Configuration saved.\nPlease redeploy RIME to apply changes."
            )
            logger.info(f"Configuration saved: file={self.current_file}, offset={offset}, speed={speed}")

            # Refresh source list to show updated progress
            self.source_widget.refresh_sources()
        else:
            QMessageBox.warning(
                self,
                "Save Failed",
                "Failed to save configuration."
            )

    def reset_progress(self):
        """Reset reading progress to beginning"""
        reply = QMessageBox.question(
            self,
            "Reset Progress",
            "Are you sure you want to reset reading progress to 0%?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )

        if reply == QMessageBox.Yes:
            self.percentage_spinbox.setValue(0.0)
            self.progress_bar.setValue(0)
            self.current_offset = 0

            # Update active source progress
            active_source = get_active_source()
            if active_source:
                from core.config_manager import update_source
                update_source(active_source.id, progress=0, utf8_offset=0)

            clear_progress()
            logger.info("Progress reset to 0%")

            # Refresh source list to show updated progress
            self.source_widget.refresh_sources()


def main():
    """Application entry point"""
    app = QApplication(sys.argv)

    # Set application info
    app.setApplicationName("MoyuPie")
    app.setApplicationVersion("1.9.0")

    # v1.7.0: TECH-DEBT-002 FIX - Cleanup old temp files
    cleanup_temp_files()

    # v1.6.0: Apply theme before showing window
    from core.theme_manager import get_effective_theme, apply_theme, load_theme_settings

    # Check if first launch
    from core.theme_manager import get_ui_settings_path
    if not get_ui_settings_path().exists():
        # First launch: follow system theme by default
        from core.theme_manager import detect_system_theme, ThemeSettings, save_theme_settings
        system_theme = detect_system_theme()
        settings = ThemeSettings(current_theme="system", follow_system=True)
        save_theme_settings(settings)
        logger.info(f"First launch detected, using system theme: {system_theme}")

    # Apply initial theme
    theme = get_effective_theme()
    apply_theme(app, theme)
    logger.info(f"Initial theme applied: {theme}")

    window = MoyuPieConfigApp()
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
