# Database - E-Wallet (MySQL 8.0+)

## Clean installation (practice project)

The clean installer creates the complete current schema from one canonical baseline. **This permanently deletes the existing `ewallet` schema** when `--reset` is used. Back up anything you need first.

From the project root (Git Bash / WSL / Linux):

```bash
./database/install.sh root --reset --seed
```

- `root`: MySQL administrator account (change if yours differs).
- `--reset`: explicitly drops the old `ewallet` schema and creates it again.
- `--seed`: inserts demonstration users, wallets, partner banks, links, transactions and audit logs.

For a clean empty database, omit `--seed`:

```bash
./database/install.sh root --reset
```

The installer runs these files in order:

1. `migrations/All_Migrations.sql` - all core tables and indexes, including the currency-exchange-rate table.
2. `trigger/All_Triggers.sql` - validation, immutable history, balance settlement and weekly limit reset.
3. `procedures/All_Procedures.sql` - every stored procedure used by the FastAPI repositories, including admin user/profile lists.
4. `migrations/009_create_user_for_clients.sql` - creates the `ewallet_app` accounts for localhost / 127.0.0.1 / remote hosts with `EXECUTE` only; no direct table access or `DELETE` privilege.
5. Optional `seed/sample_data.sql`.

## MySQL Workbench alternative

Run the same files manually, in the exact order above. Run `DROP DATABASE ewallet;` only if you intentionally want to erase the old practice database, then execute `All_Migrations.sql` first. Do not run the individual numbered migration files; `All_Migrations.sql` is the complete clean schema definition and already contains the current currency, FX and audit columns. Do not append or execute historical upgrade fragments 011–013 on a fresh database.

## Important business rules

- A profile stores `date_of_birth` before `age`. A trigger derives age from DOB; the API still uses the same `sp_user_profile_save` parameter contract.
- Partner banks are never deleted. `banks.is_valid=TRUE` means cooperating; `FALSE` means cooperation stopped.
- `bank_accounts.account_number` is stored before `status`. A link can only be cancelled; the historical row remains.
- Deposit requires an amount of at least 50,000 VND / 5 USD / 5 EUR. Partner-bank linking is optional metadata.
- Withdrawal requires an amount of at least 50,000 VND / 5 USD / 5 EUR (emptying the wallet is always allowed). Partner-bank linking is optional metadata.
- Per-currency weekly limits and minimums are stored in `currency_rules` (see `MULTI_CURRENCY_GUIDE.md`).
- Transfer requires active sender and receiver wallets, VND/USD/EUR wallets, live FX conversion for different currencies, a 1% fee deducted from the converted target amount, source-currency minimums (50,000 VND / 5 USD / 5 EUR), sufficient balance and sufficient weekly transfer limit. Partner-bank linking is optional and does not block wallet-to-wallet transfers.
- Balances are updated only when a transaction moves from `PENDING` to `SUCCESS`. Transfer settlement and both transfer audit records are committed atomically by `sp_ChuyenTien`.
- Users, profiles, wallets, banks, bank links, transactions and audit logs cannot be physically deleted by normal application operations. The API database account can execute approved stored procedures only.

## API compatibility

Stored procedure names and parameter order used by the existing Python repositories are preserved. Start the API from the project root:

```bash
python -m uvicorn src.api:app --host 0.0.0.0 --port 8000
```

Ensure `config.json` contains database user `ewallet_app` and password `514160` (or change both the grant script and config together).


Multi-currency details and upgrade steps are documented in the project-root `MULTI_CURRENCY_GUIDE.md`. For new installations, use `All_Triggers.sql` and `All_Procedures.sql`; do not execute individual legacy trigger fragments separately.
