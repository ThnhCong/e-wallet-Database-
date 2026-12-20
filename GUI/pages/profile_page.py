from PySide6.QtCore import Signal
from PySide6.QtWidgets import QLabel
from GUI.pages.common import Page, add_form, make_button, make_input
from GUI.widgets.toast import notify


class ProfilePage(Page):
    profile_updated = Signal(dict)

    def __init__(self, api, state, parent=None):
        super().__init__("Contact info", "Update your display name, email address, and phone number.", parent)
        self.api, self.state = api, state
        self.user_id_label = QLabel()
        self.user_id_label.setObjectName("DetailValue")
        self.role_label = QLabel()
        self.role_label.setObjectName("DetailValue")
        self.name, self.email, self.phone = make_input("Full name"), make_input("name@example.com"), make_input("8-15 digits")
        add_form(self, [
            ("User ID", self.user_id_label),
            ("Account type", self.role_label),
            ("Name", self.name),
            ("Email", self.email),
            ("Phone", self.phone),
        ])
        note = QLabel("Note: Your phone number is used to sign in to your account.")
        note.setObjectName("MutedLabel")
        note.setWordWrap(True)
        self.layout.addWidget(note)
        self.layout.addWidget(make_button("Save changes", self.save))
        self.layout.addStretch()

    def refresh(self):
        self.run_api(self.api.profile, self.state.user_id, on_success=self._load_profile)

    def _load_profile(self, user):
        self.user_id_label.setText(f"#{user.get('user_id', '—')}")
        self.role_label.setText("ADMIN" if self.state.is_admin else "PERSONAL")
        self.name.setText(user["user_name"])
        self.email.setText(user["email"])
        self.phone.setText(user["phone"])

    def save(self):
        name = self.name.text().strip()
        email = self.email.text().strip()
        phone = self.phone.text().strip()
        if not name or not email or not phone:
            self.show_error("Name, email, and phone number cannot be empty.")
            return
        self.run_api(self.api.update_profile, self.state.user_id, name, email, phone,
                     write=True, on_success=self._profile_saved)

    def _profile_saved(self, user):
        self.state.user.update(user)
        self.profile_updated.emit(user)
        notify(self, "Profile updated", "Your contact information has been saved.")
