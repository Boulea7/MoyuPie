"""
MoyuPie - Source List Widget
Widget for managing content sources with list display and action buttons

F105-GUI: Multi-source content management interface
v1.6.0: Added webpage source support (F203)
"""

import logging
from datetime import datetime
from typing import Optional

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QListWidget, QListWidgetItem, QGroupBox, QMessageBox,
    QProgressBar, QFrame
)
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont

logger = logging.getLogger(__name__)


class SourceItemWidget(QWidget):
    """Custom widget for displaying a single content source in the list.

    Layout:
    ┌────────────────────────────────────────────────┐
    │  [●/○] [TXT/RSS] Name                  45.2%  │
    │        Last read: 2025-12-08 14:30            │
    └────────────────────────────────────────────────┘
    """

    def __init__(self, source_id: str, name: str, source_type: str,
                 progress: float, last_read: str, is_active: bool = False):
        super().__init__()

        self.source_id = source_id
        self.is_active = is_active

        self._init_ui(name, source_type, progress, last_read)

    def _init_ui(self, name: str, source_type: str,
                 progress: float, last_read: str):
        """Initialize the widget UI."""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 6)
        layout.setSpacing(2)

        # Top row: indicator, type, name, progress
        top_row = QHBoxLayout()
        top_row.setSpacing(8)

        # Active indicator
        indicator = QLabel("\u25cf" if self.is_active else "\u25cb")
        indicator.setStyleSheet(
            f"color: {'#4CAF50' if self.is_active else '#999999'}; "
            "font-size: 14px;"
        )
        indicator.setFixedWidth(16)
        top_row.addWidget(indicator)

        # Type badge
        type_badge = QLabel(f"[{source_type.upper()}]")
        # v1.6.0: Use color names for theme compatibility
        badge_color = {
            'txt': '#2196F3',
            'rss': '#FF9800',
            'webpage': '#9C27B0'  # Purple for webpage
        }.get(source_type, '#999999')
        type_badge.setStyleSheet(
            f"color: {badge_color}; "
            "font-size: 11px; font-weight: bold;"
        )
        type_badge.setFixedWidth(55)  # Increased for "WEBPAGE" text
        top_row.addWidget(type_badge)

        # Name
        name_label = QLabel(name)
        name_font = QFont()
        name_font.setPointSize(12)
        if self.is_active:
            name_font.setBold(True)
        name_label.setFont(name_font)
        # v1.6.0: Remove hardcoded colors for theme compatibility
        # Text color will be inherited from QLabel in theme QSS
        top_row.addWidget(name_label, 1)

        # Progress
        progress_label = QLabel(f"{progress:.1f}%")
        # v1.6.0: Use semantic color (will adapt to theme)
        progress_label.setStyleSheet("font-size: 11px;")
        progress_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        top_row.addWidget(progress_label)

        layout.addLayout(top_row)

        # Bottom row: last read time
        bottom_row = QHBoxLayout()
        bottom_row.setContentsMargins(24, 0, 0, 0)  # Indent to align with name

        # Format last_read time
        last_read_text = self._format_last_read(last_read)
        last_read_label = QLabel(f"Last read: {last_read_text}")
        # v1.6.0: Remove hardcoded color for theme compatibility
        last_read_label.setStyleSheet("font-size: 10px; opacity: 0.7;")
        bottom_row.addWidget(last_read_label)
        bottom_row.addStretch()

        layout.addLayout(bottom_row)

        # Set background for active item (v1.6.0: theme-aware)
        if self.is_active:
            # Use a light tint that works in both themes
            self.setStyleSheet("""
                SourceItemWidget {
                    background-color: rgba(76, 175, 80, 0.1);
                    border-radius: 4px;
                }
            """)
            self.setObjectName("ActiveSourceItem")

    def _format_last_read(self, last_read: str) -> str:
        """Format ISO timestamp to readable format."""
        if not last_read:
            return "Never"
        try:
            dt = datetime.fromisoformat(last_read)
            return dt.strftime("%Y-%m-%d %H:%M")
        except (ValueError, TypeError):
            return last_read


