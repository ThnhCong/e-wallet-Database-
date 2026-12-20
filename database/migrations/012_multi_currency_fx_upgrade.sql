-- Multi-currency upgrade for an existing ewallet database (MySQL 8.0+).
-- Run once AFTER the original All_Migrations.sql. Then re-run All_Triggers.sql and All_Procedures.sql.
USE ewallet;
ALTER TABLE wallets DROP CHECK chk_wallets_currency;
ALTER TABLE wallets ADD CONSTRAINT chk_wallets_currency CHECK (currency IN ('VND','USD','EUR'));
ALTER TABLE transactions
  ADD COLUMN received_amount DECIMAL(15,2) NULL AFTER amount,
  ADD COLUMN exchange_rate DECIMAL(18,8) NOT NULL DEFAULT 1.00000000 AFTER received_amount,
  ADD COLUMN conversion_fee DECIMAL(15,2) NOT NULL DEFAULT 0.00 AFTER exchange_rate,
  ADD COLUMN source_currency VARCHAR(3) NULL AFTER conversion_fee,
  ADD COLUMN target_currency VARCHAR(3) NULL AFTER source_currency,
  ADD CONSTRAINT chk_transactions_received_amount CHECK (received_amount IS NULL OR received_amount >= 0),
  ADD CONSTRAINT chk_transactions_exchange_rate CHECK (exchange_rate > 0),
  ADD CONSTRAINT chk_transactions_conversion_fee CHECK (conversion_fee >= 0),
  ADD CONSTRAINT chk_transactions_currency_codes CHECK ((source_currency IS NULL OR source_currency IN ('VND','USD','EUR')) AND (target_currency IS NULL OR target_currency IN ('VND','USD','EUR')));
CREATE TABLE IF NOT EXISTS currency_exchange_rates (
  base_currency VARCHAR(3) NOT NULL,
  quote_currency VARCHAR(3) NOT NULL,
  rate DECIMAL(18,8) NOT NULL,
  provider VARCHAR(80) NOT NULL,
  fetched_at DATETIME NOT NULL,
  PRIMARY KEY (base_currency,quote_currency),
  CONSTRAINT chk_fx_currency CHECK (base_currency IN ('VND','USD','EUR') AND quote_currency IN ('VND','USD','EUR')),
  CONSTRAINT chk_fx_pair CHECK (base_currency<>quote_currency),
  CONSTRAINT chk_fx_rate CHECK (rate>0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
