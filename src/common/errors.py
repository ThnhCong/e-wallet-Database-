# src/common/errors.py
"""ServiceError KE THUA ValueError nen `except ValueError` trong main van bat duoc."""
import logging

log = logging.getLogger(__name__)


class ServiceError(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


_RULES = [  # (doan thong bao cua trigger, viet thuong) -> (code, thong bao)   {op} = ten thao tac   (Table 3)
    ("amount must be greater than 0", "AMOUNT_INVALID", "The amount must be greater than 0."),
    ("wallet does not exist", "WALLET_NOT_FOUND", "The wallet does not exist."),
    ("wallet is locked", "WALLET_LOCKED", "The wallet is locked."),
    ("insufficient balance", "INSUFFICIENT_BALANCE", "{op} failed: Insufficient balance."),
    ("weekly transfer limit exceeded", "LIMIT_EXCEEDED", "{op} failed: The weekly transfer limit has been exceeded."),
    ("below the minimum for the source currency", "TRANSFER_MINIMUM", "The transfer amount is below the minimum for the source currency."),
    ("deposit amount is below the minimum", "DEPOSIT_MINIMUM", "The deposit amount is below the minimum for this wallet's currency (50,000 VND / 5 USD / 5 EUR)."),
    ("withdrawal amount is below the minimum", "WITHDRAW_MINIMUM", "The withdrawal amount is below the minimum for this wallet's currency (50,000 VND / 5 USD / 5 EUR). Withdrawing the whole balance is always allowed."),
    ("exchange rate is unavailable", "FX_RATE_UNAVAILABLE", "A current exchange rate is unavailable."),
    ("have different currencies", "CURRENCY_MISMATCH", "The wallets use different currencies. Convert the money to the same currency first (use \"Get exchange quote\" and transfer with the conversion)."),
    ("new currencies cannot be added", "CURRENCY_UNSUPPORTED", "Only VND, USD and EUR are supported; currencies cannot be added."),
    ("FX quote metadata", "FX_QUOTE_INVALID", "The cross-currency quote is invalid. Request a new quote."),
    ("cannot be the same wallet", "SAME_WALLET", "You cannot transfer to the same wallet."),
    ("TRANSFER requires two different wallets", "SAME_WALLET", "You cannot transfer to the same wallet."),
    ("unsupported currency", "CURRENCY_UNSUPPORTED", "Only VND, USD and EUR wallets are supported."),
    ("balance can only be changed", "INTERNAL", "Internal error: the balance cannot be edited directly."),
    ("bank does not exist", "BANK_NOT_FOUND", "The bank does not exist."),
    ("bank has linked accounts", "BANK_IN_USE", "This bank cannot be deleted because customer wallets are linked to it."),
    ("cannot delete bank", "BANK_IN_USE", "This bank cannot be deleted because customer wallets are linked to it."),
    ("already linked", "BANK_ALREADY_LINKED", "This wallet is already linked to this bank."),
    ("cannot start as fail", "INTERNAL", "A new bank link cannot start as FAIL."),
]


def translate_db_error(exc, operation="Operation"):
    """Loi MySQL (pymysql) -> ServiceError than thien."""
    errno = exc.args[0] if exc.args else None
    text = str(exc.args[1]) if len(exc.args) > 1 else str(exc)
    low = text.lower()
    for fragment, code, msg in _RULES:
        if fragment.lower() in low:
            return ServiceError(code, msg.format(op=operation))
    if errno == 1062:
        if "bank" in low or "uq_banks_name" in low:
            return ServiceError("DUPLICATE_BANK", "A partner bank with this name already exists.")
        if "phone" in low:
            return ServiceError("DUPLICATE_PHONE", "This phone number is already registered.")
        if "email" in low:
            return ServiceError("DUPLICATE_EMAIL", "This email is already registered.")
        return ServiceError("DUPLICATE", "The value already exists.")
    if errno == 1452:
        return ServiceError("WALLET_NOT_FOUND", "The wallet does not exist.")
    if errno == 3819:
        return ServiceError("CONSTRAINT", "The data violates a database rule.")
    if errno in (1213, 1205):
        return ServiceError("BUSY", "The system is busy, please try again.")
    log.exception("Unexpected database error (MySQL errno=%s): %r", errno, exc)
    return ServiceError("DB_ERROR", "A system error occurred. Please try again later.")