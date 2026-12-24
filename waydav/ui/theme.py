"""Monochromatic Linear/Raycast/Vercel-inspired Light & Dark themes."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Palette:
    name: str
    bg: str
    sidebar: str
    card: str
    card_alt: str
    border: str
    border_strong: str
    text: str
    text_muted: str
    text_dim: str
    primary_bg: str
    primary_fg: str
    primary_hover: str
    secondary_hover: str
    accent_ok: str
    accent_warn: str
    accent_err: str
    input_bg: str


DARK = Palette(
    name="dark",
    bg="#09090b",
    sidebar="#0d0d10",
    card="#121215",
    card_alt="#18181c",
    border="#232329",
    border_strong="#34343d",
    text="#f4f4f5",
    text_muted="#a1a1aa",
    text_dim="#71717a",
    primary_bg="#fafafa",
    primary_fg="#09090b",
    primary_hover="#e4e4e7",
    secondary_hover="#1c1c22",
    accent_ok="#22c55e",
    accent_warn="#eab308",
    accent_err="#ef4444",
    input_bg="#0c0c0f",
)

LIGHT = Palette(
    name="light",
    bg="#f8f8f9",
    sidebar="#f1f1f4",
    card="#ffffff",
    card_alt="#f4f4f6",
    border="#e4e4e7",
    border_strong="#d4d4d8",
    text="#09090b",
    text_muted="#52525b",
    text_dim="#71717a",
    primary_bg="#18181b",
    primary_fg="#fafafa",
    primary_hover="#27272a",
    secondary_hover="#f4f4f5",
    accent_ok="#16a34a",
    accent_warn="#ca8a04",
    accent_err="#dc2626",
    input_bg="#ffffff",
)


def get_palette(theme: str) -> Palette:
    return LIGHT if theme == "light" else DARK


def build_stylesheet(theme: str) -> str:
    p = get_palette(theme)
    return f"""
    * {{
        font-family: "Segoe UI", "Inter", sans-serif;
        color: {p.text};
        outline: none;
    }}
    QMainWindow, QWidget#Root {{
        background-color: {p.bg};
    }}
    QWidget#Sidebar {{
        background-color: {p.sidebar};
        border-right: 1px solid {p.border};
    }}
    QWidget#TopBar {{
        background-color: {p.bg};
        border-bottom: 1px solid {p.border};
    }}
    QFrame#Card {{
        background-color: {p.card};
        border: 1px solid {p.border};
        border-radius: 10px;
    }}
    QFrame#SubCard {{
        background-color: {p.card_alt};
        border: 1px solid {p.border};
        border-radius: 8px;
    }}
    QLabel {{
        background: transparent;
        border: none;
    }}
    QLabel#PageTitle {{
        font-size: 20px;
        font-weight: 600;
        color: {p.text};
    }}
    QLabel#SectionTitle {{
        font-size: 13px;
        font-weight: 600;
        color: {p.text};
    }}
    QLabel#CardLabel {{
        font-size: 11px;
        font-weight: 500;
        color: {p.text_dim};
        letter-spacing: 0.4px;
    }}
    QLabel#Muted {{
        font-size: 12px;
        color: {p.text_muted};
    }}
    QLabel#MonoValue {{
        font-family: "Cascadia Mono", "Consolas", "Courier New", monospace;
        font-size: 13px;
        color: {p.text};
    }}
    QLabel#BrandTitle {{
        font-size: 15px;
        font-weight: 700;
        letter-spacing: 1.5px;
        color: {p.text};
    }}
    QLabel#BrandSub {{
        font-size: 10px;
        color: {p.text_dim};
        letter-spacing: 0.6px;
    }}
    QLabel#Badge {{
        background-color: {p.card_alt};
        border: 1px solid {p.border};
        border-radius: 999px;
        padding: 3px 10px;
        font-size: 11px;
        font-weight: 500;
        color: {p.text_muted};
    }}
    QPushButton#NavBtn {{
        background-color: transparent;
        border: 1px solid transparent;
        border-radius: 7px;
        padding: 8px 12px;
        text-align: left;
        font-size: 13px;
        font-weight: 500;
        color: {p.text_muted};
    }}
    QPushButton#NavBtn:hover {{
        background-color: {p.secondary_hover};
        color: {p.text};
    }}
    QPushButton#NavBtn[active="true"] {{
        background-color: {p.card_alt};
        border: 1px solid {p.border};
        color: {p.text};
    }}
    QPushButton {{
        background-color: {p.card_alt};
        border: 1px solid {p.border};
        border-radius: 7px;
        padding: 7px 14px;
        font-size: 12px;
        font-weight: 500;
        color: {p.text};
    }}
    QPushButton:hover {{
        background-color: {p.secondary_hover};
        border-color: {p.border_strong};
    }}
    QPushButton:disabled {{
        color: {p.text_dim};
        border-color: {p.border};
    }}
    QPushButton#PrimaryBtn {{
        background-color: {p.primary_bg};
        color: {p.primary_fg};
        border: 1px solid {p.primary_bg};
        font-weight: 600;
    }}
    QPushButton#PrimaryBtn:hover {{
        background-color: {p.primary_hover};
        border-color: {p.primary_hover};
    }}
    QPushButton#GhostBtn {{
        background-color: transparent;
        border: 1px solid transparent;
        padding: 6px 10px;
        color: {p.text_muted};
    }}
    QPushButton#GhostBtn:hover {{
        background-color: {p.secondary_hover};
        color: {p.text};
    }}
    QLineEdit, QComboBox, QSpinBox {{
        background-color: {p.input_bg};
        border: 1px solid {p.border};
        border-radius: 7px;
        padding: 6px 10px;
        font-size: 12px;
        color: {p.text};
        selection-background-color: {p.border_strong};
    }}
    QLineEdit:focus, QComboBox:focus, QSpinBox:focus {{
        border-color: {p.border_strong};
    }}
    QComboBox::drop-down {{
        border: none;
        width: 22px;
    }}
    QComboBox QAbstractItemView {{
        background-color: {p.card};
        border: 1px solid {p.border_strong};
        color: {p.text};
        selection-background-color: {p.card_alt};
        selection-color: {p.text};
        padding: 4px;
    }}
    QCheckBox {{
        spacing: 8px;
        font-size: 12px;
        color: {p.text};
        background: transparent;
    }}
    QCheckBox::indicator {{
        width: 16px;
        height: 16px;
        border-radius: 4px;
        border: 1px solid {p.border_strong};
        background-color: {p.input_bg};
    }}
    QCheckBox::indicator:checked {{
        background-color: {p.primary_bg};
        border-color: {p.primary_bg};
    }}
    QScrollArea {{
        border: none;
        background: transparent;
    }}
    QScrollBar:vertical {{
        background: transparent;
        width: 8px;
        margin: 2px;
    }}
    QScrollBar::handle:vertical {{
        background: {p.border_strong};
        border-radius: 4px;
        min-height: 24px;
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
        height: 0px;
    }}
    QSlider::groove:horizontal {{
        height: 4px;
        background: {p.border_strong};
        border-radius: 2px;
    }}
    QSlider::handle:horizontal {{
        background: {p.primary_bg};
        width: 14px;
        height: 14px;
        margin: -5px 0;
        border-radius: 7px;
    }}
    """
