"""Small reusable controls for a compact interface without losing input precision."""

from PySide6.QtWidgets import QDoubleSpinBox, QFrame, QPushButton, QVBoxLayout, QWidget


class PrecisionSpinBox(QDoubleSpinBox):
    """Round the resting display, not the stored input value.

    Focusing the field reveals its editable precision. Merely focusing,
    leaving, or initializing a mission must not commit the rounded display.
    Explicit text edits still commit exactly as ordinary spinbox edits do.
    """

    def __init__(self, display_decimals):
        self.display_decimals = display_decimals
        self._text_edited = False
        super().__init__()
        self.lineEdit().textEdited.connect(self._mark_edited)
        self.editingFinished.connect(self._finish_edit)

    def _mark_edited(self, text):
        self._text_edited = True

    def _finish_edit(self):
        self._text_edited = False

    def textFromValue(self, value):
        digits = self.decimals() if self.hasFocus() else self.display_decimals
        return self.locale().toString(value, "f", digits)

    def valueFromText(self, text):
        rounded = self.locale().toString(self.value(), "f", self.display_decimals)
        if not self._text_edited and text == rounded:
            return self.value()
        return super().valueFromText(text)

    def focusInEvent(self, event):
        super().focusInEvent(event)
        self.lineEdit().setText(self.textFromValue(self.value()))
        self.lineEdit().selectAll()

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.lineEdit().setText(self.textFromValue(self.value()))


class Disclosure(QFrame):
    """A keyboard-accessible section that starts collapsed."""

    def __init__(self, title):
        super().__init__()
        self.title = title
        self.setObjectName("disclosure")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.toggle = QPushButton()
        self.toggle.setObjectName("disclosureToggle")
        self.toggle.setCheckable(True)
        self.toggle.setAccessibleName(title)
        self.toggle.toggled.connect(self._set_open)
        layout.addWidget(self.toggle)
        self.body = QWidget()
        self.body.setObjectName("disclosureBody")
        self.body_layout = QVBoxLayout(self.body)
        self.body_layout.setContentsMargins(12, 8, 12, 14)
        self.body_layout.setSpacing(12)
        layout.addWidget(self.body)
        self._set_open(False)

    def _set_open(self, expanded):
        self.body.setVisible(expanded)
        self.toggle.setText(f"{self.title}  {'−' if expanded else '+'}")
