FONT_FAMILY = '"Ubuntu", "Noto Sans", sans-serif'

THEMES = {
    "Midnight Violet": {
        "bg": "#15171c",
        "panel": "#1c1f26",
        "panel_elevated": "#232732",
        "border": "#2b2f3a",
        "border_soft": "#262a34",
        "text": "#f2f3f5",
        "text_muted": "#8d94a0",
        "accent": "#7c5cff",
        "accent_hover": "#9078ff",
        "accent_pressed": "#6a4ce0",
        "accent_soft": "#2a2440",
        "danger": "#e5484d",
        "track_bg": "#0f1013",
    },
    "Deep Teal": {
        "bg": "#12181a",
        "panel": "#182123",
        "panel_elevated": "#1f2b2e",
        "border": "#2a3a3d",
        "border_soft": "#233133",
        "text": "#eef4f3",
        "text_muted": "#88a0a0",
        "accent": "#22c3a6",
        "accent_hover": "#3ddcbf",
        "accent_pressed": "#1aa88f",
        "accent_soft": "#123430",
        "danger": "#e5484d",
        "track_bg": "#0c1113",
    },
    "Slate Amber": {
        "bg": "#17161a",
        "panel": "#1e1c21",
        "panel_elevated": "#262329",
        "border": "#332f37",
        "border_soft": "#2b2830",
        "text": "#f3f1ee",
        "text_muted": "#9a9298",
        "accent": "#e0a527",
        "accent_hover": "#f0ba46",
        "accent_pressed": "#c48f1c",
        "accent_soft": "#3a2f16",
        "danger": "#e5484d",
        "track_bg": "#0f0e11",
    },
    "Daylight": {
        "bg": "#f4f5f7",
        "panel": "#ffffff",
        "panel_elevated": "#eef0f3",
        "border": "#dde1e6",
        "border_soft": "#e6e9ed",
        "text": "#1c1f26",
        "text_muted": "#666e7a",
        "accent": "#5b47e0",
        "accent_hover": "#6f5cea",
        "accent_pressed": "#4a3ac2",
        "accent_soft": "#e9e5fb",
        "danger": "#d5393e",
        "track_bg": "#e3e5e9",
    },
    "Synthwave": {
        "bg": "#1a1330",
        "panel": "#221a3d",
        "panel_elevated": "#2c2150",
        "border": "#3d2e66",
        "border_soft": "#362857",
        "text": "#f5eaff",
        "text_muted": "#a68fd1",
        "accent": "#ff3ec8",
        "accent_hover": "#ff6bd6",
        "accent_pressed": "#e0189f",
        "accent_soft": "#3a1f4d",
        "danger": "#ff5470",
        "track_bg": "#140d26",
    },
    "Forest Noir": {
        "bg": "#10160f",
        "panel": "#161e14",
        "panel_elevated": "#1e2a1b",
        "border": "#2c3d27",
        "border_soft": "#253321",
        "text": "#eaf2e6",
        "text_muted": "#8ba382",
        "accent": "#4caf6e",
        "accent_hover": "#62c584",
        "accent_pressed": "#3c9459",
        "accent_soft": "#1c3324",
        "danger": "#e5484d",
        "track_bg": "#0b0f0a",
    },
    "Crimson Reel": {
        "bg": "#150e0e",
        "panel": "#1c1313",
        "panel_elevated": "#261818",
        "border": "#3a2020",
        "border_soft": "#301b1b",
        "text": "#f5ece7",
        "text_muted": "#a68c86",
        "accent": "#c8272c",
        "accent_hover": "#de3d42",
        "accent_pressed": "#a91e22",
        "accent_soft": "#3a1414",
        "danger": "#ff5f5f",
        "track_bg": "#0f0a0a",
    },
    "Nordic Frost": {
        "bg": "#eef2f6",
        "panel": "#ffffff",
        "panel_elevated": "#e4ebf1",
        "border": "#ccd7e0",
        "border_soft": "#dbe3ea",
        "text": "#1c2733",
        "text_muted": "#5c6b78",
        "accent": "#2f80c9",
        "accent_hover": "#4593d6",
        "accent_pressed": "#2569a8",
        "accent_soft": "#dce9f5",
        "danger": "#d5393e",
        "track_bg": "#dbe2e8",
    },
    "Sakura": {
        "bg": "#fdf3f5",
        "panel": "#ffffff",
        "panel_elevated": "#fbe7eb",
        "border": "#f0ccd4",
        "border_soft": "#f6dde2",
        "text": "#3a2229",
        "text_muted": "#8a6b71",
        "accent": "#e0577f",
        "accent_hover": "#ea7495",
        "accent_pressed": "#c9436a",
        "accent_soft": "#f9dde5",
        "danger": "#d5393e",
        "track_bg": "#f5e0e4",
    },
}

