"""
MoyuPie - Edit Source Dialog
Dialog for editing existing content sources

F105-GUI: Multi-source content management interface
"""

import logging
from typing import Optional

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QFormLayout,
    QLabel, QLineEdit, QPushButton,
    QMessageBox, QGroupBox, QHBoxLayout
)
from PySide6.QtCore import Qt

logger = logging.getLogger(__name__)


class EditSourceDialog(QDialog):
    """Dialog for editing an existing content source.

    Allows editing:
    - Source name
    - Progress (reset only, not direct edit)

    Path cannot be changed - user should delete and re-add instead.
    """

    def __init__(self, source, parent=None):
        """
        Initialize the dialog.

        Args:
            source: ContentSource object to edit
            parent: Parent widget
        """
        super().__init__(parent)

        self.source = source
        self._updated_data: Optional[dict] = None

        self._init_ui()
        self._connect_signals()
        self._load_source_data()

    def _init_ui(self):
        """Initialize the dialog UI."""
        self.setWindowTitle(f"Edit Source: {self.source.name}")
        self.setMinimumWidth(400)
        self.setModal(True)

        layout = QVBoxLayout(self)
        layout.setSpacing(15)
        layout.setContentsMargins(20, 20, 20, 20)

        # Source info group
        info_group = QGroupBox("Source Information")
        form_layout = QFormLayout(info_group)
        form_layout.setSpacing(10)

        # Name field (editable)
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("Enter a display name")
        form_layout.addRow("Name:", self.name_edit)

        # Type field (read-only)
        self.type_label = QLabel()
        self.type_label.setStyleSheet("color: #666666;")
        form_layout.addRow("Type:", self.type_label)

        # Path field (read-only)
        self.path_label = QLabel()
        self.path_label.setStyleSheet("color: #666666;")
        self.path_label.setWordWrap(True)
        form_layout.addRow("Path:", self.path_label)

        # Progress info
        self.progress_label = QLabel()
        self.progress_label.setStyleSheet("color: #666666;")
        form_layout.addRow("Progress:", self.progress_label)

        # Created at
        self.created_label = QLabel()
        self.created_label.setStyleSheet("color: #999999; font-size: 10px;")
        form_layout.addRow("Created:", self.created_label)

        # Last read
        self.last_read_label = QLabel()
        self.last_read_label.setStyleSheet("color: #999999; font-size: 10px;")
        form_layout.addRow("Last Read:", self.last_read_label)

        layout.addWidget(info_group)

        # Note about path
        note_label = QLabel(
            "Note: To change the file path, delete this source and add a new one."
        )
        note_label.setStyleSheet("color: #999999; font-style: italic; font-size: 11px;")
        note_label.setWordWrap(True)
        layout.addWidget(note_label)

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

    def _connect_signals(self):
        """Connect dialog signals."""
        self.cancel_btn.clicked.connect(self.reject)
        self.save_btn.clicked.connect(self._on_save_clicked)

    def _load_source_data(self):
        """Load source data into the form."""
        self.name_edit.setText(self.source.name)
        self.type_label.setText(self.source.type.upper())
        self.path_label.setText(self.source.path)

        # Format progress
        from core.config_manager import calculate_percentage
        percentage = calculate_percentage(self.source.progress, self.source.path)
        self.progress_label.setText(f"{percentage:.1f}% ({self.source.progress} bytes)")

        # Format timestamps
        self.created_label.setText(self._format_timestamp(self.source.created_at))
        self.last_read_label.setText(self._format_timestamp(self.source.last_read_at))

    def _format_timestamp(self, timestamp: str) -> str:
        """Format ISO timestamp to readable format."""
        if not timestamp:
            return "Never"
        try:
            from datetime import datetime
            dt = datetime.fromisoformat(timestamp)
            return dt.strftime("%Y-%m-%d %H:%M:%S")
        except (ValueError, TypeError):
            return timestamp

    def _on_save_clicked(self):
        """Handle save button click."""
        name = self.name_edit.text().strip()

        if not name:
            QMessageBox.warning(
                self,
                "Name Required",
                "Please enter a name for the source."
            )
            return

        # Check if name changed
        if name == self.source.name:
            # No changes
            self.reject()
            return

        self._updated_data = {'name': name}
        self.accept()

    def get_source_data(self) -> Optional[dict]:
        """
        Get the updated source data.

        Returns:
            Dictionary with updated fields, or None if cancelled
        """
        return self._updated_data
