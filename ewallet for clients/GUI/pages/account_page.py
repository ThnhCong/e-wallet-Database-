"""Unified personal account page combining Contact info, Personal details, Appearance and Password."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QApplication, QColorDialog, QFrame, QGridLayout, QHBoxLayout, QLabel,
    QLineEdit, QPushButton, QTabWidget, QVBoxLayout, QWidget,
)
from GUI.pages.common import Page, add_form, make_button, make_input
from GUI.pages.personal_details_page import PersonalDetailsPage
from GUI.pages.profile_page import ProfilePage
from GUI.theme import theme_manager
from GUI.widgets.toast import notify


class AppearanceTab(Page):
    def __init__(self, api, state, parent=None):
        super().__init__(
            "Appearance",
            "Choose a background colour. Font and surface colours adjust automatically for crisp readability "
            "and are remembered for your account on this computer.",
            parent,
        )
        self.api, self.state = api, state

        self.layout.addWidget(self.section_label("Colour presets"))
        grid = QGridLayout()
        grid.setSpacing(10)
        self._swatches = {}
        cols = 5
        for idx, (label, color) in enumerate(theme_manager.PRESETS):
            button = QPushButton(label)
            button.setMinimumSize(118, 46)
            button.setToolTip(f"{label} ({color})")
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _checked=False, c=color: self.choose_background(c))
            self._swatches[color] = button
            grid.addWidget(button, idx // cols, idx % cols)
        self.layout.addLayout(grid)

        actions = QHBoxLayout()
        actions.addWidget(make_button("Custom colour…", self.pick_custom, "SecondaryButton"))
        actions.addWidget(make_button("Reset to default",
                                      lambda: self.choose_background(theme_manager.DEFAULT_BACKGROUND),
                                      "SecondaryButton"))
        self.current_label = QLabel()
        self.current_label.setObjectName("MutedLabel")
        actions.addWidget(self.current_label)
        actions.addStretch()
        self.layout.addLayout(actions)

        # Live contrast preview card
        self.layout.addWidget(self.section_label("Preview"))
        self.preview_card = QFrame()
        self.preview_card.setObjectName("BalanceCard")
        pv_layout = QVBoxLayout(self.preview_card)
        pv_layout.setContentsMargins(18, 14, 18, 14)
        pv_layout.setSpacing(4)
        self.preview_title = QLabel("Sample heading · Tiêu đề mẫu")
        self.preview_title.setObjectName("SectionLabel")
        self.preview_body = QLabel("Primary text and secondary labels adapt automatically to stay clear and readable.")
        self.preview_body.setObjectName("MutedLabel")
        self.preview_body.setWordWrap(True)
        pv_layout.addWidget(self.preview_title)
        pv_layout.addWidget(self.preview_body)
        self.layout.addWidget(self.preview_card)
        self.layout.addStretch()

        self._current = theme_manager.saved_background(self.state.user_id)
        self._paint_swatches()

    def refresh(self):
        self._current = theme_manager.saved_background(self.state.user_id)
        self._paint_swatches()

    def _paint_swatches(self):
        for color, button in self._swatches.items():
            p = theme_manager.compute_palette(color)
            selected = color == self._current
            border = "3px solid #19A66A" if selected else f"1px solid {p['border']}"
            button.setStyleSheet(
                f"QPushButton {{ background: {color}; color: {p['text_primary']}; "
                f"border: {border}; border-radius: 10px; font-weight: 700; padding: 8px 10px; }}"
            )
        mode = "Dark" if theme_manager.is_dark(self._current) else "Light"
        self.current_label.setText(f"Current: {self._current} ({mode} style)")

    def choose_background(self, color):
        app = QApplication.instance()
        uid = self.state.user_id
        applied = theme_manager.apply_background(app, color, save=True, user_id=uid) if app else theme_manager.normalize_color(color)
        self._current = applied
        self._paint_swatches()

    def pick_custom(self):
        chosen = QColorDialog.getColor(QColor(self._current), self, "Choose a background colour")
        if chosen.isValid():
            self.choose_background(chosen.name().upper())


class PasswordTab(Page):
    def __init__(self, api, state, parent=None):
        super().__init__("Password", "Change the password used to protect your account.", parent)
        self.api, self.state = api, state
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


class AccountPage(QWidget):
    profile_updated = Signal(dict)

    _TAB_INDEX = {"contact": 0, "details": 1, "appearance": 2, "password": 3}

    def __init__(self, api, state, parent=None):
        super().__init__(parent)
        self.api, self.state = api, state
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 12, 18, 12)
        layout.setSpacing(12)

        self.tabs = QTabWidget()
        self.contact_tab = ProfilePage(api, state)
        self.details_tab = PersonalDetailsPage(api, state)
        self.appearance_tab = AppearanceTab(api, state)
        self.password_tab = PasswordTab(api, state)

        self.contact_tab.profile_updated.connect(self.profile_updated.emit)

        self.tabs.addTab(self.contact_tab, "Contact info")
        self.tabs.addTab(self.details_tab, "Personal details")
        self.tabs.addTab(self.appearance_tab, "Appearance")
        self.tabs.addTab(self.password_tab, "Password")
        self.tabs.currentChanged.connect(self._on_tab_changed)
        layout.addWidget(self.tabs, 1)

    def select_tab(self, name):
        idx = self._TAB_INDEX.get(name, 0)
        prev = self.tabs.blockSignals(True)
        try:
            self.tabs.setCurrentIndex(idx)
        finally:
            self.tabs.blockSignals(prev)

    def _on_tab_changed(self, index):
        widget = self.tabs.widget(index)
        if widget and hasattr(widget, "refresh"):
            widget.refresh()

    def refresh(self):
        widget = self.tabs.currentWidget()
        if widget and hasattr(widget, "refresh"):
            widget.refresh()
