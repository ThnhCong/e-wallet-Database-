"""Load GUI theme files and the user's chosen background colour.

The background colour is stored per user on this computer (QSettings) so it survives restarts.
A light colour uses light.qss as the base, a dark colour uses dark.qss, so text stays readable.
"""
import re
from pathlib import Path

from PySide6.QtCore import QSettings
from PySide6.QtGui import QColor

_THEME_DIR = Path(__file__).resolve().parent
DEFAULT_BACKGROUND = "#F3F8F5"

# (label, background colour) - offered as one-click choices in Settings.
PRESETS = [
    ("Mint", "#F3F8F5"),
    ("White", "#FFFFFF"),
    ("Sky", "#EAF2FB"),
    ("Sand", "#F8F3EA"),
    ("Lavender", "#F1EEFA"),
    ("Forest night", "#0C1913"),
    ("Charcoal", "#1A1D23"),
]

_HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")


def _settings():
    return QSettings("Aurelia", "EWallet")


def is_dark(color_hex):
    c = QColor(color_hex)
    # perceived luminance (0..255)
    return (0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue()) < 128


def normalize_color(value):
    """Return '#RRGGBB' (upper case) or None when the value is not a valid colour."""
    v = (value or "").strip()
    return v.upper() if _HEX.match(v) else None


def saved_background():
    color = normalize_color(str(_settings().value("theme/background", "")))
    return color or DEFAULT_BACKGROUND


def save_background(color_hex):
    _settings().setValue("theme/background", normalize_color(color_hex) or DEFAULT_BACKGROUND)


def build_stylesheet(background):
    color = normalize_color(background) or DEFAULT_BACKGROUND
    base = "dark" if is_dark(color) else "light"
    try:
        stylesheet = (_THEME_DIR / f"{base}.qss").read_text(encoding="utf-8")
    except FileNotFoundError:
        stylesheet = ""
    return stylesheet + f"\nQMainWindow, QStackedWidget {{ background: {color}; }}\n"


def apply_background(app, color_hex, save=True):
    """Re-skin the whole application with the given background colour."""
    color = normalize_color(color_hex) or DEFAULT_BACKGROUND
    app.setStyleSheet(build_stylesheet(color))
    if save:
        save_background(color)
    return color


def apply_theme(app, name="light"):
    """Start-up entry point: apply the saved background (falls back to the bundled theme `name`)."""
    saved = str(_settings().value("theme/background", ""))
    if normalize_color(saved):
        apply_background(app, saved, save=False)
        return
    try:
        stylesheet = (_THEME_DIR / f"{name}.qss").read_text(encoding="utf-8")
    except FileNotFoundError:
        stylesheet = ""
    app.setStyleSheet(stylesheet)
