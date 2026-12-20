"""Load GUI theme files and the user's chosen background colour.

The background colour is stored per user on this computer (QSettings) so it survives restarts.
A light colour uses light.qss as the base, a dark colour uses dark.qss, and text/surface
colours are dynamically adapted from the background so fonts always stay crisp and readable.
"""
import re
from pathlib import Path

from PySide6.QtCore import QSettings
from PySide6.QtGui import QColor

_THEME_DIR = Path(__file__).resolve().parent
DEFAULT_BACKGROUND = "#F3F8F5"

# (label, background colour) - offered as one-click choices in My account -> Appearance.
PRESETS = [
    ("Mint", "#F3F8F5"),
    ("White", "#FFFFFF"),
    ("Ocean blue", "#DCEBFF"),
    ("Sky", "#EAF2FB"),
    ("Sand", "#F8F3EA"),
    ("Lavender", "#F1EEFA"),
    ("Soft rose", "#FBECEF"),
    ("Forest night", "#0C1913"),
    ("Midnight blue", "#0F1E33"),
    ("Charcoal", "#1A1D23"),
]

_HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")


def _settings():
    return QSettings("Aurelia", "EWallet")


def _key(user_id=None):
    return f"theme/background/user_{user_id}" if user_id is not None else "theme/background"


def _mix(hex_a, hex_b, ratio):
    """Linearly mix two RGB hex colours (ratio=0 -> hex_a, ratio=1 -> hex_b)."""
    a, b = QColor(hex_a), QColor(hex_b)
    r = round(a.red() + (b.red() - a.red()) * ratio)
    g = round(a.green() + (b.green() - a.green()) * ratio)
    bl = round(a.blue() + (b.blue() - a.blue()) * ratio)
    return QColor(r, g, bl).name().upper()


def _hsl_hex(h, s, l):
    return QColor.fromHslF(h % 1.0, max(0.0, min(1.0, s)), max(0.0, min(1.0, l))).name().upper()


def is_dark(color_hex):
    c = QColor(color_hex)
    # perceived luminance (0..255)
    return (0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue()) < 128


def normalize_color(value):
    """Return '#RRGGBB' (upper case) or None when the value is not a valid colour."""
    v = (value or "").strip()
    return v.upper() if _HEX.match(v) else None


def saved_background(user_id=None):
    color = normalize_color(str(_settings().value(_key(user_id), "")))
    return color or DEFAULT_BACKGROUND


def save_background(color_hex, user_id=None):
    _settings().setValue(_key(user_id), normalize_color(color_hex) or DEFAULT_BACKGROUND)


def compute_palette(background):
    """Compute contrast-safe font and surface colours derived from the background colour."""
    bg = normalize_color(background) or DEFAULT_BACKGROUND
    c = QColor(bg)
    h = c.hslHueF()
    s = c.hslSaturationF()
    achromatic = h < 0 or s < 0.08
    if h < 0:
        h = 0.42  # subtle emerald fallback for pure white / neutral grey

    if is_dark(bg):
        text_primary = _hsl_hex(h, 0.0 if achromatic else min(s * 0.25, 0.18), 0.94)
        text_section = _hsl_hex(h, 0.0 if achromatic else min(s * 0.25, 0.20), 0.85)
        text_muted = _hsl_hex(h, 0.0 if achromatic else min(s * 0.22, 0.22), 0.70)
        surface = _mix(bg, "#FFFFFF", 0.06)
        surface_alt = _mix(bg, "#FFFFFF", 0.10)
        input_bg = _mix(bg, "#000000", 0.22)
        border = _mix(bg, "#FFFFFF", 0.18)
        sidebar_bg = _mix(bg, "#000000", 0.36)
        sidebar_text = text_primary
        sidebar_section = text_muted
        sidebar_hover = _mix(bg, "#FFFFFF", 0.14)
        sidebar_checked = _mix(bg, "#FFFFFF", 0.22)
        return {
            "bg": bg, "dark": True,
            "text_primary": text_primary, "text_section": text_section, "text_muted": text_muted,
            "surface": surface, "surface_alt": surface_alt, "input_bg": input_bg, "border": border,
            "sidebar_bg": sidebar_bg, "sidebar_text": sidebar_text, "sidebar_section": sidebar_section,
            "sidebar_hover": sidebar_hover, "sidebar_checked": sidebar_checked,
        }

    # Light background: crisp dark ink tinted subtly to match the background hue.
    text_primary = _hsl_hex(h, 0.0 if achromatic else min(s * 0.42, 0.34), 0.13)
    text_section = _hsl_hex(h, 0.0 if achromatic else min(s * 0.40, 0.32), 0.24)
    text_muted = _hsl_hex(h, 0.0 if achromatic else min(s * 0.32, 0.24), 0.36)
    surface = "#FFFFFF"
    surface_alt = _mix(bg, "#FFFFFF", 0.55)
    input_bg = "#FFFFFF"
    border = _mix(bg, text_muted, 0.20)
    if achromatic:
        sidebar_bg = "#102F25"
        sidebar_hover = "#1B4937"
        sidebar_checked = "#1D6044"
        sidebar_text = "#DCEEE5"
        sidebar_section = "#8FB8A6"
    else:
        sidebar_bg = _hsl_hex(h, min(max(s * 0.55, 0.22), 0.48), 0.15)
        sidebar_hover = _mix(sidebar_bg, "#FFFFFF", 0.12)
        sidebar_checked = _mix(sidebar_bg, "#FFFFFF", 0.22)
        sidebar_text = _hsl_hex(h, min(s * 0.25, 0.18), 0.90)
        sidebar_section = _hsl_hex(h, min(s * 0.25, 0.20), 0.72)

    return {
        "bg": bg, "dark": False,
        "text_primary": text_primary, "text_section": text_section, "text_muted": text_muted,
        "surface": surface, "surface_alt": surface_alt, "input_bg": input_bg, "border": border,
        "sidebar_bg": sidebar_bg, "sidebar_text": sidebar_text, "sidebar_section": sidebar_section,
        "sidebar_hover": sidebar_hover, "sidebar_checked": sidebar_checked,
    }


