"""Visual theme: design tokens, bundled fonts, and the application stylesheet.

Everything visual lives here so views only set semantic hooks
(`objectName` / dynamic properties such as `variant="danger"`) instead of
hardcoding colours. Tuned for a forensics/security tool (dark by default, or
light via ``APP_THEME=light``): graphite surfaces, high-contrast primary
actions, one sage accent for selection and the intact hash chain, amber for
attention, and red reserved strictly for destructive actions and failures.

Fonts (Fira Sans / Fira Code, SIL OFL — see assets/fonts/OFL.txt) are
loaded from the bundled assets; if they're missing the app falls back to
the platform UI and monospace fonts rather than failing.
"""
from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette
from PySide6.QtWidgets import QApplication

from app.utils.logging_setup import get_logger

logger = get_logger(__name__)

_ASSETS_DIR = Path(__file__).parent / "assets"
_FONTS_DIR = _ASSETS_DIR / "fonts"
_ICONS_DIR = _ASSETS_DIR / "icons"

# --- Tokens -----------------------------------------------------------------

_DARK_COLORS = {
    # Graphite ramp: an evidence room at night. Surfaces stay grey so the
    # content (device verdicts, the hash chain, the wipe log) carries meaning.
    "bg": "#141415",
    "sidebar": "#0F0F10",
    "surface": "#19191B",
    "surface_alt": "#1E1E20",
    "surface_raised": "#232325",
    "border": "#29292C",
    "border_strong": "#36363A",
    "border_hover": "#444449",
    "nav_checked_top": "#303033",
    "button_hover": "#2A2A2D",
    "button_pressed": "#1E1E20",
    "scrollbar_hover": "#4A4A4F",
    "text": "#EDEDED",
    "text_muted": "#A1A1A6",
    "text_subtle": "#85858B",
    # Primary actions are off-white with dark text, not a coloured button.
    "primary": "#E8E8E6",
    "primary_hover": "#FFFFFF",
    "primary_pressed": "#CFCFCC",
    "primary_soft": "#26282A",
    "on_primary": "#141415",
    # One accent, sage like an instrument readout: selection, focus, progress, "intact".
    "seal": "#8FC1A9",
    "seal_soft": "#1B2622",
    "seal_checked": "#3E6B58",
    "accent": "#E0A640",
    "accent_soft": "#2A2316",
    "accent_border": "#4A3B1E",
    "accent_text": "#EBCB8F",
    "danger": "#C9363C",
    "danger_hover": "#B12E34",
    "danger_pressed": "#97272C",
    "danger_soft": "#2A1A1B",
    "danger_border": "#4A2629",
    "danger_callout_text": "#EFA3A6",
    "on_danger": "#FFFFFF",
    "success": "#4CC38A",
    "success_soft": "#16261E",
    "danger_text": "#E5686D",
    "primary_text": "#8FC1A9",
    "info": "#A1A1A6",
    "info_soft": "#232325",
    "selection": "#2B302E",
    "log_bg": "#0F0F10",
    "log_text": "#C9C9C6",
}

_LIGHT_COLORS = {
    # Graphite ramp on near-white surfaces, tuned for screen readability and
    # crisp grayscale print. Every text/background pair meets WCAG AA (>= 4.5:1).
    "bg": "#F6F6F7",
    "sidebar": "#EFEFF1",
    "surface": "#FFFFFF",
    "surface_alt": "#F4F4F6",
    "surface_raised": "#E9E9EC",
    "border": "#DFDFE3",
    "border_strong": "#C4C4CA",
    "border_hover": "#9E9EA7",
    "nav_checked_top": "#D8D8DE",
    "button_hover": "#DFDFE4",
    "button_pressed": "#D5D5DB",
    "scrollbar_hover": "#9E9EA7",
    "text": "#18181B",
    "text_muted": "#52525B",
    "text_subtle": "#5B5B63",
    # Primary actions invert cleanly: near-black with off-white text.
    "primary": "#18181B",
    "primary_hover": "#2B2B30",
    "primary_pressed": "#09090B",
    "primary_soft": "#E3ECE7",
    "on_primary": "#F8F8F7",
    # Darkened sage accent for >= 4.5:1 contrast on white/light surfaces.
    "seal": "#2A6F52",
    "seal_soft": "#E4F0EA",
    "seal_checked": "#2A6F52",
    "accent": "#925800",
    "accent_soft": "#FDF3DC",
    "accent_border": "#E3C27A",
    "accent_text": "#6E4200",
    "danger": "#C5282F",
    "danger_hover": "#A82026",
    "danger_pressed": "#8D1A1F",
    "danger_soft": "#FDECEC",
    "danger_border": "#EAB8BA",
    "danger_callout_text": "#8E1B20",
    "on_danger": "#FFFFFF",
    "success": "#1E6F49",
    "success_soft": "#E4F4EC",
    "danger_text": "#B42329",
    "primary_text": "#235A43",
    "info": "#4A4A52",
    "info_soft": "#E9E9EC",
    "selection": "#DCE8E2",
    "log_bg": "#F4F4F6",
    "log_text": "#1F1F23",
}

