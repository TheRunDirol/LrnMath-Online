"""Offline, non-modal calculator using the restricted math parser."""
import math
import re

from PySide6.QtCore import Qt, QSettings
from PySide6.QtWidgets import (QApplication, QDialog, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QPushButton, QVBoxLayout)

from core.math_engine import parse_real_number
from ui.i18n import language_state, on_language_changed


class ScientificCalculator(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlag(Qt.WindowType.Window)
        self.setMinimumSize(320, 440)
        self.resize(380, 520)
        self.settings = QSettings("LrnMath", "Calculator")
        self.degrees = bool(self.settings.value("degrees", True, type=bool))
        self.history = []
        layout = QVBoxLayout(self)
        self.expression = QLineEdit()
        self.expression.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.expression.returnPressed.connect(self.calculate)
        self.result = QLabel("0")
        self.result.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.result.setStyleSheet("font-size:26px;font-weight:700")
        self.history_label = QLabel()
        self.history_label.setWordWrap(True)
        self.history_label.setMaximumHeight(75)
        layout.addWidget(self.expression)
        layout.addWidget(self.result)
        layout.addWidget(self.history_label)
        mode_row = QHBoxLayout()
        self.mode = QPushButton()
        self.mode.clicked.connect(self.toggle_mode)
        self.copy = QPushButton()
        self.copy.clicked.connect(lambda: QApplication.clipboard().setText(self.result.text()))
        self.pin = QPushButton()
        self.pin.setCheckable(True)
        self.pin.toggled.connect(self.set_pinned)
        mode_row.addWidget(self.mode)
        mode_row.addWidget(self.copy)
        mode_row.addWidget(self.pin)
        layout.addLayout(mode_row)
        keys = [
            ["sin(", "cos(", "tan(", "asin(", "acos("],
            ["atan(", "ln(", "log(", "sqrt(", "^"],
            ["(", ")", "!", "%", "AC"],
            ["7", "8", "9", "/", "⌫"],
            ["4", "5", "6", "*", "π"],
            ["1", "2", "3", "-", "e"],
            ["0", ".", "EXP", "+", "="],
        ]
        grid = QGridLayout()
        for row, values in enumerate(keys):
            for col, value in enumerate(values):
                button = QPushButton(value)
                button.setMinimumHeight(40)
                button.clicked.connect(lambda _=False, key=value: self.press(key))
                grid.addWidget(button, row, col)
        layout.addLayout(grid)
        self._translate()
        on_language_changed(self, lambda _: self._translate())
        geometry = self.settings.value("geometry")
        if geometry: self.restoreGeometry(geometry)

    def _translate(self):
        code = language_state.language
        labels = {
            "ru": ("Калькулятор LrnMath", "Копировать", "Поверх окон", "История"),
            "kk": ("LrnMath калькуляторы", "Көшіру", "Терезелер үстінде", "Тарих"),
            "en": ("LrnMath Calculator", "Copy", "Always on top", "History"),
        }.get(code, ("Калькулятор LrnMath", "Копировать", "Поверх окон", "История"))
        self.setWindowTitle(labels[0])
        self.copy.setText(labels[1])
        self.pin.setText(labels[2])
        self.mode.setText("DEG" if self.degrees else "RAD")
        self.history_label.setToolTip(labels[3])

    def set_pinned(self, pinned):
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, pinned)
        self.show()

    def toggle_mode(self):
        self.degrees = not self.degrees
        self.settings.setValue("degrees", self.degrees)
        self._translate()

    def press(self, key):
        if key == "=":
            self.calculate()
        elif key == "AC":
            self.expression.clear()
            self.result.setText("0")
        elif key == "⌫":
            self.expression.backspace()
        else:
            token = {"π": "pi", "EXP": "e"}.get(key, key)
            self.expression.insert(token)
            self.expression.setFocus()

    def calculate(self):
        source = self.expression.text().strip()
        if not source or len(source) > 200:
            return
        try:
            if any(int(value) > 100 for value in re.findall(r"\^\s*(\d+)", source)):
                raise ValueError("Exponent too large")
            # Expand only bounded, simple calculator syntax before passing it
            # to the project's restricted AST parser.
            value = source.replace("π", "pi").replace("×", "*").replace("÷", "/")
            value = re.sub(r"(\d{1,3})!", lambda m: str(math.factorial(int(m[1])))
                           if int(m[1]) <= 170 else "invalid_factorial", value)
            value = re.sub(r"(\d+(?:\.\d+)?)%", r"(\1/100)", value)
            value = value.replace("log(", "log10(")
            value = re.sub(r"\blog10\(([^()]*)\)", lambda m: f"(log({m[1]})/log(10))", value)
            value = value.replace("ln(", "log(")
            value = re.sub(r"(?<![\w.])e(?![\w])", "E", value)
            if self.degrees:
                value = re.sub(r"\b(sin|cos|tan)\(([^()]*)\)",
                               lambda m: f"{m[1]}(({m[2]})*pi/180)", value)
                value = re.sub(r"\b(asin|acos|atan)\(([^()]*)\)",
                               lambda m: f"({m[1]}({m[2]})*180/pi)", value)
            answer = parse_real_number(value)
            output = str(answer.evalf(12))
            if "." in output and "e" not in output.lower():
                output = output.rstrip("0").rstrip(".")
            if not output: output = "0"
            self.result.setText(output)
            self.history.insert(0, f"{source} = {output}")
            self.history = self.history[:5]
            self.history_label.setText("\n".join(self.history))
        except (ValueError, SyntaxError, OverflowError, ZeroDivisionError, TypeError):
            self.result.setText({"ru": "Ошибка выражения", "kk": "Өрнек қатесі",
                                 "en": "Expression error"}.get(language_state.language, "Ошибка выражения"))

    def closeEvent(self, event):
        self.settings.setValue("geometry", self.saveGeometry())
        super().closeEvent(event)