class SourceListWidget(QWidget):
    """Widget for managing content sources with list and action buttons.

    Signals:
        source_switched(str): Emitted when source is switched (source_id)
        source_added(): Emitted when a new source is added
        source_removed(str): Emitted when a source is removed (source_id)
        source_updated(str): Emitted when a source is updated (source_id)
    """

    # Signals
    source_switched = Signal(str)
    source_added = Signal()
    source_removed = Signal(str)
    source_updated = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)

        self._init_ui()
        self._connect_signals()

        # Load initial data
        self.refresh_sources()

    def _init_ui(self):
        """Initialize the widget UI."""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        # Group box container
        group_box = QGroupBox("Content Sources")
        group_layout = QVBoxLayout(group_box)
        group_layout.setSpacing(10)

        # List widget
        self.list_widget = QListWidget()
        self.list_widget.setSelectionMode(QListWidget.SingleSelection)
        self.list_widget.setMinimumHeight(150)
        # v1.6.0: Simplified stylesheet for theme compatibility
        # Border and background colors are now defined in theme QSS
        self.list_widget.setStyleSheet("""
            QListWidget::item {
                border-bottom: 1px solid rgba(0, 0, 0, 0.1);
                padding: 2px;
            }
            QListWidget::item:selected {
                background-color: transparent;
            }
        """)
        group_layout.addWidget(self.list_widget)

        # Empty state label
        self.empty_label = QLabel("No content sources. Click '+ Add TXT', '+ Add RSS', or '+ Add Webpage' to add one.")
        # v1.6.0: Remove hardcoded color for theme compatibility
        self.empty_label.setStyleSheet("font-style: italic; opacity: 0.6;")
        self.empty_label.setAlignment(Qt.AlignCenter)
        self.empty_label.hide()
        group_layout.addWidget(self.empty_label)

        # Action buttons
        button_layout = QHBoxLayout()
        button_layout.setSpacing(8)

        self.add_txt_btn = QPushButton("+ Add TXT")
        self.add_txt_btn.setToolTip("Add a local text file as content source")
        button_layout.addWidget(self.add_txt_btn)

        self.add_rss_btn = QPushButton("+ Add RSS")
        self.add_rss_btn.setToolTip("Add an RSS feed as content source")
        button_layout.addWidget(self.add_rss_btn)

        # v1.6.0: Add webpage button
        self.add_webpage_btn = QPushButton("+ Add Webpage")
        self.add_webpage_btn.setToolTip("Add a web page as content source")
        button_layout.addWidget(self.add_webpage_btn)

        button_layout.addStretch()

        self.edit_btn = QPushButton("Edit")
        self.edit_btn.setToolTip("Edit selected source")
        self.edit_btn.setEnabled(False)
        button_layout.addWidget(self.edit_btn)

        self.delete_btn = QPushButton("Delete")
        self.delete_btn.setToolTip("Delete selected source")
        self.delete_btn.setEnabled(False)
        button_layout.addWidget(self.delete_btn)

        self.switch_btn = QPushButton("Switch")
        self.switch_btn.setToolTip("Switch to selected source")
        self.switch_btn.setEnabled(False)
        button_layout.addWidget(self.switch_btn)

        group_layout.addLayout(button_layout)

        layout.addWidget(group_box)

    def _connect_signals(self):
        """Connect internal signals."""
        self.list_widget.currentItemChanged.connect(self._on_selection_changed)
        self.list_widget.itemDoubleClicked.connect(self._on_item_double_clicked)

        self.add_txt_btn.clicked.connect(lambda: self._on_add_clicked("txt"))
        self.add_rss_btn.clicked.connect(lambda: self._on_add_clicked("rss"))
        self.add_webpage_btn.clicked.connect(lambda: self._on_add_clicked("webpage"))  # v1.6.0
        self.edit_btn.clicked.connect(self._on_edit_clicked)
        self.delete_btn.clicked.connect(self._on_delete_clicked)
        self.switch_btn.clicked.connect(self._on_switch_clicked)

    def refresh_sources(self):
        """Reload sources from config_manager."""
        from core.config_manager import list_sources, get_active_source, calculate_percentage

        # Clear existing items
        self.list_widget.clear()

        # Load sources
        sources = list_sources()
        active_source = get_active_source()
        active_id = active_source.id if active_source else None

        if not sources:
            self.list_widget.hide()
            self.empty_label.show()
            self._update_button_states()
            return

        self.empty_label.hide()
        self.list_widget.show()

        for source in sources:
            # Calculate progress percentage
            progress = calculate_percentage(source.progress, source.path)

            # Create item widget
            is_active = source.id == active_id
            item_widget = SourceItemWidget(
                source_id=source.id,
                name=source.name,
                source_type=source.type,
                progress=progress,
                last_read=source.last_read_at,
                is_active=is_active
            )

            # Create list item
            item = QListWidgetItem()
            item.setData(Qt.UserRole, source.id)
            item.setSizeHint(item_widget.sizeHint())

            self.list_widget.addItem(item)
            self.list_widget.setItemWidget(item, item_widget)

            # Select active item
            if is_active:
                self.list_widget.setCurrentItem(item)

        self._update_button_states()
        logger.debug(f"Refreshed {len(sources)} sources")

    def _update_button_states(self):
        """Update button enabled states based on selection."""
        has_selection = self.list_widget.currentItem() is not None
        has_sources = self.list_widget.count() > 0

        self.edit_btn.setEnabled(has_selection)
        self.delete_btn.setEnabled(has_selection)
        self.switch_btn.setEnabled(has_selection)

    def _get_selected_source_id(self) -> Optional[str]:
        """Get the ID of the currently selected source."""
        current_item = self.list_widget.currentItem()
        if current_item:
            return current_item.data(Qt.UserRole)
        return None

    def _on_selection_changed(self, current, previous):
        """Handle selection change in the list."""
        self._update_button_states()

    def _on_item_double_clicked(self, item):
        """Handle double-click on an item (switch to source)."""
        self._on_switch_clicked()

    def _on_add_clicked(self, source_type: str):
        """Handle add button click."""
        from dialogs.add_source_dialog import AddSourceDialog

        dialog = AddSourceDialog(source_type, self)
        if dialog.exec():
            source_data = dialog.get_source_data()
            if source_data:
                self._add_source(source_data)

    def _add_source(self, source_data: dict):
        """Add a new source."""
        from core.config_manager import add_source

        source_id = add_source(
            name=source_data['name'],
            source_type=source_data['type'],
            path=source_data['path']
        )

        if source_id:
            self.refresh_sources()
            self.source_added.emit()
            logger.info(f"Added source: {source_data['name']}")
        else:
            QMessageBox.warning(
                self,
                "Add Failed",
                f"Failed to add source: {source_data['name']}"
            )

    def _on_edit_clicked(self):
        """Handle edit button click."""
        source_id = self._get_selected_source_id()
        if not source_id:
            return

        from core.config_manager import get_source
        source = get_source(source_id)
        if not source:
            return

        # Import edit dialog (will be created later)
        try:
            from dialogs.edit_source_dialog import EditSourceDialog
            dialog = EditSourceDialog(source, self)
            if dialog.exec():
                updated_data = dialog.get_source_data()
                if updated_data:
                    self._update_source(source_id, updated_data)
        except ImportError:
            # EditSourceDialog not yet implemented
            QMessageBox.information(
                self,
                "Not Implemented",
                "Edit functionality will be available in a future update."
            )

    def _update_source(self, source_id: str, data: dict):
        """Update an existing source."""
        from core.config_manager import update_source

        success = update_source(source_id, **data)
        if success:
            self.refresh_sources()
            self.source_updated.emit(source_id)
            logger.info(f"Updated source: {source_id}")
        else:
            QMessageBox.warning(
                self,
                "Update Failed",
                "Failed to update source."
            )

    def _on_delete_clicked(self):
        """Handle delete button click."""
        source_id = self._get_selected_source_id()
        if not source_id:
            return

        from core.config_manager import get_source
        source = get_source(source_id)
        if not source:
            return

        # Confirm deletion
        reply = QMessageBox.question(
            self,
            "Confirm Delete",
            f"Are you sure you want to delete '{source.name}'?\n"
            "This will remove the source but not the underlying file.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )

        if reply == QMessageBox.Yes:
            self._delete_source(source_id)

    def _delete_source(self, source_id: str):
        """Delete a source."""
        from core.config_manager import remove_source

        success = remove_source(source_id)
        if success:
            self.refresh_sources()
            self.source_removed.emit(source_id)
            logger.info(f"Deleted source: {source_id}")
        else:
            QMessageBox.warning(
                self,
                "Delete Failed",
                "Failed to delete source."
            )

    def _on_switch_clicked(self):
        """Handle switch button click."""
        source_id = self._get_selected_source_id()
        if not source_id:
            return

        # Check if already active
        from core.config_manager import get_active_source
        active = get_active_source()
        if active and active.id == source_id:
            QMessageBox.information(
                self,
                "Already Active",
                "This source is already the active source."
            )
            return

        self._switch_source(source_id)

    def _switch_source(self, source_id: str):
        """Switch to a different source."""
        from core.config_manager import switch_source, get_source

        source = get_source(source_id)
        if not source:
            return

        success = switch_source(source_id)
        if success:
            self.refresh_sources()
            self.source_switched.emit(source_id)

            QMessageBox.information(
                self,
                "Source Switched",
                f"Switched to: {source.name}\n\n"
                "Please redeploy RIME to apply the change."
            )
            logger.info(f"Switched to source: {source.name}")
        else:
            QMessageBox.warning(
                self,
                "Switch Failed",
                "Failed to switch source."
            )