COLORS: dict[str, str] = {}
TONE_COLORS: dict[str, tuple[str, str]] = {}


def active_theme() -> str:
    """Return 'light' when APP_THEME=light (case-insensitive), else 'dark'."""
    return "light" if os.environ.get("APP_THEME", "dark").strip().lower() == "light" else "dark"


def _sync_theme_tokens(theme_name: str | None = None) -> str:
    name = "light" if (theme_name or active_theme()) == "light" else "dark"
    palette = _LIGHT_COLORS if name == "light" else _DARK_COLORS
    COLORS.clear()
    COLORS.update(palette)
    TONE_COLORS.clear()
    TONE_COLORS.update(
        {
            "neutral": (COLORS["text_muted"], COLORS["surface_raised"]),
            "info": (COLORS["info"], COLORS["info_soft"]),
            "success": (COLORS["success"], COLORS["success_soft"]),
            "warning": (COLORS["accent"], COLORS["accent_soft"]),
            "danger": (COLORS["danger_text"], COLORS["danger_soft"]),
            "primary": (COLORS["primary_text"], COLORS["primary_soft"]),
        }
    )
    return name


_sync_theme_tokens()

RADIUS = {"sm": 6, "md": 8, "lg": 12}

UI_FONT_FALLBACKS = ["Fira Sans", ".AppleSystemUIFont", "Segoe UI", "Helvetica Neue", "Arial"]
MONO_FONT_FALLBACKS = ["Fira Code", "SF Mono", "Menlo", "Consolas", "DejaVu Sans Mono", "monospace"]


def _css_family(families: list[str]) -> str:
    return ", ".join(f'"{f}"' for f in families)


def load_fonts() -> None:
    if not _FONTS_DIR.is_dir():
        logger.info("bundled fonts not found at %s; using system fonts", _FONTS_DIR)
        return
    for font_file in sorted(_FONTS_DIR.glob("*.ttf")):
        if QFontDatabase.addApplicationFont(str(font_file)) < 0:
            logger.warning("could not load font %s", font_file.name)


def mono_font(pixel_size: int = 12) -> QFont:
    font = QFont()
    font.setFamilies(MONO_FONT_FALLBACKS)
    font.setStyleHint(QFont.Monospace)
    font.setPixelSize(pixel_size)
    return font


