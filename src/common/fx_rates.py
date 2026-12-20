"""Offline FX rates. Rates are maintained by an administrator in MySQL."""
from decimal import Decimal


def build_cross_rates(usd_rates):
    currencies = ("USD", "EUR", "VND")
    return {(base, quote): usd_rates[quote] / usd_rates[base]
            for base in currencies for quote in currencies if base != quote}

def get_rate(conn, base, quote):
    base, quote = str(base).upper(), str(quote).upper()
    if base == quote:
        return Decimal('1'), 'same-currency', None
    with conn.cursor() as cur:
        cur.callproc('sp_fx_rate_get', (base, quote))
        row = cur.fetchone()
        while cur.nextset():
            pass
    if not row:
        raise RuntimeError(f'No administrator-configured exchange rate exists for {base}/{quote}.')
    return Decimal(str(row['rate'])), row.get('provider', 'admin'), row.get('fetched_at')


def refresh_fx_rates(conn, client=None, force=False):
    """Compatibility no-op: online refresh has intentionally been removed."""
    return {'provider': 'admin', 'cached': True, 'offline': True}