def build_stylesheet(background):
    p = compute_palette(background)
    base = "dark" if p["dark"] else "light"
    try:
        stylesheet = (_THEME_DIR / f"{base}.qss").read_text(encoding="utf-8")
    except FileNotFoundError:
        stylesheet = ""

    overrides = f"""
/* Dynamic contrast-safe palette for background {p['bg']} */
QWidget {{ color: {p['text_primary']}; }}
QMainWindow, QStackedWidget {{ background: {p['bg']}; }}
QWidget#PageSurface {{ background: transparent; }}
QLabel#PageTitle, QLabel#HeaderTitle, QLabel#MetricValue, QLabel#AuthTitle {{ color: {p['text_primary']}; }}
QLabel#SectionLabel {{ color: {p['text_section']}; }}
QLabel#MutedLabel {{ color: {p['text_muted']}; }}
QLabel#DetailValue {{ color: {p['text_primary']}; background: {p['surface_alt']}; border: 1px solid {p['border']}; }}
QFrame#AppHeader, QFrame#AuthCard, QFrame#BalanceCard {{ background: {p['surface']}; border: 1px solid {p['border']}; }}
QFrame#Sidebar {{ background: {p['sidebar_bg']}; }}
QFrame#Sidebar QScrollArea, QWidget#SidebarViewport, QWidget#SidebarMenu {{ background: transparent; border: none; }}
QFrame#Sidebar QScrollBar::handle:vertical {{ background: {p['sidebar_checked']}; border-radius: 4px; }}
QLabel#UserBadge, QPushButton#UserBadge {{ color: {'#B6F0CD' if p['dark'] else '#176B43'}; }}
QLabel#Brand, QLabel#HeroTitle, QLabel#AuthBrand, QLabel#AuthHeroTitle {{ color: #FFFFFF; }}
QLabel#BrandCaption, QLabel#SidebarFooter, QLabel#NavSection {{ color: {p['sidebar_section']}; }}
QLabel#HeroEyebrow, QLabel#AuthEyebrow {{ color: #D4F5E2; }}
QLabel#HeroSubtitle, QLabel#AuthHeroText {{ color: #EAF9F0; }}
QPushButton#NavButton {{ color: {p['sidebar_text']}; background: transparent; }}
QPushButton#NavButton:hover {{ background: {p['sidebar_hover']}; color: #FFFFFF; }}
QPushButton#NavButton:checked {{ background: {p['sidebar_checked']}; color: #FFFFFF; border-left: 3px solid #5BE0A0; padding-left: 9px; }}
QPushButton#LogoutButton {{ color: #FFC7C4; }}
QPushButton#LogoutButton:hover {{ color: #FFFFFF; }}
QPushButton#PrimaryButton {{ color: #FFFFFF; }}
QLineEdit, QComboBox, QDateEdit, QDoubleSpinBox, QSpinBox {{ background: {p['input_bg']}; color: {p['text_primary']}; border: 1px solid {p['border']}; }}
QTableWidget {{ background: {p['surface']}; alternate-background-color: {p['surface_alt']}; color: {p['text_primary']}; border: 1px solid {p['border']}; }}
QHeaderView::section {{ background: {p['surface_alt']}; color: {p['text_section']}; }}
QTabWidget::pane {{ background: {p['surface']}; border: 1px solid {p['border']}; border-radius: 16px; top: -1px; }}
QTabBar::tab {{ background: transparent; color: {p['text_muted']}; padding: 10px 18px; margin-right: 4px; border-top-left-radius: 10px; border-top-right-radius: 10px; font-weight: 700; }}
QTabBar::tab:hover {{ background: {p['surface_alt']}; color: {p['text_primary']}; }}
QTabBar::tab:selected {{ background: {p['surface']}; color: {p['text_primary']}; border: 1px solid {p['border']}; border-bottom-color: {p['surface']}; }}
QMessageBox {{ background: {p['surface']}; color: {p['text_primary']}; }}
QMessageBox QLabel {{ color: {p['text_primary']}; }}
"""
    return stylesheet + overrides


def apply_background(app, color_hex, save=True, user_id=None):
    """Re-skin the whole application with the given background colour."""
    color = normalize_color(color_hex) or DEFAULT_BACKGROUND
    app.setStyleSheet(build_stylesheet(color))
    if save:
        save_background(color, user_id=user_id)
    return color


def apply_theme(app, name="light", user_id=None):
    """Start-up / logout entry point: apply saved background for `user_id` or default theme."""
    saved = str(_settings().value(_key(user_id), ""))
    if normalize_color(saved):
        apply_background(app, saved, save=False)
        return
    apply_background(app, DEFAULT_BACKGROUND if name == "light" else "#0C1913", save=False)