def build_stylesheet() -> str:
    _sync_theme_tokens()
    c = COLORS
    ui = _css_family(UI_FONT_FALLBACKS)
    mono = _css_family(MONO_FONT_FALLBACKS)
    check_icon = (_ICONS_DIR / "check.svg").as_posix()
    return f"""
* {{
    font-family: {ui};
    font-size: 13px;
    color: {c['text']};
    outline: none;
}}
QMainWindow, QWidget#AppRoot, QStackedWidget#Pages, QWidget#Page, QScrollArea#PageScroll {{
    background: {c['bg']};
}}
QToolTip {{
    background: {c['surface_raised']};
    color: {c['text']};
    border: 1px solid {c['border_strong']};
    padding: 6px 8px;
    border-radius: {RADIUS['sm']}px;
}}

/* ---------- Sidebar ---------- */
QFrame#Sidebar {{
    background: {c['sidebar']};
    border-right: 1px solid {c['border']};
}}
QLabel#BrandTitle {{
    font-size: 15px;
    font-weight: 600;
}}
QLabel#BrandSubtitle, QLabel#SidebarSection, QLabel#SidebarFooter {{
    color: {c['text_subtle']};
    font-size: 11px;
}}
QLabel#SidebarSection {{
    font-weight: 500;
    padding: 0 12px;
}}
QLabel#BrandMark {{
    background: transparent;
    border: 1px solid {c['border_strong']};
    border-radius: 8px;
    color: {c['text']};
    font-family: {mono};
    font-size: 11px;
}}
QPushButton[nav="true"] {{
    text-align: left;
    padding: 8px 12px;
    border: none;
    border-radius: {RADIUS['md']}px;
    background: transparent;
    color: {c['text_muted']};
    font-size: 13px;
    font-weight: 500;
}}
QPushButton[nav="true"]:hover {{
    background: {c['surface_alt']};
    color: {c['text']};
}}
QPushButton[nav="true"]:checked {{
    background: {c['surface_raised']};
    color: {c['text']};
    border-top: 1px solid {c['nav_checked_top']};
}}
QPushButton[nav="true"]:focus {{
    border: 1px solid {c['seal']};
}}

/* ---------- Page header ---------- */
QLabel#PageTitle {{
    font-size: 24px;
    font-weight: 500;
}}
QLabel#PageSubtitle {{
    color: {c['text_muted']};
    font-size: 13px;
}}

/* ---------- Cards ---------- */
QFrame#Card {{
    background: {c['surface']};
    border: 1px solid {c['border']};
    border-radius: {RADIUS['lg']}px;
}}
QLabel#CardTitle {{
    font-size: 14px;
    font-weight: 600;
}}
QLabel#CardSubtitle, QLabel#Hint {{
    color: {c['text_muted']};
    font-size: 12px;
}}
QLabel#FieldLabel {{
    color: {c['text_muted']};
    font-size: 12px;
    font-weight: 500;
}}
QFrame#StatTile {{
    background: {c['surface']};
    border: 1px solid {c['border']};
    border-radius: {RADIUS['lg']}px;
}}
QLabel#StatLabel {{
    color: {c['text_muted']};
    font-size: 12px;
    font-weight: 500;
}}
QLabel#StatValue {{
    font-family: {mono};
    font-size: 26px;
    font-weight: 400;
}}
QLabel#StatCaption {{
    color: {c['text_subtle']};
    font-size: 11px;
}}
QFrame#Callout {{
    background: {c['accent_soft']};
    border: 1px solid {c['accent_border']};
    border-radius: {RADIUS['md']}px;
}}
QFrame#Callout QLabel {{
    color: {c['accent_text']};
    font-size: 12px;
}}
QFrame#DangerCallout {{
    background: {c['danger_soft']};
    border: 1px solid {c['danger_border']};
    border-radius: {RADIUS['md']}px;
}}
QFrame#DangerCallout QLabel {{
    color: {c['danger_callout_text']};
}}

/* ---------- Buttons ---------- */
QPushButton {{
    background: {c['surface_raised']};
    border: 1px solid {c['border_strong']};
    border-radius: {RADIUS['md']}px;
    padding: 8px 14px;
    min-height: 20px;
    font-weight: 500;
}}
QPushButton:hover {{
    background: {c['button_hover']};
    border-color: {c['border_hover']};
}}
QPushButton:pressed {{
    background: {c['button_pressed']};
}}
QPushButton:focus {{
    border: 1px solid {c['seal']};
}}
QPushButton:disabled {{
    color: {c['text_subtle']};
    background: {c['surface_alt']};
    border-color: {c['border']};
}}
QPushButton[variant="primary"] {{
    background: {c['primary']};
    border: 1px solid {c['primary']};
    color: {c['on_primary']};
    font-weight: 500;
}}
QPushButton[variant="primary"]:hover {{
    background: {c['primary_hover']};
    border-color: {c['primary_hover']};
}}
QPushButton[variant="primary"]:pressed {{
    background: {c['primary_pressed']};
}}
QPushButton[variant="danger"] {{
    background: {c['danger']};
    border: 1px solid {c['danger']};
    color: {c['on_danger']};
    font-weight: 500;
}}
QPushButton[variant="danger"]:hover {{
    background: {c['danger_hover']};
    border-color: {c['danger_hover']};
}}
QPushButton[variant="danger"]:pressed {{
    background: {c['danger_pressed']};
}}
QPushButton[variant="danger"]:disabled, QPushButton[variant="primary"]:disabled {{
    background: {c['surface_alt']};
    border-color: {c['border']};
    color: {c['text_subtle']};
}}
QPushButton[variant="ghost"] {{
    background: transparent;
    border: 1px solid transparent;
    color: {c['text_muted']};
}}
QPushButton[variant="ghost"]:hover {{
    background: {c['surface_alt']};
    color: {c['text']};
}}
QPushButton[size="lg"] {{
    padding: 11px 18px;
    font-size: 14px;
}}

/* ---------- Inputs ---------- */
QLineEdit, QComboBox, QSpinBox {{
    background: {c['surface_alt']};
    border: 1px solid {c['border_strong']};
    border-radius: {RADIUS['md']}px;
    padding: 7px 10px;
    min-height: 20px;
    selection-background-color: {c['selection']};
}}
QLineEdit:hover, QComboBox:hover {{
    border-color: {c['border_hover']};
}}
QLineEdit:focus, QComboBox:focus {{
    border: 1px solid {c['seal']};
}}
QComboBox::drop-down {{
    border: none;
    width: 24px;
}}
QComboBox QAbstractItemView {{
    background: {c['surface_raised']};
    border: 1px solid {c['border_strong']};
    selection-background-color: {c['selection']};
    padding: 4px;
}}
QCheckBox {{
    spacing: 8px;
}}
QCheckBox::indicator {{
    width: 16px;
    height: 16px;
    border-radius: 4px;
    border: 1px solid {c['border_strong']};
    background: {c['surface_alt']};
}}
QCheckBox::indicator:hover {{
    border-color: {c['seal']};
}}
QCheckBox::indicator:checked {{
    background: {c['seal_checked']};
    border-color: {c['seal']};
    image: url({check_icon});
}}

/* ---------- Tables & lists ---------- */
QTableWidget, QTableView, QListWidget {{
    background: {c['surface']};
    alternate-background-color: {c['surface_alt']};
    border: 1px solid {c['border']};
    border-radius: {RADIUS['md']}px;
    gridline-color: transparent;
    selection-background-color: {c['selection']};
    selection-color: {c['text']};
}}
QTableWidget::item, QTableView::item {{
    padding: 0 8px;
    border: none;
}}
QTableWidget::item:selected, QTableView::item:selected {{
    background: {c['selection']};
}}
QListWidget {{
    padding: 4px;
}}
QListWidget::item {{
    padding: 8px 10px;
    border-radius: {RADIUS['sm']}px;
}}
QListWidget::item:hover {{
    background: {c['surface_alt']};
}}
QListWidget::item:selected {{
    background: {c['selection']};
    color: {c['text']};
}}
QHeaderView::section {{
    background: {c['surface_alt']};
    color: {c['text_muted']};
    border: none;
    border-bottom: 1px solid {c['border']};
    padding: 8px;
    font-size: 12px;
    font-weight: 500;
}}
QTableCornerButton::section {{
    background: {c['surface_alt']};
    border: none;
}}

/* ---------- Tabs ---------- */
QTabWidget::pane {{
    border: none;
    top: -1px;
}}
QTabBar {{
    qproperty-drawBase: 0;
}}
QTabBar::tab {{
    background: transparent;
    color: {c['text_muted']};
    padding: 8px 14px;
    margin-right: 4px;
    border: none;
    border-bottom: 2px solid transparent;
    font-weight: 500;
}}
QTabBar::tab:hover {{
    color: {c['text']};
}}
QTabBar::tab:selected {{
    color: {c['text']};
    border-bottom: 2px solid {c['seal']};
}}

/* ---------- Qt's own file dialog (used on every OS) ---------- */
QFileDialog QTreeView, QFileDialog QListView, QTreeView, QListView {{
    background: {c['surface']};
    alternate-background-color: {c['surface_alt']};
    border: 1px solid {c['border']};
    border-radius: {RADIUS['md']}px;
    selection-background-color: {c['selection']};
    selection-color: {c['text']};
}}
QTreeView::item, QListView::item {{
    padding: 4px 6px;
}}
QTreeView::item:hover, QListView::item:hover {{
    background: {c['surface_alt']};
}}
QTreeView::item:selected, QListView::item:selected {{
    background: {c['selection']};
    color: {c['text']};
}}
QFileDialog QListView#sidebar {{
    background: {c['sidebar']};
}}
QToolButton {{
    background: {c['surface_raised']};
    border: 1px solid {c['border_strong']};
    border-radius: {RADIUS['sm']}px;
    padding: 4px;
}}
QToolButton:hover {{
    background: {c['button_hover']};
}}
QToolButton:disabled {{
    background: {c['surface_alt']};
    border-color: {c['border']};
}}
QMenu {{
    background: {c['surface_raised']};
    border: 1px solid {c['border_strong']};
    padding: 4px;
}}
QMenu::item {{
    padding: 6px 18px;
    border-radius: {RADIUS['sm']}px;
}}
QMenu::item:selected {{
    background: {c['selection']};
}}

/* ---------- Progress & log ---------- */
QProgressBar {{
    background: {c['surface_alt']};
    border: none;
    border-radius: 3px;
    max-height: 6px;
    min-height: 6px;
    text-align: center;
    color: transparent;
}}
QProgressBar::chunk {{
    background: {c['seal']};
    border-radius: 3px;
}}
QPlainTextEdit#Log {{
    background: {c['log_bg']};
    border: 1px solid {c['border']};
    border-radius: {RADIUS['md']}px;
    padding: 8px;
    font-family: {mono};
    font-size: 12px;
    color: {c['log_text']};
    selection-background-color: {c['selection']};
}}
QLabel#StatusText {{
    font-weight: 500;
}}
QLabel#Mono {{
    font-family: {mono};
    font-size: 12px;
}}

/* ---------- Scrollbars ---------- */
QScrollBar:vertical {{
    background: transparent;
    width: 10px;
    margin: 2px;
}}
QScrollBar::handle:vertical {{
    background: {c['border_strong']};
    border-radius: 3px;
    min-height: 28px;
}}
QScrollBar::handle:vertical:hover {{
    background: {c['scrollbar_hover']};
}}
QScrollBar:horizontal {{
    background: transparent;
    height: 10px;
    margin: 2px;
}}
QScrollBar::handle:horizontal {{
    background: {c['border_strong']};
    border-radius: 3px;
    min-width: 28px;
}}
QScrollBar::add-line, QScrollBar::sub-line {{
    width: 0;
    height: 0;
}}
QScrollBar::add-page, QScrollBar::sub-page {{
    background: transparent;
}}
QScrollArea {{
    background: transparent;
    border: none;
}}

/* ---------- Dialogs ---------- */
QDialog, QMessageBox, QInputDialog {{
    background: {c['surface']};
}}
QMessageBox QLabel {{
    color: {c['text']};
}}
QSplitter::handle {{
    background: transparent;
}}
"""


