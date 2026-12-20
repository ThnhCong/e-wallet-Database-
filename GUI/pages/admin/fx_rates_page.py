from PySide6.QtWidgets import QHBoxLayout, QComboBox
from GUI.pages.common import Page, add_table, make_button, make_input
from GUI.widgets.toast import notify

class AdminFxRatesPage(Page):
    def __init__(self, api, state, parent=None):
        super().__init__("Exchange-rate management", "Offline rates are stored in MySQL. Only administrators can change them.", parent)
        self.api, self.state = api, state
        row = QHBoxLayout()
        self.base = QComboBox(); self.base.addItems(["USD", "EUR", "VND"])
        self.quote = QComboBox(); self.quote.addItems(["VND", "USD", "EUR"]); self.quote.setCurrentText("VND")
        self.rate = make_input("Rate (1 base = ? quote)")
        row.addWidget(self.base); row.addWidget(self.quote); row.addWidget(self.rate, 1)
        row.addWidget(make_button("Save rate", self.save_rate))
        self.layout.addLayout(row)
        self.table = add_table(self, [("Base", "base_currency"), ("Quote", "quote_currency"), ("Rate", "rate"), ("Source", "provider"), ("Updated", "fetched_at")])
        self.layout.addWidget(make_button("Refresh", self.refresh, "SecondaryButton"))
    def refresh(self):
        self.run_api(self.api.admin_fx_rates, self.state.user_id, on_success=lambda rows: self.table.set_rows(rows or []))
    def save_rate(self):
        if self.base.currentText() == self.quote.currentText():
            self.show_error("Choose two different currencies."); return
        try:
            value = float(self.rate.text().strip())
            if not (value > 0 and value < float('inf')): raise ValueError()
        except ValueError:
            self.show_error("Enter a valid positive exchange rate."); return
        self.run_api(self.api.admin_set_fx_rate, self.state.user_id, self.base.currentText(), self.quote.currentText(), self.rate.text().strip(), write=True, on_success=lambda _r: self._saved())
    def _saved(self):
        self.rate.clear(); notify(self, "Exchange rate saved", "The administrator-managed rate is now active."); self.refresh()