DEFAULT_THEME = "Midnight Violet"

# Colors for actor-segment highlights on the seek bar. Cycled in order of
# selection so each selected actor gets a visually distinct, stable color.
ACTOR_TIMELINE_COLORS = ["#7c5cff", "#22c3a6", "#e0a527", "#e5484d", "#4aa8f0", "#f06fb0"]

_active_theme_name = DEFAULT_THEME


def theme_names():
    return list(THEMES.keys())


def set_active_theme(name):
    global _active_theme_name
    if name in THEMES:
        _active_theme_name = name


def get_active_theme_name():
    return _active_theme_name


def get_colors(theme_name=None):
    return THEMES[theme_name or _active_theme_name]


def build_stylesheet(theme_name=None):
    c = get_colors(theme_name)

    return f"""
* {{
    font-family: {FONT_FAMILY};
}}

QWidget {{
    background-color: {c['bg']};
    color: {c['text']};
    font-size: 13px;
}}

QMainWindow, QDialog {{
    background-color: {c['bg']};
}}

QLabel#appTitle {{
    font-size: 19px;
    font-weight: 700;
    color: {c['text']};
}}

QLabel#appTagline {{
    color: {c['text_muted']};
    font-size: 12px;
}}

QFrame#panel {{
    background-color: {c['panel']};
    border: 1px solid {c['border_soft']};
    border-radius: 10px;
}}

QLabel#sectionHeader {{
    color: {c['text_muted']};
    font-size: 11px;
    font-weight: 700;
}}

#videoFrame {{
    background-color: #000000;
    border-radius: 6px;
}}

QLabel#mutedLabel {{
    color: {c['text_muted']};
}}

QLabel#statusPill {{
    background-color: {c['accent_soft']};
    color: {c['text']};
    border-radius: 10px;
    padding: 3px 10px;
    font-size: 12px;
}}

QPushButton {{
    background-color: {c['panel_elevated']};
    border: 1px solid {c['border']};
    border-radius: 7px;
    padding: 7px 16px;
    color: {c['text']};
}}

QPushButton:hover:!disabled {{
    background-color: {c['accent_soft']};
    border-color: {c['accent']};
}}

QPushButton:pressed {{
    background-color: {c['border_soft']};
}}

QPushButton:disabled {{
    color: {c['text_muted']};
    background-color: {c['panel']};
    border-color: {c['border_soft']};
}}

QPushButton:checkable:checked {{
    background-color: {c['accent']};
    border-color: {c['accent']};
    color: #ffffff;
}}

QPushButton#primaryButton {{
    background-color: {c['accent']};
    border-color: {c['accent']};
    color: #ffffff;
    font-weight: 600;
}}

QPushButton#primaryButton:hover:!disabled {{
    background-color: {c['accent_hover']};
    border-color: {c['accent_hover']};
}}

QPushButton#primaryButton:pressed {{
    background-color: {c['accent_pressed']};
}}

QPushButton#primaryButton:disabled {{
    background-color: {c['panel_elevated']};
    border-color: {c['panel_elevated']};
    color: {c['text_muted']};
}}

QPushButton#dangerButton {{
    background-color: transparent;
    border: 1px solid {c['border']};
    color: {c['text_muted']};
}}

QPushButton#dangerButton:hover:!disabled {{
    background-color: {c['danger']};
    border-color: {c['danger']};
    color: #ffffff;
}}

QPushButton#transportButton {{
    border-radius: 20px;
    min-width: 40px;
    max-width: 40px;
    min-height: 40px;
    max-height: 40px;
    font-size: 15px;
    padding: 0px;
}}

QFrame#castCard[selected="true"] {{
    border: 2px solid {c['accent']};
    border-radius: 10px;
    background-color: {c['accent_soft']};
}}

QFrame#castCard[selected="false"] {{
    border: 2px solid transparent;
    border-radius: 10px;
    background-color: {c['panel_elevated']};
}}

QFrame#castCard:hover {{
    border: 2px solid {c['accent_hover']};
}}

QLabel#checkBadge {{
    background-color: {c['accent']};
    color: #ffffff;
    border-radius: 11px;
    font-weight: 700;
    font-size: 12px;
}}

QLabel#portraitFrame {{
    background-color: {c['track_bg']};
    border-radius: 6px;
    color: {c['text_muted']};
}}

QLabel#castCardName {{
    font-weight: 600;
    color: {c['text']};
    font-size: 12.5px;
}}

QLabel#castCardCharacter {{
    color: {c['text_muted']};
    font-size: 11px;
}}

QFrame#selectedActorRow {{
    background-color: {c['panel']};
    border: 1px solid {c['border_soft']};
    border-radius: 8px;
}}

QComboBox {{
    background-color: {c['track_bg']};
    border: 1px solid {c['border']};
    border-radius: 5px;
    padding: 4px 8px;
}}

QComboBox:hover {{
    border-color: {c['accent']};
}}

QComboBox QAbstractItemView {{
    background-color: {c['panel_elevated']};
    border: 1px solid {c['border']};
    selection-background-color: {c['accent']};
    outline: none;
}}

QProgressBar {{
    border: 1px solid {c['border']};
    border-radius: 7px;
    text-align: center;
    background-color: {c['track_bg']};
    height: 20px;
    color: {c['text']};
}}

QProgressBar::chunk {{
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {c['accent_pressed']}, stop:1 {c['accent']});
    border-radius: 6px;
}}

QScrollArea {{
    border: none;
    background: transparent;
}}

QScrollArea > QWidget > QWidget {{
    background: transparent;
}}

QScrollBar:vertical {{
    background: transparent;
    width: 10px;
    margin: 2px;
}}

QScrollBar::handle:vertical {{
    background: {c['border']};
    border-radius: 4px;
    min-height: 24px;
}}

QScrollBar::handle:vertical:hover {{
    background: {c['accent']};
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}

QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: transparent;
}}

QToolTip {{
    background-color: {c['panel_elevated']};
    color: {c['text']};
    border: 1px solid {c['border']};
    padding: 4px 8px;
}}

/* Theater layout: same widgets as Standard, styled differently via these
   ancestor object names -- flatter, pill-shaped controls, no panel framing. */
QWidget#theaterControlBar {{
    background-color: {c['panel']};
    border: 1px solid {c['border_soft']};
    border-radius: 26px;
}}

QWidget#theaterControlBar QPushButton {{
    border-radius: 16px;
    padding: 8px 18px;
}}

QWidget#theaterCastRow {{
    background-color: {c['panel']};
    border: 1px solid {c['border_soft']};
    border-radius: 14px;
}}

/* Sidebar layout: video on the left, a fixed-width side panel with
   full-width, left-aligned, block-style buttons on the right. */
QWidget#sidebarPanel {{
    background-color: {c['panel']};
    border-left: 1px solid {c['border_soft']};
}}

QWidget#sidebarPanel QPushButton {{
    text-align: left;
    border-radius: 4px;
    padding: 8px 10px;
}}

QWidget#sidebarPanel QFrame[frameShape="4"] {{
    background-color: {c['border']};
    max-height: 1px;
    border: none;
}}
"""


# Backwards-compatible module-level constants for the default theme, in case
# anything imports colors directly rather than going through get_colors().
APP_STYLESHEET = build_stylesheet(DEFAULT_THEME)
