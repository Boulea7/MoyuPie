"""
MoyuPie - Configuration Tool
GUI application for configuring MoyuPie RIME extension
"""

import sys
import logging
from pathlib import Path

from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout,
    QHBoxLayout, QLabel, QLineEdit, QDoubleSpinBox, QPushButton,
    QFileDialog, QFormLayout, QMessageBox, QGroupBox, QProgressBar
)
from PySide6.QtCore import Qt

from core.config_manager import (
    read_config, save_config, get_effective_offset,
    calculate_percentage, calculate_offset, get_config_path,
    clear_progress
)
from core.dropbox_handler import (
    copy_to_dropbox, get_dropbox_info, get_rime_user_dir,
    get_dropbox_dir, ensure_dropbox_dir
)
from core.encoding_detector import detect_encoding, get_encoding_info
from core.rss_fetcher import (
    fetch_rss, fetch_and_save, is_valid_url, get_feed_info,
    check_feedparser_available
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='[%(levelname)s] %(message)s'
)
logger = logging.getLogger(__name__)


class MoyuPieConfigApp(QMainWindow):
    """Main configuration window for MoyuPie"""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("MoyuPie Configuration")
        self.setMinimumWidth(550)
        self.setMinimumHeight(400)

        # Current state
        self.current_offset = 0
        self.current_file = ""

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

        # File selection group
        file_group = QGroupBox("Content File")
        file_layout = QVBoxLayout(file_group)

        # File path input
        file_input_layout = QHBoxLayout()
        self.file_path_edit = QLineEdit()
        self.file_path_edit.setPlaceholderText("Select a text file to read...")
        self.file_path_edit.setReadOnly(True)

        browse_button = QPushButton("Browse...")
        browse_button.clicked.connect(self.browse_file)

        file_input_layout.addWidget(self.file_path_edit)
        file_input_layout.addWidget(browse_button)
        file_layout.addLayout(file_input_layout)

        # Encoding status
        self.encoding_label = QLabel("Encoding: -")
        self.encoding_label.setStyleSheet("color: gray; font-size: 11px;")
        file_layout.addWidget(self.encoding_label)

        layout.addWidget(file_group)

        # RSS source group (F104)
        rss_group = QGroupBox("RSS Source (Optional)")
        rss_layout = QVBoxLayout(rss_group)

        # RSS URL input
        rss_input_layout = QHBoxLayout()
        self.rss_url_edit = QLineEdit()
        self.rss_url_edit.setPlaceholderText("Enter RSS feed URL (e.g., https://example.com/feed.xml)")

        import_rss_button = QPushButton("Import RSS")
        import_rss_button.clicked.connect(self.import_rss)

        rss_input_layout.addWidget(self.rss_url_edit)
        rss_input_layout.addWidget(import_rss_button)
        rss_layout.addLayout(rss_input_layout)

        # RSS status
        self.rss_status_label = QLabel("Status: Ready")
        self.rss_status_label.setStyleSheet("color: gray; font-size: 11px;")
        rss_layout.addWidget(self.rss_status_label)

        # Feedparser availability check
        if not check_feedparser_available():
            self.rss_status_label.setText("Warning: feedparser not installed. Run: pip install feedparser")
            self.rss_status_label.setStyleSheet("color: orange; font-size: 11px;")

        layout.addWidget(rss_group)

        # Settings group
        settings_group = QGroupBox("Settings")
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

        reset_button = QPushButton("Reset")
        reset_button.setMaximumWidth(60)
        reset_button.clicked.connect(self.reset_progress)

        progress_layout.addWidget(self.percentage_spinbox)
        progress_layout.addWidget(reset_button)
        form_layout.addRow("Progress:", progress_layout)

        layout.addWidget(settings_group)

        # Progress bar
        self.progress_bar = QProgressBar()
        self.progress_bar.setMinimum(0)
        self.progress_bar.setMaximum(100)
        self.progress_bar.setValue(0)
        layout.addWidget(self.progress_bar)

        # Action buttons
        button_layout = QHBoxLayout()
        button_layout.addStretch()

        save_button = QPushButton("Save Configuration")
        save_button.setMinimumWidth(150)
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

        layout.addLayout(info_layout)

    def browse_file(self):
        """Open file dialog to select a text file"""
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Text File",
            str(Path.home()),
            "Text Files (*.txt);;All Files (*.*)"
        )

        if not file_path:
            return

        # Get encoding info
        encoding_info = get_encoding_info(file_path)
        detected_encoding = encoding_info.get('detected_encoding', 'unknown')

        # Update encoding label
        if detected_encoding in ('utf-8', 'utf-8-sig', 'ascii'):
            self.encoding_label.setText(f"Encoding: {detected_encoding} (no conversion needed)")
            self.encoding_label.setStyleSheet("color: green; font-size: 11px;")
        else:
            self.encoding_label.setText(f"Encoding: {detected_encoding} (will convert to UTF-8)")
            self.encoding_label.setStyleSheet("color: orange; font-size: 11px;")

        # Copy to dropbox with encoding conversion
        success, result = copy_to_dropbox(
            file_path,
            convert_encoding=True,
            overwrite=True
        )

        if success:
            self.current_file = result  # relative path
            self.file_path_edit.setText(f"{Path(file_path).name} -> {result}")
            logger.info(f"File imported: {result}")

            # Reset progress for new file
            self.percentage_spinbox.setValue(0.0)
            self.progress_bar.setValue(0)
            self.current_offset = 0
        else:
            QMessageBox.warning(
                self,
                "Import Failed",
                f"Failed to import file:\n{result}"
            )

    def load_config(self):
        """Load existing configuration"""
        config = read_config()
        if not config:
            logger.info("No existing configuration found")
            return

        # Load values
        self.current_file = config.content_file
        self.speed_spinbox.setValue(config.speed)

        if config.content_file:
            self.file_path_edit.setText(config.content_file)

        # Get effective offset (progress takes precedence)
        byte_offset, _ = get_effective_offset()
        self.current_offset = byte_offset

        # Calculate percentage
        if config.content_file:
            percentage = calculate_percentage(byte_offset, config.content_file)
            self.percentage_spinbox.setValue(percentage)
            self.progress_bar.setValue(int(percentage))

        logger.info(f"Configuration loaded: file={config.content_file}, offset={byte_offset}")

    def save_config(self):
        """Save current configuration"""
        if not self.current_file:
            QMessageBox.warning(
                self,
                "No File Selected",
                "Please select a text file first."
            )
            return

        # Calculate offset from percentage
        percentage = self.percentage_spinbox.value()
        offset = calculate_offset(percentage, self.current_file)
        speed = self.speed_spinbox.value()

        # Save configuration
        success = save_config(
            content_file=self.current_file,
            speed=speed,
            offset=offset
        )

        if success:
            self.current_offset = offset
            QMessageBox.information(
                self,
                "Save Successful",
                "Configuration saved.\nPlease redeploy RIME to apply changes."
            )
            logger.info(f"Configuration saved: file={self.current_file}, offset={offset}, speed={speed}")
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
            clear_progress()
            logger.info("Progress reset to 0%")

    def import_rss(self):
        """Import content from RSS feed (F104)"""
        url = self.rss_url_edit.text().strip()

        if not url:
            QMessageBox.warning(
                self,
                "No URL",
                "Please enter an RSS feed URL."
            )
            return

        if not is_valid_url(url):
            QMessageBox.warning(
                self,
                "Invalid URL",
                "Please enter a valid HTTP/HTTPS URL."
            )
            return

        # Update status
        self.rss_status_label.setText("Status: Fetching RSS feed...")
        self.rss_status_label.setStyleSheet("color: blue; font-size: 11px;")
        QApplication.processEvents()  # Force UI update

        # Fetch RSS
        success, content = fetch_rss(url, max_items=50)

        if not success:
            self.rss_status_label.setText(f"Error: {content}")
            self.rss_status_label.setStyleSheet("color: red; font-size: 11px;")
            QMessageBox.warning(
                self,
                "RSS Import Failed",
                f"Failed to fetch RSS:\n{content}"
            )
            return

        # Generate filename from URL
        from urllib.parse import urlparse
        import hashlib
        parsed = urlparse(url)
        domain = parsed.netloc.replace('.', '_')
        url_hash = hashlib.md5(url.encode()).hexdigest()[:8]
        filename = f"rss_{domain}_{url_hash}.txt"

        # Save to dropbox
        dropbox_path = ensure_dropbox_dir()
        if not dropbox_path:
            self.rss_status_label.setText("Error: Cannot find RIME dropbox directory")
            self.rss_status_label.setStyleSheet("color: red; font-size: 11px;")
            return

        output_path = dropbox_path / filename

        try:
            output_path.parent.mkdir(parents=True, exist_ok=True)
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(content)

            # Update file path display
            relative_path = f"moyupie_books/{filename}"
            self.current_file = relative_path
            self.file_path_edit.setText(f"RSS: {parsed.netloc} -> {relative_path}")

            # Reset progress for new content
            self.percentage_spinbox.setValue(0.0)
            self.progress_bar.setValue(0)
            self.current_offset = 0

            # Update status
            char_count = len(content)
            self.rss_status_label.setText(f"Status: Imported {char_count} characters")
            self.rss_status_label.setStyleSheet("color: green; font-size: 11px;")

            # Update encoding label
            self.encoding_label.setText("Encoding: UTF-8 (RSS content)")
            self.encoding_label.setStyleSheet("color: green; font-size: 11px;")

            logger.info(f"RSS imported: {url} -> {output_path}")

            QMessageBox.information(
                self,
                "RSS Import Successful",
                f"RSS content imported successfully.\n"
                f"Characters: {char_count}\n"
                f"File: {relative_path}"
            )

        except Exception as e:
            error_msg = f"Failed to save RSS content: {e}"
            self.rss_status_label.setText(f"Error: {error_msg}")
            self.rss_status_label.setStyleSheet("color: red; font-size: 11px;")
            logger.error(error_msg)
            QMessageBox.warning(
                self,
                "Save Failed",
                error_msg
            )


def main():
    """Application entry point"""
    app = QApplication(sys.argv)

    # Set application info
    app.setApplicationName("MoyuPie")
    app.setApplicationVersion("1.0.0")

    window = MoyuPieConfigApp()
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
