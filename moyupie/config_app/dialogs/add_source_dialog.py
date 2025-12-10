"""
MoyuPie - Add Source Dialog
Dialog for adding new content sources (TXT files, RSS feeds, or web pages)

F105-GUI: Multi-source content management interface
v1.6.0: Added webpage content fetching support (F203)
"""

import logging
import hashlib
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout,
    QLabel, QLineEdit, QPushButton, QFileDialog,
    QMessageBox, QGroupBox, QApplication
)
from PySide6.QtCore import Qt, QThread, Signal

logger = logging.getLogger(__name__)


# ============================================================
# M1 FIX: Async RSS fetching to prevent UI blocking
# ============================================================

class RSSFetchThread(QThread):
    """Background thread for fetching RSS content.

    M1 FIX: Prevents UI blocking during network operations.
    Uses Qt signals for thread-safe communication.
    """

    # Signal emitted when fetch completes: (success, result_or_error)
    finished = Signal(bool, str)

    def __init__(self, url: str, parent=None):
        super().__init__(parent)
        self.url = url
        self._cancelled = False

    def run(self):
        """Execute RSS fetch in background thread."""
        try:
            from core.rss_fetcher import fetch_rss

            # Check if cancelled before starting
            if self._cancelled:
                return

            success, content = fetch_rss(self.url, max_items=50)

            # Check if cancelled after fetch
            if self._cancelled:
                return

            self.finished.emit(success, content)

        except Exception as e:
            if not self._cancelled:
                logger.error(f"RSS fetch thread error: {e}")
                self.finished.emit(False, str(e))

    def cancel(self):
        """Request cancellation of the fetch operation."""
        self._cancelled = True


# ============================================================
# v1.6.0: Async Webpage fetching (similar to RSS)
# ============================================================

class WebFetchThread(QThread):
    """Background thread for fetching webpage content.

    v1.6.0: Prevents UI blocking during web content fetching.
    Uses Qt signals for thread-safe communication.
    """

    # Signal emitted when fetch completes: (success, result_or_error)
    finished = Signal(bool, str)

    def __init__(self, url: str, parent=None):
        super().__init__(parent)
        self.url = url
        self._cancelled = False

    def run(self):
        """Execute webpage fetch in background thread."""
        try:
            from core.web_fetcher import fetch_webpage

            # Check if cancelled before starting
            if self._cancelled:
                return

            success, content = fetch_webpage(self.url)

            # Check if cancelled after fetch
            if self._cancelled:
                return

            self.finished.emit(success, content)

        except Exception as e:
            if not self._cancelled:
                logger.error(f"Webpage fetch thread error: {e}")
                self.finished.emit(False, str(e))

    def cancel(self):
        """Request cancellation of the fetch operation."""
        self._cancelled = True


