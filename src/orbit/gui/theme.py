"""Shared mission-control colors and restrained Qt widget styling."""

from pathlib import Path

BACKGROUND = "#070B12"
PANEL = "#0D1520"
BORDER = "#203044"
ACCENT = "#45D9FF"
TEXT = "#ECF3FA"
SECONDARY = "#8195AC"
NOMINAL = "#39D98A"
WARNING = "#FFB547"
CRITICAL = "#FF5263"

STYLESHEET = """
QWidget { background: #070B12; color: #ECF3FA; font-family: 'Segoe UI'; font-size: 13px; }
QFrame#panel, QFrame#top, QFrame#playback { background: #0D1520; border: 1px solid #203044; }
QFrame#disclosure { background: #0D1520; border: 1px solid #203044; }
QWidget#disclosureBody, QWidget#metric { background: transparent; }
QFrame#disclosure QLabel { background: transparent; }
QWidget#metric QLabel { background: transparent; }
QPushButton#disclosureToggle { text-align: left; border: none; border-radius: 0; background: transparent; padding: 11px 12px; color: #A6B8CA; }
QPushButton#disclosureToggle:hover { color: #ECF3FA; background: #132231; }
QLabel#title { font-size: 15px; font-weight: 600; }
QLabel#diagnosticNumber { font-family: 'Consolas'; font-size: 16px; }
QLabel#impact { color: #FFB547; background: #19191B; border: 1px solid #5C4430; padding: 10px 14px; }
QFrame#panel QLabel, QFrame#top QLabel, QFrame#playback QLabel { background: transparent; }
QLabel#section { color: #8195AC; font-size: 11px; font-weight: 600; letter-spacing: 1px; }
QLabel#brand { font-size: 22px; font-weight: 600; letter-spacing: 3px; }
QLabel#number { font-family: 'Consolas'; font-size: 21px; color: #ECF3FA; }
QLabel#muted { color: #8195AC; font-size: 12px; }
QLabel#error { color: #FFB547; }
QPushButton { background: #111F2F; border: 1px solid #294057; border-radius: 4px; padding: 8px 12px; }
QPushButton:hover { background: #183147; border-color: #45D9FF; }
QPushButton:pressed { background: #224157; }
QPushButton:disabled { color: #526579; border-color: #1A2635; background: #0D1520; }
QPushButton#primary { background: #45D9FF; color: #070B12; font-weight: 600; border-color: #45D9FF; }
QPushButton#primary:hover { background: #8CE9FF; }
QPushButton#primary:disabled { background: #1C5365; color: #8195AC; border-color: #203044; }
QComboBox, QDoubleSpinBox { background: #070B12; border: 1px solid #294057; border-radius: 3px; padding: 7px; min-height: 20px; }
QDoubleSpinBox { font-family: 'Consolas'; font-size: 15px; }
QComboBox:focus, QDoubleSpinBox:focus { border-color: #45D9FF; }
QComboBox { padding-right: 26px; }
QComboBox::drop-down { subcontrol-origin: padding; subcontrol-position: top right; width: 22px; border: none; }
QComboBox::down-arrow { image: url('CHEVRON_PATH'); width: 10px; height: 6px; }
QComboBox QAbstractItemView { background: #0D1520; selection-background-color: #203044; padding: 5px; }
QCheckBox { spacing: 6px; background: transparent; }
QSlider::groove:horizontal { height: 4px; background: #203044; border-radius: 2px; }
QSlider::sub-page:horizontal { background: #45D9FF; border-radius: 2px; }
QSlider::handle:horizontal { width: 12px; margin: -4px 0; background: #ECF3FA; border-radius: 6px; }
QScrollArea { border: none; background: transparent; }
QScrollBar:vertical { width: 6px; background: #0D1520; }
QScrollBar::handle:vertical { background: #294057; border-radius: 3px; min-height: 24px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QToolTip { background: #152536; color: #ECF3FA; border: 1px solid #294057; padding: 5px; }
""".replace("CHEVRON_PATH", (Path(__file__).parent / "assets" / "chevron.png").as_posix())