def _palette() -> QPalette:
    _sync_theme_tokens()
    c = COLORS
    pal = QPalette()
    pal.setColor(QPalette.Window, QColor(c["bg"]))
    pal.setColor(QPalette.WindowText, QColor(c["text"]))
    pal.setColor(QPalette.Base, QColor(c["surface"]))
    pal.setColor(QPalette.AlternateBase, QColor(c["surface_alt"]))
    pal.setColor(QPalette.Text, QColor(c["text"]))
    pal.setColor(QPalette.PlaceholderText, QColor(c["text_subtle"]))
    pal.setColor(QPalette.Button, QColor(c["surface_raised"]))
    pal.setColor(QPalette.ButtonText, QColor(c["text"]))
    pal.setColor(QPalette.Highlight, QColor(c["selection"]))
    pal.setColor(QPalette.HighlightedText, QColor(c["text"]))
    pal.setColor(QPalette.ToolTipBase, QColor(c["surface_raised"]))
    pal.setColor(QPalette.ToolTipText, QColor(c["text"]))
    pal.setColor(QPalette.Link, QColor(c["seal"]))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        pal.setColor(QPalette.Disabled, role, QColor(c["text_subtle"]))
    return pal


def apply_theme(app: QApplication) -> None:
    """Fusion style + theme palette (dark default, or APP_THEME=light) + stylesheet.
    Fusion makes QSS render the same on macOS/Linux/Windows instead of mixing
    with native widget chrome."""
    _sync_theme_tokens()
    load_fonts()
    # Qt-drawn dialogs everywhere (file pickers, message boxes, input dialogs),
    # so they follow this theme and look the same on Windows, Linux and macOS.
    QApplication.setAttribute(Qt.AA_DontUseNativeDialogs, True)
    app.setStyle("Fusion")
    app.setPalette(_palette())
    ui_font = QFont()
    ui_font.setFamilies(UI_FONT_FALLBACKS)
    ui_font.setPixelSize(13)
    app.setFont(ui_font)
    app.setStyleSheet(build_stylesheet())