class AddSourceDialog(QDialog):
    """Dialog for adding a new content source.

    Supports three modes:
    - TXT: Select a local text file
    - RSS: Enter an RSS feed URL
    - WEBPAGE: Enter a web page URL (v1.6.0)

    The dialog handles:
    - File selection with encoding detection
    - RSS URL validation
    - Webpage content extraction
    - Source name auto-generation
    """

    def __init__(self, source_type: str = "txt", parent=None):
        """
        Initialize the dialog.

        Args:
            source_type: "txt", "rss", or "webpage"
            parent: Parent widget
        """
        if source_type not in ("txt", "rss", "webpage"):
            raise ValueError(f"Invalid source_type: {source_type}")

        super().__init__(parent)

        self.source_type = source_type
        self._source_data: Optional[dict] = None
        self._rss_fetch_thread: Optional[RSSFetchThread] = None  # M1 FIX
        self._web_fetch_thread: Optional[WebFetchThread] = None  # v1.6.0

        self._init_ui()
        self._connect_signals()

    def _init_ui(self):
        """Initialize the dialog UI."""
        # Set window title based on source type
        title_map = {
            "txt": "Text File",
            "rss": "RSS Feed",
            "webpage": "Web Page"
        }
        self.setWindowTitle(f"Add {title_map.get(self.source_type, 'Source')}")
        self.setMinimumWidth(450)
        self.setModal(True)

        layout = QVBoxLayout(self)
        layout.setSpacing(15)
        layout.setContentsMargins(20, 20, 20, 20)

        # Source info group
        info_group = QGroupBox("Source Information")
        form_layout = QFormLayout(info_group)
        form_layout.setSpacing(10)

        # Name field
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("Enter a display name for this source")
        form_layout.addRow("Name:", self.name_edit)

        if self.source_type == "txt":
            # File path field for TXT
            path_layout = QHBoxLayout()
            self.path_edit = QLineEdit()
            self.path_edit.setPlaceholderText("Select a text file...")
            self.path_edit.setReadOnly(True)

            self.browse_btn = QPushButton("Browse...")
            path_layout.addWidget(self.path_edit)
            path_layout.addWidget(self.browse_btn)

            form_layout.addRow("File:", path_layout)

            # Encoding info
            self.encoding_label = QLabel("Encoding: -")
            self.encoding_label.setStyleSheet("color: gray; font-size: 11px;")
            form_layout.addRow("", self.encoding_label)

            # Hidden field for relative path
            self._relative_path = ""

        elif self.source_type == "rss":
            # URL field for RSS
            self.url_edit = QLineEdit()
            self.url_edit.setPlaceholderText("https://example.com/feed.xml")
            form_layout.addRow("URL:", self.url_edit)

            # RSS status
            self.status_label = QLabel("Status: Ready")
            self.status_label.setStyleSheet("color: gray; font-size: 11px;")
            form_layout.addRow("", self.status_label)

            # Check feedparser availability
            from core.rss_fetcher import check_feedparser_available
            if not check_feedparser_available():
                self.status_label.setText(
                    "Warning: feedparser not installed. Run: pip install feedparser"
                )
                self.status_label.setStyleSheet("color: orange; font-size: 11px;")

        else:  # webpage
            # URL field for Webpage (v1.6.0)
            self.url_edit = QLineEdit()
            self.url_edit.setPlaceholderText("https://example.com/article")
            form_layout.addRow("URL:", self.url_edit)

            # Webpage status
            self.status_label = QLabel("Status: Ready")
            self.status_label.setStyleSheet("color: gray; font-size: 11px;")
            form_layout.addRow("", self.status_label)

            # Check web_fetcher availability
            from core.web_fetcher import check_web_fetcher_available
            deps = check_web_fetcher_available()
            if deps['status'] == 'unavailable':
                self.status_label.setText(
                    "Warning: beautifulsoup4 not installed. Run: pip install beautifulsoup4"
                )
                self.status_label.setStyleSheet("color: orange; font-size: 11px;")
            elif deps['status'] == 'basic':
                self.status_label.setText(
                    "Info: readability-lxml not installed (optional for better extraction)"
                )
                self.status_label.setStyleSheet("color: blue; font-size: 11px;")

        layout.addWidget(info_group)

        # Buttons
        button_layout = QHBoxLayout()
        button_layout.addStretch()

        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.setMinimumWidth(80)
        button_layout.addWidget(self.cancel_btn)

        self.add_btn = QPushButton("Add")
        self.add_btn.setMinimumWidth(80)
        self.add_btn.setDefault(True)
        button_layout.addWidget(self.add_btn)

        layout.addLayout(button_layout)

    def _connect_signals(self):
        """Connect dialog signals."""
        self.cancel_btn.clicked.connect(self._on_cancel_clicked)
        self.add_btn.clicked.connect(self._on_add_clicked)
        self._setup_type_specific_signals()

    def _on_cancel_clicked(self):
        """Handle cancel button click.

        M1 FIX: Cancel ongoing RSS fetch if active.
        v1.6.0: Also cancel webpage fetch if active.

        Note: Cancellation is best-effort. Due to blocking I/O in _safe_download(),
        the fetch may continue until timeout if already started.
        """
        # Cancel RSS fetch if active
        if self._rss_fetch_thread and self._rss_fetch_thread.isRunning():
            self._rss_fetch_thread.cancel()

            # UX-04 FIX: Show waiting message
            self.status_label.setText("Status: Cancelling... (waiting for network)")
            self.status_label.setStyleSheet("color: orange; font-size: 11px;")
            QApplication.instance().processEvents()  # Update UI immediately

            self._rss_fetch_thread.wait(3000)  # Wait up to 3 seconds (increased from 1s)

            if self._rss_fetch_thread:
                self._rss_fetch_thread.deleteLater()
                self._rss_fetch_thread = None

            # Reset UI
            self.add_btn.setEnabled(True)
            self.add_btn.setText("Add")
            self.cancel_btn.setText("Cancel")
            self.status_label.setText("Status: Fetch cancelled")
            self.status_label.setStyleSheet("color: orange; font-size: 11px;")

            logger.info("RSS fetch cancelled by user")
            return

        # Cancel webpage fetch if active (v1.6.0)
        if self._web_fetch_thread and self._web_fetch_thread.isRunning():
            self._web_fetch_thread.cancel()

            # UX-04 FIX: Show waiting message
            self.status_label.setText("Status: Cancelling... (waiting for network)")
            self.status_label.setStyleSheet("color: orange; font-size: 11px;")
            QApplication.instance().processEvents()  # Update UI immediately

            self._web_fetch_thread.wait(3000)  # Wait up to 3 seconds

            if self._web_fetch_thread:
                self._web_fetch_thread.deleteLater()
                self._web_fetch_thread = None

            # Reset UI
            self.add_btn.setEnabled(True)
            self.add_btn.setText("Add")
            self.cancel_btn.setText("Cancel")
            self.status_label.setText("Status: Fetch cancelled")
            self.status_label.setStyleSheet("color: orange; font-size: 11px;")

            logger.info("Webpage fetch cancelled by user")
            return

        # No fetch in progress, just close dialog
        self.reject()

    def _setup_type_specific_signals(self):
        """Set up signals specific to source type."""
        if self.source_type == "txt":
            self.browse_btn.clicked.connect(self._on_browse_clicked)
        else:  # rss or webpage
            # Auto-generate name from URL domain
            self.url_edit.textChanged.connect(self._on_url_changed)

    def _on_browse_clicked(self):
        """Handle browse button click for TXT source."""
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Text File",
            str(Path.home()),
            "Text Files (*.txt);;All Files (*.*)"
        )

        if not file_path:
            return

        # Get encoding info
        from core.encoding_detector import get_encoding_info
        encoding_info = get_encoding_info(file_path)
        detected_encoding = encoding_info.get('detected_encoding', 'unknown')

        # Update encoding label
        if detected_encoding in ('utf-8', 'utf-8-sig', 'ascii'):
            self.encoding_label.setText(
                f"Encoding: {detected_encoding} (no conversion needed)"
            )
            self.encoding_label.setStyleSheet("color: green; font-size: 11px;")
        else:
            self.encoding_label.setText(
                f"Encoding: {detected_encoding} (will convert to UTF-8)"
            )
            self.encoding_label.setStyleSheet("color: orange; font-size: 11px;")

        # Copy to dropbox with encoding conversion
        # M2 FIX: Use overwrite=False to generate unique filename instead of silently overwriting
        from core.dropbox_handler import copy_to_dropbox
        success, result = copy_to_dropbox(
            file_path,
            convert_encoding=True,
            overwrite=False  # Generate unique name if file exists
        )

        if success:
            self._relative_path = result  # Relative path
            self.path_edit.setText(f"{Path(file_path).name} -> {result}")

            # Auto-fill name if empty
            if not self.name_edit.text():
                self.name_edit.setText(Path(file_path).stem)

            logger.info(f"File imported: {result}")
        else:
            QMessageBox.warning(
                self,
                "Import Failed",
                f"Failed to import file:\n{result}"
            )

    def _on_url_changed(self, url: str):
        """Auto-generate name from RSS URL."""
        if not url or self.name_edit.text():
            return

        try:
            parsed = urlparse(url)
            if parsed.netloc:
                # Use domain as suggested name
                domain = parsed.netloc.replace('www.', '')
                self.name_edit.setPlaceholderText(f"e.g., {domain}")
        except Exception:
            pass

    def _on_add_clicked(self):
        """Handle add button click."""
        # Validate input
        name = self.name_edit.text().strip()

        if self.source_type == "txt":
            if not self._relative_path:
                QMessageBox.warning(
                    self,
                    "No File Selected",
                    "Please select a text file."
                )
                return

            if not name:
                # Use filename as default name
                name = Path(self._relative_path).stem

            self._source_data = {
                'name': name,
                'type': 'txt',
                'path': self._relative_path
            }

        elif self.source_type == "rss":
            url = self.url_edit.text().strip()

            if not url:
                QMessageBox.warning(
                    self,
                    "No URL Entered",
                    "Please enter an RSS feed URL."
                )
                return

            # Validate URL
            from core.rss_fetcher import is_valid_url
            if not is_valid_url(url):
                QMessageBox.warning(
                    self,
                    "Invalid URL",
                    "Please enter a valid HTTP/HTTPS URL."
                )
                return

            # M1 FIX: Start async RSS fetch
            self._start_rss_fetch(url, name)
            return  # Don't accept yet - wait for async completion

        else:  # webpage (v1.6.0)
            url = self.url_edit.text().strip()

            if not url:
                QMessageBox.warning(
                    self,
                    "No URL Entered",
                    "Please enter a web page URL."
                )
                return

            # Validate URL
            from core.rss_fetcher import is_valid_url
            if not is_valid_url(url):
                QMessageBox.warning(
                    self,
                    "Invalid URL",
                    "Please enter a valid HTTP/HTTPS URL."
                )
                return

            # v1.6.0: Start async webpage fetch
            self._start_web_fetch(url, name)
            return  # Don't accept yet - wait for async completion

        self.accept()

    def _start_rss_fetch(self, url: str, name: str):
        """Start async RSS fetch in background thread.

        M1 FIX: Prevents UI blocking during network operations.

        Args:
            url: RSS feed URL
            name: User-provided source name (may be empty)
        """
        # Store name for use in callback
        self._pending_rss_name = name
        self._pending_rss_url = url

        # Update UI to show fetching state
        self.status_label.setText("Status: Fetching RSS feed...")
        self.status_label.setStyleSheet("color: blue; font-size: 11px;")

        # Disable buttons during fetch
        self.add_btn.setEnabled(False)
        self.add_btn.setText("Fetching...")
        self.cancel_btn.setText("Cancel Fetch")

        # Create and start fetch thread
        self._rss_fetch_thread = RSSFetchThread(url, self)
        self._rss_fetch_thread.finished.connect(self._on_rss_fetch_finished)
        self._rss_fetch_thread.start()

        logger.info(f"Started async RSS fetch: {url}")

    def _on_rss_fetch_finished(self, success: bool, content: str):
        """Handle completion of async RSS fetch.

        M1 FIX: Called from main thread via Qt signal.

        Args:
            success: Whether fetch succeeded
            content: RSS content or error message
        """
        # Re-enable buttons
        self.add_btn.setEnabled(True)
        self.add_btn.setText("Add")
        self.cancel_btn.setText("Cancel")

        # Clean up thread reference
        if self._rss_fetch_thread:
            self._rss_fetch_thread.deleteLater()
            self._rss_fetch_thread = None

        if not success:
            self.status_label.setText(f"Error: {content}")
            self.status_label.setStyleSheet("color: red; font-size: 11px;")
            QMessageBox.warning(
                self,
                "RSS Import Failed",
                f"Failed to fetch RSS:\n{content}"
            )
            return

        # Save fetched content to file
        success, result = self._save_rss_content(self._pending_rss_url, content)

        if not success:
            self.status_label.setText(f"Error: {result}")
            self.status_label.setStyleSheet("color: red; font-size: 11px;")
            QMessageBox.warning(
                self,
                "RSS Save Failed",
                f"Failed to save RSS:\n{result}"
            )
            return

        # Use domain as default name if not provided
        name = self._pending_rss_name
        if not name:
            parsed = urlparse(self._pending_rss_url)
            name = parsed.netloc.replace('www.', '')

        self._source_data = {
            'name': name,
            'type': 'rss',
            'path': result  # Relative path to saved RSS content
        }

        self.status_label.setText("Status: RSS imported successfully")
        self.status_label.setStyleSheet("color: green; font-size: 11px;")

        logger.info(f"RSS fetch completed: {name}")
        self.accept()

    def _save_rss_content(self, url: str, content: str) -> tuple[bool, str]:
        """
        Save fetched RSS content to dropbox.

        M1 FIX: Separated from fetch operation for async support.

        Args:
            url: RSS feed URL (used for filename generation)
            content: Already-fetched RSS content

        Returns:
            Tuple of (success, relative_path_or_error)
        """
        from core.dropbox_handler import ensure_dropbox_dir
        import re

        # Generate filename from URL with enhanced security
        parsed = urlparse(url)
        # Sanitize domain: remove port, replace unsafe chars
        domain = parsed.netloc.split(':')[0]  # Remove port
        domain = domain.replace('.', '_')
        domain = re.sub(r'[^\w\-_]', '_', domain)  # Keep only safe chars

        # Use SHA256 with longer hash for better collision resistance
        url_hash = hashlib.sha256(url.encode()).hexdigest()[:16]
        filename = f"rss_{domain}_{url_hash}.txt"

        # Security: Validate generated filename
        if '/' in filename or '\\' in filename or '..' in filename:
            logger.error(f"SECURITY: Invalid filename generated from URL: {filename}")
            return False, "Invalid filename generated from URL"

        # Save to dropbox
        dropbox_path = ensure_dropbox_dir()
        if not dropbox_path:
            return False, "Cannot find RIME dropbox directory"

        output_path = dropbox_path / filename

        try:
            output_path.parent.mkdir(parents=True, exist_ok=True)
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(content)

            relative_path = f"moyupie_books/{filename}"
            logger.info(f"RSS saved: {url} -> {relative_path}")

            return True, relative_path

        except Exception as e:
            logger.error(f"Failed to save RSS content: {e}")
            return False, str(e)

    def _start_web_fetch(self, url: str, name: str):
        """Start async webpage fetch in background thread.

        v1.6.0: Prevents UI blocking during network operations.

        Args:
            url: Web page URL
            name: User-provided source name (may be empty)
        """
        # Store name for use in callback
        self._pending_web_name = name
        self._pending_web_url = url

        # Update UI to show fetching state
        self.status_label.setText("Status: Fetching webpage...")
        self.status_label.setStyleSheet("color: blue; font-size: 11px;")

        # Disable buttons during fetch
        self.add_btn.setEnabled(False)
        self.add_btn.setText("Fetching...")
        self.cancel_btn.setText("Cancel Fetch")

        # Create and start fetch thread
        self._web_fetch_thread = WebFetchThread(url, self)
        self._web_fetch_thread.finished.connect(self._on_web_fetch_finished)
        self._web_fetch_thread.start()

        logger.info(f"Started async webpage fetch: {url}")

    def _on_web_fetch_finished(self, success: bool, content: str):
        """Handle completion of async webpage fetch.

        v1.6.0: Called from main thread via Qt signal.

        Args:
            success: Whether fetch succeeded
            content: Webpage content or error message
        """
        # Re-enable buttons
        self.add_btn.setEnabled(True)
        self.add_btn.setText("Add")
        self.cancel_btn.setText("Cancel")

        # Clean up thread reference
        if self._web_fetch_thread:
            self._web_fetch_thread.deleteLater()
            self._web_fetch_thread = None

        if not success:
            self.status_label.setText(f"Error: {content[:100]}")
            self.status_label.setStyleSheet("color: red; font-size: 11px;")
            QMessageBox.warning(
                self,
                "Webpage Import Failed",
                f"Failed to fetch webpage:\n{content}"
            )
            return

        # Save fetched content to file
        success, result = self._save_web_content(self._pending_web_url, content)

        if not success:
            self.status_label.setText(f"Error: {result}")
            self.status_label.setStyleSheet("color: red; font-size: 11px;")
            QMessageBox.warning(
                self,
                "Webpage Save Failed",
                f"Failed to save webpage:\n{result}"
            )
            return

        # Use domain or title as default name if not provided
        name = self._pending_web_name
        if not name:
            # Extract domain from URL
            parsed = urlparse(self._pending_web_url)
            name = parsed.netloc.replace('www.', '')

        self._source_data = {
            'name': name,
            'type': 'webpage',  # v1.6.0: New source type
            'path': result  # Relative path to saved webpage content
        }

        self.status_label.setText("Status: Webpage imported successfully")
        self.status_label.setStyleSheet("color: green; font-size: 11px;")

        logger.info(f"Webpage fetch completed: {name}")
        self.accept()

    def _save_web_content(self, url: str, content: str) -> tuple[bool, str]:
        """
        Save fetched webpage content to dropbox.

        v1.6.0: Similar to RSS save but with 'web_' prefix.

        Args:
            url: Web page URL (used for filename generation)
            content: Already-fetched webpage content

        Returns:
            Tuple of (success, relative_path_or_error)
        """
        from core.dropbox_handler import ensure_dropbox_dir
        import re

        # Generate filename from URL with enhanced security
        parsed = urlparse(url)
        # Sanitize domain: remove port, replace unsafe chars
        domain = parsed.netloc.split(':')[0]  # Remove port
        domain = domain.replace('.', '_')
        domain = re.sub(r'[^\w\-_]', '_', domain)  # Keep only safe chars

        # Use SHA256 with longer hash for better collision resistance
        url_hash = hashlib.sha256(url.encode()).hexdigest()[:16]
        filename = f"web_{domain}_{url_hash}.txt"

        # Security: Validate generated filename
        if '/' in filename or '\\' in filename or '..' in filename:
            logger.error(f"SECURITY: Invalid filename generated from URL: {filename}")
            return False, "Invalid filename generated from URL"

        # Save to dropbox
        dropbox_path = ensure_dropbox_dir()
        if not dropbox_path:
            return False, "Cannot find RIME dropbox directory"

        output_path = dropbox_path / filename

        try:
            output_path.parent.mkdir(parents=True, exist_ok=True)
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(content)

            relative_path = f"moyupie_books/{filename}"
            logger.info(f"Webpage saved: {url} -> {relative_path}")

            return True, relative_path

        except Exception as e:
            logger.error(f"Failed to save webpage content: {e}")
            return False, str(e)

    def get_source_data(self) -> Optional[dict]:
        """
        Get the source data entered by the user.

        Returns:
            Dictionary with keys: name, type, path
            Or None if dialog was cancelled
        """
        return self._source_data
