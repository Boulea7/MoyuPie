"""
MoyuPie - Theme Manager Module
Manages light/dark theme switching and persistence

v1.6.0: Initial implementation
"""

import json
import logging
import sys
from pathlib import Path
from typing import Optional, Literal
from dataclasses import dataclass, asdict
from datetime import datetime

logger = logging.getLogger(__name__)

ThemeType = Literal["light", "dark", "system"]


@dataclass
class ThemeSettings:
    """User theme preferences"""
    current_theme: ThemeType = "system"
    follow_system: bool = True
    last_updated: str = ""


# ============================================================
# File paths
# ============================================================

def get_ui_settings_path() -> Path:
    r"""
    Get path to UI settings file.

    Returns:
        ~/.moyupie/ui_settings.json (macOS/Linux)
        %USERPROFILE%\.moyupie\ui_settings.json (Windows)
    """
    from core.config_manager import get_config_dir
    return get_config_dir() / "ui_settings.json"


# ============================================================
# Persistence
# ============================================================

def load_theme_settings() -> ThemeSettings:
    """Load theme settings from file"""
    path = get_ui_settings_path()

    if not path.exists():
        logger.debug("ui_settings.json not found, using defaults")
        return ThemeSettings()

    try:
        with open(path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        return ThemeSettings(
            current_theme=data.get('current_theme', 'system'),
            follow_system=data.get('follow_system', True),
            last_updated=data.get('last_updated', '')
        )
    except Exception as e:
        logger.error(f"Failed to load theme settings: {e}")
        return ThemeSettings()


def save_theme_settings(settings: ThemeSettings) -> bool:
    """
    Save theme settings to file (atomic write).

    Args:
        settings: ThemeSettings object

    Returns:
        True if successful
    """
    from core.config_manager import ensure_config_dir, _atomic_replace

    if not ensure_config_dir():
        return False

    path = get_ui_settings_path()
    tmp_path = path.with_suffix('.tmp')

    try:
        settings.last_updated = datetime.now().isoformat()

        data = asdict(settings)

        with open(tmp_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
            f.flush()
            import os
            os.fsync(f.fileno())

        # Atomic rename
        if not _atomic_replace(tmp_path, path):
            return False

        logger.info(f"Theme settings saved: {settings.current_theme}")
        return True

    except Exception as e:
        logger.error(f"Failed to save theme settings: {e}")
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except Exception:
                pass
        return False


# ============================================================
# Theme detection
# ============================================================

def detect_system_theme() -> Literal["light", "dark"]:
    """
    Detect system theme preference.

    Returns:
        "light" or "dark"
    """
    if sys.platform == "darwin":
        # macOS: Check user defaults
        try:
            import subprocess
            result = subprocess.run(
                ["defaults", "read", "-g", "AppleInterfaceStyle"],
                capture_output=True,
                text=True,
                timeout=1
            )
            # If "Dark" is returned, system is in dark mode
            if result.returncode == 0 and "Dark" in result.stdout:
                return "dark"
            return "light"
        except Exception:
            return "light"

    elif sys.platform == "win32":
        # Windows 10+: Check registry
        try:
            import winreg
            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
            )
            value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
            winreg.CloseKey(key)
            # 0 = dark mode, 1 = light mode
            return "dark" if value == 0 else "light"
        except Exception:
            return "light"

    else:
        # Linux/other: No reliable detection, default to light
        return "light"


def get_effective_theme() -> Literal["light", "dark"]:
    """
    Get the effective theme to apply.

    Returns:
        "light" or "dark" (resolved from "system" if needed)
    """
    settings = load_theme_settings()

    if settings.current_theme == "system" or settings.follow_system:
        return detect_system_theme()

    return settings.current_theme


# ============================================================
# QSS Style Sheets
# ============================================================

def get_light_stylesheet() -> str:
    """Get light theme stylesheet (QSS)"""
    return """
/* MoyuPie Light Theme */

QMainWindow {
    background-color: #ffffff;
    color: #000000;
}

QWidget {
    background-color: #ffffff;
    color: #000000;
}

QGroupBox {
    border: 1px solid #ddd;
    border-radius: 4px;
    margin-top: 10px;
    padding-top: 10px;
    font-weight: bold;
}

QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    padding: 0 5px;
    color: #000000;
}

QListWidget {
    border: 1px solid #ddd;
    border-radius: 4px;
    background-color: #ffffff;
    color: #000000;
}

QListWidget::item {
    border-bottom: 1px solid #eee;
    padding: 2px;
}

QListWidget::item:selected {
    background-color: transparent;
}

QPushButton {
    background-color: #f0f0f0;
    border: 1px solid #ccc;
    border-radius: 4px;
    padding: 5px 10px;
    color: #000000;
}

QPushButton:hover {
    background-color: #e0e0e0;
}

QPushButton:pressed {
    background-color: #d0d0d0;
}

QPushButton:disabled {
    background-color: #f5f5f5;
    color: #999999;
}

QLineEdit, QSpinBox, QDoubleSpinBox {
    border: 1px solid #ccc;
    border-radius: 4px;
    padding: 4px;
    background-color: #ffffff;
    color: #000000;
}

QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus {
    border: 1px solid #4CAF50;
}

QLabel {
    color: #000000;
}

QProgressBar {
    border: 1px solid #ccc;
    border-radius: 4px;
    background-color: #f0f0f0;
    text-align: center;
    color: #000000;
}

QProgressBar::chunk {
    background-color: #4CAF50;
    border-radius: 3px;
}

QMenuBar {
    background-color: #ffffff;
    color: #000000;
}

QMenuBar::item {
    background-color: transparent;
    padding: 4px 8px;
}

QMenuBar::item:selected {
    background-color: #e0e0e0;
}

QMenu {
    background-color: #ffffff;
    color: #000000;
    border: 1px solid #ccc;
}

QMenu::item:selected {
    background-color: #e0e0e0;
}
"""


def get_dark_stylesheet() -> str:
    """Get dark theme stylesheet (QSS)"""
    return """
/* MoyuPie Dark Theme */

QMainWindow {
    background-color: #2b2b2b;
    color: #e0e0e0;
}

QWidget {
    background-color: #2b2b2b;
    color: #e0e0e0;
}

QGroupBox {
    border: 1px solid #444;
    border-radius: 4px;
    margin-top: 10px;
    padding-top: 10px;
    font-weight: bold;
    color: #e0e0e0;
}

QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    padding: 0 5px;
    color: #e0e0e0;
}

QListWidget {
    border: 1px solid #444;
    border-radius: 4px;
    background-color: #1e1e1e;
    color: #e0e0e0;
}

QListWidget::item {
    border-bottom: 1px solid #333;
    padding: 2px;
}

QListWidget::item:selected {
    background-color: transparent;
}

QPushButton {
    background-color: #3c3c3c;
    border: 1px solid #555;
    border-radius: 4px;
    padding: 5px 10px;
    color: #e0e0e0;
}

QPushButton:hover {
    background-color: #4a4a4a;
}

QPushButton:pressed {
    background-color: #555;
}

QPushButton:disabled {
    background-color: #333;
    color: #666;
}

QLineEdit, QSpinBox, QDoubleSpinBox {
    border: 1px solid #555;
    border-radius: 4px;
    padding: 4px;
    background-color: #1e1e1e;
    color: #e0e0e0;
}

QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus {
    border: 1px solid #4CAF50;
}

QLabel {
    color: #e0e0e0;
}

QProgressBar {
    border: 1px solid #555;
    border-radius: 4px;
    background-color: #3c3c3c;
    text-align: center;
    color: #e0e0e0;
}

QProgressBar::chunk {
    background-color: #4CAF50;
    border-radius: 3px;
}

QMenuBar {
    background-color: #2b2b2b;
    color: #e0e0e0;
}

QMenuBar::item {
    background-color: transparent;
    padding: 4px 8px;
}

QMenuBar::item:selected {
    background-color: #3c3c3c;
}

QMenu {
    background-color: #2b2b2b;
    color: #e0e0e0;
    border: 1px solid #444;
}

QMenu::item:selected {
    background-color: #3c3c3c;
}

/* Dark mode specific adjustments */
QLabel[styleSheet*="color: gray"] {
    color: #999 !important;
}

QLabel[styleSheet*="color: #999999"] {
    color: #777 !important;
}

/* Active source background in dark mode */
QWidget[styleSheet*="#E3F2FD"] {
    background-color: #1a3a52;
}
"""


def apply_theme(app, theme: Literal["light", "dark"]) -> None:
    """
    Apply theme to application.

    Args:
        app: QApplication instance
        theme: "light" or "dark"
    """
    if theme == "light":
        app.setStyleSheet(get_light_stylesheet())
    else:
        app.setStyleSheet(get_dark_stylesheet())

    logger.info(f"Applied {theme} theme")
