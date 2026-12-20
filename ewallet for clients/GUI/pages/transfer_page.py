from GUI.pages.common import Page, add_form, make_button, make_combo, make_input
from GUI.widgets.amount_input import AmountInput
from GUI.widgets.toast import notify
from PySide6.QtWidgets import QLabel


class TransferPage(Page):
    def __init__(self, api, state, parent=None):
        super().__init__("Transfer money", "Supports VND, USD and EUR. Cross-currency transfers use a refreshed FX quote and a 1% conversion fee. Minimums: 50,000 VND / 5 USD / 5 EUR. Bank linking is optional.", parent)
        self.api, self.state = api, state
        self.sender = make_combo([])
        self.receiver = make_input("Receiver wallet ID")
        self.amount = AmountInput()
        self.quote_label = QLabel("Quote is a preview; the live rate is refreshed again when you confirm the transfer.")
        self.quote_label.setWordWrap(True)
        add_form(self, [("From wallet", self.sender), ("Receiver wallet ID", self.receiver), ("Amount", self.amount)])
        self.layout.addWidget(self.quote_label)
        self.layout.addWidget(make_button("Get exchange quote", self.get_quote, "SecondaryButton"))
        self.layout.addWidget(make_button("Confirm transfer", self.submit))
        self.layout.addStretch()

    def refresh(self):
        self.run_api(self.api.wallets, self.state.user_id, on_success=self._set_wallets)

    def _set_wallets(self, wallets):
        self.sender.clear()
        for w in wallets:
            label = f"#{w['wallet_id']} · {w['currency']} · {w['status']}"
            self.sender.addItem(label, w["wallet_id"])
    def get_quote(self):
        sender_id = self.sender.currentData()
        receiver_text = self.receiver.text().strip()
        amount = self.amount.value()
        try:
            receiver_id = int(receiver_text)
            if not sender_id or receiver_id <= 0 or amount <= 0:
                raise ValueError("Select wallets and enter an amount greater than zero.")
        except ValueError as error:
            self.show_error(error)
            return
        self.run_api(self.api.exchange_quote, self.state.user_id, sender_id, receiver_id, amount,
                     on_success=self._show_quote)

    def _show_quote(self, quote):
        self.quote_label.setText(
            f"{quote['source_amount']:,.2f} {quote['source_currency']} → "
            f"{quote['received_amount']:,.2f} {quote['target_currency']}\n"
            f"Rate: {quote['exchange_rate']} | Conversion fee: "
            f"{quote['conversion_fee']:,.2f} {quote['target_currency']} (1%) | Provider: {quote['provider']} (Rates by ExchangeRate-API)"
        )

    def submit(self):
        sender_id = self.sender.currentData()
        amount = self.amount.value()
        receiver_text = self.receiver.text().strip()
        if amount <= 0:
            self.show_error("The amount must be greater than 0.")
            return
        if sender_id is None or not receiver_text:
            self.show_error("Select a sender wallet and enter the receiver wallet ID.")
            return
        try:
            receiver_id = int(receiver_text)
        except ValueError:
            self.show_error("Receiver wallet ID must be a positive integer.")
            return
        if receiver_id <= 0:
            self.show_error("Receiver wallet ID must be a positive integer.")
            return
        self.run_api(self.api.transfer, self.state.user_id, sender_id, receiver_id, amount,
                     write=True, on_success=self._transfer_complete)

    def _transfer_complete(self, result):
        notify(self, "Transfer complete", f"Transaction #{result['transaction_id']} succeeded. Receiver gets {result.get('received_amount', result.get('amount'))} {result.get('target_currency', '')}.")
        self.amount.setValue(0)
        self.refresh()
