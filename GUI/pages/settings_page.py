from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QColorDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton
from GUI.pages.common import Page, add_form, make_button, make_input
from GUI.theme import theme_manager
from GUI.widgets.toast import notify


class SettingsPage(Page):
    def __init__(self, api, state, parent=None):
        super().__init__("Settings", "Change the app background colour and your account password.", parent)
        self.api, self.state = api, state

        # ---- appearance
        self.layout.addWidget(self.section_label("Appearance"))
        hint = QLabel("Pick a background colour. Dark colours switch the app to the dark style automatically. "
                      "The choice is remembered on this computer.")
        hint.setObjectName("MutedLabel")
        hint.setWordWrap(True)
        self.layout.addWidget(hint)
        swatches = QHBoxLayout()
        swatches.setSpacing(10)
        self._swatches = {}
        for label, color in theme_manager.PRESETS:
            button = QPushButton()
            button.setFixedSize(44, 44)
            button.setToolTip(f"{label} ({color})")
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _checked=False, c=color: self.choose_background(c))
            self._swatches[color] = button
            swatches.addWidget(button)
        swatches.addStretch()
        self.layout.addLayout(swatches)
        custom = QHBoxLayout()
        custom.addWidget(make_button("Custom colour…", self.pick_custom, "SecondaryButton"))
        custom.addWidget(make_button("Reset to default", lambda: self.choose_background(theme_manager.DEFAULT_BACKGROUND),
                                     "SecondaryButton"))
        self.current_label = QLabel()
        self.current_label.setObjectName("MutedLabel")
        custom.addWidget(self.current_label)
        custom.addStretch()
        self.layout.addLayout(custom)
        self._current = theme_manager.saved_background()
        self._paint_swatches()

        # ---- password
        self.layout.addWidget(self.section_label("Password"))
        self.current = make_input("Current password")
        self.current.setEchoMode(QLineEdit.EchoMode.Password)
        self.new = make_input("New password (at least 6 characters)")
        self.new.setEchoMode(QLineEdit.EchoMode.Password)
        self.confirm = make_input("Confirm new password")
        self.confirm.setEchoMode(QLineEdit.EchoMode.Password)
        add_form(self, [("Current password", self.current), ("New password", self.new),
                        ("Confirm password", self.confirm)])
        self.layout.addWidget(make_button("Update password", self.save))
        self.layout.addStretch()

    # ---------------------------------------------------------------- background colour
    def _paint_swatches(self):
        for color, button in self._swatches.items():
            border = "3px solid #19A66A" if color == self._current else "1px solid #94A3B8"
            button.setStyleSheet(f"QPushButton {{ background: {color}; border: {border}; border-radius: 10px; }}")
        self.current_label.setText(f"Current: {self._current}")

    def choose_background(self, color):
        app = QApplication.instance()
        applied = theme_manager.apply_background(app, color) if app else theme_manager.normalize_color(color)
        self._current = applied
        self._paint_swatches()

    def pick_custom(self):
        from PySide6.QtGui import QColor
        chosen = QColorDialog.getColor(QColor(self._current), self, "Choose a background colour")
        if chosen.isValid():
            self.choose_background(chosen.name().upper())

    # ---------------------------------------------------------------- password
    def save(self):
        if self.new.text() != self.confirm.text():
            self.show_error("The new passwords do not match.")
            return
        self.run_api(self.api.change_password, self.state.user_id, self.current.text(), self.new.text(),
                     write=True, on_success=self._password_changed)

    def _password_changed(self, _result):
        self.current.clear()
        self.new.clear()
        self.confirm.clear()
        notify(self, "Password updated", "Your password has been changed.")
